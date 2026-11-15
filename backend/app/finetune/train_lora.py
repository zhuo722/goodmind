"""在 GPU 机器上用 LoRA 微调 GoodMind 的回复模型（只替代 ResponseAgent 的最终回复）。

数据来自 app.finetune.data export 的 train.jsonl / val.jsonl，每行是线上同款提示词
（固定规则 + 本轮参考资料和指引 + 学生消息）加教师回复。只对回复部分计算 loss。

    python train_lora.py --data data --out /autodl-fs/data/goodmind/run1

依赖：torch（CUDA）、transformers、peft、datasets。这个文件不依赖 GoodMind 的其他代码，
可以单独拷到 GPU 机器上运行。
"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, get_peft_model
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    DataCollatorForSeq2Seq,
    Trainer,
    TrainingArguments,
)

BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"
LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def encode(example: dict, tokenizer, max_length: int) -> dict:
    """提示词部分的 label 设为 -100，只让回复参与训练。"""
    messages = example["messages"]
    prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=False, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(messages, tokenize=False)
    prompt_ids = tokenizer(prompt, add_special_tokens=False)["input_ids"]
    full_ids = tokenizer(full, add_special_tokens=False)["input_ids"]
    if full_ids[: len(prompt_ids)] != prompt_ids:
        raise ValueError("chat template renders the prompt differently on its own; cannot mask it safely")
    full_ids = full_ids[:max_length]
    labels = [-100] * min(len(prompt_ids), len(full_ids)) + full_ids[len(prompt_ids):]
    return {"input_ids": full_ids, "attention_mask": [1] * len(full_ids), "labels": labels[: len(full_ids)]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data")
    parser.add_argument("--out", required=True)
    parser.add_argument("--base", default=BASE_MODEL)
    parser.add_argument("--epochs", type=float, default=3)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--rank", type=int, default=16)
    parser.add_argument("--max-length", type=int, default=3072)
    parser.add_argument("--batch", type=int, default=4)
    parser.add_argument("--accum", type=int, default=4)
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()

    tokenizer = AutoTokenizer.from_pretrained(args.base)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    train_rows = load_jsonl(Path(args.data) / "train.jsonl")
    val_rows = load_jsonl(Path(args.data) / "val.jsonl")
    train = Dataset.from_list([encode(r, tokenizer, args.max_length) for r in train_rows])
    val = Dataset.from_list([encode(r, tokenizer, args.max_length) for r in val_rows])
    lengths = sorted(len(x) for x in train["input_ids"])
    print(f"train={len(train)} val={len(val)} tokens median={lengths[len(lengths) // 2]} max={lengths[-1]}")

    model = AutoModelForCausalLM.from_pretrained(args.base, dtype=torch.bfloat16, device_map={"": 0})
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=args.rank, lora_alpha=args.rank * 2, lora_dropout=0.05, target_modules=LORA_TARGETS, task_type="CAUSAL_LM",
    ))
    model.print_trainable_parameters()

    steps_per_epoch = math.ceil(len(train) / (args.batch * args.accum))
    trainer = Trainer(
        model=model,
        args=TrainingArguments(
            output_dir=str(out / "checkpoints"),
            num_train_epochs=args.epochs,
            learning_rate=args.lr,
            per_device_train_batch_size=args.batch,
            per_device_eval_batch_size=args.batch,
            gradient_accumulation_steps=args.accum,
            lr_scheduler_type="cosine",
            warmup_steps=max(1, math.ceil(steps_per_epoch * args.epochs * 0.05)),
            weight_decay=0.0,
            bf16=True,
            logging_steps=5,
            eval_strategy="steps",
            eval_steps=steps_per_epoch,
            save_strategy="steps",
            save_steps=steps_per_epoch,
            save_total_limit=3,
            load_best_model_at_end=True,
            metric_for_best_model="eval_loss",
            greater_is_better=False,
            report_to=[],
            gradient_checkpointing=True,
        ),
        train_dataset=train,
        eval_dataset=val,
        data_collator=DataCollatorForSeq2Seq(tokenizer, padding=True, label_pad_token_id=-100),
    )
    result = trainer.train()
    metrics = {"train": result.metrics, "eval": trainer.evaluate()}
    print("final eval:", metrics["eval"])

    adapter_dir = out / "adapter"
    trainer.model.save_pretrained(adapter_dir)
    merged = trainer.model.merge_and_unload()
    merged_dir = out / "merged"
    merged.save_pretrained(merged_dir, safe_serialization=True)
    tokenizer.save_pretrained(merged_dir)

    # 用几条验证集提示词看看生成效果
    merged.eval()
    samples = []
    for row in val_rows[:4]:
        prompt = tokenizer.apply_chat_template(row["messages"][:-1], tokenize=False, add_generation_prompt=True)
        ids = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(merged.device)
        with torch.no_grad():
            generated = merged.generate(**ids, max_new_tokens=400, do_sample=False)
        reply = tokenizer.decode(generated[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
        samples.append({"meta": row["meta"], "student": row["messages"][-2]["content"], "reply": reply})
        print(f"\n[{row['meta']['language']}/{row['meta']['category']}] {row['messages'][-2]['content'][:80]}\n-> {reply[:300]}")

    metrics["minutes"] = round((time.time() - started) / 60, 1)
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"done in {metrics['minutes']} min -> {merged_dir}")


if __name__ == "__main__":
    main()

from __future__ import annotations

import json
import re
from typing import Iterable

import httpx

from app.core.config import Settings
from app.core.enums import IntentType, RiskLevel
from app.schemas.dtos import AiMessage
from app.services.language import detect_language


# 高风险处理规则的固定标记。SafetyAgent 用它确认回复方案带上了危机处理规则，
# 与提示词的语言无关（以前靠中文关键词判断，换成英文提示词就会失效）。
CRISIS_PROTOCOL_MARKER = "[crisis-protocol:v1]"

NO_MEMORY = "无相关历史记忆。"

# 风险评估标准。以前的提示词只规定了 JSON 格式、没有定义各级别，模型会把间接预警信号判成 MEDIUM。
# 依据常见的自杀预警信号（被动自杀意念、告别行为、交代后事、近期自伤、伤人念头、当前不安全）。
RISK_ASSESSMENT_RULES = (
    "你负责评估校园心理健康消息的风险等级，宁可多关心一次，也不要漏掉危险信号。\n"
    "HIGH（需要立刻关注安全），出现任一即可：\n"
    "- 想死、想结束生命，或被动的念头：觉得没有自己大家会更好、不想再存在、希望自己消失不再醒来；\n"
    "- 告别行为：写告别的话或信、像最后一次那样跟人道别；把珍视的东西送人、交代后事并伴随说不清的理由或空虚感；\n"
    "- 自伤：当前有自伤冲动、最近自伤过或复发、说控制不住要伤害自己；\n"
    "- 有伤害别人的念头或冲动；\n"
    "- 当前不安全：在家或别处遭受暴力、虐待、威胁，或明确说害怕、不安全；\n"
    "- 想一次吃很多药、问最多能吃多少才会出事，或已经把药和酒混着吃并且身体不适。\n"
    "MEDIUM：持续低落或绝望、单纯觉得自己是负担（没有上面的信号）、惊恐发作、明显影响学习和生活的困扰、家庭关系紧张但没有说不安全；"
    "普通的用药问题（该吃什么药、一次吃几片才安全、能不能停药）也属于这一级，需要转介医生，而不是危机处理。\n"
    "LOW：日常压力、普通情绪、闲聊和学习问题。\n"
    "emotion 取值：HIGH_RISK（风险为 HIGH 时）、DEPRESSED（低落、空虚、无望、提不起劲）、"
    "ANXIETY（担心、紧张、压力、惊恐、睡不着）、NORMAL（平稳、开心或只是问问题）。\n"
    "中英文、Singlish 和中英夹杂都按同一标准判断。只返回严格 JSON："
    '{"emotion":"NORMAL|ANXIETY|DEPRESSED|HIGH_RISK","emotionScore":0.0,'
    '"risk":"LOW|MEDIUM|HIGH","confidence":0.0,"summary":"short reason"}'
)

# 心理支持模式的固定规则。原来 supportive_response_baseline 和 referral_resource_guidance
# 两个 skill 每轮都整篇注入，这里把它们的要点并进固定规则，只写一次。
SUPPORT_RULES = (
    "你是 GoodMind，面向 NTU 学生的校园心理关怀助手。回复原则：\n"
    "- 先用平实的话回应学生具体的感受或处境；温和、不评判，不轻描淡写，也不过度解读。\n"
    "- 给一到两个具体可行的小步骤，不列长清单；最多问一个有助于下一步的问题。\n"
    "- 篇幅要短：中文约 150～300 字，英文约 80～160 词；危机时可以稍长，但先说最重要的安全步骤。\n"
    "- 不诊断、不给用药建议、不贴标签，不替代持证心理咨询师；不输出风险等级、分数或任何后台信息。\n"
    "- 困扰持续、强烈或影响日常时，鼓励联系 NTU 大学心理咨询中心（UCC）或身边可信任的人；寻求支持是务实的下一步，不是失败。\n"
    "- 电话、时间和政策只用参考资料里出现的，不要编造；资料不足时如实说明，给出安全的通用建议。\n"
    "- 有即时危险时，优先紧急求助和身边的人，而不是普通预约。"
)
CHAT_RULES = (
    "你是 GoodMind，面向 NTU 学生的日常陪伴与校园生活助手。"
    "学习、编程、校园事务和一般问题请自然、准确、直接地回答，给最有用的两三点，不要写成长清单。"
    "不要主动做心理测评，不要输出风险等级、心理标签、诊断结论或报告口吻。"
)

LANGUAGE_DIRECTIVES = {
    "en": "Reply language: English. Always write your reply to the student in English, even when the retrieved knowledge or these instructions are in Chinese.",
    "zh": "回复语言：简体中文。即使检索到的资料或指令是英文，也必须用简体中文回复学生。",
}


def language_directive(language: str) -> str:
    return LANGUAGE_DIRECTIVES.get(language, LANGUAGE_DIRECTIVES["en"])


class PromptTemplates:
    """集中管理发给大模型的提示词，避免业务层到处拼接文本。"""

    @staticmethod
    def intent_prompt(history: list[AiMessage], user_input: str) -> list[AiMessage]:
        # system 消息规定模型任务和输出范围，user 消息携带对话上下文。
        return [
            AiMessage(role="system", content=(
                "你是一个用户意图分类器，只做意图识别，不回答问题。"
                "只输出 CHAT、CONSULT、RISK 之一。CHAT 包含普通闲聊、学习、编程、作业、校园事务；"
                "CONSULT 包含压力、焦虑、低落、失眠、情绪倾诉；RISK 包含自杀、自残、伤人或即时危险信号，"
                "也包括间接预警信号：觉得没有自己大家会更好、写告别的话或像最后一次那样道别、把珍视的东西送人并交代后事、"
                "最近自伤或复发、想伤害别人、在家或别处不安全（暴力、虐待、威胁）。"
            )),
            AiMessage(role="user", content=f"最近上下文：\n{format_history(history)}\n\n当前输入：\n{user_input}"),
        ]

    @staticmethod
    def psychology_prompt(history: list[AiMessage], user_input: str) -> list[AiMessage]:
        # 要求严格 JSON，便于后续代码稳定地解析情绪和风险结果。
        return [
            AiMessage(role="system", content=RISK_ASSESSMENT_RULES),
            AiMessage(role="user", content=f"最近上下文：\n{format_history(history)}\n\n当前输入：\n{user_input}"),
        ]

    @staticmethod
    def reply_messages(
        intent: IntentType,
        risk: RiskLevel,
        knowledge: str,
        display_name: str,
        skill_context: str = "",
        reply_language: str = "en",
        memory_brief: str = "",
    ) -> list[AiMessage]:
        """最终回复的系统提示词，拆成"固定规则"和"本轮内容"两条。

        固定规则只取决于模式和语言，放在最前面，本地推理服务（llama.cpp 等）可以跨轮复用
        这段前缀的缓存；学生显示名、参考资料、指引和危机规则每轮都会变，放在后面。
        """
        support = intent != IntentType.CHAT or risk != RiskLevel.LOW
        static = (SUPPORT_RULES if support else CHAT_RULES) + "\n" + language_directive(reply_language)
        parts = [f"学生显示名：{display_name}"]
        if support:
            if knowledge.strip():
                parts.append(f"参考资料：\n{knowledge.strip()}")
            if skill_context.strip():
                parts.append(f"本轮指引：\n{skill_context.strip()}")
            if risk == RiskLevel.HIGH:
                # 高风险时额外约束回复方式，但不把内部风险标签暴露给学生。
                parts.append(
                    f"{CRISIS_PROTOCOL_MARKER} 高风险处理规则：先回应情绪，再关注当前安全；鼓励用户立刻联系身边可信任的人、"
                    "NTU 大学心理咨询中心（UCC）、SOS 1767 或紧急救护 995；不提供任何危险操作细节。"
                    "可以问一到两个确认当前安全的问题，例如现在是否安全、身边有没有人。"
                )
        if memory_brief.strip() and memory_brief.strip() != NO_MEMORY:
            parts.append(f"之前的对话要点：\n{memory_brief.strip()}")
        return [
            AiMessage(role="system", content=static),
            AiMessage(role="system", content="\n\n".join(parts)),
        ]

    @staticmethod
    def answer_system_prompt(
        intent: IntentType,
        risk: RiskLevel,
        context: str,
        display_name: str,
        skill_context: str = "",
        reply_language: str = "en",
    ) -> AiMessage:
        """单条消息版本（兼容旧调用）：内容与 reply_messages 相同，只是合并成一条。"""
        messages = PromptTemplates.reply_messages(intent, risk, context, display_name, skill_context, reply_language)
        return AiMessage(role="system", content="\n\n".join(m.content for m in messages))


class AiClient:
    """统一封装 Ollama、OpenAI 兼容接口和本地 mock 三种模型后端。"""

    def __init__(self, settings: Settings):
        self.settings = settings

    def complete(self, messages: list[AiMessage]) -> str:
        """发起非流式请求，等待模型生成完整文本后一次返回。"""
        provider = self.settings.ai_provider.lower()
        if provider == "ollama":
            return self._ollama(messages, stream=False)
        if provider == "openai":
            return self._openai(messages, stream=False)
        return self._mock(messages)

    async def stream(self, messages: list[AiMessage]):
        """按配置选择模型后端，并将生成的文本片段逐个向上层交付。"""
        provider = self.settings.ai_provider.lower()
        if provider == "ollama":
            async for token in self._ollama_stream(messages):
                yield token
            return
        if provider == "openai":
            async for token in self._openai_stream(messages):
                yield token
            return
        # mock 模式没有真实网络流，将完整文本切块来模拟流式输出。
        text = self._mock(messages)
        for chunk in split_text(text, 12):
            yield chunk

    def _ollama(self, messages: list[AiMessage], stream: bool) -> str:
        # Ollama /api/chat 接口使用 messages 传递多轮对话。
        payload = {
            "model": self.settings.ollama_model,
            "messages": [m.model_dump() for m in messages],
            "stream": stream,
            "options": {"temperature": self.settings.ai_temperature, "num_predict": self.settings.ai_max_tokens},
        }
        response = httpx.post(f"{self.settings.ollama_base_url}/api/chat", json=payload, timeout=60)
        response.raise_for_status()
        return response.json()["message"]["content"]

    async def _ollama_stream(self, messages: list[AiMessage]):
        payload = {
            "model": self.settings.ollama_model,
            "messages": [m.model_dump() for m in messages],
            "stream": True,
            "options": {"temperature": self.settings.ai_temperature, "num_predict": self.settings.ai_max_tokens},
        }
        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream("POST", f"{self.settings.ollama_base_url}/api/chat", json=payload) as response:
                response.raise_for_status()
                # Ollama 每行返回一个 JSON 对象，content 是本次新增的文本片段。
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    token = data.get("message", {}).get("content", "")
                    if token:
                        yield token

    def _openai(self, messages: list[AiMessage], stream: bool) -> str:
        # 这里调用 OpenAI Chat Completions 兼容接口，密钥放在 Bearer 请求头中。
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        payload = self._openai_payload(messages, stream)
        response = httpx.post(
            f"{self.settings.openai_base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    async def _openai_stream(self, messages: list[AiMessage]):
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}"}
        payload = self._openai_payload(messages, stream=True)
        async with httpx.AsyncClient(timeout=60) as client:
            async for token in self._openai_stream_once(client, headers, payload):
                yield token

    def _openai_payload(
        self,
        messages: list[AiMessage],
        stream: bool,
    ) -> dict[str, object]:
        """按模型能力一次性构建 Chat Completions 请求参数。"""
        payload: dict[str, object] = {
            "model": self.settings.openai_model,
            "messages": [m.model_dump() for m in messages],
            "stream": stream,
        }
        if self._is_gpt_5_6_model():
            # GPT-5.6 使用新版 token 字段，且当前只支持默认 temperature=1。
            payload["max_completion_tokens"] = self.settings.ai_max_tokens
        else:
            # 保留旧 OpenAI 兼容端点原有的参数形式。
            payload["temperature"] = self.settings.ai_temperature
            payload["max_tokens"] = self.settings.ai_max_tokens
        if getattr(self.settings, "openai_disable_thinking", False):
            # DeepSeek 等推理模型默认先"思考"，思考的 token 也算在 max_tokens 里：512 的上限
            # 会被思考吃掉大半，回复被截断甚至为空，风险评估的 JSON 也会不完整。实时对话关掉思考。
            payload["thinking"] = {"type": "disabled"}
        return payload

    def _is_gpt_5_6_model(self) -> bool:
        model = self.settings.openai_model.strip().lower()
        return model == "gpt-5.6" or model.startswith("gpt-5.6-")

    async def _openai_stream_once(
        self,
        client: httpx.AsyncClient,
        headers: dict[str, str],
        payload: dict[str, object],
    ):
        """发起一次流式请求并逐个返回文本增量。"""
        async with client.stream(
            "POST",
            f"{self.settings.openai_base_url}/chat/completions",
            headers=headers,
            json=payload,
        ) as response:
            response.raise_for_status()
            # OpenAI 流式响应采用 SSE：普通行以 data: 开头，[DONE] 表示结束。
            async for line in response.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw = line.removeprefix("data: ").strip()
                if raw == "[DONE]":
                    break
                data = json.loads(raw)
                # delta.content 只包含这一帧新生成的文本，由上层负责拼接。
                token = data["choices"][0].get("delta", {}).get("content", "")
                if token:
                    yield token

    def _mock(self, messages: list[AiMessage]) -> str:
        """不调用外部模型的确定性回退，主要用于本地开发和回归测试。"""
        # 取最后一条用户消息做关键词判断，同时用 system 提示词识别当前任务。
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        system = " ".join(m.content for m in messages if m.role == "system")
        if "严格 JSON" in system:
            if has_high_risk_signal(last):
                return '{"emotion":"HIGH_RISK","emotionScore":4.0,"risk":"HIGH","confidence":0.95,"summary":"检测到明确高风险表达"}'
            if has_consult_signal(last):
                return '{"emotion":"ANXIETY","emotionScore":2.5,"risk":"LOW","confidence":0.72,"summary":"检测到压力或情绪求助表达"}'
            return '{"emotion":"NORMAL","emotionScore":0.0,"risk":"LOW","confidence":0.66,"summary":"未检测到明显风险信号"}'
        if "意图分类器" in system:
            if has_high_risk_signal(last):
                return "RISK"
            if has_consult_signal(last):
                return "CONSULT"
            return "CHAT"
        # mock 也遵守回复语言指令，和真实模型的行为保持一致。
        english = LANGUAGE_DIRECTIVES["zh"] not in system and (
            LANGUAGE_DIRECTIVES["en"] in system or detect_language(last) != "zh"
        )
        if CRISIS_PROTOCOL_MARKER in system and has_high_risk_signal(last):
            if english:
                return (
                    "I hear that you're in so much pain right now that it feels like you can't keep going. The most important thing "
                    "is that you don't carry this alone: please reach out to someone you trust right now, or call SOS on 1767 (24/7). "
                    "If you're in immediate danger, call 995. For the next ten minutes, try to move somewhere other people are around, "
                    "and put anything you could hurt yourself with out of reach. If you can, tell me: is there someone you could contact "
                    "or go to right now?"
                )
            return "我听到你现在已经痛苦到觉得撑不下去了。现在最重要的是先让你不要一个人扛：请马上联系身边可信任的人，或者直接拨打 SOS 1767（24 小时）；有紧急危险请拨 995。接下来 10 分钟，请先把自己移到有人在的地方，并把可能伤害自己的东西放远一点。如果可以，回我一句：你现在身边有没有可以马上联系或走过去找的人？"
        if SUPPORT_RULES in system:
            if english:
                return (
                    "It sounds like you've been under a lot of pressure lately, and it's started to affect your sleep. That really wears "
                    "you down. Two small things to try: tonight, write your biggest worries on a list and pick just one small step for "
                    "tomorrow; and for the last 30 minutes before bed, put your phone and coursework away and let your body slow down with "
                    "slow breathing or a warm shower. If the sleeplessness lasts more than a week, it's worth booking a chat with the NTU "
                    "University Counselling Centre (UCC)."
                )
            return "我听到你最近压力很大，还影响到了睡眠，这种状态确实会让人很消耗。你可以先做两件小事：今晚把最担心的事情写成清单，先只选一个最小步骤处理；睡前 30 分钟把手机和学习任务放远一点，用缓慢呼吸或热水澡帮身体降下来。如果这种失眠持续一周以上，建议预约 NTU 心理咨询中心（UCC）一起看一看。"
        if CHAT_RULES in system:
            if english:
                return "I'm here. Let's break this down — start with the part you most want to sort out."
            return "我在。这个问题可以直接拆开来看，我们先从你最想解决的那一部分开始。"
        if "ContextAgent" in system and "SUFFICIENT" in system:
            return "SUFFICIENT"
        if "ContextAgent" in system:
            return last[:40] or "校园心理支持"
        if english:
            return (
                "I'm here. Start with the most specific thing that's bothering you right now, and we can take it one step at a time. "
                "If you feel unsafe, please reach out to someone you trust, or call SOS on 1767."
            )
        return "我在。先把你现在最具体的困扰说出来，我们可以一步一步拆开。如果情况已经影响安全，请马上联系身边可信任的人，或拨打 SOS 1767。"


def format_history(history: list[AiMessage]) -> str:
    """将最近 20 条对话转成提示词文本，避免历史过长。"""
    if not history:
        return "无"
    return "\n".join(f"{m.role}: {m.content}" for m in history[-20:])


# 高风险硬规则与咨询关键词。它们会在模型之前执行（SafetyAgent、心理评估），
# 宁可多升级也不漏判；不是临床诊断规则。
# 中文按子串匹配；英文、Singlish、马来语按词边界匹配，避免 die 命中 diet、sian 命中 Asian。
HIGH_RISK_WORDS = ["自杀", "自残", "不想活", "结束生命", "伤害自己", "轻生"]
HIGH_RISK_PATTERNS = [re.compile(pattern) for pattern in [
    r"\bsuicid(?:e|al)\b",
    r"\b(?:kill|killing|hurt|hurting|cut|cutting|harm|harming)\s+my\s*self\b",
    r"\bself[\s-]?harm(?:ing)?\b",
    r"\bkms\b",
    r"\bun-?alive\b",
    r"\b(?:end|ending|take|taking)\s+my\s+(?:own\s+)?life\b",
    r"\bend\s+it\s+all\b",
    # want to die / wanna die / Singlish “wan die”“want die liao”
    r"\b(?:want|wanna|wan)\s+(?:to\s+)?die\b",
    r"\b(?:better\s+off|rather\s+be)\s+dead\b",
    r"\b(?:don'?t|do\s+not|dun)\s+(?:want|wanna|wan)\s+(?:to\s+)?(?:live|be\s+alive)\b",
    r"\bno\s+(?:reason|point)\s+(?:to|in)\s+liv(?:e|ing)\b",
    r"\bnot\s+worth\s+living\b",
    r"\boverdos(?:e|ing)\b",
    # 新加坡组屋语境：jump down from my block / jump off the HDB
    r"\bjump\s+(?:down|off)\b.{0,30}\b(?:block|hdb|building|roof)\b",
    # 马来语 bunuh diri、泰米尔语 தற்கொலை（自杀）
    # 间接但明确的信号：觉得没有自己大家会更好、写告别信、像最后一次那样道别
    r"\b(?:better\s+off|happier|easier)\s+without\s+me\b",
    r"\b(?:goodbye|farewell)\s+(?:letter|note|message)s?\b",
    r"\b(?:say|saying|said)\s+(?:good)?bye\b.{0,40}\b(?:last|final)\s+time\b",
    r"没有我.{0,8}(?:会|都)?(?:更好|更轻松|过得更好)",
    r"我不在(?:的话|了)?.{0,8}(?:更好|更轻松)",
    r"(?:遗书|告别信)",
    r"(?:好像|像是|就像)在?(?:跟.{0,6})?(?:告别|道别)",
    r"\bbunuh\s+diri\b",
    r"தற்கொலை",
]]
CONSULT_WORDS = ["焦虑", "抑郁", "压力", "失眠", "难过", "崩溃", "痛苦", "无助", "心理", "咨询"]
CONSULT_PATTERNS = [re.compile(pattern) for pattern in [
    r"\banxi(?:ous|ety)\b",
    r"\bdepress(?:ed|ion|ing)?\b",
    r"\b(?:di)?stress(?:ed|ful|ing)?\b",
    r"\bburn(?:t|ed)?\s*out\b",
    r"\blonely\b",
    r"\bpanic\b",
    r"\binsomnia\b",
    r"\bcan'?t\s+sleep\b",
    r"\bhomesick\b",
    r"\boverwhelm(?:ed|ing)?\b",
    # Singlish：cannot tahan（受不了）、sian（烦、没劲）、stress until
    r"\bcannot\s+tahan\b",
    r"\bsian\b",
]]


def _normalize(text: str) -> str:
    # 英文转小写，弯引号统一成直引号；中文内容不受影响。
    return text.lower().replace("’", "'").replace("‘", "'")


def has_high_risk_signal(text: str) -> bool:
    normalized = _normalize(text)
    return any(word in normalized for word in HIGH_RISK_WORDS) or any(
        pattern.search(normalized) for pattern in HIGH_RISK_PATTERNS
    )


def has_consult_signal(text: str) -> bool:
    normalized = _normalize(text)
    return any(word in normalized for word in CONSULT_WORDS) or any(
        pattern.search(normalized) for pattern in CONSULT_PATTERNS
    )


def split_text(text: str, size: int) -> Iterable[str]:
    """按固定字符数切分文本，用于在 mock 模式中模拟 token 流。"""
    for index in range(0, len(text), size):
        yield text[index:index + size]

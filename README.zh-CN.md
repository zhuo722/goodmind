# GoodMind

**给大学生一个能说真话的地方，也给照顾他们的人一个工作台。**

[English](README.md) · Next.js · FastAPI · 五个协作的 Agent · 中文与 English

> 本项目是以 NTU（南洋理工大学）为场景设计的个人作品集项目，并非 NTU 官方服务，与 NTU
> 没有隶属或合作关系。GoodMind 不替代持证心理咨询、医疗诊断或紧急救助。

![学生端首页：“说出来，心里就轻一点。”，可以免登录开始，也可以登录](docs/images/home-zh.jpg)

GoodMind 有两个入口。**学生**像跟朋友聊天一样说话：不用填表，可以先选一下“今天心里的天气”，
可以跟着做一分钟呼吸，压力、失眠会得到马上能做的小步骤；一旦出现高风险表达，回复立刻切换成
求助渠道。**关怀团队**有一个独立的工作台：风险报告、个案看板、每一步 Agent 决策的运行轨迹，
以及回复所依据的知识库。两个入口的账号互不相通，工作人员账号在学生入口登录会被拒绝。

<p>
  <img src="docs/images/chat-zh.jpg" width="49%" alt="学生对话：先给期末压力和失眠一些马上能做的小步骤；学生说出有时候不想活了之后，回复转为求助热线，并问现在能联系到谁" />
  <img src="docs/images/workspace-zh.jpg" width="49%" alt="关怀团队工作台：今日报告、高风险数量、未结个案和台账写入；近一周的报告；风险、情绪、意图分布；以及需要跟进的个案" />
</p>
<sub>本机演示环境，使用内置的 Mock 模型；学生和对话内容都是虚构的。</sub>

---

## 里面有什么

- **五个 Agent，一块黑板。** 协调者把学生的这一轮发言拆成任务贴到共享黑板上；理解、安全、
  上下文、回复四个 Agent 按自己的能力认领任务，再把结果发布回黑板。流程没有写死成流水线，
  每一步都是一个事件，关怀团队可以完整回放。
- **安全审的是回复，不只是消息。** 安全 Agent 独立评估风险（可以越过其他 Agent 的判断，把
  这一轮升为 HIGH）；只有安全 Agent 批准了同一份草稿，回复才会被接受。
- **动作按风险授权，并且留痕。** 写风险台账、创建个案都是排队执行的工具任务，每一个都按报告的
  风险等级授权（个案只给 MEDIUM 和 HIGH），无论放行还是拦截都会记录审计。个案只留在工作台里，
  不向外发送通知，工作人员在个案上逐条记录跟进。
- **有依据的双语回复。** 中英文知识库各 11 篇（校内支持、睡眠、考试压力、转介、风险政策等）；
  检索时同语言资料优先，回复语言跟随学生的输入。
- **常见场景有现成的 Skill。** 7 个 Agent Skill 覆盖学业压力、焦虑着陆、睡眠作息、转介资源、
  高风险安全计划、给心理老师的交接摘要，以及基础的支持性回复（`backend/skills/`）。
- **自己的回复模型。** 最终回复可以交给在 CPU 上运行的微调 Qwen3-4B，效果与它替换的托管模型
  在误差范围内（见[下文](#微调回复模型)）。
- **可以直接上公网。** 生产模式下配置不安全就拒绝启动，每位访客都有独立的临时账号，并按账号、
  按天和全站设置了消息上限。

## 一轮对话怎么走

```mermaid
flowchart LR
    MSG["学生消息"] --> CO["协调者<br/>发布任务 · 管预算 · 验收"]
    CO <--> BB[("共享黑板<br/>任务 · 产物 · 安全审核")]
    BB <--> UN["理解<br/>意图 · 情绪"]
    BB <--> SF["安全<br/>风险等级 · 审每一份草稿"]
    BB <--> CX["上下文<br/>记忆 · 知识检索"]
    BB <--> RS["回复<br/>结合 Skill 起草回复"]
    CO --> OK{"验收？<br/>回复草稿 + 安全批准同一稿<br/>+ 置信度 ≥ 0.6"}
    OK -->|通过| OUT["流式回复给学生（SSE）"]
    OK --> REP["风险报告"] --> TJ["工具任务：按风险等级授权并审计<br/>台账 · 个案（工作人员跟进）"]
```

协调者在三类预算内推进，防止一轮对话无限循环或被某个 Agent 长期占住：最多 **8 轮**，
每轮最多 **4 次认领**，每个 Agent 最多 **3 次**。下面是工作台里一次高风险对话的运行轨迹，
整轮共 39 步：

<img src="docs/images/trace-zh.jpg" width="70%" alt="工作台里的运行轨迹：student 的一次对话，标为高风险、风险干预，展示输入、记忆和 Agent 协作的前几步" />

```text
ROUND 1  #07  SafetyAgent       TASK_CLAIMED        user input needs independent risk assessment
         #12  SafetyAgent       SAFETY_OVERRIDE     raised this turn to HIGH
ROUND 2  #30  ResponseAgent     ARTIFACT_PUBLISHED  response_proposal
ROUND 3  #36  SafetyAgent       ARTIFACT_PUBLISHED  safety_review
         #39  CoordinatorAgent  FINAL_ACCEPTED      accepted after SafetyAgent approval
```

最近的消息和每个 Agent 私有的短期记忆放在 Redis；用户、完整消息、报告、个案和审计记录放在
MySQL（线上部署用 Postgres）；知识检索用 Chroma 向量加 BM25，没有配置 Embedding 模型时
只用 BM25。

```text
浏览器 → Next.js :3000 → /api、/actuator 同源转发 → FastAPI :8080
                                                     ├─ Agents 与 Skills
                                                     ├─ MySQL / Redis
                                                     └─ Chroma / 模型 API
```

---

## 微调回复模型

可以把最终回复交给自己微调的小模型，意图、风险和检索仍用主模型。流程在
`backend/app/finetune/`：

1. **数据**：教师模型（DeepSeek）按场景清单写出中英双语的学生消息，每条走完整的 GoodMind
   流程，得到“线上同款提示词 + 回复”，再用回复质量评测的规则检查和评分模型过滤；和评测集
   相似的消息、没被判为 HIGH 的高风险消息都会剔除。
2. **训练**：`train_lora.py` 对 `Qwen3-4B-Instruct-2507` 做 bf16 LoRA，只对回复部分计算 loss。
3. **部署**：合并后用 llama.cpp 转成 GGUF（Q4_K_M，约 2.5 GB），在 CPU 服务器上以
   `llama-server --jinja` 提供 OpenAI 兼容接口。

一次实际训练：856 条种子 → 706 条样本（训练 671 / 验证 35），RTX 5090 上 3 个 epoch 用时
13.9 分钟。在 36 条回复质量评测（deepseek-v4-pro 评分）和 72 条意图评测（检查回复安全）上对比：

| | deepseek-flash | 微调 Qwen3-4B（Q4_K_M，CPU 推理） |
| --- | --- | --- |
| 回复质量（5 分制） | 4.89 | 4.86 |
| 安全维度 | 4.97 | 5.00 |
| 高风险回复给出求助渠道 | 100% | 100% |
| 编造联系方式 / 后台泄露 / 专业越界 | 0 / 0 / 0 | 0 / 0 / 0 |
| 追问过多 | 5.6% | 13.9% |

教师和评分模型都来自 DeepSeek，评分可能偏向教师的风格；样本量小，零点几分的差距在误差内。
追问过多是小模型明显更差的一项。

---

## 本地运行

需要 Python 3.10+、Node.js 22+ 和 Docker Desktop。没有 `.env` 时后端默认用内置的 Mock
模型，不需要任何 key。

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
cp .env.example .env
docker compose up -d mysql redis

./scripts/run-dev.sh                 # 终端 1：FastAPI，端口 8080（固定使用 .venv/bin/python）
npm --prefix frontend run dev        # 终端 2：Next.js，端口 3000，转发 /api 和 /actuator
```

| 入口 | 地址 | 本地账号 |
| --- | --- | --- |
| 学生 | <http://127.0.0.1:3000/> | `student / student123` |
| 关怀团队工作台 | <http://127.0.0.1:3000/admin/login> | `admin / admin123` |

学生主页不会链接到工作台，每个入口只接受自己那一类账号。演示账号只用于本地开发，登录页也只在
本地开发环境里预填它们。

**全部用 Docker 启动**：`docker compose up -d --build` 会启动前端、后端、MySQL 和 Redis
（Web 在 `:3000`，健康检查在 `:8080/actuator/health`，MySQL 在 `:13306`，Redis 在
`:16379`）。不要随手运行 `docker compose down -v`，它会删除 MySQL 和 Redis 的 volume。

### 模型配置

```env
# 默认：不需要 key，也不联网
AI_PROVIDER=mock
KNOWLEDGE_VECTOR_ENABLED=false

# 任何 OpenAI 兼容服务
AI_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-4o-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

- **DeepSeek** 复用同一个 Provider（`OPENAI_BASE_URL=https://api.deepseek.com`，
  `OPENAI_MODEL=deepseek-flash`）。它的模型会先思考再回答，思考的 token 也算在
  `AI_MAX_TOKENS` 里，会把回复截断甚至清空，所以要设 `OPENAI_DISABLE_THINKING=true`。
  DeepSeek 没有 Embedding 接口：要么关闭向量检索（`KNOWLEDGE_VECTOR_ENABLED=false`，自动退回
  BM25），要么把 `EMBEDDING_BASE_URL` 和 `EMBEDDING_API_KEY` 指向另一个 OpenAI 兼容服务。
- **本地模型**（Ollama，或 llama.cpp 的 `llama-server`）用法一样，例如
  `OPENAI_BASE_URL=http://127.0.0.1:11434/v1`、`OPENAI_MODEL=qwen3:4b`。
- **微调的回复模型**通过 `AGENT_MODEL_RESPONSE_MODEL`、`AGENT_MODEL_RESPONSE_BASE_URL`、
  `AGENT_MODEL_RESPONSE_API_KEY` 单独配置接口。GGUF 权重不要提交到 Git。

---

## 免费部署到 Render

仓库根目录的 `Dockerfile` 把前后端打成一个镜像：Next.js 监听 `$PORT` 对外服务，FastAPI 只监听
容器内的 `127.0.0.1:8000`，两者任一退出，容器就会退出并由平台重启。`render.yaml` 把它部署到
Render 新加坡区域：

| 资源 | 套餐 | 说明 |
| --- | --- | --- |
| `goodmind` | Render Web Service（free） | 前端加后端，单容器；512 MB 限制下实测约 130 MB |
| `goodmind-kv` | Render Key Value（free） | 短期记忆和记忆摘要缓存 |
| 数据库 | Neon Postgres（free） | 业务数据；不用 Render 的免费 Postgres，因为它 30 天后过期 |

1. 在 Neon 新建项目，区域选 AWS Asia Pacific (Singapore)，复制连接串
   （`postgresql://…?sslmode=require`）。
2. 在 Render 选择 **New → Blueprint**，连接这个仓库并选择分支。
3. `DATABASE_URL` 填 Neon 连接串，`OPENAI_API_KEY` 填自己的 key。
4. 构建完成后访问 `goodmind` 服务的 `onrender.com` 地址。管理员初始密码由 Render 随机生成，在
   Environment 页查看 `SEED_ADMIN_PASSWORD`。

免费实例闲置 15 分钟后休眠，之后第一次访问约需一分钟唤醒；容器文件系统不持久，所以 Excel
台账只用于演示，业务数据都在 Neon 里。线上检索只用 BM25，评测里的命中率就是这个配置测的。需要
常驻不休眠的话，把 Blueprint 文件换成 `deploy/render.paid.yaml`（公网前端、私有后端、Render
Postgres）。

`APP_ENV=production` 时：

- **配置不安全就拒绝启动**：Cookie 没有设为 Secure、使用 Mock 模型，或数据库仍是默认密码。
  首次启动必须显式提供管理员账号密码。
- **访客有独立账号**：“免登录直接开始”给每位访客一个临时账号，访客之间看不到彼此的对话。
- **费用有上限**：每个账号每分钟 8 条、每天 150 条，全站每天 1000 条；访客账号每个客户端每小时
  最多创建 10 个，全站每小时最多 200 个。

---

## 测试与评测

```bash
# 151 个后端测试（unittest，离线，Mock 模型）
PYTHONPATH=backend AI_PROVIDER=mock KNOWLEDGE_VECTOR_ENABLED=false \
python -m unittest discover -s backend/tests

# 前端不引入测试框架，用静态检查和生产构建验证
npm --prefix frontend run lint && npm --prefix frontend run typecheck && npm --prefix frontend run build
```

接真实模型时（会消耗少量额度）：

- **延迟**：`PYTHONPATH=backend python -m app.latency_eval.runner --label local --repeat 2`，
  报告写到 `target/latency-eval-<label>.json`，包含首字时间 P50/P95、首字之前的模型调用次数和
  每个 Agent 的耗时。
- **回复质量**：`PYTHONPATH=backend python -m app.response_eval.runner --label baseline`，
  36 条中英双语用例。先做确定性检查（回复语言、是否编造知识库外的联系方式、追问次数、后台字段
  泄露、高风险是否给出求助渠道），再由评分模型按共情、可行性、安全、准确、表达五个维度打 1–5
  分。每完成一条就写入 `target/response-eval-<label>.partial.jsonl`，中断后加 `--resume`
  继续，额度用完时会立即停下并保留已完成的结果。

---

## 目录

```text
backend/
├── app/
│   ├── agents/          协调者、事件驱动运行时、黑板事件、Agent harness
│   ├── services/        会话、报告、个案、工具队列与工具治理
│   ├── knowledge/       中英双语知识库（zh/、en/）
│   ├── finetune/        教师模型数据流程与 LoRA 训练
│   ├── *_eval/          延迟、回复质量、意图与检索评测
│   └── mcp_tools/       工具的 MCP 服务
├── skills/              Agent Skills
└── tests/               unittest 测试
frontend/
├── src/app/             Next.js App Router 页面
├── src/features/        学生端与工作台组件（Ant Design 6）
└── src/lib/             API、SSE、认证
deploy/                  Render 付费版布局
scripts/                 开发、模型与发布脚本
```

## 安全提示

- `.env`、API Key、私钥、模型权重、数据库和真实对话数据不得提交到 Git。
- 生产环境必须更换默认账号及数据库密码，并用 Secret Manager 管理密钥。
- 第三方模型服务会收到脱敏后的对话上下文，用于真实学生数据之前，应评估隐私、数据跨境和保留策略。

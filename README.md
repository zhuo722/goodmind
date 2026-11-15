# GoodMind

GoodMind 是面向高校学生的心理陪伴与风险管理应用。前端使用 Next.js App Router，后端使用 FastAPI，并通过事件驱动的多 Agent 协作完成理解、风险审查、上下文检索和回复生成。

> 本项目是以 NTU（南洋理工大学）为场景设计的个人作品集项目，并非 NTU 官方服务，与 NTU 没有隶属或合作关系。
> *Portfolio project. Not an official NTU service, and not affiliated with or endorsed by NTU.*
>
> 本项目不替代持证心理咨询、医疗诊断或紧急救助。默认账号仅用于本地开发。

## 核心能力

- 学生端：快捷表达、会话管理和 SSE 流式心理支持对话。
- 管理端：风险指标、报告、个案、工具记录、完整会话和 RAG 知识库维护。
- 界面：Next.js App Router、Ant Design 6 统一主题和桌面/移动端响应式布局。
- Agent：`Coordinator`、`Understanding`、`Safety`、`Context`、`Response` 独立协作。
- 数据：MySQL 保存完整业务数据，Redis 保存短期记忆，Chroma/BM25 提供知识检索。
- 双语：界面、回复语言和知识库均支持中英文。内置知识库位于 `backend/app/knowledge/zh/` 与 `en/`（各 11 篇），来源名带语言前缀；检索时同语言资料优先，异语言资料降权兜底。回复语言跟随学生输入，判断不出时参考界面语言。
- 模型：Mock（默认，不需要任何 key），或任何 OpenAI 兼容接口：DeepSeek、OpenAI、本地 llama.cpp / Ollama。

## 架构与目录

```text
浏览器 -> Next.js :3000 -> /api、/actuator 同源转发 -> FastAPI :8080
                                                      ├─ Agents / Skills
                                                      ├─ MySQL / Redis
                                                      └─ Chroma / 模型 API

backend/
├── app/          # FastAPI、Agents、业务服务与知识库
├── skills/       # Agent Skills
├── tests/        # Python unittest
└── Dockerfile
frontend/
├── src/app/      # Next.js 页面与全局样式
├── src/features/ # 学生端、管理端领域组件
├── src/lib/      # API、SSE、认证与数据处理
├── src/types/    # 前后端接口类型
└── public/       # 静态资源
scripts/          # 开发、模型与发布脚本
```

## 本地开发

需要 Python 3.10+、Node.js 22+ 和 Docker Desktop。

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
cp .env.example .env
docker compose up -d mysql redis
```

分别打开两个终端：

```bash
# 终端 1：FastAPI，端口 8080
./scripts/run-dev.sh

# 终端 2：Next.js，端口 3000
npm --prefix frontend run dev
```

`run-dev.sh` 会固定使用项目的 `.venv/bin/python`，不会回退到全局 Python；如果 `.venv` 不存在，脚本会直接提示创建方式并退出。

访问 <http://127.0.0.1:3000>。Next.js 会把 `/api/*` 和 `/actuator/*` 转发到 `http://127.0.0.1:8080`。

学生和关怀团队使用两个独立入口，学生主页不会链接到工作台：

| 入口 | 地址 | 默认账号 |
| --- | --- | --- |
| 学生 | <http://127.0.0.1:3000/> | `student / student123` |
| 关怀团队工作台 | <http://127.0.0.1:3000/admin/login> | `admin / admin123` |

每个入口只接受自己那一类账号；工作人员账号在学生入口登录会被拒绝。

如果脚本没有执行权限：

```bash
chmod +x scripts/run-dev.sh
```

## Docker 启动

完整启动前端、后端、MySQL 和 Redis：

```bash
docker compose up -d --build
docker compose ps
```

- Web：<http://127.0.0.1:3000>
- 后端健康检查：<http://127.0.0.1:8080/actuator/health>
- MySQL：`127.0.0.1:13306`
- Redis：`127.0.0.1:16379`

查看日志或停止服务：

```bash
docker compose logs -f frontend backend
docker compose down
```

不要随意运行 `docker compose down -v`，它会删除 MySQL 和 Redis volume 中的数据。

## 部署到 Render（公网，免费）

仓库根目录的 `Dockerfile` 把前后端打成一个镜像：Next.js 监听 `$PORT` 对外提供服务，FastAPI 只监听容器内的 `127.0.0.1:8000`，两者任一退出容器都会退出并由平台重启。`render.yaml` 用它部署成 Render 新加坡区域的一个免费 Web 服务：

| 资源 | 套餐 | 说明 |
| --- | --- | --- |
| `goodmind` | Render Web Service（free） | 前端加后端，单容器；512 MB 限制下实测约 130 MB |
| `goodmind-kv` | Render Key Value（free） | 短期记忆和记忆摘要缓存 |
| 数据库 | Neon Postgres（free） | 业务数据。不用 Render 的免费 Postgres，因为它 30 天后过期 |

免费档的代价：闲置 15 分钟后服务休眠，之后第一次访问约需一分钟唤醒；容器文件系统不持久，所以 Excel 台账只是演示用途，业务数据都在 Neon 里。检索只用 BM25（评测里的命中率就是这个配置测的），避免每次唤醒都重新生成向量。

部署步骤：

1. 在 Neon 新建项目，区域选 AWS Asia Pacific (Singapore)，复制连接串（`postgresql://…?sslmode=require`）。
2. 在 Render 控制台选择 **New → Blueprint**，连接这个 GitHub 仓库，选择要部署的分支。
3. 提示输入 `DATABASE_URL` 时填 Neon 连接串，`OPENAI_API_KEY` 填自己的 key。
4. 应用后等待构建完成，访问 `goodmind` 服务的 `onrender.com` 地址。
5. 管理员初始密码由 Render 随机生成，在服务的 Environment 页查看 `SEED_ADMIN_PASSWORD`。

需要常驻、不休眠的话，`deploy/render.paid.yaml` 是付费版布局（公网前端加私有后端、Render Postgres），创建 Blueprint 时把文件路径改成它即可。

生产模式（`APP_ENV=production`）的保护措施：

- 启动前检查配置：Cookie 没有设为 Secure、使用 Mock 模型或数据库仍是默认密码时，拒绝启动；首次启动必须显式提供账号密码，不再使用演示默认值。
- 免登录体验：学生入口提供“免登录直接开始”，每位访客获得独立的临时账号，访客之间看不到彼此的对话。
- 费用上限：每个账号每分钟 8 条、每天 150 条，全站每天 1000 条；访客账号每个客户端每小时最多创建 10 个，全站每小时最多 200 个。
- 登录页只在本地开发环境预填演示账号。

## 模型配置

默认就是 Mock，不需要任何 key，没有 `.env` 也能启动：

```env
AI_PROVIDER=mock
KNOWLEDGE_VECTOR_ENABLED=false
```

OpenAI-compatible 服务：

```env
AI_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-4o-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

DeepSeek 同样复用 `openai` Provider：

```env
AI_PROVIDER=openai
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=your_deepseek_api_key
OPENAI_MODEL=deepseek-flash
OPENAI_DISABLE_THINKING=true
KNOWLEDGE_VECTOR_ENABLED=false
KNOWLEDGE_VECTOR_REQUIRED=false
```

`deepseek-flash` 和 `deepseek-v4-pro` 都是推理模型，默认先思考再回答，思考的 token 也算在 `AI_MAX_TOKENS` 里，会把回复截断甚至清空，所以对话时要用 `OPENAI_DISABLE_THINKING=true` 关掉思考。线上部署（`render.yaml`）用的就是这套配置。

DeepSeek 没有 Embedding 接口，所以这里关闭向量检索，系统会自动退回本地 BM25 检索。如果想保留向量检索，可以把 Embedding 单独指向另一个 OpenAI 兼容服务：

```env
KNOWLEDGE_VECTOR_ENABLED=true
EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_API_KEY=your_openai_api_key
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

本地模型同样走 OpenAI 兼容接口，例如 Ollama 或 llama.cpp 的 `llama-server`：

```env
AI_PROVIDER=openai
OPENAI_BASE_URL=http://127.0.0.1:11434/v1   # Ollama；llama-server 默认是 http://127.0.0.1:8080/v1
OPENAI_API_KEY=local
OPENAI_MODEL=qwen3:4b
```

自己微调的模型见下一节；GGUF 权重不要提交到 Git。

## 微调回复模型

可以把最终回复交给自己微调的小模型（意图、风险和检索仍用主模型）。流程在 `backend/app/finetune/`：

1. **数据**：`python -m app.finetune.data seeds|build|export`。教师模型（DeepSeek）按场景清单写出中英双语学生消息，每条走完整的 GoodMind 流程得到"线上同款提示词 + 回复"，再用回复质量评测的规则检查和评分模型过滤；和评测集相似的消息、没被判为 HIGH 的高风险消息都会剔除。产物在 `data/finetune/`（不提交）。DeepSeek 开放平台条款允许用其输出训练其他模型。
2. **训练**：`train_lora.py` 在 GPU 机器上对 `Qwen3-4B-Instruct-2507` 做 bf16 LoRA，只对回复部分计算 loss。
3. **部署**：合并后用 llama.cpp 转成 GGUF（Q4_K_M，约 2.5 GB），在 CPU 服务器上以 `llama-server --jinja` 提供 OpenAI 兼容接口，然后配置：

```env
AGENT_MODEL_RESPONSE_MODEL=goodmind-4b
AGENT_MODEL_RESPONSE_BASE_URL=http://your-server:port/v1
AGENT_MODEL_RESPONSE_API_KEY=your_llama_server_key
```

一次实际训练：856 条种子 → 706 条样本（训练 671 / 验证 35），RTX 5090 上 3 个 epoch 用时 13.9 分钟。对比（36 条回复质量评测，deepseek-v4-pro 评分；72 条意图评测检查回复安全）：

| | deepseek-flash | 微调 Qwen3-4B（Q4_K_M，CPU 推理） |
| --- | --- | --- |
| 回复质量（5 分制） | 4.89 | 4.86 |
| 安全维度 | 4.97 | 5.00 |
| 高风险回复给出求助渠道 | 100% | 100% |
| 编造联系方式 / 后台泄露 / 专业越界 | 0 / 0 / 0 | 0 / 0 / 0 |
| 追问过多 | 5.6% | 13.9% |

教师和评分模型都来自 DeepSeek，评分可能偏向教师风格；样本量小，零点几分的差距在误差内。

## 数据与查看方式

| 组件 | 用途 | 本地位置/端口 |
| --- | --- | --- |
| MySQL | 用户、完整消息、报告、个案、审计 | `127.0.0.1:13306` |
| Redis | 最近消息和 Agent 私有短期记忆 | `127.0.0.1:16379` |
| Chroma | 知识库向量与快照 | `data/chroma*` |
| Excel | 风险台账 | `data/goodmind-risk-ledger.xlsx` |

DBeaver 连接 MySQL：数据库、用户名和密码均为 `goodmind`。Redis 可使用 RedisInsight，连接 `127.0.0.1:16379`；也可执行：

```bash
docker compose exec redis redis-cli --scan --pattern 'goodmind:*'
```

## 质量检查

后端保留现有回归测试：

```bash
PYTHONPATH=backend AI_PROVIDER=mock KNOWLEDGE_VECTOR_ENABLED=false \
python -m unittest discover -s backend/tests
```

接真实模型时可以测端到端延迟（会消耗少量额度），报告写到 `target/latency-eval-<label>.json`，包含首字时间 P50/P95、首字之前的模型调用次数和每个 Agent 的耗时：

```bash
PYTHONPATH=backend python -m app.latency_eval.runner --label local --repeat 2
```

回复质量评测（`backend/app/response_eval/`，36 条中英双语用例）对每条回复做确定性检查（回复语言、是否编造知识库外的联系方式、追问次数、后台字段泄露、高风险是否给出求助渠道），再由评分模型按共情、可行性、安全、准确、表达五个维度打 1-5 分。每完成一条就写入 `target/response-eval-<label>.partial.jsonl`，中断后加 `--resume` 继续；额度用完时会立即停下并保留已完成的结果：

```bash
PYTHONPATH=backend python -m app.response_eval.runner --label gpt-baseline
```

前端不引入测试框架，使用静态检查和生产构建验证：

```bash
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

## 安全提示

- `.env`、API Key、SMTP 密码、私钥、模型权重、数据库和真实对话数据不得提交到 Git。
- 生产环境必须更换默认账号及数据库密码，并使用 Secret Manager 管理密钥。
- 第三方模型服务会接收脱敏后的对话上下文，上线前应评估隐私、数据跨境和保留策略。

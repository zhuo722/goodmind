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
- 模型：支持 Mock、OpenAI-compatible API（包括 DeepSeek）和 Ollama。

## 架构与目录

```text
浏览器 -> Next.js :3000 -> /api、/actuator 同源转发 -> FastAPI :8080
                                                      ├─ Agents / Skills
                                                      ├─ MySQL / Redis
                                                      └─ Chroma / 模型 API

backend/
├── app/          # FastAPI、Agents、业务服务与知识库
├── skills/       # Agent Skills
├── models/       # 本地模型描述文件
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

## 部署到 Render（公网）

仓库根目录的 `render.yaml` 是 Render Blueprint，全部资源都在新加坡区域：

| 资源 | 类型 | 说明 |
| --- | --- | --- |
| `goodmind-web` | Web Service（Docker） | 公网入口，Next.js 通过私有网络把 `/api/*` 转发给后端 |
| `goodmind-api` | Private Service（Docker） | FastAPI 后端，没有公网地址 |
| `goodmind-db` | Render Postgres | 业务数据；代码同时支持 MySQL（本地）和 Postgres（Render） |
| `goodmind-kv` | Render Key Value | 短期记忆和记忆摘要缓存 |

部署步骤：

1. 在 Render 控制台选择 **New → Blueprint**，连接这个 GitHub 仓库，选择要部署的分支。
2. 在审核页确认各资源的套餐和费用；提示输入 `OPENAI_API_KEY` 时填入自己的 key。
3. 应用后等待构建完成，访问 `goodmind-web` 的 `onrender.com` 地址。
4. 管理员初始密码由 Render 随机生成，在 `goodmind-api` 的 Environment 页查看 `SEED_ADMIN_PASSWORD`。

生产模式（`APP_ENV=production`）的保护措施：

- 启动前检查配置：Cookie 没有设为 Secure、使用 Mock 模型或数据库仍是默认密码时，拒绝启动；首次启动必须显式提供账号密码，不再使用演示默认值。
- 免登录体验：学生入口提供“免登录直接开始”，每位访客获得独立的临时账号，访客之间看不到彼此的对话。
- 费用上限：每个账号每分钟 8 条、每天 150 条，全站每天 1000 条；访客账号每个客户端每小时最多创建 10 个，全站每小时最多 200 个。
- 登录页只在本地开发环境预填演示账号。

## 模型配置

首次运行建议在 `.env` 使用 Mock：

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
OPENAI_MODEL=deepseek-chat
KNOWLEDGE_VECTOR_ENABLED=false
KNOWLEDGE_VECTOR_REQUIRED=false
```

DeepSeek 没有 Embedding 接口，所以这里关闭向量检索，系统会自动退回本地 BM25 检索。如果想保留向量检索，可以把 Embedding 单独指向另一个 OpenAI 兼容服务：

```env
KNOWLEDGE_VECTOR_ENABLED=true
EMBEDDING_BASE_URL=https://api.openai.com/v1
EMBEDDING_API_KEY=your_openai_api_key
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

Ollama 配置示例：

```env
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=goodmind-qwen2.5-7b-ft:latest
```

本地模型权重放在 `backend/models/goodmind-qwen2.5-7b-ft/`，不要提交 GGUF 文件。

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

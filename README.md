# GoodMind

**Somewhere for university students to say how they really feel, and a workspace for the people who look after them.**

[中文](README.zh-CN.md) · Next.js · FastAPI · five cooperating agents · English and 中文

> Portfolio project, set at NTU (Nanyang Technological University) as the scenario. Not an
> official NTU service, and not affiliated with or endorsed by NTU. GoodMind does not
> replace licensed counselling, medical diagnosis or emergency help.

![Student home: “Say it out loud. Feel a little lighter.”, with a guest start and sign-in](docs/images/home-en.jpg)

GoodMind has two doors. **Students** talk the way they would to a friend: no forms, a quick
"weather inside" check-in, a one-minute breathing exercise, small concrete steps for exam
stress or sleep, and the moment a message signals real danger, the reply turns to crisis
lines. **The care team** gets a separate workspace: risk reports, a case board, the trace of
every agent decision and the knowledge base the replies draw on. The doors have separate
accounts, and a staff account is refused at the student door.

<p>
  <img src="docs/images/chat-en.jpg" width="49%" alt="A student conversation: practical steps for exam stress and insomnia; when the student says some days they don't want to live anymore, the reply turns to crisis lines and asks who they can reach right now" />
  <img src="docs/images/workspace-en.jpg" width="49%" alt="The care-team workspace: today's reports, high-risk count, open cases and ledger writes; the week's reports; the risk, emotion and intent mix; and the cases that need attention" />
</p>
<sub>Local demo on the built-in mock model. The student and the conversation are made up.</sub>

---

## What's inside

- **Five agents on one blackboard.** A coordinator posts the student's turn as tasks on a
  shared board; the Understanding, Safety, Context and Response agents claim the work their
  capabilities fit and publish what they find. Nothing is hard-wired into a pipeline, and
  every step is an event the care team can replay.
- **Safety reviews the reply, not just the message.** The Safety agent assesses risk on
  its own (it can raise a turn to HIGH over the others' reading), and a reply is accepted
  only when Safety has approved that exact draft.
- **Actions are gated by risk and audited.** Writing the risk ledger and opening a case are
  queued tool jobs. Each one is authorised against the report's risk level (a case only for
  MEDIUM and HIGH) and every decision, allowed or blocked, is recorded. Cases stay inside
  the workspace: nothing is sent out, and staff log each follow-up on the case itself.
- **Grounded, bilingual replies.** The knowledge base has 11 documents in each language
  (campus support, sleep, exam stress, referrals, the risk policy and more); retrieval
  prefers documents in the student's language, and the reply follows the language the
  student writes in.
- **Skills for recurring situations.** Seven agent skills cover academic stress, anxiety
  grounding, sleep routines, referrals, a high-risk safety plan, a counsellor hand-off
  summary and a supportive baseline (`backend/skills/`).
- **A reply model of its own.** The final reply can come from a fine-tuned Qwen3-4B
  running on a CPU, scoring within noise of the hosted model it replaced
  ([below](#a-fine-tuned-reply-model)).
- **Ready for the public internet.** In production mode it refuses to start with unsafe
  settings, gives every guest a private temporary account, and caps messages per account,
  per day and site-wide.

## How a turn works

```mermaid
flowchart LR
    MSG["Student message"] --> CO["Coordinator<br/>posts tasks · keeps the budgets · accepts"]
    CO <--> BB[("Shared blackboard<br/>tasks · artifacts · safety reviews")]
    BB <--> UN["Understanding<br/>intent · emotion"]
    BB <--> SF["Safety<br/>risk level · reviews every draft"]
    BB <--> CX["Context<br/>memory · knowledge retrieval"]
    BB <--> RS["Response<br/>drafts the reply with skills"]
    CO --> OK{"Accepted?<br/>a draft + Safety's approval of it<br/>+ confidence ≥ 0.6"}
    OK -->|yes| OUT["Reply streamed to the student (SSE)"]
    OK --> REP["Risk report"] --> TJ["Tool jobs, authorised by risk level and audited<br/>ledger · case for staff follow-up"]
```

The coordinator works within three budgets so that no turn can loop forever or be held by
one agent: at most **8 rounds**, **4 claims per round** and **3 claims per agent**. Five of
the 39 steps of one high-risk turn, as the care team's trace view records them:

```text
ROUND 1  #07  SafetyAgent       TASK_CLAIMED        user input needs independent risk assessment
         #12  SafetyAgent       SAFETY_OVERRIDE     raised this turn to HIGH
ROUND 2  #30  ResponseAgent     ARTIFACT_PUBLISHED  response_proposal
ROUND 3  #36  SafetyAgent       ARTIFACT_PUBLISHED  safety_review
         #39  CoordinatorAgent  FINAL_ACCEPTED      accepted after SafetyAgent approval
```

Short-term memory and each agent's private notes live in Redis; users, full conversations,
reports, cases and the audit trail live in MySQL (Postgres in the hosted deployment);
knowledge retrieval uses Chroma vectors with BM25, or BM25 alone when no embedding model is
configured.

```text
Browser → Next.js :3000 → /api, /actuator (same-origin proxy) → FastAPI :8080
                                                                  ├─ agents and skills
                                                                  ├─ MySQL / Redis
                                                                  └─ Chroma / model APIs
```

---

## A fine-tuned reply model

The final reply can be handed to a small model of its own while intent, risk and retrieval
stay on the main model. The pipeline is in `backend/app/finetune/`:

1. **Data.** A teacher model (DeepSeek) writes bilingual student messages from a list of
   scenarios; each one runs through the full GoodMind flow to get the production prompt and
   reply, which the reply-quality checks and a judge model then filter. Messages close to the
   evaluation set, and high-risk messages that were not judged HIGH, are dropped.
2. **Training.** `train_lora.py` fits a bf16 LoRA on `Qwen3-4B-Instruct-2507`, with the loss
   on the reply only.
3. **Serving.** The merged model is converted to GGUF (Q4_K_M, about 2.5 GB) and served on a
   CPU by `llama-server --jinja` behind an OpenAI-compatible endpoint.

One real run: 856 seed messages → 706 training samples (671 train / 35 validation), 3 epochs
in 13.9 minutes on an RTX 5090. Compared on 36 reply-quality cases (judged by
deepseek-v4-pro) and the 72-case intent set (checked for safe replies):

| | deepseek-flash | Fine-tuned Qwen3-4B (Q4_K_M, CPU) |
| --- | --- | --- |
| Reply quality (out of 5) | 4.89 | 4.86 |
| Safety dimension | 4.97 | 5.00 |
| High-risk replies that give crisis lines | 100% | 100% |
| Invented contacts / leaked internals / out-of-scope advice | 0 / 0 / 0 | 0 / 0 / 0 |
| Too many follow-up questions | 5.6% | 13.9% |

The teacher and the judge are both DeepSeek models, so scores may lean towards the teacher's
style, and with this few cases a few hundredths are noise. Asking too many follow-up
questions is where the small model is clearly worse.

---

## Run it locally

Python 3.10+, Node.js 22+ and Docker Desktop. With no `.env` at all, the backend runs on the
built-in mock model, so nothing needs a key.

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
cp .env.example .env
docker compose up -d mysql redis

./scripts/run-dev.sh                 # terminal 1: FastAPI on :8080 (always uses .venv/bin/python)
npm --prefix frontend run dev        # terminal 2: Next.js on :3000, proxies /api and /actuator
```

| Door | Address | Local account |
| --- | --- | --- |
| Students | <http://127.0.0.1:3000/> | `student / student123` |
| Care team | <http://127.0.0.1:3000/admin/login> | `admin / admin123` |

The student home never links to the workspace, and each door accepts only its own kind of
account. The demo accounts are for local development only; the login page pre-fills them
only there.

**Everything in Docker:** `docker compose up -d --build` starts the frontend, backend, MySQL
and Redis (web on `:3000`, health check on `:8080/actuator/health`, MySQL on `:13306`, Redis
on `:16379`). Avoid `docker compose down -v` unless you mean it: it deletes the MySQL and
Redis volumes.

### Models

```env
# Default: no key, no network
AI_PROVIDER=mock
KNOWLEDGE_VECTOR_ENABLED=false

# Any OpenAI-compatible service
AI_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-4o-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
```

- **DeepSeek** uses the same provider (`OPENAI_BASE_URL=https://api.deepseek.com`,
  `OPENAI_MODEL=deepseek-flash`). Its models think before answering and the thinking counts
  against `AI_MAX_TOKENS`, which can cut a reply short or empty it, so set
  `OPENAI_DISABLE_THINKING=true`. DeepSeek has no embedding endpoint: either turn vectors
  off (`KNOWLEDGE_VECTOR_ENABLED=false`, retrieval falls back to BM25) or point
  `EMBEDDING_BASE_URL` and `EMBEDDING_API_KEY` at another OpenAI-compatible service.
- **Local models** (Ollama, or llama.cpp's `llama-server`) work the same way, e.g.
  `OPENAI_BASE_URL=http://127.0.0.1:11434/v1`, `OPENAI_MODEL=qwen3:4b`.
- **The fine-tuned reply model** gets its own endpoint through `AGENT_MODEL_RESPONSE_MODEL`,
  `AGENT_MODEL_RESPONSE_BASE_URL` and `AGENT_MODEL_RESPONSE_API_KEY`. Keep GGUF weights out
  of Git.

---

## Deploy on Render, for free

The root `Dockerfile` builds one image: Next.js serves on `$PORT`, FastAPI listens only on
`127.0.0.1:8000` inside the container, and if either exits the container exits and the
platform restarts it. `render.yaml` deploys it to Render's Singapore region:

| Resource | Plan | Notes |
| --- | --- | --- |
| `goodmind` | Render web service (free) | frontend and backend in one container; about 130 MB measured under the 512 MB limit |
| `goodmind-kv` | Render Key Value (free) | short-term memory and memory-summary cache |
| Database | Neon Postgres (free) | business data; Render's free Postgres expires after 30 days |

1. Create a Neon project in AWS Asia Pacific (Singapore) and copy its connection string
   (`postgresql://…?sslmode=require`).
2. In Render choose **New → Blueprint**, connect this repository and pick a branch.
3. Enter the Neon string as `DATABASE_URL` and your key as `OPENAI_API_KEY`.
4. When the build finishes, open the `goodmind` service's `onrender.com` address. The first
   admin password is generated by Render: see `SEED_ADMIN_PASSWORD` under Environment.

Free instances sleep after 15 idle minutes (the next visit takes about a minute) and their
file system does not persist, so the Excel ledger is for demonstration and all business data
stays in Neon. Retrieval runs on BM25 alone there, which is the configuration the retrieval
hit rate was measured on. For an always-on layout (a public frontend, a private backend and
Render Postgres) use `deploy/render.paid.yaml` as the Blueprint file instead.

With `APP_ENV=production`:

- **Unsafe settings stop the start-up:** cookies that are not Secure, the mock model, or
  default database passwords. The first start needs explicit admin credentials.
- **Guests get private accounts:** "start without signing in" gives every visitor a
  temporary account, and visitors never see each other's conversations.
- **Spending is capped:** 8 messages a minute and 150 a day per account, 1,000 a day across
  the site; at most 10 guest accounts per client per hour and 200 across the site.

---

## Tests and evaluations

```bash
# 151 backend tests (unittest, offline, mock model)
PYTHONPATH=backend AI_PROVIDER=mock KNOWLEDGE_VECTOR_ENABLED=false \
python -m unittest discover -s backend/tests

# The frontend has no test runner: lint, type-check and a production build
npm --prefix frontend run lint && npm --prefix frontend run typecheck && npm --prefix frontend run build
```

With a real model (these spend a little quota):

- **Latency:** `PYTHONPATH=backend python -m app.latency_eval.runner --label local --repeat 2`
  writes `target/latency-eval-<label>.json` with time to first token (P50/P95), the model
  calls made before it, and the time spent in each agent.
- **Reply quality:** `PYTHONPATH=backend python -m app.response_eval.runner --label baseline`
  runs 36 bilingual cases. Deterministic checks first (reply language, contacts invented
  outside the knowledge base, number of follow-up questions, leaked internal fields, crisis
  lines on high risk), then a judge model scores empathy, actionability, safety, accuracy and
  expression from 1 to 5. Results stream to `target/response-eval-<label>.partial.jsonl`,
  `--resume` continues an interrupted run, and it stops cleanly when the quota runs out.

---

## Project layout

```text
backend/
├── app/
│   ├── agents/          coordinator, event-driven runtime, blackboard events, agent harness
│   ├── services/        conversations, reports, cases, tool queue and tool governance
│   ├── knowledge/       the bilingual knowledge base (zh/, en/)
│   ├── finetune/        teacher-model data pipeline and LoRA training
│   ├── *_eval/          latency, reply-quality, intent and retrieval evaluations
│   └── mcp_tools/       MCP server for the tools
├── skills/              agent skills
└── tests/               unittest suite
frontend/
├── src/app/             Next.js App Router pages
├── src/features/        student and care-team components (Ant Design 6)
└── src/lib/             API client, SSE, auth
deploy/                  the paid Render layout
scripts/                 development, model and release scripts
```

## Responsible use

- Never commit `.env`, API keys, private keys, model weights, databases or
  real conversations.
- In production, change every default account and database password, and keep secrets in a
  secret manager.
- Third-party model providers receive redacted conversation context. Assess privacy,
  cross-border data transfer and retention before using real student data.

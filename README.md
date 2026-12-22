# Student Tutor Agent

A small, deployable tutoring agent built with Python and the Gemini API from Google AI Studio. It adapts explanations to a student's question and can call a safe calculator tool for worked examples.

## Run locally

Requirements: Python 3.10+ and a Gemini API key created in [Google AI Studio](https://aistudio.google.com/app/apikey).

```bash
git clone https://github.com/Madhu-712/student-tutor-agent.git
cd student-tutor-agent
export GEMINI_API_KEY="your-ai-studio-api-key"
python app.py
```

Open `http://localhost:8080`. Keep the API key private; do not commit it to the repository.

Run the tests with `python -m unittest discover -s tests`.

## Deploy to Cloud Run

You need a Google Cloud project with billing enabled, the Google Cloud CLI, and permission to deploy Cloud Run services and use Secret Manager. The app calls the Gemini API directly using an AI Studio API key; it does not use Vertex AI or Google Cloud credentials for inference.

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
export PROJECT_ID="$(gcloud config get-value project)"
export REGION="us-central1"
export GEMINI_API_KEY="your-ai-studio-api-key"
```

Enable the deployment APIs and Secret Manager, then store the API key as a secret:

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project "$PROJECT_ID"
gcloud iam service-accounts create tutor-agent --project "$PROJECT_ID"
gcloud secrets create gemini-api-key --replication-policy=automatic --project "$PROJECT_ID"
printf %s "$GEMINI_API_KEY" | gcloud secrets versions add gemini-api-key --data-file=- --project "$PROJECT_ID"
gcloud secrets add-iam-policy-binding gemini-api-key \
  --member="serviceAccount:tutor-agent@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor" \
  --project "$PROJECT_ID"
```

From this repository's directory, deploy the service privately with the secret injected at runtime:

```bash
gcloud run deploy student-tutor-agent \
  --source . \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --service-account "tutor-agent@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-secrets "GEMINI_API_KEY=gemini-api-key:latest" \
  --no-allow-unauthenticated
```

The deployer also needs permission to create Cloud Run services, build and upload the container, and use the runtime service account (commonly Cloud Run Admin, Service Account User, and the required Cloud Build/Artifact Registry permissions). Open **IAM** in Google Cloud Console or ask a project administrator if deployment reports a permission error.

The service is private by default. Grant `roles/run.invoker` to the Google account that should access it, then use the authenticated proxy:

```bash
gcloud run services add-iam-policy-binding student-tutor-agent \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --member="user:YOUR_GOOGLE_ACCOUNT" \
  --role="roles/run.invoker"
gcloud run services proxy student-tutor-agent --project "$PROJECT_ID" --region "$REGION"
```

Visit `http://localhost:8080` while the proxy is running. Do not make the service public until you have added student authentication, abuse protections, and spending limits; an unauthenticated public endpoint can incur Gemini API charges.

## System Architecture

```mermaid
flowchart LR
  User["Student / Browser UI (GET /)"] -->|"POST /api/chat (history <= 12 turns)"| Server["Python HTTP Server (app.py)"]
  Secret["Secret Manager (gemini-api-key)"] -->|"GEMINI_API_KEY env"| Server
  Server -->|"generateContent + tool declarations"| Gemini["Gemini API (gemini-2.5-flash)"]
  Gemini -->|"functionCall: calculator"| Calc["Safe AST Calculator (calculate)"]
  Gemini -->|"functionCall: load_tutor_skill"| Skills[".github/skills/*/SKILL.md"]
  Calc -->|"functionResponse"| Gemini
  Skills -->|"functionResponse"| Gemini
  Gemini -->|"Final reply"| Server
  Server -->|"JSON { reply }"| User
```

- **Browser UI (`INDEX_HTML` in `app.py`):** Served at `GET /` (with `GET /healthz` for health checks). Keeps up to `12` conversation turns in browser memory (`MAX_HISTORY_ITEMS = 12`) and sends requests up to `16,384` bytes (`MAX_TEXT_LENGTH = 2,000` characters per message) to `POST /api/chat`.
- **Tutor Server (`app.py`, `ThreadingHTTPServer`):** Attaches `SYSTEM_INSTRUCTION` and tool declarations (`get_tool_declaration()`), then runs up to 3 tool-calling rounds per turn (`tutor_reply`) against `generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent`.
- **Cloud Run & Secret Manager:** Runs as service account `tutor-agent@<PROJECT_ID>.iam.gserviceaccount.com` with `roles/secretmanager.secretAccessor` injecting `GEMINI_API_KEY=gemini-api-key:latest`.

## How it works

- The browser sends the current conversation to a small Python HTTP server.
- The server calls the Gemini API using the `GEMINI_API_KEY` environment variable; Cloud Run reads the key from Secret Manager, not from the repository.
- The model can request the `calculator` tool; the server evaluates arithmetic using a restricted Python `ast` expression parser, never `eval`.
- The model receives short Agent Skill names and descriptions, then loads only the full `SKILL.md` instructions relevant to the current request via `load_tutor_skill`.
- The conversation is held in the browser and is not persisted by the server.

## How to Interact with the Agents

### 1. Interacting with the Student Tutor Agent (Web UI or API)

Open the web UI (`http://localhost:8080` locally/via proxy, or your Cloud Run URL) and ask questions naturally. Example prompts and what they trigger:

- **Step-by-step math + calculator:**
  > *"Solve `3 * (14 + 6) ** 2 / 4` step by step and check the arithmetic."*
  Triggers `load_tutor_skill("step-by-step-math")` and `calculator`.
- **Exam preparation:**
  > *"Prep 5 important questions and answers on Cloud Storage classes for an exam."*
  Triggers `load_tutor_skill("exam-prep")`.
- **Full study pack:**
  > *"Create a study pack on linear regression with examples, FAQs, and MCQs."*
  Triggers `load_tutor_skill("study-pack")`.
- **Source-grounded or visual questions:**
  > *"Summarize this pasted article..."* -> `topic-grounding` | *"Explain this data table..."* -> `visual-decoder`.

You can also call the API directly:

```bash
curl -X POST http://localhost:8080/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Explain quadratic equations step by step and calculate 5**2 - 4*1*6", "history": []}'
```

### 2. Interacting with the Antigravity Agent & Plugins (Development & Cloud Ops)

When working on this repo in Antigravity, you can ask the coding agent to use installed plugins:

- **Using `google-cloud-developer`:**
  > *"Use `google-cloud-developer` to check the `gcloud run deploy` flags and deploy `student-tutor-agent` to Cloud Run."*
  > *"Use `developer-knowledge` MCP to look up Google Cloud Storage storage classes."*

## Tools, `SKILL.md` Skills, and Plugins

### Runtime Tools (`app.py`)

| Tool | Purpose | Implementation |
| --- | --- | --- |
| `calculator` | Evaluates basic arithmetic (`+`, `-`, `*`, `/`, `//`, `%`, `**`) | Restricted `ast.parse` evaluator (`calculate()`) |
| `load_tutor_skill` | Progressive-disclosure loader for tutor skills | Reads `.github/skills/<skill_name>/SKILL.md` (`discover_skills()`) |

### Tutor `SKILL.md` Skills (`.github/skills/`)

Each skill lives in `.github/skills/<skill-name>/SKILL.md` with YAML frontmatter (`name`, `description`) and full instructions:

- [`.github/skills/step-by-step-math/SKILL.md`](.github/skills/step-by-step-math/SKILL.md) — Worked math and STEM derivations.
- [`.github/skills/topic-grounding/SKILL.md`](.github/skills/topic-grounding/SKILL.md) — Source-based and current factual questions.
- [`.github/skills/visual-decoder/SKILL.md`](.github/skills/visual-decoder/SKILL.md) — Interpreting images, charts, tables, and diagrams.
- [`.github/skills/study-pack/SKILL.md`](.github/skills/study-pack/SKILL.md) — Full topic guide, examples, 20 FAQs, 20 MCQs, and exam-prep suite.
- [`.github/skills/exam-prep/SKILL.md`](.github/skills/exam-prep/SKILL.md) — Revision guides, formulas, practice, and mistake analysis.

Add a skill by creating another `SKILL.md` directory with valid frontmatter and focused instructions. Keep always-on behavior concise in the base `SYSTEM_INSTRUCTION`; put task-specific rules in skills. Web search and image uploads are not integrated yet in `app.py`, so their skills explicitly instruct the tutor not to claim those capabilities.

### Antigravity Plugins (`google-cloud-developer`)

This project uses the **Google Cloud Developer** (`google-cloud-developer`) Antigravity plugin for GCP workflows, documentation lookup, and Cloud Run deployment:

- **Plugin `SKILL.md` skills:** `finding-google-skills`, `gcloud`, `google-cloud-recipe-auth`, `google-cloud-recipe-onboarding`, `retrieving-developer-knowledge`
- **Plugin MCP server (`developer-knowledge` at `https://developerknowledge.googleapis.com/mcp`):**
  - `search_documents` — Keyword search across official Google developer docs
  - `answer_query` — Synthesized conceptual answers with citations
  - `get_documents` — Fetch full Markdown pages by document resource name

For full setup, API enablement (`developerknowledge.googleapis.com`), Cloud Run deployment, and optional runtime integration steps, see [docs/google-developer-plugin.md](docs/google-developer-plugin.md).

## Configuration

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | — | API key created in Google AI Studio |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini API model name |
| `PORT` | `8080` | HTTP port provided by Cloud Run |

## Before using with students

This is a learning-project starter, not a production student service. Add student sign-in (for example, Identity Platform or Firebase Authentication), server-side authorization, rate limits, monitoring, and age-appropriate privacy controls before storing student data or exposing it publicly. Avoid collecting personal or sensitive information.

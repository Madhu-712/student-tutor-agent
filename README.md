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

## How it works

- The browser sends the current conversation to a small Python HTTP server.
- The server calls the Gemini API using the `GEMINI_API_KEY` environment variable; Cloud Run reads the key from Secret Manager, not from the repository.
- The model can request the calculator tool; the server evaluates arithmetic using a restricted Python expression parser, never `eval`.
- The model receives short Agent Skill names and descriptions, then loads only the full skill instructions relevant to the current request.
- The conversation is held in the browser and is not persisted by the server.

## Agent Skills and progressive disclosure

Skills live in `.github/skills/<skill-name>/SKILL.md`. Each file has YAML frontmatter with a matching `name` and a short `description`, followed by the full instructions. The tutor sends the names and descriptions to the model as a skill-loading tool; the model calls that tool to load a skill only when it applies.

Available skills:

- `step-by-step-math` for worked math and STEM derivations
- `topic-grounding` for source-based and current factual questions
- `visual-decoder` for interpreting images, charts, tables, and diagrams
- `study-pack` for a full topic guide, including examples, 20 FAQs, 20 MCQs, and the exam-prep suite
- `exam-prep` for revision guides, formulas, practice, and mistake analysis

Add a skill by creating another `SKILL.md` directory with valid frontmatter and focused instructions. Keep always-on behavior concise in the base system instruction; put task-specific rules in skills. Web search and image uploads are not integrated yet, so their skills explicitly instruct the tutor not to claim those capabilities.

## Configuration

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | — | API key created in Google AI Studio |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini API model name |
| `PORT` | `8080` | HTTP port provided by Cloud Run |

## Before using with students

This is a learning-project starter, not a production student service. Add student sign-in (for example, Identity Platform or Firebase Authentication), server-side authorization, rate limits, monitoring, and age-appropriate privacy controls before storing student data or exposing it publicly. Avoid collecting personal or sensitive information.

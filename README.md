# Student Tutor Agent

A small, deployable tutoring agent built with Python and Google Cloud Vertex AI. It adapts explanations to a student's question and can call a safe calculator tool for worked examples.

## Run locally

Requirements: Python 3.10+ and the Google Cloud CLI.

```bash
git clone https://github.com/Madhu-712/student-tutor-agent.git
cd student-tutor-agent
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="your-gcp-project-id"
export GOOGLE_CLOUD_LOCATION="us-central1"
python app.py
```

Open `http://localhost:8080`. Enable the Vertex AI API in the project before chatting:

```bash
gcloud services enable aiplatform.googleapis.com --project "$GOOGLE_CLOUD_PROJECT"
```

Run the tests with `python -m unittest discover -s tests`.

## Deploy to Cloud Run

You need a Google Cloud project with billing enabled, the Google Cloud CLI, and permission to deploy Cloud Run services and attach service accounts. Authenticate and select your project:

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
export PROJECT_ID="$(gcloud config get-value project)"
export REGION="us-central1"
```

Enable the APIs, create a dedicated runtime service account, and grant it access to call Vertex AI:

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com aiplatform.googleapis.com --project "$PROJECT_ID"
gcloud iam service-accounts create tutor-agent --project "$PROJECT_ID"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:tutor-agent@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/aiplatform.user"
```

From this repository's directory, deploy the service privately:

```bash
gcloud run deploy student-tutor-agent \
  --source . \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --service-account "tutor-agent@$PROJECT_ID.iam.gserviceaccount.com" \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT_ID,GOOGLE_CLOUD_LOCATION=$REGION" \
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

Visit `http://localhost:8080` while the proxy is running. Do not make the service public until you have added student authentication, abuse protections, and spending limits; an unauthenticated public endpoint can incur Vertex AI charges.

## How it works

- The browser sends the current conversation to a small Python HTTP server.
- The server calls Gemini on Vertex AI using the Cloud Run service account (no API key is stored in the repository).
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
| `GOOGLE_CLOUD_PROJECT` | — | Google Cloud project containing the Vertex AI endpoint |
| `GOOGLE_CLOUD_LOCATION` | `us-central1` | Vertex AI location |
| `VERTEX_MODEL` | `gemini-2.5-flash` | Vertex AI model name |
| `PORT` | `8080` | HTTP port provided by Cloud Run |

## Before using with students

This is a learning-project starter, not a production student service. Add student sign-in (for example, Identity Platform or Firebase Authentication), server-side authorization, rate limits, monitoring, and age-appropriate privacy controls before storing student data or exposing it publicly. Avoid collecting personal or sensitive information.

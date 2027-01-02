# InterviewOS

InterviewOS is an adaptive technical-interview platform. The React frontend
communicates with one Python FastAPI backend. That backend owns the API,
interview lifecycle, PostgreSQL persistence, and internal LangGraph workflows.
Gemini is the default inference provider; Ollama remains an optional local
provider.

## Current interview scope

- **Technical interview** generates role-specific questions. Add a resume to
  focus the same interview on your projects and technical decisions.
- **Live coding interview** starts a separate three-question round. You can
  start it directly from the dashboard.

Both paths end with a report. HR and behavioral interviews are deferred
and are outside the current release scope.

## Architecture

- `backend/` — Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic,
  LangGraph, LangChain, Gemini integration, and optional Ollama integration.
- `frontend/` — React 19, TypeScript, Vite, Tailwind CSS, Axios, and React
  Router.
- `docs/` — architecture, engineering notes, and interview preparation.
- PostgreSQL 17 or 18 — persistent interviews, questions, criteria, answers, and
  evaluations.

Question generation and answer evaluation invoke LangGraph directly in backend
services. Answers are committed with `PENDING` status before model inference;
inference runs outside database transactions. A failed evaluation keeps the
answer and records `FAILED`.

## Prerequisites

- Windows PowerShell (commands below use PowerShell syntax).
- Python 3.13.
- Node.js and npm (for the Vite frontend).
- PostgreSQL 17 or 18 installed locally.
- A Google Gemini API key for the default provider, or Ollama with
  `gpt-oss:20b` downloaded when selecting the local provider.

## Local setup

### 1. Start PostgreSQL

For the configured Windows workspace, run `.\start-local.ps1` from the
repository root to start the private PostgreSQL 18 instance on localhost:5434
and the backend. Run `npm run dev` in `frontend` in a second terminal.
Stopping the backend leaves PostgreSQL running. To stop this instance, run
`& "$env:ProgramFiles\PostgreSQL\18\bin\pg_ctl.exe" -D "$env:LOCALAPPDATA\InterviewOS\pg18" stop`.

On a fresh machine, start your local PostgreSQL service and create an
`interviewos` database owned by your application role, or reuse an existing
database. Follow the manual steps below with your own port and credentials.

### 2. Create and configure the Python environment

```powershell
Set-Location .\backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `backend\.env` and set `DATABASE_URL` to the PostgreSQL database that
contains the existing InterviewOS schema. URL-encode special characters in the
database username or password. When using Ollama, set `OLLAMA_BASE_URL` if it
is not listening at `http://localhost:11434`.

Before upgrading a database created by the Java application, set
`LEGACY_TIMESTAMP_TIMEZONE` to the timezone used by the Java host when it wrote
the old timezone-naive timestamps. The migration defaults to `UTC`; do not use
that default unless it matches the legacy data. The migration converts those
values to timezone-aware UTC instants and retains all rows.

### 3. Apply the Alembic migration

Run this from `backend/` after verifying the database URL and legacy timezone:

```powershell
alembic upgrade head
```

This migration adopts the existing JPA tables and constraints in place. It
does not drop tables or copy candidate records elsewhere. On an empty database
it creates the Python schema. SQLAlchemy `create_all()` is used only by isolated
tests, never to manage production schema.

### 4. Configure the LLM provider and run the backend

The backend reads provider settings from the process environment first, then
`backend/.env`. The Gemini key is only used by the backend and must never be
placed in frontend environment files. Create the backend env file only when it
does not exist:

```powershell
if (-not (Test-Path .\backend\.env)) {
  Copy-Item .\backend\.env.example .\backend\.env
}
```

Configure these values in `backend/.env` for Gemini:

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-google-ai-studio-api-key
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_TIMEOUT_SECONDS=600
```

The backend uses LangChain's `ChatGoogleGenerativeAI` with Gemini native
JSON-schema structured output. The existing Pydantic schemas validate both
generated question sets and independent criterion assessments. Scores remain
deterministic backend calculations. Transient network/server errors and
explicitly transient rate limits receive at most three attempts with bounded
exponential backoff. Authentication failures and quota exhaustion are surfaced
without retry. Provider switching is explicit; there is no silent fallback.

Gemini free-tier quotas and request limits vary by model, region, account, and
Google policy. Check the current Google AI Studio quota before relying on
free-tier capacity. HTTP 429 quota errors are reported so the user can retry
later or adjust their plan.

To switch explicitly to local Ollama, configure:

```dotenv
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=gpt-oss:20b
OLLAMA_TIMEOUT_SECONDS=600
```

Then start Ollama and ensure the model is installed:

```powershell
ollama pull gpt-oss:20b
ollama serve
```

Ollama keeps its existing structured-output integration. For GPT-OSS,
reasoning is set to `low` with a 4K context and 1K output limit. Gemini and
Ollama use separate configurable timeouts, each bounded at ten minutes. The
question-generation browser request allows an additional minute for validation
and persistence.

Start the API from the repository root with the development script. The
`-StopExisting` switch stops only confirmed InterviewOS listeners on port 8000,
including an orphaned reload worker verified by its parent PID and the
InterviewOS health response. It refuses to stop unverified processes. The
script runs one foreground Uvicorn process with application DEBUG diagnostics
and HTTP access logging; press `Ctrl+C` in that terminal to stop it cleanly:

```powershell
.\backend\scripts\start-dev.ps1 -StopExisting
```

- Health: <http://localhost:8000/api/health>
- Swagger UI: <http://localhost:8000/docs>

The app reads `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`,
`GEMINI_TIMEOUT_SECONDS`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`,
`OLLAMA_TIMEOUT_SECONDS`, `DATABASE_URL`, and `CORS_ORIGINS` from the
environment or `backend/.env`. Shell environment variables take precedence
over `.env` values. For a one-session PowerShell override that does not edit
`backend/.env`:

```powershell
$env:LLM_PROVIDER = 'gemini'
$env:GEMINI_API_KEY = 'your-google-ai-studio-api-key'
$env:GEMINI_MODEL = 'gemini-3.5-flash-lite'
$env:GEMINI_TIMEOUT_SECONDS = '600'
.\backend\scripts\start-dev.ps1 -StopExisting
```

To switch back, set `LLM_PROVIDER=ollama` and configure the Ollama variables
above, then restart the backend.

Ordinary frontend API calls wait up to 30 seconds. Question generation uses an
11-minute request timeout (including response validation and persistence), and
answer evaluation uses a 15-minute timeout. A browser timeout does not cancel
backend inference; retrying question generation with the same interview ID
returns already-persisted questions rather than creating another interview or
question set.

### 5. Start the frontend

In another PowerShell window, from the repository root:

```powershell
Set-Location .\frontend
Copy-Item .env.example .env.local
npm ci
npm run dev
```

Vite serves the frontend at <http://localhost:5173>. The example
`VITE_API_BASE_URL` points to the local backend at `http://localhost:8000`;
change it in `frontend/.env.local` if the backend uses another URL.

## Optional Docker Compose alternative

The Compose PostgreSQL service reuses the named `interviewos-postgres-data`
volume. If this volume is not present on a fresh machine, create it first:

```powershell
docker volume create interviewos-postgres-data
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit the root `.env` and use a local-only password. **Do not start the Compose
PostgreSQL profile while another PostgreSQL container is using this same
volume.** If the existing `interviewos-postgres` container owns the volume,
keep using it or stop that container before starting the profile; do not remove
the volume.

Start the Compose-managed database and wait for it to become healthy:

```powershell
docker compose --profile postgres up -d postgres
docker compose ps
```

Build the backend image, apply the schema migration, then start the API:

```powershell
docker compose build backend
docker compose --profile postgres run --rm backend alembic upgrade head
docker compose up backend
```

Ollama remains on the host and the container uses
`http://host.docker.internal:11434`. To use an already-running host PostgreSQL
container instead, set the root `.env` `DATABASE_URL` host to
`host.docker.internal`, then build, migrate against that database, and start
only the backend service:

```powershell
docker compose build backend
docker compose run --rm backend alembic upgrade head
docker compose up backend
```

## Interview API workflow

The API uses camelCase JSON fields. Invalid requests return HTTP 400, missing
resources return 404, and invalid lifecycle transitions/conflicts return 409.

### Create an interview

```http
POST /api/interviews
Content-Type: application/json

{
  "targetRole": "Backend Engineer",
  "difficulty": "INTERMEDIATE",
  "numberOfQuestions": 2
}
```

The response contains the UUID, role, difficulty, question limit, initial
`CREATED` status, and UTC `createdAt`.

### Generate and persist questions

```http
POST /api/interviews/{interviewId}/questions
```

Returns the persisted ordered question list, including each question's
`evaluationCriteria` and `source`. Repeated calls return the existing list.

### Start, retrieve, and progress

```http
POST /api/interviews/{interviewId}/start
GET  /api/interviews/{interviewId}
GET  /api/interviews/{interviewId}/current-question
POST /api/interviews/{interviewId}/next-question
```

Only a `CREATED` interview with questions can start. Starting sets
`IN_PROGRESS` and current order 1. Current-question retrieval and progression
require `IN_PROGRESS`; the API rejects advancement beyond the final question.

### Submit an answer and evaluate it

```http
POST /api/interviews/{interviewId}/questions/{questionId}/answers
Content-Type: application/json

{"candidateAnswer": "A transaction groups operations atomically."}
```

Only the current question of an `IN_PROGRESS` interview accepts one nonblank
answer. The backend loads evaluation criteria from PostgreSQL; clients cannot
override them. The response includes evaluation status, scores, assessments,
feedback, and any suggested follow-up. If the configured AI provider fails,
the answer remains persisted with `FAILED` status and no evaluation scores.

### Adaptive follow-ups and reporting

The backend uses a valid suggested follow-up only after a completed evaluation
when the overall score is below 7.0 or a criterion is missing/partial, follow-up
criteria are valid and nonempty, and a next question slot exists. A selected
follow-up replaces that next persisted question and preserves its order and the
configured question count.

```http
GET  /api/interviews/{interviewId}/report
POST /api/interviews/{interviewId}/complete
```

The report aggregates persisted questions and answers; it makes no additional
LLM call. Only `IN_PROGRESS` interviews can be completed.

### Résumé-based interviews

On New Interview, paste a project excerpt or choose a text-based PDF or TXT
(up to 5 MiB, at most 10 PDF pages). Scanned images require manual transcription.
Review and edit the extracted text, remove private details and approve sending
up to 8,000 characters to the configured model. Gemini processes it externally.
Only the approved text is sent as optional JSON `{"resumeText":"..."}` on
`POST /api/interviews/{id}/questions`. The original file stays in the browser.
InterviewOS does not store the excerpt in the database. Saved questions and
criteria may contain project details. Retry generation on the same page to
retain the excerpt. History-based generation has no résumé context.

If evaluation fails, use Retry evaluation in the room. The bodyless
`POST /api/interviews/{id}/questions/{questionId}/answers/retry` endpoint
reuses the saved answer and only accepts a failed current question in an
active interview. Retrying makes new provider requests.

For balanced initial questions, use a Projects or Selected Projects heading,
then a project name on its own line, a comma-separated stack on the next line
(e.g. "Tech stack: Python, SQLite"), and project details. Repeat per project.
Recognized projects rotate in document order. If there are fewer slots than
projects, the first projects receive the available slots. Question generation
checks names and common technology aliases in questions and criteria, tries
one correction if needed, and rejects a second mismatch. Unknown tools are
not exhaustively checked. Free-form excerpts without detected projects use
general résumé prompting. Adaptive follow-ups can replace later slots.

### Performance analytics

Open [Analytics](http://localhost:5173/analytics) or use
`GET /api/interviews/analytics?difficulty=INTERMEDIATE`. Omit the filter for
all difficulties. The dashboard uses the latest ten completed interviews by
creation time with at least one completed, scored answer. It includes test
sessions in the local database. Each answer has equal weight in the headline
average. Each chart bar represents one interview, oldest first.

Practice suggestions use the lowest average competency. Up to five missed
concepts are ranked by distinct interview count, matching wording after
normalizing case and whitespace. Links open the latest relevant report.
No model requests are made.

## PowerShell API walkthrough

With the backend on port 8000 and the configured AI provider/PostgreSQL ready:

```powershell
$base = "http://localhost:8000"
$interview = Invoke-RestMethod -Method Post -Uri "$base/api/interviews" `
  -ContentType "application/json" -Body (@{
    targetRole = "Backend Engineer"
    difficulty = "INTERMEDIATE"
    numberOfQuestions = 2
  } | ConvertTo-Json)
$id = $interview.id

$questions = Invoke-RestMethod -Method Post -Uri "$base/api/interviews/$id/questions"
Invoke-RestMethod -Method Post -Uri "$base/api/interviews/$id/start"
$current = Invoke-RestMethod -Method Get -Uri "$base/api/interviews/$id/current-question"

$answer = Invoke-RestMethod -Method Post `
  -Uri "$base/api/interviews/$id/questions/$($current.id)/answers" `
  -ContentType "application/json" `
  -Body (@{ candidateAnswer = "A transaction groups related database operations." } | ConvertTo-Json)
$answer | ConvertTo-Json -Depth 8

if ($questions.Count -gt 1) {
  $current = Invoke-RestMethod -Method Post -Uri "$base/api/interviews/$id/next-question"
  if ($current.source -eq "FOLLOW_UP") {
    Write-Output "Adaptive follow-up replaced the scheduled next question."
  } else {
    Write-Output "The scheduled next question was retained."
  }
  $answer = Invoke-RestMethod -Method Post `
    -Uri "$base/api/interviews/$id/questions/$($current.id)/answers" `
    -ContentType "application/json" `
    -Body (@{ candidateAnswer = "I would test commit and rollback behavior." } | ConvertTo-Json)
}

$report = Invoke-RestMethod -Method Get -Uri "$base/api/interviews/$id/report"
$report | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri "$base/api/interviews/$id/complete"
```

When adapting the walkthrough to a different question count, submit an answer
for each current question and advance only when a next slot remains. An adaptive
follow-up replaces the next question rather than adding one.

## Tests and verification

From `backend/`:

```powershell
python -m compileall -q app tests
python -m pytest -q
```

Tests use an isolated SQLite database and mocked LangGraph model calls. They do
not require PostgreSQL, Ollama, or network access.

From `frontend/`:

```powershell
npm ci
npm run build
npm run lint
```



### Live coding interviews

Open **Live coding interview** on the dashboard or **Coding** in the sidebar.
Each 30-minute round draws one beginner, one intermediate and one advanced
problem from a pool of 12. The last two rounds are excluded from the draw.
The sequence is saved at the start. Resume from history to keep the same
questions. Each question has two hints and a code-only submission. The editor shows two examples and checks 40 hidden
cases (12 fixed and 28 generated per question). Rerunning unchanged code reuses
the last successful run in the open editor. Run tests after editing. The fraction of passing
cases determines the score. The AI provider sees the code and suggests
efficiency improvements separately from grading. A reference strategy is
shown if the provider is unavailable. Drafts survive reloads in the same tab.

JavaScript and TypeScript run locally in a QuickJS WebAssembly worker with
execution and memory limits. TypeScript is transpiled without type checking.
Java, C, C++, Python, Go, Rust and Ruby use Wandbox with explicit opt-in.
The API sends a generated harness, source and inputs to the public compiler
with save disabled. Never submit secrets. Availability depends on Wandbox.
Return one integer per solve call without printing output.

Hidden inputs reach the browser and a modified client could misreport results.
These scores are for practice, not proctored assessment. Preserve existing
versioned prompts when adding problems so saved sessions remain readable.

Run npm test in frontend with Node 24 to check the runner and voice controls.

### Voice controls for technical interviews

Choose an interviewer voice and playback speed independently of dictation
language (English India, US or UK). Auto prefers natural voices where available.
The browser remembers your voice selection. Technical pronunciation adjustments
only affect playback, leaving the question and grading criteria unchanged.
Use Read question aloud for playback, or Dictate answer for live transcription.
Allow microphone access only when you want to dictate. Stop dictation and
review the text before submitting. Changing tabs stops voice activity.
Browser speech support varies. The browser may send audio or question text
to its own speech service. InterviewOS receives the submitted answer as text
and does not record audio. Typing works without microphone permission.

## Evaluation limitations

Verbatim quote matching accepts only case and whitespace normalization and
confirms that the quote occurs in the submitted answer. It does not prove that
the quoted content semantically satisfies a criterion; semantic assessment
remains an LLM judgment. The application calculates completeness and overall
score and derives strengths, missing concepts, and feedback from validated
criterion assessments.

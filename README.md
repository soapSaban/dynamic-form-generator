# Dynamic Form Generator (Generative UI)

A Generative UI web application that turns plain-English marketing prompts into validated, interactive HTML/React forms, and maps submitted responses to canonical keywords and meta-tags.

## Features

- **Natural-Language Form Generation (`gemini-3.5-flash-lite`)**: Describe the campaign or registration form you need (e.g., *"I need a registration form for a Fintech conference with Name, Mobile number, and their business pain points"*), and Gemini produces a structured form schema with field types, placeholders, options, and marketing meta-tags.
- **Safe Deterministic Rendering (No Raw LLM HTML)**: LLM output is validated through strict Pydantic contracts (`schemas.py`) against an allowed HTML input type whitelist (`text`, `email`, `tel`, `number`, `textarea`, `select`, `radio`, `checkbox`, `date`) and rendered via React 18 + Tailwind CSS (`static/app.js`) without `dangerouslySetInnerHTML`.
- **Dual-Layer Keyword & Meta-Tag Mapping**:
  - **Schema-level `meta_tags`**: Every populated field maps deterministically to its assigned keywords/meta-tags.
  - **Value-level `value_tags` (`all-MiniLM-L6-v2`)**: Open-ended semantic fields (`extract_value_topics: true`) are matched offline on CPU against the field's `candidate_topics` using normalized cosine similarity (`threshold >= 0.35`), returning tags with similarity scores (e.g., `#kyc_and_onboarding 0.57`) and grouping submissions in an inverted `tag_map`.
- **Input Validation**: Enforces required fields, valid email syntax, numeric coercion, option checks, and strict phone validation (`tel` requires 7–15 digits with no letters), returning field-level `422` errors inline.
- **Persistence & Live Monitoring**: Forms and tagged submissions are stored in SQLite (`app.db`), while operational events and top-3 semantic similarity scores stream to a rotating log file (`app.log`, also exposed via `GET /api/logs` and the UI's **Monitor Logs** tab).

---

## Architecture & Dataflow

### System Architecture
![System Architecture Diagram](docs/architecture_diagram.png)

### End-to-End Dataflow
![End-to-End Dataflow Diagram](docs/dataflow_diagram.png)

---

## Project Structure

```text
assessment/
├── main.py                  # FastAPI server, lifespan model preload, API routes
├── schemas.py               # Pydantic contracts, input type whitelist, slug/tag helpers
├── llm_service.py           # Gemini 3.5 Flash-Lite structured JSON generator & sanitizer
├── semantic_tagger.py       # Offline all-MiniLM-L6-v2 cosine similarity value tagger
├── tag_mapper.py            # Field validation and schema + semantic meta-tag mapper
├── storage.py               # SQLAlchemy SQLite persistence (forms & submissions)
├── logger.py                # Rotating file (app.log) + stdout logger
├── static/
│   ├── index.html           # Landing page shell (Tailwind CDN + React 18 UMD)
│   └── app.js               # React UI (Prompt Composer, DynamicField, Result & Log views)
├── tests/
│   └── test_app.py          # Offline unit, MiniLM semantic, and API integration tests
├── docs/
│   ├── architecture_diagram.png
│   └── dataflow_diagram.png
├── docker-compose.yml       # Local Docker stack (assessment-dev on port 8000)
├── Dockerfile               # Container definition
├── requirements.txt         # Python dependencies
├── .env.example             # Environment variable template (safe to commit)
└── .gitignore               # Excludes .env, app.db, app.log, caches, node_modules
```

---

## Quick Start (Docker Compose)

1. **Configure environment variables** (never commit `.env` with real API keys):
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set your `GEMINI_API_KEY`:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   ```

2. **Start the application container**:
   ```bash
   docker compose up -d --no-build
   ```
   *(Omit `--no-build` if building the image for the first time.)*

3. **Open the landing screen**:
   Visit **[http://localhost:8000](http://localhost:8000)** in your browser.

---

## Local Setup (Without Docker)

```bash
python -m venv .venv
# Activate the virtual environment, then install CPU PyTorch and dependencies:
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

cp .env.example .env
# Add your GEMINI_API_KEY to .env, then start the server:
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | *(required)* | Google Gemini API key used by `google-genai`. |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model ID for structured form generation. |
| `PORT` | `8000` | HTTP server port. |
| `DATABASE_URL` | `sqlite:///./app.db` | SQLAlchemy database connection string. |
| `SIMILARITY_THRESHOLD` | `0.35` | Minimum `all-MiniLM-L6-v2` cosine similarity (`0.0–1.0`) for `value_tags`. |
| `LOG_FILE` | `app.log` | Path for the rotating monitor log file (`2 MB × 3` backups). |
| `LOG_LEVEL` | `INFO` | Python logging level (`INFO`, `DEBUG`, `WARNING`, `ERROR`). |

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the React + Tailwind landing page (`static/index.html`). |
| `GET` | `/health` | Returns service status, active Gemini model, embedding model, and threshold. |
| `POST` | `/api/forms/generate` | Generates, validates, and persists a `FormSchema` from `{"prompt": "..."}`. |
| `GET` | `/api/forms` | Lists recently generated forms. |
| `GET` | `/api/forms/{form_id}` | Fetches a specific `FormSchema` by ID. |
| `POST` | `/api/forms/{form_id}/submit` | Validates `{"values": {...}}` and returns mapped `meta_tags`, `value_tags` (with similarity scores), and `tag_map`. |
| `GET` | `/api/forms/{form_id}/submissions` | Lists past mapped submissions for a form. |
| `GET` | `/api/logs?lines=100` | Returns the latest `10–500` lines from `app.log`. |

---

## Testing & Monitoring

### Run Offline Unit & Integration Tests
Runs inside the container with Hugging Face offline flags enforced:
```bash
docker exec -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 assessment-dev python -m unittest discover -s tests -v
```

### Monitor Live Logs
Watch `app.log` directly in the repository root or via Docker / API:
```bash
# Tail app.log via the API
curl "http://localhost:8000/api/logs?lines=50"

# Or stream container stdout logs
docker logs -f assessment-dev
```

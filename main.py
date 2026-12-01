"""FastAPI entrypoint for the Dynamic Form Generator (Generative UI)."""

from __future__ import annotations

from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from llm_service import (
    LLMConfigurationError,
    LLMGenerationError,
    generate_form_schema,
    get_active_model_name,
)
from logger import app_logger, get_log_file_path
from schemas import (
    FormSchema,
    FormSummary,
    GenerateFormRequest,
    SubmissionResponse,
    SubmitFormRequest,
)
from semantic_tagger import get_similarity_threshold, preload_embedding_model
from storage import (
    get_form,
    init_db,
    list_forms,
    list_submissions,
    save_form,
    save_submission,
)
from tag_mapper import SubmissionValidationError, validate_and_map_submission

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite storage and warm up all-MiniLM-L6-v2 on startup."""
    init_db()
    try:
        preload_embedding_model()
    except Exception:
        app_logger.exception("Failed to preload embedding model on startup.")
    app_logger.info(
        "APP_STARTUP model=%s threshold=%.2f log_file=%s",
        get_active_model_name(),
        get_similarity_threshold(),
        get_log_file_path(),
    )
    yield


app = FastAPI(
    title="Dynamic Form Generator",
    description="Generative UI tool converting marketing prompts into validated interactive forms with semantic meta-tag mapping.",
    version="0.2.0",
    lifespan=lifespan,
)

STATIC_DIR.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/health")
def health() -> dict[str, str | float]:
    """Return service health, active LLM model, and semantic similarity threshold."""
    return {
        "status": "ok",
        "model": get_active_model_name(),
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "similarity_threshold": get_similarity_threshold(),
    }


@app.get("/")
def serve_landing() -> FileResponse:
    """Serve the React + Tailwind landing page."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Landing UI not found.")
    return FileResponse(index_path)


@app.post("/api/forms/generate", response_model=FormSchema)
def api_generate_form(payload: GenerateFormRequest) -> FormSchema:
    """Generate a validated dynamic form schema from a natural-language prompt."""
    try:
        form = generate_form_schema(payload.prompt)
    except LLMConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMGenerationError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    save_form(form)
    return form


@app.get("/api/forms", response_model=list[FormSummary])
def api_list_forms() -> list[FormSummary]:
    """List recently generated forms."""
    return list_forms()


@app.get("/api/forms/{form_id}", response_model=FormSchema)
def api_get_form(form_id: str) -> FormSchema:
    """Retrieve a generated form schema by ID."""
    form = get_form(form_id)
    if form is None:
        raise HTTPException(status_code=404, detail="Form not found.")
    return form


@app.post("/api/forms/{form_id}/submit", response_model=SubmissionResponse)
def api_submit_form(form_id: str, payload: SubmitFormRequest):
    """Validate submitted values and map them to schema meta-tags and semantic value_tags."""
    form = get_form(form_id)
    if form is None:
        raise HTTPException(status_code=404, detail="Form not found.")

    try:
        result = validate_and_map_submission(form, payload.values)
    except SubmissionValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "detail": "Please fix the highlighted fields.",
                "field_errors": exc.field_errors,
            },
        )

    save_submission(payload.values, result)
    return result


@app.get("/api/forms/{form_id}/submissions", response_model=list[SubmissionResponse])
def api_list_submissions(form_id: str) -> list[SubmissionResponse]:
    """List submissions and meta-tag mappings for a given form."""
    if get_form(form_id) is None:
        raise HTTPException(status_code=404, detail="Form not found.")
    return list_submissions(form_id)


@app.get("/api/logs")
def api_read_logs(lines: int = Query(default=100, ge=10, le=500)) -> dict[str, object]:
    """Return the latest lines from the rotating application log file."""
    log_path = get_log_file_path()
    if not log_path.exists():
        return {"log_file": log_path.name, "lines": []}
    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        tail = [line.rstrip("\r\n") for line in deque(fh, maxlen=lines)]
    return {"log_file": log_path.name, "lines": tail}

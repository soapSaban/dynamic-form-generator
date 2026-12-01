"""Gemini-powered natural-language-to-form-schema generator."""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone

from dotenv import dotenv_values
from google import genai
from google.genai import types

from logger import app_logger
from schemas import (
    CandidateTopic,
    FormField,
    FormSchema,
    LLMFormSchema,
    coerce_field_type,
    normalize_slug,
    normalize_tags,
)

SYSTEM_INSTRUCTION = """You are a senior product & marketing form architect.
Given a marketing manager's plain-English prompt, design a structured, conversion-ready web form schema.

Rules:
1. Extract every requested field and choose the best HTML input type from:
   text, email, tel, number, textarea, select, radio, checkbox, date.
   Use textarea for open-ended answers such as business pain points, goals, feedback, or custom dietary notes.
2. Add sensible placeholders and concise help_text where helpful.
3. For select, radio, or multi-choice fields, provide clean, practical options (3-6 choices).
   For open-ended inputs (textarea or text), set options to [].
4. Assign a concise snake_case `category` (e.g., identity, contact, credential, preference, business_insight, compliance)
   and 2 to 4 descriptive snake_case `meta_tags` (marketing/CRM keywords) to EVERY field.
5. Value-level semantic topic extraction (`extract_value_topics` and `candidate_topics`):
   - Set `extract_value_topics: true` ONLY on fields whose answers carry meaningful marketing topics/themes
     (e.g., business pain points, dietary restrictions, goals, challenges, interests).
   - Set `extract_value_topics: false` and `candidate_topics: []` on pure identity/contact/credential fields
     (e.g., name, email, mobile number, medical license number, date, consent checkbox).
   - When `extract_value_topics: true`, provide 5 to 7 distinct canonical `candidate_topics`, each with:
     * `tag`: clean snake_case tag name (e.g., "kyc_and_onboarding", "fraud_and_risk", "payments_and_fees", "regulatory_compliance")
     * `description`: a rich, natural-language phrase written the way an actual user might describe that issue
       (e.g., "slow customer identity verification, ID and document checks, manual signup approval, user onboarding delays").
       Avoid bare acronyms alone; use everyday descriptive words so sentence embeddings match accurately.
6. Provide 2 to 4 snake_case `domain_tags` describing the overall campaign/event.
7. Never include HTML tags, script snippets, or markdown in any text field."""


class LLMConfigurationError(RuntimeError):
    """Raised when the required LLM API key is missing or invalid."""


class LLMGenerationError(RuntimeError):
    """Raised when the LLM call or schema parsing fails."""


def _read_config() -> tuple[str, str]:
    """Read Gemini API key and model name, refreshing from .env if present."""
    env_file_cfg = dotenv_values(".env")
    api_key = (env_file_cfg.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    model = (
        env_file_cfg.get("GEMINI_MODEL")
        or os.getenv("GEMINI_MODEL")
        or "gemini-3.5-flash-lite"
    ).strip()
    if model.startswith("models/"):
        model = model[len("models/") :]
    return api_key, model


def get_active_model_name() -> str:
    """Return the currently configured Gemini model identifier."""
    _, model = _read_config()
    return model


def _sanitize_candidate_topics(
    raw_topics: list[CandidateTopic], enabled: bool
) -> list[CandidateTopic]:
    """Normalize and deduplicate candidate semantic topics for a field."""
    if not enabled:
        return []
    seen: set[str] = set()
    cleaned: list[CandidateTopic] = []
    for topic in raw_topics:
        tag = normalize_slug(topic.tag, fallback="")
        if not tag or tag in seen:
            continue
        seen.add(tag)
        desc = (topic.description or "").strip() or tag.replace("_", " ")
        cleaned.append(CandidateTopic(tag=tag, description=desc))
    return cleaned


def _sanitize_schema(raw: LLMFormSchema, prompt: str, model_name: str) -> FormSchema:
    """Convert raw LLM output into a strictly validated, deduplicated FormSchema."""
    if not raw.fields:
        raise LLMGenerationError("LLM returned a form with zero fields. Please clarify your prompt.")

    used_names: set[str] = set()
    validated_fields: list[FormField] = []

    for idx, field in enumerate(raw.fields, start=1):
        base_name = normalize_slug(field.name or field.label, fallback=f"field_{idx}")
        unique_name = base_name
        suffix = 2
        while unique_name in used_names:
            unique_name = f"{base_name}_{suffix}"
            suffix += 1
        used_names.add(unique_name)

        safe_type = coerce_field_type(field.type)
        clean_options = [opt.strip() for opt in field.options if opt and opt.strip()]
        if safe_type in ("select", "radio") and not clean_options:
            safe_type = "text"

        category = normalize_slug(field.category, fallback="general")
        meta_tags = normalize_tags(field.meta_tags)
        if not meta_tags:
            meta_tags = normalize_tags([unique_name, category])

        candidate_topics = _sanitize_candidate_topics(
            field.candidate_topics, bool(field.extract_value_topics)
        )
        extract_enabled = bool(field.extract_value_topics) and len(candidate_topics) > 0

        validated_fields.append(
            FormField(
                name=unique_name,
                label=(field.label or unique_name.replace("_", " ").title()).strip(),
                type=safe_type,
                required=bool(field.required),
                placeholder=(field.placeholder or "").strip(),
                help_text=(field.help_text or "").strip(),
                options=clean_options if safe_type in ("select", "radio", "checkbox") else [],
                category=category,
                meta_tags=meta_tags,
                extract_value_topics=extract_enabled,
                candidate_topics=candidate_topics,
            )
        )

    domain_tags = normalize_tags(raw.domain_tags) or ["dynamic_form", "marketing_lead"]
    return FormSchema(
        form_id=uuid.uuid4().hex[:12],
        prompt=prompt.strip(),
        title=(raw.title or "Registration Form").strip(),
        subtitle=(raw.subtitle or "").strip(),
        submit_label=(raw.submit_label or "Submit").strip(),
        domain_tags=domain_tags,
        fields=validated_fields,
        generator_model=model_name,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def generate_form_schema(prompt: str) -> FormSchema:
    """Generate and validate a FormSchema from a natural-language prompt via Gemini."""
    api_key, model_name = _read_config()
    if not api_key:
        app_logger.error("Form generation aborted: GEMINI_API_KEY is missing.")
        raise LLMConfigurationError(
            "GEMINI_API_KEY is not set. Add your key to .env to generate forms with Gemini."
        )

    started = time.perf_counter()
    client = genai.Client(api_key=api_key)
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=f"Marketing manager request:\n{prompt.strip()}",
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.2,
                response_mime_type="application/json",
                response_schema=LLMFormSchema,
            ),
        )
    except Exception as exc:
        app_logger.exception("Gemini API request failed for prompt=%r", prompt[:120])
        raise LLMGenerationError(f"Gemini API request failed: {exc}") from exc

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, LLMFormSchema):
        schema = _sanitize_schema(parsed, prompt, model_name)
    else:
        text = getattr(response, "text", None) or ""
        if not text.strip():
            app_logger.error("Gemini returned an empty response.")
            raise LLMGenerationError("Gemini returned an empty response.")
        try:
            parsed_model = LLMFormSchema.model_validate_json(text)
        except Exception as exc:
            app_logger.exception("Failed to parse Gemini JSON schema.")
            raise LLMGenerationError(f"Failed to parse Gemini JSON schema: {exc}") from exc
        schema = _sanitize_schema(parsed_model, prompt, model_name)

    elapsed_ms = (time.perf_counter() - started) * 1000
    topic_fields = {
        f.name: [t.tag for t in f.candidate_topics]
        for f in schema.fields
        if f.extract_value_topics
    }
    app_logger.info(
        "FORM_GENERATED id=%s model=%s fields=%d semantic_fields=%s elapsed_ms=%.1f",
        schema.form_id,
        model_name,
        len(schema.fields),
        topic_fields,
        elapsed_ms,
    )
    return schema

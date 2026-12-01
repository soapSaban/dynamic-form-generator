"""Pydantic schemas and sanitization helpers for dynamic form generation and submission mapping."""

from __future__ import annotations

import re
from typing import Any, Literal
from pydantic import BaseModel, Field

FieldType = Literal[
    "text",
    "email",
    "tel",
    "number",
    "textarea",
    "select",
    "radio",
    "checkbox",
    "date",
]

ALLOWED_FIELD_TYPES: tuple[str, ...] = (
    "text",
    "email",
    "tel",
    "number",
    "textarea",
    "select",
    "radio",
    "checkbox",
    "date",
)

FIELD_TYPE_ALIASES: dict[str, FieldType] = {
    "string": "text",
    "short_text": "text",
    "input": "text",
    "phone": "tel",
    "mobile": "tel",
    "telephone": "tel",
    "long_text": "textarea",
    "multiline": "textarea",
    "paragraph": "textarea",
    "dropdown": "select",
    "enum": "select",
    "choice": "select",
    "single_choice": "radio",
    "boolean": "checkbox",
    "bool": "checkbox",
    "multi_select": "checkbox",
    "int": "number",
    "integer": "number",
    "float": "number",
    "datetime": "date",
}


def normalize_slug(raw: str, fallback: str = "field") -> str:
    """Convert arbitrary text into a safe lowercase snake_case identifier."""
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (raw or "").strip().lower()).strip("_")
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        cleaned = f"f_{cleaned}"
    return cleaned[:64]


def normalize_tags(tags: list[str]) -> list[str]:
    """Normalize and deduplicate keyword/meta-tag strings while preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for raw in tags:
        slug = normalize_slug(raw, fallback="")
        if slug and slug not in seen:
            seen.add(slug)
            result.append(slug)
    return result


def coerce_field_type(raw_type: str) -> FieldType:
    """Map an arbitrary type string to a whitelisted safe HTML input type."""
    normalized = normalize_slug(raw_type, fallback="text")
    if normalized in ALLOWED_FIELD_TYPES:
        return normalized  # type: ignore[return-value]
    return FIELD_TYPE_ALIASES.get(normalized, "text")


class CandidateTopic(BaseModel):
    """Canonical topic bucket paired with natural-language phrases for semantic matching."""

    tag: str
    description: str = ""


class ValueTagMatch(BaseModel):
    """A semantic value-level topic tag extracted by all-MiniLM-L6-v2 with similarity score."""

    tag: str
    score: float


class LLMFormField(BaseModel):
    """Structured output contract expected from Gemini for a single form field."""

    name: str
    label: str
    type: str
    required: bool = True
    placeholder: str = ""
    help_text: str = ""
    options: list[str] = Field(default_factory=list)
    category: str = "general"
    meta_tags: list[str] = Field(default_factory=list)
    extract_value_topics: bool = False
    candidate_topics: list[CandidateTopic] = Field(default_factory=list)


class LLMFormSchema(BaseModel):
    """Structured output contract expected from Gemini for a complete form."""

    title: str
    subtitle: str = ""
    submit_label: str = "Submit"
    domain_tags: list[str] = Field(default_factory=list)
    fields: list[LLMFormField]


class FormField(BaseModel):
    """Validated, safe form field schema sent to the UI and persisted in storage."""

    name: str
    label: str
    type: FieldType
    required: bool = True
    placeholder: str = ""
    help_text: str = ""
    options: list[str] = Field(default_factory=list)
    category: str = "general"
    meta_tags: list[str] = Field(default_factory=list)
    extract_value_topics: bool = False
    candidate_topics: list[CandidateTopic] = Field(default_factory=list)


class FormSchema(BaseModel):
    """Validated dynamic form definition."""

    form_id: str
    prompt: str
    title: str
    subtitle: str = ""
    submit_label: str = "Submit"
    domain_tags: list[str] = Field(default_factory=list)
    fields: list[FormField]
    generator_model: str
    created_at: str


class GenerateFormRequest(BaseModel):
    """Request payload for generating a dynamic form from natural language."""

    prompt: str = Field(..., min_length=3, max_length=2000)


class SubmitFormRequest(BaseModel):
    """Request payload containing submitted form values keyed by field name."""

    values: dict[str, Any]


class MappedFieldResult(BaseModel):
    """A single submitted field value paired with schema meta-tags and semantic value_tags."""

    field_name: str
    label: str
    field_type: FieldType
    value: Any
    category: str
    meta_tags: list[str]
    value_tags: list[ValueTagMatch] = Field(default_factory=list)


class TagMappingEntry(BaseModel):
    """Reference to a submitted field value associated with a meta-tag."""

    field_name: str
    label: str
    value: Any
    source: Literal["schema", "semantic"] = "schema"
    score: float | None = None


class SubmissionResponse(BaseModel):
    """Result returned after validating a submission and mapping inputs to meta-tags."""

    submission_id: str
    form_id: str
    form_title: str
    submitted_at: str
    domain_tags: list[str]
    mapped_fields: list[MappedFieldResult]
    tag_map: dict[str, list[TagMappingEntry]]


class FormSummary(BaseModel):
    """Lightweight summary item for listing previously generated forms."""

    form_id: str
    title: str
    prompt: str
    domain_tags: list[str]
    field_count: int
    created_at: str

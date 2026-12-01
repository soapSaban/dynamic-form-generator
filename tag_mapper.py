"""Submission validation, schema meta-tag mapping, and semantic value-tag extraction."""

from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from logger import app_logger
from schemas import (
    FormField,
    FormSchema,
    MappedFieldResult,
    SubmissionResponse,
    TagMappingEntry,
    ValueTagMatch,
)
from semantic_tagger import extract_value_tags


class SubmissionValidationError(ValueError):
    """Raised when submitted form values fail field validation."""

    def __init__(self, field_errors: dict[str, str]) -> None:
        self.field_errors = field_errors
        super().__init__("Form submission validation failed.")


def _has_value(field: FormField, value: Any) -> bool:
    """Return True when a field received a non-empty user response."""
    if field.type == "checkbox" and not field.options:
        return bool(value)
    if isinstance(value, list):
        return len(value) > 0
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def _value_to_text(value: Any) -> str:
    """Convert a submitted field value into clean plain text for semantic matching."""
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    if isinstance(value, bool):
        return ""
    return str(value).strip()


def _coerce_field_value(field: FormField, raw_value: Any) -> tuple[Any, str | None]:
    """Normalize a single field value and return (value, error_message)."""
    if field.type == "checkbox" and not field.options:
        coerced = bool(raw_value)
        if field.required and not coerced:
            return coerced, f"{field.label} must be checked."
        return coerced, None

    if field.type == "checkbox" and field.options:
        items = raw_value if isinstance(raw_value, list) else ([raw_value] if raw_value else [])
        cleaned = [str(item).strip() for item in items if str(item).strip()]
        invalid = [item for item in cleaned if item not in field.options]
        if invalid:
            return cleaned, f"Invalid selection for {field.label}."
        if field.required and not cleaned:
            return cleaned, f"Please select at least one option for {field.label}."
        return cleaned, None

    if raw_value is None or (isinstance(raw_value, str) and not raw_value.strip()):
        if field.required:
            return "", f"{field.label} is required."
        return "", None

    if field.type == "number":
        try:
            num = float(raw_value)
            coerced_num: int | float = int(num) if num.is_integer() else num
            return coerced_num, None
        except (TypeError, ValueError):
            return raw_value, f"{field.label} must be a valid number."

    text_val = str(raw_value).strip()
    if field.type in ("select", "radio") and field.options and text_val not in field.options:
        return text_val, f"Please choose a valid option for {field.label}."
    if field.type == "email" and ("@" not in text_val or "." not in text_val.split("@")[-1]):
        return text_val, f"{field.label} must be a valid email address."
    if field.type == "tel":
        digits = re.sub(r"\D", "", text_val)
        if not re.fullmatch(r"[+\d\s().-]+", text_val) or not (7 <= len(digits) <= 15):
            return text_val, f"{field.label} must be a valid phone number (7–15 digits, no letters)."

    return text_val, None


def validate_and_map_submission(
    form: FormSchema, raw_values: dict[str, Any]
) -> SubmissionResponse:
    """Validate submitted answers, map schema meta-tags, and extract semantic value_tags."""
    field_errors: dict[str, str] = {}
    mapped_fields: list[MappedFieldResult] = []
    grouped_tags: dict[str, list[TagMappingEntry]] = defaultdict(list)

    for field in form.fields:
        coerced_value, err = _coerce_field_value(field, raw_values.get(field.name))
        if err:
            field_errors[field.name] = err
            continue

        populated = _has_value(field, coerced_value)
        value_tags: list[ValueTagMatch] = []
        if populated and field.extract_value_topics and field.candidate_topics:
            text_val = _value_to_text(coerced_value)
            if text_val:
                value_tags = extract_value_tags(
                    text_val,
                    field.candidate_topics,
                    field_name=field.name,
                )

        mapped_fields.append(
            MappedFieldResult(
                field_name=field.name,
                label=field.label,
                field_type=field.type,
                value=coerced_value,
                category=field.category,
                meta_tags=field.meta_tags,
                value_tags=value_tags,
            )
        )

        if populated:
            semantic_scores = {vt.tag: vt.score for vt in value_tags}
            seen_for_field: set[str] = set()

            for tag in field.meta_tags:
                seen_for_field.add(tag)
                if tag in semantic_scores:
                    grouped_tags[tag].append(
                        TagMappingEntry(
                            field_name=field.name,
                            label=field.label,
                            value=coerced_value,
                            source="semantic",
                            score=semantic_scores[tag],
                        )
                    )
                else:
                    grouped_tags[tag].append(
                        TagMappingEntry(
                            field_name=field.name,
                            label=field.label,
                            value=coerced_value,
                            source="schema",
                            score=None,
                        )
                    )

            for vt in value_tags:
                if vt.tag not in seen_for_field:
                    grouped_tags[vt.tag].append(
                        TagMappingEntry(
                            field_name=field.name,
                            label=field.label,
                            value=coerced_value,
                            source="semantic",
                            score=vt.score,
                        )
                    )

    if field_errors:
        app_logger.warning("SUBMISSION_INVALID form_id=%s errors=%s", form.form_id, field_errors)
        raise SubmissionValidationError(field_errors)

    submission_id = uuid.uuid4().hex[:12]
    semantic_summary = {
        mf.field_name: [(vt.tag, vt.score) for vt in mf.value_tags]
        for mf in mapped_fields
        if mf.value_tags
    }
    app_logger.info(
        "SUBMISSION_MAPPED id=%s form_id=%s fields=%d value_tags=%s",
        submission_id,
        form.form_id,
        len(mapped_fields),
        semantic_summary,
    )

    return SubmissionResponse(
        submission_id=submission_id,
        form_id=form.form_id,
        form_title=form.title,
        submitted_at=datetime.now(timezone.utc).isoformat(),
        domain_tags=form.domain_tags,
        mapped_fields=mapped_fields,
        tag_map=dict(grouped_tags),
    )

"""SQLite persistence layer using SQLAlchemy for generated forms and tagged submissions."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import Column, ForeignKey, String, Text, create_engine, desc
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from schemas import FormSchema, FormSummary, SubmissionResponse

Base = declarative_base()


class FormRecord(Base):
    """Database row storing a generated dynamic form schema."""

    __tablename__ = "forms"

    id = Column(String(64), primary_key=True)
    prompt = Column(Text, nullable=False)
    title = Column(String(255), nullable=False)
    schema_json = Column(Text, nullable=False)
    created_at = Column(String(64), nullable=False)


class SubmissionRecord(Base):
    """Database row storing a form submission and its meta-tag mapping."""

    __tablename__ = "submissions"

    id = Column(String(64), primary_key=True)
    form_id = Column(String(64), ForeignKey("forms.id"), nullable=False, index=True)
    raw_values_json = Column(Text, nullable=False)
    mapped_json = Column(Text, nullable=False)
    created_at = Column(String(64), nullable=False)


def _build_session_factory() -> sessionmaker:
    load_dotenv(override=False)
    db_url = os.getenv("DATABASE_URL", "sqlite:///./app.db").strip() or "sqlite:///./app.db"
    connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
    engine = create_engine(db_url, connect_args=connect_args, future=True)
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


SessionLocal = _build_session_factory()


def init_db() -> None:
    """Ensure database tables exist."""
    with SessionLocal() as _:
        pass


def save_form(form: FormSchema) -> None:
    """Persist a generated FormSchema to SQLite."""
    row = FormRecord(
        id=form.form_id,
        prompt=form.prompt,
        title=form.title,
        schema_json=form.model_dump_json(),
        created_at=form.created_at,
    )
    with SessionLocal() as session:  # type: Session
        session.add(row)
        session.commit()


def get_form(form_id: str) -> FormSchema | None:
    """Fetch a stored FormSchema by ID, or None if not found."""
    with SessionLocal() as session:
        row = session.get(FormRecord, form_id)
        if row is None:
            return None
        return FormSchema.model_validate_json(row.schema_json)


def list_forms(limit: int = 15) -> list[FormSummary]:
    """Return recent generated forms ordered newest-first."""
    with SessionLocal() as session:
        rows = (
            session.query(FormRecord)
            .order_by(desc(FormRecord.created_at))
            .limit(limit)
            .all()
        )
        summaries: list[FormSummary] = []
        for row in rows:
            schema = FormSchema.model_validate_json(row.schema_json)
            summaries.append(
                FormSummary(
                    form_id=schema.form_id,
                    title=schema.title,
                    prompt=schema.prompt,
                    domain_tags=schema.domain_tags,
                    field_count=len(schema.fields),
                    created_at=schema.created_at,
                )
            )
        return summaries


def save_submission(raw_values: dict[str, Any], response: SubmissionResponse) -> None:
    """Persist a validated form submission and its meta-tag mapping."""
    row = SubmissionRecord(
        id=response.submission_id,
        form_id=response.form_id,
        raw_values_json=json.dumps(raw_values, ensure_ascii=False),
        mapped_json=response.model_dump_json(),
        created_at=response.submitted_at,
    )
    with SessionLocal() as session:
        session.add(row)
        session.commit()


def list_submissions(form_id: str, limit: int = 30) -> list[SubmissionResponse]:
    """Return recent submissions for a given form ID ordered newest-first."""
    with SessionLocal() as session:
        rows = (
            session.query(SubmissionRecord)
            .filter(SubmissionRecord.form_id == form_id)
            .order_by(desc(SubmissionRecord.created_at))
            .limit(limit)
            .all()
        )
        return [SubmissionResponse.model_validate_json(row.mapped_json) for row in rows]

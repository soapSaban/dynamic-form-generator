"""Unit, semantic MiniLM, and API tests for dynamic form generation and meta-tag mapping."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import storage
from llm_service import _sanitize_schema
from main import app
from schemas import (
    CandidateTopic,
    FormField,
    FormSchema,
    LLMFormField,
    LLMFormSchema,
    coerce_field_type,
    normalize_slug,
    normalize_tags,
)
from semantic_tagger import extract_value_tags
from tag_mapper import SubmissionValidationError, validate_and_map_submission


class SchemaAndSanitizationTests(unittest.TestCase):
    def test_slug_and_tag_normalization(self) -> None:
        self.assertEqual(normalize_slug("Medical License #"), "medical_license")
        self.assertEqual(normalize_slug("123_code"), "f_123_code")
        self.assertEqual(
            normalize_tags(["Credential", "credential", "Medical License!"]),
            ["credential", "medical_license"],
        )

    def test_field_type_whitelisting_and_aliases(self) -> None:
        self.assertEqual(coerce_field_type("phone"), "tel")
        self.assertEqual(coerce_field_type("dropdown"), "select")
        self.assertEqual(coerce_field_type("script_tag"), "text")

    def test_sanitize_schema_deduplicates_names_and_candidate_topics(self) -> None:
        raw = LLMFormSchema(
            title="Fintech Conference",
            subtitle="Annual Summit",
            submit_label="Register",
            domain_tags=["Fintech", "Conference"],
            fields=[
                LLMFormField(
                    name="Full Name",
                    label="Full Name",
                    type="text",
                    required=True,
                    meta_tags=["Identity", "Attendee"],
                    extract_value_topics=False,
                    candidate_topics=[CandidateTopic(tag="ignored_tag", description="should be cleared")],
                ),
                LLMFormField(
                    name="Pain Points",
                    label="Business Pain Points",
                    type="textarea",
                    category="business_insight",
                    meta_tags=["pain_points"],
                    extract_value_topics=True,
                    candidate_topics=[
                        CandidateTopic(
                            tag="KYC & Onboarding",
                            description="slow identity verification and customer onboarding",
                        ),
                        CandidateTopic(
                            tag="kyc_onboarding",
                            description="duplicate tag after normalization",
                        ),
                    ],
                ),
            ],
        )
        sanitized = _sanitize_schema(raw, "fintech conference", "gemini-3.5-flash-lite")
        self.assertEqual([f.name for f in sanitized.fields], ["full_name", "pain_points"])
        self.assertFalse(sanitized.fields[0].extract_value_topics)
        self.assertEqual(sanitized.fields[0].candidate_topics, [])
        self.assertTrue(sanitized.fields[1].extract_value_topics)
        self.assertEqual(len(sanitized.fields[1].candidate_topics), 1)
        self.assertEqual(sanitized.fields[1].candidate_topics[0].tag, "kyc_onboarding")


class OfflineMiniLMSemanticTests(unittest.TestCase):
    def setUp(self) -> None:
        self.topics = [
            CandidateTopic(
                tag="kyc_and_onboarding",
                description="slow identity verification, KYC checks, manual onboarding, customer signup delays",
            ),
            CandidateTopic(
                tag="fraud_and_risk",
                description="fraudulent transactions, chargebacks, account takeover, security risk",
            ),
            CandidateTopic(
                tag="payments_and_fees",
                description="high cross-border transaction fees, slow payment settlement, FX costs",
            ),
        ]

    def test_paraphrases_map_to_same_canonical_tag_with_scores(self) -> None:
        m1 = extract_value_tags(
            "Takes 5 days to verify customer IDs and passport documents",
            self.topics,
            field_name="pain_points",
        )
        m2 = extract_value_tags(
            "Manual signup approval slows down new user activation",
            self.topics,
            field_name="pain_points",
        )
        self.assertTrue(m1 and m1[0].tag == "kyc_and_onboarding")
        self.assertTrue(m2 and m2[0].tag == "kyc_and_onboarding")
        self.assertGreaterEqual(m1[0].score, 0.35)
        self.assertGreaterEqual(m2[0].score, 0.35)

    def test_topic_separation_and_neutral_threshold_rejection(self) -> None:
        fraud = extract_value_tags(
            "Too many fraudulent card chargebacks and stolen accounts",
            self.topics,
            field_name="pain_points",
        )
        self.assertTrue(fraud and fraud[0].tag == "fraud_and_risk")
        self.assertNotIn("kyc_and_onboarding", [m.tag for m in fraud])

        neutral = extract_value_tags("Looking forward to attending", self.topics, field_name="pain_points")
        na = extract_value_tags("N/A", self.topics, field_name="pain_points")
        self.assertEqual(neutral, [])
        self.assertEqual(na, [])


class SubmissionAndApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmp_dir.name) / "test.db"
        self.orig_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        storage.SessionLocal = storage._build_session_factory()
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self.orig_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self.orig_db_url
        storage.SessionLocal = storage._build_session_factory()
        self.tmp_dir.cleanup()

    def test_missing_required_fields_raise_validation_error(self) -> None:
        schema = FormSchema(
            form_id="doc01",
            prompt="Doctors conference",
            title="Doctors' Conference",
            domain_tags=["healthcare"],
            generator_model="gemini-3.5-flash-lite",
            created_at="2026-12-01T00:00:00Z",
            fields=[
                FormField(
                    name="name",
                    label="Full Name",
                    type="text",
                    required=True,
                    meta_tags=["attendee_name"],
                ),
                FormField(
                    name="consent",
                    label="Accept Terms",
                    type="checkbox",
                    required=True,
                    meta_tags=["consent"],
                ),
                FormField(
                    name="phone_number",
                    label="Phone Number",
                    type="tel",
                    required=False,
                    meta_tags=["phone"],
                ),
            ],
        )
        with self.assertRaises(SubmissionValidationError) as ctx:
            validate_and_map_submission(
                schema, {"name": "   ", "consent": False, "phone_number": "s"}
            )
        self.assertIn("name", ctx.exception.field_errors)
        self.assertIn("consent", ctx.exception.field_errors)
        self.assertIn("phone_number", ctx.exception.field_errors)

        ok = validate_and_map_submission(
            schema, {"name": "Tanmay", "consent": True, "phone_number": "+91-9876543210"}
        )
        self.assertEqual(ok.mapped_fields[2].value, "+91-9876543210")

    def test_generate_submit_with_semantic_scores_and_logs_endpoint(self) -> None:
        mock_form = FormSchema(
            form_id="fintech_sem_01",
            prompt="Fintech conference form",
            title="Fintech Summit Registration",
            subtitle="Join industry leaders",
            submit_label="Complete Registration",
            domain_tags=["fintech", "b2b_event"],
            generator_model="gemini-3.5-flash-lite",
            created_at="2026-12-01T00:00:00Z",
            fields=[
                FormField(
                    name="name",
                    label="Full Name",
                    type="text",
                    required=True,
                    category="identity",
                    meta_tags=["attendee_name", "identity"],
                ),
                FormField(
                    name="mobile_number",
                    label="Mobile Number",
                    type="tel",
                    required=True,
                    category="contact",
                    meta_tags=["phone", "lead_reachability"],
                ),
                FormField(
                    name="business_pain_points",
                    label="Business Pain Points",
                    type="textarea",
                    required=True,
                    category="business_insight",
                    meta_tags=["pain_points", "b2b_intent"],
                    extract_value_topics=True,
                    candidate_topics=[
                        CandidateTopic(
                            tag="kyc_and_onboarding",
                            description="slow identity verification, KYC checks, manual onboarding",
                        ),
                        CandidateTopic(
                            tag="payments_and_fees",
                            description="high cross-border transaction fees, slow payment settlement",
                        ),
                    ],
                ),
            ],
        )

        with patch("main.generate_form_schema", return_value=mock_form):
            gen_res = self.client.post(
                "/api/forms/generate",
                json={"prompt": "Fintech conference with Name, Mobile number, and business pain points"},
            )
        self.assertEqual(gen_res.status_code, 200)

        s1 = self.client.post(
            "/api/forms/fintech_sem_01/submit",
            json={
                "values": {
                    "name": "Tanmay",
                    "mobile_number": "+91-9876543210",
                    "business_pain_points": "Slow customer ID verification and high cross-border fees",
                }
            },
        )
        self.assertEqual(s1.status_code, 200)
        body = s1.json()
        pain_field = next(f for f in body["mapped_fields"] if f["field_name"] == "business_pain_points")
        matched_tags = {vt["tag"]: vt["score"] for vt in pain_field["value_tags"]}
        self.assertIn("kyc_and_onboarding", matched_tags)
        self.assertIn("payments_and_fees", matched_tags)
        self.assertGreaterEqual(matched_tags["kyc_and_onboarding"], 0.35)
        self.assertIn("kyc_and_onboarding", body["tag_map"])
        self.assertEqual(body["tag_map"]["kyc_and_onboarding"][0]["source"], "semantic")
        self.assertIsNotNone(body["tag_map"]["kyc_and_onboarding"][0]["score"])

        logs_res = self.client.get("/api/logs?lines=20")
        self.assertEqual(logs_res.status_code, 200)
        self.assertIn("lines", logs_res.json())


if __name__ == "__main__":
    unittest.main()

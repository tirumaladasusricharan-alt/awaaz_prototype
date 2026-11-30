"""Automated smoke tests for Awaaz backend and onboarding flow."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

os.environ["AWAAZ_DB_PATH"] = str(ROOT / "data" / "test_awaaz.db")

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    db_file = Path(os.environ["AWAAZ_DB_PATH"])
    if db_file.exists():
        db_file.unlink()
    init_db(db_file)
    yield
    if db_file.exists():
        db_file.unlink()


def test_health_and_seeded_data():
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["workers_seeded"] >= 3

        home = client.get("/")
        assert home.status_code == 200
        assert "Awaaz" in home.text


def test_full_six_step_hinglish_onboarding():
    with TestClient(app) as client:
        state = {}
        steps = [
            (1, "Mera naam Raju Sharma hai, main plumber aur pipe fitting ka kaam karta hoon."),
            (2, "Mujhe 8 saal ka experience hai."),
            (3, "Vizag aur Vijayawada mein kaam karta hoon."),
            (4, "Pipe wrench, pressure pump, concealed valve fitting."),
            (5, "MVP Colony mein 6 bathrooms ki poori plumbing line fit ki thi."),
            (6, "900 rupees per day."),
            (7, "Full-time local site work."),
            (8, "Telugu aur Hindi."),
            (9, "Vikram Contractor, 9829011223"),
            (10, "Pehle pressure check karke valve band karte hain, wall nahi todte."),
        ]

        # Test noise & low-confidence guardrails first
        noise = client.post(
            "/api/onboard",
            json={"step": 1, "transcript": "Raju", "state": {}, "simulate_noise": True},
        )
        assert noise.status_code == 200
        assert noise.json()["status"] == "retry"

        low_conf = client.post(
            "/api/onboard",
            json={"step": 1, "transcript": "Raju", "state": {}, "simulate_low_confidence": True},
        )
        assert low_conf.status_code == 200
        assert low_conf.json()["status"] == "confirm"

        final_res = None
        for step_num, text in steps:
            r = client.post("/api/onboard", json={"step": step_num, "transcript": text, "state": state})
            assert r.status_code == 200
            data = r.json()
            state = data["state"]
            final_res = data

        assert final_res["status"] == "completed"
        worker = final_res["worker"]
        assert worker["full_name"] == "Raju Sharma"
        assert worker["primary_trade"] == "Plumber"
        assert worker["experience_years"] == 8
        assert "Visakhapatnam (Vizag)" in worker["locations"]
        assert worker["qa_verified"] is True
        assert worker["trust_score"] >= 85

        pdf_res = client.get(f"/api/workers/{worker['id']}/resume.pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF-")


def test_reviews_and_job_matching_apply():
    with TestClient(app) as client:
        rev = client.post(
            "/api/reviews",
            json={
                "worker_id": 1,
                "reviewer_name": "Neha Kapoor",
                "rating": 5,
                "comment": "Time par kaam complete kiya, bahut badiya finishing.",
            },
        )
        assert rev.status_code == 200
        assert rev.json()["updated_trust_score"] >= 92

        jobs = client.get("/api/jobs?worker_id=1")
        assert jobs.status_code == 200
        job_list = jobs.json()["jobs"]
        assert len(job_list) >= 5
        assert job_list[0]["match_score"] >= 80

        apply_res = client.post(f"/api/jobs/{job_list[0]['id']}/apply", json={"worker_id": 1})
        assert apply_res.status_code == 200
        assert apply_res.json()["status"] == "submitted"

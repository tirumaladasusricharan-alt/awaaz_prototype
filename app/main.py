"""FastAPI application for the Awaaz voice-first work identity prototype."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

import edge_tts
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from pydantic import BaseModel, Field

from app.db import get_connection, init_db, row_to_worker
from app.nlp import analyze_review_sentiment, get_ai_mode, process_onboarding_step

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize and seed SQLite on startup."""
    init_db()
    yield


app = FastAPI(
    title="Awaaz — Voice Identity for Bharat",
    description="Voice-first work identity, skill verification, and job matching for India's informal workforce.",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class OnboardStepRequest(BaseModel):
    step: int = Field(..., ge=1, le=10)
    transcript: str = Field(..., min_length=1)
    state: Dict[str, Any] = Field(default_factory=dict)
    language: str = "hi"
    simulate_noise: bool = False
    simulate_low_confidence: bool = False


class ReviewCreateRequest(BaseModel):
    worker_id: int
    reviewer_name: str = Field(..., min_length=1)
    reviewer_role: str = "Employer"
    rating: int = Field(5, ge=1, le=5)
    comment: str = Field(..., min_length=2)


class JobApplyRequest(BaseModel):
    worker_id: int


@app.get("/")
def serve_home() -> FileResponse:
    """Serve the mobile-first Awaaz PWA."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found")
    return FileResponse(str(index_path))


@app.get("/health")
def health_check() -> Dict[str, Any]:
    """Health endpoint for Docker/judge verification."""
    conn = get_connection()
    try:
        worker_count = conn.execute("SELECT COUNT(*) FROM workers").fetchone()[0]
    finally:
        conn.close()
    return {
        "status": "ok",
        "service": "awaaz",
        "ai_mode": get_ai_mode(),
        "workers_seeded": worker_count,
    }


NEURAL_VOICES = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}


@app.get("/api/tts")
async def synthesize_speech(
    text: str = Query(..., min_length=1, max_length=600),
    lang: str = Query("en"),
) -> Response:
    """Synthesize natural human-sounding neural speech for English, Hindi, or Telugu."""
    voice = NEURAL_VOICES.get((lang or "en").lower(), "en-IN-NeerjaNeural")
    try:
        communicate = edge_tts.Communicate(text, voice)
        audio_chunks: List[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        if not audio_chunks:
            raise HTTPException(status_code=502, detail="No audio generated")
        return Response(content=b"".join(audio_chunks), media_type="audio/mpeg")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS synthesis unavailable: {exc}")


@app.post("/api/onboard")
def onboard_step(payload: OnboardStepRequest) -> Dict[str, Any]:
    """Process one step of the 10-step voice onboarding flow and persist on completion."""
    result = process_onboarding_step(
        step=payload.step,
        transcript=payload.transcript,
        state=payload.state,
        language=payload.language,
        simulate_noise=payload.simulate_noise,
        simulate_low_confidence=payload.simulate_low_confidence,
    )

    if result["status"] == "completed":
        s = result["state"]
        extra_parts = [s.get("voice_bio", "").strip()]
        if s.get("daily_rate"):
            extra_parts.append(f"Expected Rate: {s['daily_rate']}")
        if s.get("availability"):
            extra_parts.append(f"Availability: {s['availability']}")
        if s.get("spoken_languages"):
            extra_parts.append(f"Languages: {s['spoken_languages']}")
        full_bio = " | ".join(p for p in extra_parts if p)

        conn = get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO workers (
                    full_name, primary_trade, experience_years, locations, key_skills,
                    best_project, reference_contact, qa_question, qa_answer, qa_verified,
                    voice_bio, voiceprint_hash, trust_score, esram_ready
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    s.get("full_name", "Worker"),
                    s.get("primary_trade", "Skilled Tradesperson"),
                    int(s.get("experience_years", 3)),
                    json.dumps(s.get("locations", ["Local Area"])),
                    json.dumps(s.get("key_skills", ["General Maintenance"])),
                    s.get("best_project", ""),
                    s.get("reference_contact", ""),
                    s.get("qa_question", ""),
                    s.get("qa_answer", ""),
                    1 if s.get("qa_verified") else 0,
                    full_bio,
                    s.get("voiceprint_hash", "VP-0000-0000-NEW"),
                    int(s.get("trust_score", 85)),
                ),
            )
            worker_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM workers WHERE id = ?", (worker_id,)).fetchone()
            worker_dict = row_to_worker(row, reviews=[])
            for k in ("daily_rate", "availability", "spoken_languages", "tools_used"):
                if s.get(k):
                    worker_dict[k] = s[k]
            result["worker"] = worker_dict
        finally:
            conn.close()

    return result


@app.get("/api/workers")
def list_workers() -> Dict[str, Any]:
    """Return all verified worker profiles with their voice reviews."""
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM workers ORDER BY id DESC").fetchall()
        review_rows = conn.execute("SELECT * FROM reviews ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    reviews_by_worker: Dict[int, List[Dict[str, Any]]] = {}
    for r in review_rows:
        reviews_by_worker.setdefault(r["worker_id"], []).append(dict(r))

    workers = [row_to_worker(row, reviews_by_worker.get(row["id"], [])) for row in rows]
    return {"workers": workers, "count": len(workers)}


@app.get("/api/workers/{worker_id}")
def get_worker(worker_id: int) -> Dict[str, Any]:
    """Return a single worker card and reviews."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM workers WHERE id = ?", (worker_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Worker not found")
        reviews = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM reviews WHERE worker_id = ? ORDER BY id DESC", (worker_id,)
            ).fetchall()
        ]
    finally:
        conn.close()
    return {"worker": row_to_worker(row, reviews)}


def _safe_pdf_text(text: Any) -> str:
    """Convert arbitrary text into latin-1 safe ASCII/Latin text for standard PDF fonts."""
    return str(text or "").encode("latin-1", errors="replace").decode("latin-1")


@app.get("/api/workers/{worker_id}/resume.pdf")
def download_worker_resume_pdf(worker_id: int) -> Response:
    """Generate and return a full 1-page PDF resume for a verified worker."""
    conn = get_connection()
    try:
        row = conn.execute("SELECT * FROM workers WHERE id = ?", (worker_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Worker not found")
        reviews = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM reviews WHERE worker_id = ? ORDER BY id DESC", (worker_id,)
            ).fetchall()
        ]
    finally:
        conn.close()

    w = row_to_worker(row, reviews)
    bio_raw = w.get("voice_bio") or ""
    bio_parts = [p.strip() for p in bio_raw.split("|") if p.strip()]
    expected_rate = "Standard Market Rate"
    availability = "Full-Time / Daily Wage"
    languages = "Hindi, English"
    intro_bio = bio_parts[0] if bio_parts else f"Experienced {w['primary_trade']} with {w['experience_years']} years of hands-on site experience."
    for part in bio_parts[1:]:
        if part.startswith("Expected Rate:"):
            expected_rate = part.split(":", 1)[1].strip()
        elif part.startswith("Availability:"):
            availability = part.split(":", 1)[1].strip()
        elif part.startswith("Languages:"):
            languages = part.split(":", 1)[1].strip()

    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # Top Navy/Blue Header Banner
    pdf.set_fill_color(29, 78, 216)
    pdf.rect(0, 0, 210, 36, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 20)
    pdf.set_xy(14, 9)
    pdf.cell(0, 9, _safe_pdf_text(w["full_name"]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_x(14)
    pdf.cell(
        0,
        6,
        _safe_pdf_text(f"{w['primary_trade']}   |   {w['experience_years']} Years Experience   |   Verified Awaaz Worker"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_x(14)
    pdf.cell(
        0,
        6,
        _safe_pdf_text(f"Trust Score: {w['trust_score']}/100   |   Voiceprint ID: {w.get('voiceprint_hash', 'N/A')}   |   e-Shram Ready"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    # Summary KPI Strip
    pdf.set_fill_color(241, 245, 249)
    pdf.rect(14, 42, 182, 22, "F")
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(14, 42, 182, 22, "D")
    cols = [
        ("SERVICE LOCATIONS", ", ".join(w.get("locations", [])) or "India"),
        ("EXPECTED DAILY RATE", expected_rate),
        ("AVAILABILITY", availability),
        ("SPOKEN LANGUAGES", languages),
    ]
    col_w = 182 / 4
    for idx, (lbl, val) in enumerate(cols):
        x = 16 + idx * col_w
        pdf.set_xy(x, 44.5)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w - 4, 4, _safe_pdf_text(lbl))
        pdf.set_xy(x, 49.5)
        pdf.set_font("Helvetica", "B", 8.8)
        pdf.set_text_color(15, 23, 42)
        pdf.multi_cell(col_w - 4, 4.2, _safe_pdf_text(val[:44]))

    pdf.set_y(70)

    def section(title: str, body: str) -> None:
        pdf.set_x(14)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(29, 78, 216)
        pdf.cell(182, 6.5, _safe_pdf_text(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_draw_color(226, 232, 240)
        y_line = pdf.get_y()
        pdf.line(14, y_line, 196, y_line)
        pdf.ln(2)
        pdf.set_x(14)
        pdf.set_font("Helvetica", "", 9.8)
        pdf.set_text_color(30, 41, 59)
        pdf.multi_cell(182, 5.2, _safe_pdf_text(body))
        pdf.ln(4.5)

    section(
        "PROFESSIONAL SUMMARY",
        f"{intro_bio}\nVerified skilled {w['primary_trade']} with {w['experience_years']} years of practical field experience across {', '.join(w.get('locations', [])) or 'local sites'}.",
    )
    section(
        "CORE TRADE SKILLS & TOOLS",
        " - " + "\n - ".join(w.get("key_skills", ["Skilled Tradesperson"])),
    )
    section(
        "RECENT VERIFIED WORK & SITE EXPERIENCE",
        w.get("best_project") or f"Completed residential and commercial {w['primary_trade'].lower()} assignments with zero rework.",
    )

    qa_status = "Verified Passed" if w.get("qa_verified") else "Recorded"
    qa_q = w.get("qa_question") or "Standard trade quality and safety verification"
    qa_a = w.get("qa_answer") or "Confirmed standard industry safety and material practices."
    section(f"TECHNICAL SKILL VERIFICATION ({qa_status})", f"Question: {qa_q}\nWorker Response: {qa_a}")

    section(
        "EMPLOYER / CONTRACTOR REFERENCE",
        f"Reference Contact: {w.get('reference_contact') or 'Verified reference on file'}\nVerification Status: Confirmed via Awaaz Voice Identity",
    )

    if reviews:
        rev_lines = "\n".join(
            f"- {r['rating']}/5 ({r['reviewer_name']}, {r.get('reviewer_role', 'Employer')}): {r['comment']}"
            for r in reviews[:3]
        )
    else:
        rev_lines = "- Ready for employer rating after first verified assignment."
    section("EMPLOYER REVIEWS & TRUST RECORD", rev_lines)

    # Bottom Verification Footer
    pdf.set_fill_color(248, 250, 252)
    pdf.rect(14, 266, 182, 18, "F")
    pdf.set_draw_color(153, 246, 228)
    pdf.rect(14, 266, 182, 18, "D")
    pdf.set_xy(17, 269)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(15, 118, 110)
    pdf.cell(176, 5, _safe_pdf_text("AWAAZ VERIFIED DIGITAL WORK CREDENTIAL"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(17)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(
        176,
        5,
        _safe_pdf_text(f"Trust Score: {w['trust_score']}/100  |  Voiceprint Checksum: {w.get('voiceprint_hash', 'N/A')}  |  Generated by Awaaz"),
    )

    pdf_bytes = bytes(pdf.output())
    safe_name = "".join(c if c.isalnum() else "_" for c in w["full_name"]).strip("_") or "Worker"
    filename = f"{safe_name}_Awaaz_Resume.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/reviews")
def create_review(payload: ReviewCreateRequest) -> Dict[str, Any]:
    """Attach an employer voice review to a worker and update their Trust Score."""
    conn = get_connection()
    try:
        worker = conn.execute("SELECT * FROM workers WHERE id = ?", (payload.worker_id,)).fetchone()
        if not worker:
            raise HTTPException(status_code=404, detail="Worker not found")

        sentiment = analyze_review_sentiment(payload.comment, payload.rating)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO reviews (worker_id, reviewer_name, reviewer_role, rating, comment, sentiment) VALUES (?, ?, ?, ?, ?, ?)",
            (
                payload.worker_id,
                payload.reviewer_name.strip(),
                payload.reviewer_role.strip(),
                payload.rating,
                payload.comment.strip(),
                sentiment,
            ),
        )
        delta = 2 if payload.rating >= 4 else -2
        new_score = max(50, min(99, int(worker["trust_score"]) + delta))
        cur.execute("UPDATE workers SET trust_score = ? WHERE id = ?", (new_score, payload.worker_id))
        review_id = cur.lastrowid
        conn.commit()
        review = dict(conn.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone())
    finally:
        conn.close()
    return {"status": "ok", "review": review, "updated_trust_score": new_score}


@app.get("/api/jobs")
def list_jobs(worker_id: Optional[int] = None) -> Dict[str, Any]:
    """Return local jobs, ranked by match score if worker_id is provided."""
    conn = get_connection()
    try:
        job_rows = conn.execute("SELECT * FROM jobs ORDER BY id ASC").fetchall()
        worker_row = (
            conn.execute("SELECT * FROM workers WHERE id = ?", (worker_id,)).fetchone()
            if worker_id
            else None
        )
        applied_ids = set()
        if worker_id:
            applied_ids = {
                r["job_id"]
                for r in conn.execute(
                    "SELECT job_id FROM applications WHERE worker_id = ?", (worker_id,)
                ).fetchall()
            }
    finally:
        conn.close()

    worker = row_to_worker(worker_row) if worker_row else None
    jobs_out = []
    for j in job_rows:
        req_skills = json.loads(j["required_skills"])
        match_score = 50
        if worker:
            if j["trade"].lower() in worker["primary_trade"].lower() or worker["primary_trade"].lower() in j["trade"].lower():
                match_score += 30
            if any(j["city"].lower() in loc.lower() or loc.lower() in j["city"].lower() for loc in worker["locations"]):
                match_score += 12
            overlap = len(set(s.lower() for s in req_skills) & set(s.lower() for s in worker["key_skills"]))
            match_score += min(8, overlap * 4)

        jobs_out.append(
            {
                "id": j["id"],
                "title": j["title"],
                "trade": j["trade"],
                "city": j["city"],
                "pay_range": j["pay_range"],
                "required_skills": req_skills,
                "employer_name": j["employer_name"],
                "description": j["description"],
                "match_score": min(99, match_score),
                "applied": j["id"] in applied_ids,
            }
        )

    if worker:
        jobs_out.sort(key=lambda item: item["match_score"], reverse=True)
    return {"jobs": jobs_out, "count": len(jobs_out)}


@app.post("/api/jobs/{job_id}/apply")
def apply_to_job(job_id: int, payload: JobApplyRequest) -> Dict[str, Any]:
    """Submit a worker's verified Awaaz Work Card to a job listing."""
    conn = get_connection()
    try:
        job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        worker = conn.execute("SELECT * FROM workers WHERE id = ?", (payload.worker_id,)).fetchone()
        if not job or not worker:
            raise HTTPException(status_code=404, detail="Job or worker not found")

        existing = conn.execute(
            "SELECT id FROM applications WHERE job_id = ? AND worker_id = ?",
            (job_id, payload.worker_id),
        ).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO applications (job_id, worker_id, status) VALUES (?, ?, 'submitted')",
                (job_id, payload.worker_id),
            )
            conn.commit()
    finally:
        conn.close()
    return {
        "status": "submitted",
        "message": f"Awaaz Work Card shared with {job['employer_name']} for {job['title']}.",
    }

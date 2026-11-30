# Awaaz — Your Voice Is Your Resume

**Scaler × Wispr Flow Hackathon ("India Runs on Voice")**

**Live Demo:** https://awaaz-prototype.onrender.com

![Awaaz Live Walkthrough](docs/awaaz_demo.gif)

Awaaz is a voice-first digital work identity platform for India's 400M+ informal workers (masons, carpenters, plumbers, electricians, cooks, domestic helpers). Workers speak in English, Hindi, or Telugu and get a verified, portable 1-page PDF resume and digital work card with Trust Score, trade Q&A verification, employer reviews, and smart job matching.

## Quick Start (Docker — Zero Extra Steps)

```bash
docker compose up --build
```

Then open **http://localhost:8000** in your browser.
No external database, Node.js build step, or mandatory API keys required — SQLite auto-initializes and seeds realistic sample data on startup.

## Local Python Execution (Without Docker)

```bash
pip install -r requirements.txt
python run.py
```

Open **http://localhost:8000**.

## Run Automated Tests

```bash
pytest -v
```

## API Endpoints

- `GET /health` — Service & AI engine health check
- `POST /api/onboard` — 6-step Hinglish voice onboarding state machine
- `GET /api/workers` — List verified worker cards + reviews
- `POST /api/reviews` — Attach employer voice review & update Trust Score
- `GET /api/jobs?worker_id=1` — Trade & city-ranked job matches
- `POST /api/jobs/{job_id}/apply` — Share Awaaz Work Card with employer

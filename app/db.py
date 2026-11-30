"""SQLite persistence and automatic seeding for the Awaaz prototype."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = Path(os.getenv("AWAAZ_DB_PATH", str(BASE_DIR / "data" / "awaaz.db")))


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Return a SQLite connection with row_factory enabled."""
    target = db_path or DEFAULT_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Optional[Path] = None) -> None:
    """Create tables if missing and seed realistic demo data once."""
    conn = get_connection(db_path)
    try:
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS workers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                primary_trade TEXT NOT NULL,
                experience_years INTEGER NOT NULL DEFAULT 1,
                locations TEXT NOT NULL,
                key_skills TEXT NOT NULL,
                best_project TEXT NOT NULL DEFAULT '',
                reference_contact TEXT NOT NULL DEFAULT '',
                qa_question TEXT NOT NULL DEFAULT '',
                qa_answer TEXT NOT NULL DEFAULT '',
                qa_verified INTEGER NOT NULL DEFAULT 0,
                voice_bio TEXT NOT NULL DEFAULT '',
                voiceprint_hash TEXT NOT NULL,
                trust_score INTEGER NOT NULL DEFAULT 60,
                esram_ready INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                worker_id INTEGER NOT NULL,
                reviewer_name TEXT NOT NULL,
                reviewer_role TEXT NOT NULL DEFAULT 'Employer',
                rating INTEGER NOT NULL DEFAULT 5,
                comment TEXT NOT NULL,
                sentiment TEXT NOT NULL DEFAULT 'positive',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (worker_id) REFERENCES workers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                trade TEXT NOT NULL,
                city TEXT NOT NULL,
                pay_range TEXT NOT NULL,
                required_skills TEXT NOT NULL,
                employer_name TEXT NOT NULL,
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                worker_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'submitted',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                FOREIGN KEY (worker_id) REFERENCES workers(id) ON DELETE CASCADE
            );
            """
        )

        existing = cur.execute("SELECT COUNT(*) FROM workers").fetchone()[0]
        if existing == 0:
            _seed_data(cur)
        conn.commit()
    finally:
        conn.close()


def _seed_data(cur: sqlite3.Cursor) -> None:
    workers = [
        (
            "Ramesh Mistri",
            "Tile & Marble Mason",
            15,
            json.dumps(["Gurgaon", "Noida", "Delhi NCR"]),
            json.dumps(["Italian Marble", "Tile Fitting", "Kitchen Counter", "Waterproofing"]),
            "DLF Phase 3 mein 4 flats ka poora Italian marble aur bathroom tile fitting kiya.",
            "Suresh Contractor (+91 98110-44210)",
            "Kitchen counter ke tile mein chemical lagate hain ya normal cement?",
            "Heavy granite aur marble ke liye epoxy chemical adhesive best hota hai.",
            1,
            "Mera naam Ramesh hai, main 15 saal se mistri ka kaam karta hoon. Tile aur marble fitting sab aata hai.",
            "VP-8F3A-91C2-RAMESH",
            92,
            1,
        ),
        (
            "Sunita Devi",
            "Home Chef & Tiffin Cook",
            9,
            json.dumps(["Indiranagar", "Koramangala", "Bengaluru"]),
            json.dumps(["North Indian Meals", "Tiffin Service", "Hygiene Prep", "Diet Cooking"]),
            "Koramangala mein 12 working professionals ke liye daily fresh tiffin chalaya.",
            "Meera Sharma (+91 99001-22318)",
            "Dal tadka aur sabzi mein hygiene aur oil control kaise rakhte hain?",
            "Roz fresh sabzi dhokar kam tel aur alag cutting board use karti hoon.",
            1,
            "Main Sunita hoon, 9 saal se gharelu khana aur tiffin service ka kaam karti hoon.",
            "VP-4B19-77E0-SUNITA",
            89,
            1,
        ),
        (
            "Karim Ansari",
            "Electrician & Wiring Specialist",
            7,
            json.dumps(["Andheri", "Bandra", "Mumbai"]),
            json.dumps(["MCB Panel", "House Wiring", "Inverter Setup", "Earthing Check"]),
            "Andheri West mein 3BHK society ka poora concealed wiring aur MCB board upgrade kiya.",
            "Imran Builder (+91 98204-55190)",
            "Short circuit se bachne ke liye ghar mein kaunsa breaker lagate hain?",
            "Har circuit ke hisaab se proper rating ka MCB aur RCCB earthing ke saath lagate hain.",
            1,
            "Mera naam Karim hai, 7 saal se Mumbai mein house wiring aur MCB panel ka kaam karta hoon.",
            "VP-2D7C-64A9-KARIM",
            86,
            1,
        ),
    ]
    cur.executemany(
        """
        INSERT INTO workers (
            full_name, primary_trade, experience_years, locations, key_skills,
            best_project, reference_contact, qa_question, qa_answer, qa_verified,
            voice_bio, voiceprint_hash, trust_score, esram_ready
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        workers,
    )

    reviews = [
        (1, "Ankit Verma", "Homeowner (DLF Phase 3)", 5, "Ramesh ji ne bathroom aur kitchen marble 2 din mein bilkul level ke saath finish kiya.", "positive"),
        (1, "Suresh Contractor", "Site Supervisor", 5, "Time par aate hain aur finishing top class hai. Zero wastage.", "positive"),
        (2, "Meera Sharma", "Working Professional", 5, "Sunita didi ka khana ghar jaisa aur bilkul saaf-suthra hota hai.", "positive"),
        (3, "Rohan Kulkarni", "Society Secretary", 4, "Karim ne MCB fault 30 minute mein trace karke fix kar diya.", "positive"),
    ]
    cur.executemany(
        "INSERT INTO reviews (worker_id, reviewer_name, reviewer_role, rating, comment, sentiment) VALUES (?, ?, ?, ?, ?, ?)",
        reviews,
    )

    jobs = [
        ("Senior Tile & Marble Fitter", "Tile & Marble Mason", "Gurgaon", "₹1,100 - ₹1,400 / day", json.dumps(["Italian Marble", "Tile Fitting", "Waterproofing"]), "Apex Interiors", "3BHK renovation in Sector 56, Gurgaon. Immediate start."),
        ("Bathroom Waterproofing & Flooring", "Tile & Marble Mason", "Noida", "₹950 - ₹1,200 / day", json.dumps(["Tile Fitting", "Kitchen Counter"]), "Noida Homes", "2 bathrooms + kitchen counter granite installation."),
        ("Family Cook (Morning + Evening)", "Home Chef & Tiffin Cook", "Bengaluru", "₹14,000 - ₹18,000 / month", json.dumps(["North Indian Meals", "Hygiene Prep"]), "Rao Family (Indiranagar)", "Veg & light home-style meals for family of 4."),
        ("3BHK Concealed Wiring & MCB", "Electrician & Wiring Specialist", "Mumbai", "₹1,000 - ₹1,300 / day", json.dumps(["MCB Panel", "House Wiring", "Earthing Check"]), "Kulkarni Residency", "Full flat rewiring and inverter changeover setup."),
        ("Commercial Carpenter (Modular)", "Carpenter", "Delhi NCR", "₹1,100 - ₹1,500 / day", json.dumps(["Modular Kitchen", "Door Fitting", "Woodwork"]), "Metro Woodcraft", "Office partition and cabinet fitting in Okhla."),
    ]
    cur.executemany(
        "INSERT INTO jobs (title, trade, city, pay_range, required_skills, employer_name, description) VALUES (?, ?, ?, ?, ?, ?, ?)",
        jobs,
    )


def row_to_worker(row: sqlite3.Row, reviews: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Convert a SQLite worker row to a JSON-serializable dict."""
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "primary_trade": row["primary_trade"],
        "experience_years": row["experience_years"],
        "locations": json.loads(row["locations"]),
        "key_skills": json.loads(row["key_skills"]),
        "best_project": row["best_project"],
        "reference_contact": row["reference_contact"],
        "qa_question": row["qa_question"],
        "qa_answer": row["qa_answer"],
        "qa_verified": bool(row["qa_verified"]),
        "voice_bio": row["voice_bio"],
        "voiceprint_hash": row["voiceprint_hash"],
        "trust_score": row["trust_score"],
        "esram_ready": bool(row["esram_ready"]),
        "created_at": row["created_at"],
        "reviews": reviews if reviews is not None else [],
    }

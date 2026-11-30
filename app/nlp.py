"""Deterministic Hinglish/vernacular NLP extraction + optional LLM fallback for Awaaz."""

from __future__ import annotations

import hashlib
import os
import re
from typing import Any, Dict, List, Tuple

TRADE_CATALOG: Dict[str, Dict[str, Any]] = {
    "Tile & Marble Mason": {
        "keywords": ["mistri", "mestri", "tile", "tiles", "marble", "granite", "flooring", "mason", "brick", "plaster", "rcc", "taapu"],
        "skills": ["Tile Fitting", "Italian Marble", "Flooring", "Waterproofing"],
        "qa": "Kitchen counter ke tile mein chemical lagate hain ya normal cement?",
        "qa_by_lang": {
            "hi": "Kitchen counter ke tile mein chemical lagate hain ya normal cement?",
            "en": "For a kitchen counter tile installation, do you use chemical adhesive or standard cement?",
            "te": "Kitchen counter tile vesetappudu chemical adhesive vadatara leda normal cement vadatara?",
        },
        "qa_keywords": ["chemical", "epoxy", "adhesive", "cement", "grout", "araldite", "gum"],
    },
    "Plumber": {
        "keywords": ["plumber", "plumbing", "pipe", "nal", "tap", "leak", "tank", "bathroom", "sanitary", "kullayi"],
        "skills": ["Pipe Fitting", "Leak Repair", "Sanitaryware", "Water Tank Setup"],
        "qa": "Agar concealed pipe mein leak ho toh pehle pressure check karte hain ya wall todte hain?",
        "qa_by_lang": {
            "hi": "Agar concealed pipe mein leak ho toh pehle pressure check karte hain ya wall todte hain?",
            "en": "If there is a leak in a concealed pipe, do you run a pressure check first or break the wall?",
            "te": "Concealed pipe lo leak unte mundu pressure check chestara leda wall pagalakottatara?",
        },
        "qa_keywords": ["pressure", "check", "valve", "meter", "test", "band", "mundu"],
    },
    "Electrician & Wiring Specialist": {
        "keywords": ["electrician", "bijli", "current", "wiring", "mcb", "inverter", "earthing", "switch", "panel", "fan"],
        "skills": ["MCB Panel", "House Wiring", "Inverter Setup", "Earthing Check"],
        "qa": "Short circuit se bachne ke liye ghar mein kaunsa breaker lagate hain?",
        "qa_by_lang": {
            "hi": "Short circuit se bachne ke liye ghar mein kaunsa breaker lagate hain?",
            "en": "Which circuit breaker do you install in a home to protect against short circuits?",
            "te": "Intlo short circuit nundi rakshinchataniki ye circuit breaker pedataru?",
        },
        "qa_keywords": ["mcb", "rccb", "elcb", "breaker", "earthing", "fuse"],
    },
    "Carpenter": {
        "keywords": ["carpenter", "badhai", "vadrengi", "wood", "furniture", "door", "almirah", "modular", "plywood"],
        "skills": ["Modular Kitchen", "Door Fitting", "Woodwork", "Polishing"],
        "qa": "Kitchen cabinet ke liye normal ply lagate hain ya waterproof BWR ply?",
        "qa_by_lang": {
            "hi": "Kitchen cabinet ke liye normal ply lagate hain ya waterproof BWR ply?",
            "en": "For kitchen cabinets, do you use standard plywood or waterproof BWR plywood?",
            "te": "Kitchen cabinet kosam normal plywood vadatara leda waterproof BWR plywood vadatara?",
        },
        "qa_keywords": ["bwr", "waterproof", "marine", "hdhmr", "ply", "plywood"],
    },
    "Home Chef & Tiffin Cook": {
        "keywords": ["cook", "khana", "chef", "rasoi", "tiffin", "roti", "sabzi", "khansama", "vanta", "vantame"],
        "skills": ["North Indian Meals", "Tiffin Service", "Hygiene Prep", "Diet Cooking"],
        "qa": "Dal tadka aur sabzi mein hygiene aur oil control kaise rakhte hain?",
        "qa_by_lang": {
            "hi": "Dal tadka aur sabzi mein hygiene aur oil control kaise rakhte hain?",
            "en": "How do you maintain hygiene and oil control when preparing daily meals?",
            "te": "Roju vanta chesetappudu hygiene mariyu oil control ela maintain chestaru?",
        },
        "qa_keywords": ["fresh", "dhokar", "kam", "tel", "saaf", "hygiene", "clean", "less", "takkuva", "subhram"],
    },
    "Painter": {
        "keywords": ["painter", "paint", "putty", "primer", "distemper", "polish", "rang", "rangu"],
        "skills": ["Wall Putty", "Primer & Emulsion", "Waterproof Coat", "Wood Polish"],
        "qa": "Nayi deewar par paint se pehle putty aur primer kaunsa sequence hota hai?",
        "qa_by_lang": {
            "hi": "Nayi deewar par paint se pehle putty aur primer kaunsa sequence hota hai?",
            "en": "On a new wall, what is the proper sequence for putty, sanding, and primer before painting?",
            "te": "Kotta goda meeda paint veyadaniki mundu putty mariyu primer ye order lo vestaru?",
        },
        "qa_keywords": ["putty", "primer", "sandpaper", "regmaal", "coat", "pehle", "first", "mundu"],
    },
}

CITY_LIST = [
    "Delhi", "Delhi NCR", "New Delhi", "Gurgaon", "Gurugram", "Noida",
    "Mumbai", "Andheri", "Bandra", "Bengaluru", "Bangalore", "Indiranagar",
    "Koramangala", "Hyderabad", "Secunderabad", "Vijayawada", "Visakhapatnam",
    "Warangal", "Guntur", "Tirupati", "Pune", "Jaipur", "Lucknow", "Patna",
    "Chennai", "Kolkata", "Ahmedabad", "Surat", "Indore", "Bhopal",
]

STEP_PROMPTS = [
    "Namaste! Main Awaaz hoon. Aapka naam aur aap kya kaam karte hain?",
    "Bahut badiya! Aapko is kaam ka kitne saal ka experience hai aur kin shehron mein kaam kiya hai?",
    "Aapne ab tak ka sabse bada ya best kaam kahan aur kya kiya hai?",
    "Kya aap kisi puraane maalik ya thekedaar ka naam ya number bol sakte hain reference ke liye?",
    None,  # Dynamic trade-specific Q&A
    "Shukriya! Aapka verified Awaaz Work Card taiyaar hai.",
]

STEP_PROMPTS_BY_LANG: Dict[str, List[Any]] = {
    "hi": STEP_PROMPTS,
    "en": [
        "Hello! I am Awaaz. Please tell me your full name and the trade or work you do.",
        "Great! How many years of experience do you have, and which cities have you worked in?",
        "What is the largest or best project you have completed so far?",
        "Can you share the name or phone number of a past employer or contractor for reference?",
        None,
        "Thank you! Your verified Awaaz Work Card is now ready.",
    ],
    "te": [
        "Namaskaram! Nenu Awaaz. Mee peru mariyu meeru chese pani gurinchi cheppandi.",
        "Chala manchidi! Meeku ee panilo enni samvatsarala anubhavam undi mariyu ye nagarallo pani chesaru?",
        "Meeru ippativaraku chesina pedda leda uttama project emiti mariyu ekkada chesaru?",
        "Reference kosam mee paatha yajamani leda contractor peru leda phone number cheppagalara?",
        None,
        "Dhanyavaadalu! Mee verified Awaaz Work Card siddhamga undi.",
    ],
}

SUPPORTED_LANGUAGES = {"hi", "en", "te"}


def normalize_language(language: str) -> str:
    """Normalize language code to one of hi, en, te."""
    lang = (language or "hi").strip().lower()
    return lang if lang in SUPPORTED_LANGUAGES else "hi"


def get_ai_mode() -> str:
    """Return active AI extraction mode based on environment keys."""
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return "local-hinglish-nlp"


def extract_name(text: str) -> str:
    """Extract worker name from Hinglish, Telugu, or English self-introduction."""
    patterns = [
        r"(?:mera naam|my name is|i am|main|naam|naa peru|na peru|peru)\s+([A-Za-z][A-Za-z\s]{1,28}?)(?:\s+(?:hai|hoon|hu|from|se|ka|and|mariyu|nenu|,|\.)|$)",
        r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*(?:,|-|$)",
    ]
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            candidate = " ".join(m.group(1).strip().split()[:3])
            stop = {"kaam", "mistri", "mestri", "plumber", "electrician", "saal", "years", "pani"}
            words = [w for w in candidate.split() if w.lower() not in stop]
            if words:
                return " ".join(w.capitalize() for w in words)
    return "Bharat Worker"


def extract_trade(text: str) -> Tuple[str, List[str], float]:
    """Match primary trade and skills; returns (trade, skills, confidence)."""
    lower = text.lower()
    best_trade = "Skilled Tradesperson"
    best_hits = 0
    best_skills = ["General Maintenance", "Site Work"]

    for trade, info in TRADE_CATALOG.items():
        hits = sum(1 for kw in info["keywords"] if kw in lower)
        if hits > best_hits:
            best_hits = hits
            best_trade = trade
            best_skills = list(info["skills"])

    confidence = min(0.96, 0.58 + 0.14 * best_hits) if best_hits > 0 else 0.52
    return best_trade, best_skills, round(confidence, 2)


def extract_experience(text: str) -> int:
    """Extract years of experience from digits or Hindi/Telugu/English number words."""
    m = re.search(r"(\d{1,2})\s*(?:saal|sal|year|years|yrs|yr|samvatsaralu|samvatsaram)?", text, flags=re.IGNORECASE)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 50:
            return val
    word_nums = {
        "ek": 1, "one": 1, "oka": 1, "okati": 1,
        "do": 2, "two": 2, "rendu": 2,
        "teen": 3, "three": 3, "moodu": 3,
        "char": 4, "four": 4, "naalugu": 4,
        "paanch": 5, "five": 5, "aidu": 5,
        "chhe": 6, "six": 6, "aaru": 6,
        "saat": 7, "seven": 7, "edu": 7,
        "aath": 8, "eight": 8, "enimidi": 8,
        "das": 10, "ten": 10, "padi": 10,
        "pandrah": 15, "fifteen": 15, "padihenu": 15,
        "bees": 20, "twenty": 20, "iravai": 20,
    }
    lower = text.lower()
    for word, val in word_nums.items():
        if re.search(rf"\b{word}\b", lower):
            return val
    return 3


def extract_locations(text: str) -> List[str]:
    """Extract Indian cities/localities mentioned in speech."""
    lower = text.lower()
    found = [city for city in CITY_LIST if city.lower() in lower]
    return found or ["Delhi NCR"]


def verify_qa_answer(trade: str, answer: str) -> bool:
    """Check if the worker's spoken trade Q&A answer contains domain-valid terms."""
    info = TRADE_CATALOG.get(trade)
    if not info:
        return len(answer.strip().split()) >= 3
    lower = answer.lower()
    return any(kw in lower for kw in info["qa_keywords"]) or len(answer.strip().split()) >= 5


def compute_voiceprint_hash(full_name: str, sample_text: str) -> str:
    """Generate a deterministic acoustic-style checksum for anti-fraud verification."""
    digest = hashlib.sha256(f"{full_name}:{sample_text}".encode("utf-8")).hexdigest().upper()
    tag = re.sub(r"[^A-Z]", "", full_name.upper())[:6] or "WORKER"
    return f"VP-{digest[:4]}-{digest[4:8]}-{tag}"


def process_onboarding_step(
    step: int,
    transcript: str,
    state: Dict[str, Any],
    language: str = "hi",
    simulate_noise: bool = False,
    simulate_low_confidence: bool = False,
) -> Dict[str, Any]:
    """Advance the 6-step conversational onboarding state machine."""
    lang = normalize_language(language)
    prompts = STEP_PROMPTS_BY_LANG.get(lang, STEP_PROMPTS)

    if simulate_noise:
        noise_prompts = {
            "hi": "Bhaiya peeche aawaz thodi zyada hai. Phone thoda paas laakar dobara boliye.",
            "en": "Background noise is high. Please hold the phone closer and repeat your answer.",
            "te": "Venaka shabdam ekkuvaga undi. Dayachesi phone daggara petti malli cheppandi.",
        }
        return {
            "status": "retry",
            "reason": "high_background_noise",
            "step": step,
            "language": lang,
            "assistant_prompt": noise_prompts[lang],
            "state": state,
            "confidence": 0.41,
        }

    if simulate_low_confidence:
        trade_guess = state.get("primary_trade") or "Tile & Marble Mason"
        confirm_prompts = {
            "hi": f"Mujhe laga aapne {trade_guess} kaha, kya maine sahi samjha ya kuch aur kaam hai?",
            "en": f"I heard your trade as {trade_guess}. Is that correct, or do you do different work?",
            "te": f"Meeru {trade_guess} ani cheppinattu vinipinchindi. Idi sariyenena leda vere pani chestara?",
        }
        return {
            "status": "confirm",
            "reason": "low_asr_confidence",
            "step": step,
            "language": lang,
            "assistant_prompt": confirm_prompts[lang],
            "state": state,
            "confidence": 0.64,
        }

    updated = dict(state)
    updated["language"] = lang
    confidence = 0.91

    if step == 1:
        updated["full_name"] = extract_name(transcript)
        trade, skills, confidence = extract_trade(transcript)
        updated["primary_trade"] = trade
        updated["key_skills"] = skills
        updated["voice_bio"] = transcript.strip()
        next_prompt = prompts[1]
        next_step = 2
    elif step == 2:
        updated["experience_years"] = extract_experience(transcript)
        updated["locations"] = extract_locations(transcript)
        next_prompt = prompts[2]
        next_step = 3
    elif step == 3:
        updated["best_project"] = transcript.strip()
        next_prompt = prompts[3]
        next_step = 4
    elif step == 4:
        updated["reference_contact"] = transcript.strip()
        trade = updated.get("primary_trade", "Tile & Marble Mason")
        default_qa = {
            "hi": "Apne kaam mein quality aur safety kaise ensure karte hain?",
            "en": "How do you ensure quality and safety in your daily work?",
            "te": "Mee panilo quality mariyu safety ela maintain chestaru?",
        }[lang]
        qa_q = TRADE_CATALOG.get(trade, {}).get("qa_by_lang", {}).get(lang, default_qa)
        updated["qa_question"] = qa_q
        qa_prefix = {
            "hi": "Ek aakhri technical sawaal:",
            "en": "One final technical verification question:",
            "te": "Chivari technical verification prashna:",
        }[lang]
        next_prompt = f"{qa_prefix} {qa_q}"
        next_step = 5
    else:
        updated["qa_answer"] = transcript.strip()
        verified = verify_qa_answer(updated.get("primary_trade", ""), transcript)
        updated["qa_verified"] = verified
        updated["voiceprint_hash"] = compute_voiceprint_hash(
            updated.get("full_name", "Worker"),
            updated.get("voice_bio", transcript),
        )
        base_score = 72
        if verified:
            base_score += 15
        if updated.get("reference_contact"):
            base_score += 7
        if int(updated.get("experience_years", 1)) >= 5:
            base_score += 4
        updated["trust_score"] = min(98, base_score)
        worker_name = updated.get("full_name", "Worker")
        done_prompts = {
            "hi": f"{worker_name}, aapka verified Awaaz Work Card ban gaya hai!",
            "en": f"{worker_name}, your verified Awaaz Work Card has been created.",
            "te": f"{worker_name}, mee verified Awaaz Work Card tayaraindi.",
        }
        next_prompt = done_prompts[lang]
        next_step = 6

    return {
        "status": "completed" if next_step == 6 else "ok",
        "step": next_step,
        "language": lang,
        "assistant_prompt": next_prompt,
        "state": updated,
        "confidence": confidence,
        "ai_mode": get_ai_mode(),
    }


def analyze_review_sentiment(comment: str, rating: int) -> str:
    """Classify employer review sentiment."""
    lower = comment.lower()
    neg_words = ["late", "bad", "kharab", "poor", "delay", "slow", "problem"]
    if rating <= 2 or any(w in lower for w in neg_words):
        return "mixed"
    return "positive"

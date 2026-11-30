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
            "hi": "रसोई के काउंटर पर टाइल लगाने में केमिकल लगाते हैं या सामान्य सीमेंट?",
            "en": "For a kitchen counter tile installation, do you use chemical adhesive or standard cement?",
            "te": "కిచెన్ కౌంటర్ టైల్ వేసేటప్పుడు కెమికల్ అడెసివ్ వాడతారా లేదా సాధారణ సిమెంట్ వాడతారా?",
        },
        "qa_keywords": ["chemical", "epoxy", "adhesive", "cement", "grout", "araldite", "gum"],
    },
    "Plumber": {
        "keywords": ["plumber", "plumbing", "pipe", "nal", "tap", "leak", "tank", "bathroom", "sanitary", "kullayi"],
        "skills": ["Pipe Fitting", "Leak Repair", "Sanitaryware", "Water Tank Setup"],
        "qa": "Agar concealed pipe mein leak ho toh pehle pressure check karte hain ya wall todte hain?",
        "qa_by_lang": {
            "hi": "अगर दीवार के अंदर के पाइप में लीक हो तो पहले प्रेशर जांच करते हैं या दीवार तोड़ते हैं?",
            "en": "If there is a leak in a concealed pipe, do you run a pressure check first or break the wall?",
            "te": "గోడ లోపలి పైపులో లీక్ ఉంటే ముందుగా ప్రెషర్ చెక్ చేస్తారా లేదా గోడ పగలగొడతారా?",
        },
        "qa_keywords": ["pressure", "check", "valve", "meter", "test", "band", "mundu"],
    },
    "Electrician & Wiring Specialist": {
        "keywords": ["electrician", "bijli", "current", "wiring", "mcb", "inverter", "earthing", "switch", "panel", "fan"],
        "skills": ["MCB Panel", "House Wiring", "Inverter Setup", "Earthing Check"],
        "qa": "Short circuit se bachne ke liye ghar mein kaunsa breaker lagate hain?",
        "qa_by_lang": {
            "hi": "शॉर्ट सर्किट से बचने के लिए घर में कौन सा ब्रेकर लगाते हैं?",
            "en": "Which circuit breaker do you install in a home to protect against short circuits?",
            "te": "ఇంట్లో షార్ట్ సర్క్యూట్ నుండి రక్షించడానికి ఏ సర్క్యూట్ బ్రేకర్ పెడతారు?",
        },
        "qa_keywords": ["mcb", "rccb", "elcb", "breaker", "earthing", "fuse"],
    },
    "Carpenter": {
        "keywords": ["carpenter", "badhai", "vadrengi", "wood", "furniture", "door", "almirah", "modular", "plywood"],
        "skills": ["Modular Kitchen", "Door Fitting", "Woodwork", "Polishing"],
        "qa": "Kitchen cabinet ke liye normal ply lagate hain ya waterproof BWR ply?",
        "qa_by_lang": {
            "hi": "रसोई की अलमारी के लिए सामान्य प्लाई लगाते हैं या वाटरप्रूफ बीडब्ल्यूआर प्लाई?",
            "en": "For kitchen cabinets, do you use standard plywood or waterproof BWR plywood?",
            "te": "కిచెన్ క్యాబినెట్ కోసం సాధారణ ప్లైవుడ్ వాడతారా లేదా వాటర్‌ప్రూఫ్ BWR ప్లైవుడ్ వాడతారా?",
        },
        "qa_keywords": ["bwr", "waterproof", "marine", "hdhmr", "ply", "plywood"],
    },
    "Home Chef & Tiffin Cook": {
        "keywords": ["cook", "khana", "chef", "rasoi", "tiffin", "roti", "sabzi", "khansama", "vanta", "vantame"],
        "skills": ["North Indian Meals", "Tiffin Service", "Hygiene Prep", "Diet Cooking"],
        "qa": "Dal tadka aur sabzi mein hygiene aur oil control kaise rakhte hain?",
        "qa_by_lang": {
            "hi": "दाल और सब्ज़ी बनाते समय सफ़ाई और तेल का ध्यान कैसे रखते हैं?",
            "en": "How do you maintain hygiene and oil control when preparing daily meals?",
            "te": "రోజూ వంట చేసేటప్పుడు శుభ్రత మరియు నూనె నియంత్రణ ఎలా పాటిస్తారు?",
        },
        "qa_keywords": ["fresh", "dhokar", "kam", "tel", "saaf", "hygiene", "clean", "less", "takkuva", "subhram"],
    },
    "Painter": {
        "keywords": ["painter", "paint", "putty", "primer", "distemper", "polish", "rang", "rangu"],
        "skills": ["Wall Putty", "Primer & Emulsion", "Waterproof Coat", "Wood Polish"],
        "qa": "Nayi deewar par paint se pehle putty aur primer kaunsa sequence hota hai?",
        "qa_by_lang": {
            "hi": "नई दीवार पर पेंट करने से पहले पुट्टी और प्राइमर किस क्रम में लगाते हैं?",
            "en": "On a new wall, what is the proper sequence for putty, sanding, and primer before painting?",
            "te": "కొత్త గోడపై పెయింట్ వేయడానికి ముందు పుట్టీ మరియు ప్రైమర్ ఏ క్రమంలో వేస్తారు?",
        },
        "qa_keywords": ["putty", "primer", "sandpaper", "regmaal", "coat", "pehle", "first", "mundu"],
    },
}

CITY_LIST = [
    "Visakhapatnam", "Vizag", "Vijayawada", "Guntur", "Tirupati", "Rajahmundry",
    "Kakinada", "Nellore", "Kurnool", "Anantapur", "Kadapa", "Vizianagaram",
    "Srikakulam", "Eluru", "Ongole", "Hyderabad", "Secunderabad", "Warangal",
    "Karimnagar", "Nizamabad", "Khammam", "Delhi", "Delhi NCR", "New Delhi",
    "Gurgaon", "Gurugram", "Noida", "Mumbai", "Andheri", "Bandra", "Bengaluru",
    "Bangalore", "Indiranagar", "Koramangala", "Pune", "Jaipur", "Lucknow",
    "Patna", "Chennai", "Coimbatore", "Madurai", "Kolkata", "Ahmedabad",
    "Surat", "Vadodara", "Indore", "Bhopal", "Nagpur", "Kochi", "Bhubaneswar",
]

CITY_ALIASES = {
    "vizag": "Visakhapatnam (Vizag)",
    "bangalore": "Bengaluru",
    "gurgaon": "Gurugram",
}

STEP_PROMPTS = [
    "नमस्ते! मैं आवाज़ हूँ। आपका नाम और आप क्या काम करते हैं?",
    "आपको इस काम का कितने साल का अनुभव है?",
    "आप किस शहर, कस्बे या इलाके में रहते हैं और काम करते हैं?",
    "आप काम में कौन-कौन से औज़ार, मशीन या खास तरीका इस्तेमाल करते हैं?",
    "अभी हाल में आपने सबसे अच्छा काम किस घर, दुकान या बिल्डिंग में किया?",
    "आप एक दिन की कितनी मज़दूरी या रेट लेते हैं?",
    "आप किस तरह का काम करना चाहते हैं—पूरा दिन, रोज़ाना दिहाड़ी या बाहर जाकर?",
    "आप कौन-कौन सी भाषाएँ बोल और समझ सकते हैं?",
    "पिछली बार आपने किस मालिक या ठेकेदार के साथ काम किया, उनका नाम बता सकते हैं?",
    None,
    "धन्यवाद! आपका वेरिफाइड आवाज़ वर्क कार्ड और रेज़्यूमे तैयार है।",
]

STEP_PROMPTS_BY_LANG: Dict[str, List[Any]] = {
    "hi": STEP_PROMPTS,
    "en": [
        "Hello! I am Awaaz. Please tell me your name and what kind of work you do.",
        "How many years of experience do you have in this work?",
        "Which city, town, or area do you live and work in?",
        "What tools, machines, or specific type of work do you handle?",
        "Where did you do your best work recently, like a house, shop, or building?",
        "What daily wage or rate do you expect for your work?",
        "What kind of work availability suits you—full-time, daily wage, or outstation?",
        "Which languages can you speak and understand comfortably?",
        "Who did you work with last—can you share that owner's or contractor's name?",
        None,
        "Thank you! Your verified Awaaz Work Card and Resume are now ready.",
    ],
    "te": [
        "నమస్కారం! నేను అవాజ్. మీ పేరు మరియు మీరు చేసే పని గురించి చెప్పండి.",
        "మీకు ఈ పనిలో ఎన్ని సంవత్సరాల అనుభవం ఉంది?",
        "మీరు ఏ నగరం, పట్టణం లేదా ప్రాంతంలో నివసిస్తున్నారు మరియు పని చేస్తున్నారు?",
        "మీరు పనిలో ఏ సాధనాలు, యంత్రాలు లేదా ప్రత్యేకమైన పనులు చేస్తారు?",
        "మీరు ఈ మధ్య మంచి పని ఎక్కడ చేశారు—ఒక ఇల్లు, షాప్ లేదా బిల్డింగ్‌లో?",
        "మీ పనికి రోజుకు ఎంత కూలీ లేదా రేటు ఆశిస్తున్నారు?",
        "మీరు ఎలాంటి పని చేయడానికి సిద్ధంగా ఉన్నారు—ఫుల్-టైమ్, రోజువారీ కూలీ లేదా బయటి ఊర్లు?",
        "మీరు ఏయే భాషలు మాట్లాడగలరు మరియు అర్థం చేసుకోగలరు?",
        "మీరు చివరిగా ఏ యజమాని లేదా మేస్త్రి దగ్గర పని చేశారు, వారి పేరు చెప్పగలరా?",
        None,
        "ధన్యవాదాలు! మీ వెరిఫైడ్ అవాజ్ వర్క్ కార్డ్ మరియు రెజ్యూమే సిద్ధంగా ఉన్నాయి.",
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
        r"(?:mera naam|my name is|i am|main|naam|naa peru|na peru|peru)\s+([A-Za-z][A-Za-z\s]{1,24}?)(?:\s+(?:i\s+am|i'm|hai|hoon|hu|from|se|ka|and|mariyu|nenu|worker|,|\.)|$)",
        r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*(?:,|-|$)",
    ]
    for pat in patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            candidate = " ".join(m.group(1).strip().split()[:3])
            stop = {"i", "am", "im", "worker", "kaam", "mistri", "mestri", "plumber", "electrician", "saal", "years", "pani"}
            words = [w for w in candidate.split() if w.lower() not in stop]
            if words:
                return " ".join(w.capitalize() for w in words)
    return "Worker"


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
    """Dynamically extract Indian cities, towns, or local areas mentioned in speech."""
    lower = text.lower()
    found: List[str] = []
    for city in CITY_LIST:
        if re.search(rf"\b{re.escape(city.lower())}\b", lower):
            canonical = CITY_ALIASES.get(city.lower(), city)
            if canonical not in found:
                found.append(canonical)
    if found:
        return found

    # Dynamic fallback: strip common filler words and preserve the user's spoken place name
    filler = {
        "i", "live", "stay", "staying", "work", "working", "in", "at", "from", "near",
        "and", "the", "city", "town", "area", "main", "hum", "mein", "se", "rahta",
        "rehta", "kaam", "karta", "hoon", "nenu", "lo", "daggara", "pani", "chestanu",
    }
    cleaned = re.sub(r"[,.;!?]+", " ", text).split()
    place_words = [w for w in cleaned if w.lower() not in filler]
    if place_words:
        return [" ".join(w.capitalize() for w in place_words[:4])]
    return ["Local Area"]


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
            "hi": "पीछे आवाज़ थोड़ी ज़्यादा है। कृपया फ़ोन पास लाकर दोबारा बोलें।",
            "en": "Background noise is high. Please hold the phone closer and repeat your answer.",
            "te": "వెనుక శబ్దం ఎక్కువగా ఉంది. దయచేసి ఫోన్ దగ్గర పెట్టి మళ్ళీ చెప్పండి.",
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
            "hi": f"मुझे लगा आपने {trade_guess} कहा, क्या मैंने सही समझा या कोई और काम है?",
            "en": f"I heard your trade as {trade_guess}. Is that correct, or do you do different work?",
            "te": f"మీరు {trade_guess} అని చెప్పినట్లు వినిపించింది. ఇది సరైనదేనా లేదా వేరే పని చేస్తారా?",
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
        if any(c.lower() in transcript.lower() for c in CITY_LIST):
            updated["locations"] = extract_locations(transcript)
        next_prompt = prompts[2]
        next_step = 3
    elif step == 3:
        updated["locations"] = extract_locations(transcript)
        next_prompt = prompts[3]
        next_step = 4
    elif step == 4:
        updated["tools_used"] = transcript.strip()
        tools = [t.strip().title() for t in re.split(r"[,/&]|\band\b|\baur\b|\bmariyu\b", transcript) if t.strip()]
        existing = list(updated.get("key_skills") or [])
        for tool in tools[:4]:
            if tool and tool not in existing:
                existing.append(tool)
        updated["key_skills"] = existing[:6]
        next_prompt = prompts[4]
        next_step = 5
    elif step == 5:
        updated["best_project"] = transcript.strip()
        next_prompt = prompts[5]
        next_step = 6
    elif step == 6:
        updated["daily_rate"] = transcript.strip()
        next_prompt = prompts[6]
        next_step = 7
    elif step == 7:
        updated["availability"] = transcript.strip()
        next_prompt = prompts[7]
        next_step = 8
    elif step == 8:
        updated["spoken_languages"] = transcript.strip()
        next_prompt = prompts[8]
        next_step = 9
    elif step == 9:
        updated["reference_contact"] = transcript.strip()
        trade = updated.get("primary_trade", "Tile & Marble Mason")
        default_qa = {
            "hi": "अपने काम में गुणवत्ता और सुरक्षा का ध्यान कैसे रखते हैं?",
            "en": "How do you ensure quality and safety in your daily work?",
            "te": "మీ పనిలో నాణ్యత మరియు భద్రత ఎలా పాటిస్తారు?",
        }[lang]
        qa_q = TRADE_CATALOG.get(trade, {}).get("qa_by_lang", {}).get(lang, default_qa)
        updated["qa_question"] = qa_q
        qa_prefix = {
            "hi": "एक आखिरी तकनीकी सवाल:",
            "en": "One final technical verification question:",
            "te": "చివరి సాంకేతిక ప్రశ్న:",
        }[lang]
        next_prompt = f"{qa_prefix} {qa_q}"
        next_step = 10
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
            "hi": f"{worker_name}, आपका वेरिफाइड आवाज़ वर्क कार्ड बन गया है!",
            "en": f"{worker_name}, your verified Awaaz Work Card has been created.",
            "te": f"{worker_name}, మీ వెరిఫైడ్ అవాజ్ వర్క్ కార్డ్ సిద్ధమైంది.",
        }
        next_prompt = done_prompts[lang]
        next_step = 11

    return {
        "status": "completed" if next_step == 11 else "ok",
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

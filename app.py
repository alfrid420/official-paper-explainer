"""
Official Paper Explainer (Edvinci PS-03)

One simple Python file, no web framework.
- Serves index.html
- /api/explain : explain a paper in simple words (5 languages)
- /api/chat    : answer questions ONLY from the paper, with a quote
- /api/extract : pull text out of an uploaded PDF / DOCX / TXT file

If GROQ_API_KEY is set, an AI model (Groq, openai/gpt-oss-120b)
writes the explanation. If not, a simple rule-based backup still pulls
out dates, amounts, deadlines and risky words, so the page never breaks.
"""

import base64
import io
import json
import os
import re
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parent
LANGUAGES = ["English", "Hindi", "Telugu", "Tamil", "Bengali"]
SAFETY = "This is an explanation, not legal advice. For important decisions, please check with the office that gave you this paper."

# ---------------------------------------------------------------- risky words
RISKY_TERMS = {
    "penalty": "Extra money you may have to pay if you are late or break a rule.",
    "disconnect": "Your service (like electricity) can be cut off.",
    "disconnection": "Your service (like electricity) can be cut off.",
    "eviction": "You can be made to leave the house/place.",
    "legal action": "They can take you to court or start a case against you.",
    "notice period": "The number of days you must inform the other side before leaving or ending the agreement.",
    "forfeit": "You lose the money or thing, and you will not get it back.",
    "liable": "You are responsible, and you may have to pay or face the result.",
    "arrears": "Money that is still unpaid from before.",
    "surcharge": "An extra charge added on top of the normal amount.",
}

# ---------------------------------------------------------------- legal alerts
# Clauses that can legally or financially affect the person. Each entry:
# (category, severity, keywords, plain meaning, what to do)
LEGAL_CATEGORIES = [
    ("eviction", "high", ["eviction", "evict", "vacate the premises", "forced to leave"],
     "You can be made to leave the house or place.",
     "Ask how much time you will get and what happens to your deposit before you sign."),
    ("legal action", "high", ["legal action", "legal proceedings", "court", "recovery proceedings", "sue", "lawsuit"],
     "They can start a court case or recovery process against you.",
     "Do not ignore this. Ask what amount or action can trigger a case, and keep all receipts."),
    ("disconnection", "high", ["disconnect", "disconnection", "supply will be cut", "service will be stopped"],
     "Your service, like electricity or water, can be cut off.",
     "Pay or respond before the last date, and ask the reconnection fee and time."),
    ("deposit forfeit", "high", ["forfeit", "deposit will not be returned", "deposit shall not be refunded", "no refund"],
     "You can lose your deposit or money and not get it back.",
     "Ask exactly in which situations the money is kept, and get it in writing."),
    ("termination", "high", ["termination", "terminate", "agreement will end", "contract will be cancelled", "suspended"],
     "The agreement or service can be ended, sometimes without much warning.",
     "Ask how much notice they must give you and whether any money is returned."),
    ("penalty", "high", ["penalty", "fine of", "penal charges"],
     "You may have to pay extra money if you are late or break a rule.",
     "Ask the exact penalty amount and the last safe date to avoid it."),
    ("notice period", "medium", ["notice period", "days notice", "days' notice", "prior notice"],
     "You must inform the other side in advance before leaving or ending this.",
     "Note the number of days. If you leave without notice, ask if rent or money is deducted."),
    ("lock-in", "medium", ["lock-in", "lock in period", "minimum stay", "cannot leave before"],
     "You may not be allowed to leave or cancel before a fixed time.",
     "Ask what you must pay if you have to leave early."),
    ("auto-renewal", "medium", ["auto-renew", "automatically renew", "renewed automatically"],
     "This can renew by itself, and you may keep paying if you forget.",
     "Ask how to stop the renewal and set a reminder before the renewal date."),
    ("interest / late fee", "medium", ["interest", "late fee", "late payment charges", "surcharge"],
     "Extra charges keep adding if payment is late.",
     "Ask the rate per month and pay before charges grow."),
    ("liability", "medium", ["liable", "liability", "indemnify", "indemnity", "responsible for all damages"],
     "You can be made responsible for loss or damage, and may have to pay for it.",
     "Ask what damage you are responsible for and whether there is a maximum limit."),
    ("arbitration / jurisdiction", "medium", ["arbitration", "jurisdiction", "courts of", "legal disputes"],
     "If there is a fight, it may have to be settled in a fixed city or process, which can be costly for you.",
     "Check which city is named. Ask if disputes can be solved locally first."),
    ("price increase", "medium", ["rent will increase", "increase by", "hike", "charges may be revised", "tariff revision"],
     "The amount you pay can go up later.",
     "Ask how much it can increase, how often, and how much notice you will get."),
    ("security deposit", "medium", ["security deposit", "deposit will be returned", "deposit shall be refunded"],
     "Your deposit money is with them; deductions may be made before returning it.",
     "Take photos of the house, keep the deposit receipt, and ask for the deduction list in writing."),
    ("waiver of rights", "medium", ["waive", "waiver", "shall not claim", "no right to"],
     "You may be giving up a right to claim or complain later.",
     "Read this slowly and ask what exactly you are giving up before signing."),
]


def find_legal_alerts(text):
    """Scan sentences for clauses that can affect the person. Quote exactly."""
    alerts, seen_clauses, seen_categories = [], set(), set()
    for sentence in split_sentences(text):
        low = sentence.lower()
        for category, severity, keywords, meaning, action in LEGAL_CATEGORIES:
            if any(k in low for k in keywords):
                clause = sentence.strip()
                if clause.lower() in seen_clauses or category in seen_categories:
                    break
                seen_clauses.add(clause.lower())
                seen_categories.add(category)
                alerts.append({
                    "severity": severity,
                    "clause": clause,
                    "meaning": meaning,
                    "action": action,
                })
                break  # one alert per sentence, highest-priority category first
    # High severity first, keeping document order inside each level.
    alerts = [a for a in alerts if a["severity"] == "high"]
    return alerts[:2]


STOPWORDS = set(
    "the a an is are was were what when where who whom how why which this that "
    "in on of to for and or i you he she it we they my your me do does did can "
    "will would should please tell about from with as at by be been has have had".split()
)


# ---------------------------------------------------------------- text helpers
def clean_text(text):
    return re.sub(r"[ \t]+", " ", (text or "")).strip()


def split_sentences(text):
    flat = re.sub(r"\s+", " ", text or "")
    # Protect abbreviations/decimals so "Rs. 1,764" is not split in half.
    flat = re.sub(r"\b(Rs|Mr|Mrs|Ms|Dr|No|St)\.", r"\1", flat)
    flat = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", flat)
    parts = re.split(r"(?<=[.!?])\s+|\n+", flat)
    return [p.replace("<DOT>", ".").strip(" -•\t") for p in parts if len(p.strip()) > 8]


def find_dates(text):
    patterns = [
        r"\b\d{1,2}[-/ ](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-/ ,]+\d{4}\b",
        r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b",
        r"\b\d{1,2}[-/]\d{1,2}[-/]\d{2,4}\b",
    ]
    found = []
    for pat in patterns:
        for m in re.findall(pat, text, re.I):
            if m not in found:
                found.append(m)
    return found


def find_amounts(text):
    found = []
    for m in re.findall(r"(?<![A-Za-z])(?:₹|Rs\.?|INR)\s?\d[\d,]*(?:\.\d{1,2})?", text, re.I):
        value = m.strip()
        if value not in found:
            found.append(value)
    return found


def find_phones(text):
    found = []
    for m in re.findall(r"(?:\+91[\s-]?)?(?<!\d)([6-9]\d{9})(?!\d)", text):
        value = "+91 " + m
        if value not in found:
            found.append(value)
    for m in re.findall(r"(?<!\d)(1800\d{6,7})(?!\d)", text):  # toll-free helplines
        if m not in found:
            found.append(m)
    return found


def find_amount_to_pay(text):
    """Prefer the TOTAL / amount-to-pay figure over smaller line items."""
    for sentence in split_sentences(text):
        low = sentence.lower()
        if any(w in low for w in ("total amount", "amount to pay", "amount payable",
                                  "net payable", "total payable", "grand total")):
            amounts = find_amounts(sentence)
            if amounts:
                return amounts[0]
    amounts = find_amounts(text)
    return amounts[0] if amounts else ""


def find_deadline(text):
    for sentence in split_sentences(text):
        low = sentence.lower()
        if any(w in low for w in ("due date", "last date", "deadline", "pay before",
                                  "submit before", "on or before", "within")):
            dates = find_dates(sentence)
            if dates:
                return dates[0] + " — " + sentence
            return sentence
    return ""


def find_risky_terms(text):
    low = (text or "").lower()
    out, seen_meanings = [], set()
    for term, meaning in RISKY_TERMS.items():
        if term in low and meaning not in seen_meanings:
            out.append({"term": term, "meaning": meaning})
            seen_meanings.add(meaning)
    return out


DOCUMENT_KEYWORDS = [
    "aadhaar card", "aadhaar", "ration card", "voter id", "pan card",
    "bank passbook", "passport size photo", "photograph", "photo",
    "income certificate", "caste certificate", "birth certificate",
    "electricity bill", "rent receipt", "identity proof", "address proof",
]


def build_checklist(text):
    checklist = []
    # 1) Sentences that tell the reader to carry / bring / submit something.
    for sentence in split_sentences(text):
        low = sentence.lower()
        if any(w in low for w in ("carry", "bring", "submit", "attach", "produce",
                                  "documents required", "required documents")):
            # If the sentence lists items after a colon, split them out.
            if ":" in sentence:
                tail = sentence.split(":", 1)[1]
                items = [i.strip(" .") for i in re.split(r",| and ", tail) if len(i.strip()) > 3]
                for item in items:
                    entry = "Carry: " + item[0].upper() + item[1:]
                    if entry not in checklist:
                        checklist.append(entry)
                continue
            if sentence not in checklist:
                checklist.append(sentence)
    # 2) Known documents mentioned anywhere in the paper.
    low = text.lower()
    for doc in DOCUMENT_KEYWORDS:
        if doc in low:
            entry = "Carry your " + doc
            if not any(doc in c.lower() for c in checklist):
                checklist.append(entry)
    # 3) A payment step, if an amount and a date both exist.
    amount, deadline = find_amount_to_pay(text), find_deadline(text)
    if amount and deadline:
        checklist.append("Pay " + amount + " before the last date")
    return checklist[:8]


def guess_title(text):
    low = text.lower()
    if "electricity" in low and ("bill" in low or "units" in low):
        return "Electricity Bill"
    if "rent" in low and ("agreement" in low or "tenant" in low):
        return "Rent Agreement"
    if "ration card" in low:
        return "Ration Card Notice"
    lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 4]
    return (lines[0][:80] if lines else "Official Paper")



# ---------------------------------------------------------------- doc type + deadline
DOC_TYPES = ["Electricity bill", "Rent agreement", "Government notice",
             "Bank notice", "Legal notice", "Other official paper"]

def detect_doc_type(text):
    """Simple keyword guess of what kind of official paper this is."""
    low = (text or "").lower()
    if "electricity" in low and any(w in low for w in ("bill", "units", "consumer", "service number")):
        return "Electricity bill"
    if any(w in low for w in ("rent agreement", "rental agreement", "lease agreement")) or \
            ("tenant" in low and "rent" in low):
        return "Rent agreement"
    if any(w in low for w in ("legal notice", "advocate", "summons", "court notice",
                              "notice through counsel", "on behalf of my client")):
        return "Legal notice"
    if any(w in low for w in ("bank account", "your bank", "bank branch",
                              "loan account", "emi", "credit card",
                              "savings account", "kyc")):
        return "Bank notice"
    if any(w in low for w in ("government", "department", "municipal", "ration card",
                              "collector", "mandal", "panchayat", "notice")):
        return "Government notice"
    return "Other official paper"


MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
for _full, _num in list(MONTHS.items()):
    MONTHS[_full[:3]] = _num


def parse_date_value(value):
    """Parse '20 December 2026', 'December 20, 2026', '20/12/2026' or
    '2026-12-20' anywhere inside a string. Returns a date or None.
    Day-first for numeric dates (Indian format)."""
    if not value:
        return None
    text = str(value)
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\s*,?\s+(\d{4})\b", text)
    if m and m.group(2).lower() in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        except ValueError:
            return None
    m = re.search(r"\b([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\b", text)
    if m and m.group(1).lower() in MONTHS:
        try:
            return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2)))
        except ValueError:
            return None
    m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b", text)
    if m:
        year = int(m.group(3))
        if year < 100:
            year += 2000
        try:
            return date(year, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def deadline_info(text, today=None):
    """Return {'deadline_date': ISO or '', 'days_left': int or None}."""
    parsed = parse_date_value(find_deadline(text)) or parse_date_value(
        ", ".join(find_dates(text)))
    if not parsed:
        return {"deadline_date": "", "days_left": None}
    today = today or date.today()
    return {"deadline_date": parsed.isoformat(),
            "days_left": (parsed - today).days}


# ---------------------------------------------------------------- glossary
GLOSSARY = {
    "arrears": "Money that is still unpaid from before.",
    "surcharge": "An extra charge added on top of the normal amount.",
    "indemnify": "To promise to pay for someone else's loss or damage.",
    "jurisdiction": "The city or court area where a legal fight must be settled.",
    "arbitration": "Settling a fight through a private person instead of a court.",
    "liable": "Responsible for something, and may have to pay for it.",
    "forfeit": "To lose money or a thing, with no return.",
    "notice period": "Days you must inform the other side before leaving or ending.",
    "verification": "Checking that your documents and details are correct.",
    "beneficiary": "The person who receives the money or benefit.",
    "acknowledgement": "A receipt or proof that something was received.",
    "acknowledgment": "A receipt or proof that something was received.",
    "suspended": "Stopped for some time, until a condition is completed.",
    "consumer number": "Your unique customer ID number for the service.",
    "service number": "Your unique ID number for this electricity/water connection.",
    "tenant": "The person who rents and lives in the house.",
    "landlord": "The owner of the house that is rented out.",
    "security deposit": "Advance money kept by the owner, returned later if rules are followed.",
    "sublet": "Giving your rented house to another person to live in.",
    "helpline": "A phone number you can call for help.",
    "mandal": "A local government area / office level in Telangana and Andhra Pradesh.",
    "tariff": "The official price list or rate charged for a service.",
    "penalty": "Extra money you pay for being late or breaking a rule.",
    "eviction": "Being made to leave a house or place, often by legal order.",
    "due date": "The last date by which you must pay or act.",
}

def find_glossary(text):
    """Hard official words actually present in the paper, in plain words."""
    low = (text or "").lower()
    out = []
    for word, meaning in GLOSSARY.items():
        if re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", low):
            if not any(g["meaning"] == meaning for g in out):
                out.append({"word": word, "meaning": meaning})
    return out[:10]


# ---------------------------------------------------------------- if ignored
CONSEQUENCE_WORDS = ["disconnect", "penalty", "eviction", "legal action",
                     "suspended", "will stop", "supply will", "fine",
                     "forfeit", "terminate", "recovery", "court",
                     "will be cancelled", "will not be returned"]

def find_if_ignored(text):
    """What the paper itself says happens if you ignore it. Never invented."""
    hits = []
    for sentence in split_sentences(text):
        low = sentence.lower()
        if any(w in low for w in CONSEQUENCE_WORDS) and \
                any(w in low for w in ("if ", "not ", "fail", "miss", "unpaid",
                                        "do not", "does not", "without")):
            if sentence not in hits:
                hits.append(sentence)
        if len(hits) >= 2:
            break
    if not hits:
        return "The paper does not say what happens if you ignore it."
    return "According to the paper: " + " ".join(hits)


def find_next_action(text):
    """One clear next step, derived only from facts in the paper."""
    doc_type = detect_doc_type(text)
    alerts = find_legal_alerts(text)
    amount = find_amount_to_pay(text)
    info = deadline_info(text)
    checklist = build_checklist(text)
    date_text = ""
    if info["deadline_date"]:
        d = parse_date_value(info["deadline_date"])
        date_text = d.strftime("%d %B %Y") if d else info["deadline_date"]
    if doc_type in ("Rent agreement", "Legal notice") and \
            any(a["severity"] == "high" for a in alerts):
        return ("Read the legal alerts carefully and ask your questions "
                "before you sign anything.")
    if amount and date_text:
        return "Pay " + amount + " before " + date_text + "."
    carry = [c for c in checklist if c.lower().startswith("carry")]
    if carry and date_text:
        docs = ", ".join(c[7:].rstrip(".") for c in carry[:4])
        return "Carry " + docs + " and go on " + date_text + "."
    if amount:
        return "Pay " + amount + " as written in the paper."
    if checklist:
        return checklist[0].rstrip(".") + "."
    if alerts:
        return "Read the legal alerts carefully before you act on this paper."
    return "Read the explanation below and keep this paper safe."

# ---------------------------------------------------------------- fallback explain
def explain_fallback(text, language="English"):
    text = clean_text(text)
    if not text:
        raise ValueError("Please paste the paper text, upload a file, or tap a sample paper first.")

    sentences = split_sentences(text)
    amounts = find_amounts(text)
    dates = find_dates(text)
    phones = find_phones(text)
    deadline = find_deadline(text)

    simple = " ".join(sentences[:3])
    explanation = "In simple words: " + simple
    if language != "English":
        explanation = ("(Translation to " + language + " needs the AI key, so here is the "
                       "simple English version.)\n\n" + explanation)

    key_facts = [
        {"label": "Amount to pay", "value": find_amount_to_pay(text) or "Not mentioned"},
        {"label": "Last date / deadline", "value": deadline if deadline else "Not mentioned"},
        {"label": "Dates mentioned", "value": ", ".join(dates) if dates else "Not mentioned"},
        {"label": "Phone number", "value": phones[0] if phones else "Not mentioned"},
    ]
    total = find_amount_to_pay(text).replace(".", "")
    others = [a for a in amounts if a.replace(".", "") != total]
    if others:
        key_facts.append({"label": "Other amounts", "value": ", ".join(others)})

    info = deadline_info(text)
    return {
        "title": guess_title(text),
        "doc_type": detect_doc_type(text),
        "deadline_date": info["deadline_date"],
        "days_left": info["days_left"],
        "next_action": find_next_action(text),
        "if_ignored": find_if_ignored(text),
        "glossary": find_glossary(text),
        "explanation": explanation,
        "key_facts": key_facts,
        "checklist": build_checklist(text),
        "legal_alerts": find_legal_alerts(text),
        "risky_terms": find_risky_terms(text),
        "safety": SAFETY,
        "engine": "simple backup (no AI key)",
    }


# ---------------------------------------------------------------- fallback chat
def chat_fallback(text, question, language="English"):
    text = clean_text(text)
    if not text:
        raise ValueError("Please add a paper first, then ask your question.")
    if not clean_text(question):
        raise ValueError("Please type a question about this paper.")

    q_words = {w for w in re.findall(r"[a-z0-9]+", question.lower()) if w not in STOPWORDS}
    best, best_score = "", 0
    for sentence in split_sentences(text):
        s_words = set(re.findall(r"[a-z0-9]+", sentence.lower()))
        score = len(q_words & s_words)
        if score > best_score:
            best, best_score = sentence, score

    if not best or best_score == 0:
        return {"answer": "This is not mentioned in the paper.", "quote": "",
                "engine": "simple backup (no AI key)"}
    answer = "From the paper: " + best
    if language != "English":
        answer += "\n(Answer in " + language + " needs the AI key.)"
    return {"answer": answer, "quote": best, "engine": "simple backup (no AI key)"}


# ---------------------------------------------------------------- Groq LLM
def ai_error_text(e):
    """Short, safe reason for an AI failure (never includes the key)."""
    if isinstance(e, urllib.error.HTTPError):
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            detail = ""
        return "HTTP %s %s" % (e.code, detail)
    return "%s: %s" % (type(e).__name__, str(e)[:200])


def groq_chat(messages, json_mode=False, model=None, max_tokens=None):
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY not set")
    payload = {
        "model": model or os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
        "messages": messages,
        "temperature": 0.2,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key,
                 "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) "
                               "AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/126.0 Safari/537.36 "
                               "official-paper-explainer/1.0",
                 "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"]


def parse_json_reply(reply):
    """Parse an AI JSON reply, tolerating common model formatting slips.

    Translated explanations can contain literal line breaks inside strings,
    and models occasionally emit code fences or trailing commas.  Try the
    reply as-is first (with strict=False for control characters), then a
    trailing-comma repair, before giving up so the caller can retry.
    """
    cleaned = str(reply or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("AI reply was not JSON")
    candidate = cleaned[start:end + 1]
    attempts = [candidate]
    repaired = candidate
    while True:
        next_repaired = re.sub(r",\s*([}\]])", r"\1", repaired)
        if next_repaired == repaired:
            break
        repaired = next_repaired
    if repaired != candidate:
        attempts.append(repaired)
    last_error = None
    for attempt in attempts:
        try:
            parsed = json.loads(attempt, strict=False)
        except json.JSONDecodeError as e:
            last_error = e
            continue
        if not isinstance(parsed, dict):
            raise ValueError("AI reply JSON was not an object")
        return parsed
    raise last_error


def explain_with_llm(text, language, compact=False, model=None, json_mode=True):
    max_alerts = 2
    max_glossary = 5 if compact else 10
    explanation_size = "at most 2 short simple paragraphs" if compact else "2-4 short simple paragraphs"
    document_limit = 9000 if compact else 12000
    prompt = (
        "You explain official papers to ordinary people in very simple words.\n"
        "Use ONLY facts from the document below. Never invent a date, amount, "
        "name or rule. If a fact is missing, write \"Not mentioned\".\n"
        "Write EVERY text field in " + language + ": explanation, key fact "
        "labels and values, checklist, risky-term meanings, legal-alert "
        "meanings and actions, next_action, if_ignored and glossary "
        "meanings. Only exact clause quotes and amounts/dates stay as in "
        "the document. Do not leave any field in English. Language: " + language +
        " (keep amounts and dates as they are).\n"
        "Also find legal_alerts: clauses in the document that can legally or "
        "financially affect the person — penalties, eviction/termination, "
        "lock-in, auto-renewal, deposit forfeit, interest/late fees, "
        "liability/indemnity, arbitration/jurisdiction, notice period, "
        "rent/price increase, disconnection, legal action/recovery, waiver "
        "of rights. For each alert, quote the clause EXACTLY as written in "
        "the document, give its plain meaning and one action the person "
        "should take or ask before signing/paying. Never invent a law, act "
        "or section that is not in the document. Severity is \"high\" for "
        "eviction, legal action, disconnection, forfeit, termination and "
        "penalty; \"medium\" for the rest. Maximum " + str(max_alerts) +
        " alerts, high first. Cover EVERY different risk category present "
        "in the document (lock-in, deposit forfeit, penal interest, "
        "eviction, indemnity, arbitration, escalation, waiver) — if the "
        "document has 4 or more risky clauses, return at least 4 alerts, "
        "never just one. "
        "If there are no such clauses, legal_alerts must be an empty list.\n"
        "Keep glossary to at most " + str(max_glossary) + " items.\n"
        "Reply with ONLY one valid JSON object, no other text. "
        "Escape all quotes inside strings; no line breaks inside string values. "
        "Use \\n only where a paragraph break is essential.\n"
        "{\"title\": \"...\", \"doc_type\": \"one of: Electricity bill, "
        "Rent agreement, Government notice, Bank notice, Legal notice, "
        "Other official paper\", "
        "\"next_action\": \"one clear sentence: the single next step "
        "(pay amount before date / carry documents on date / read legal "
        "alerts before signing)\", "
        "\"if_ignored\": \"what the paper itself says happens if ignored, "
        "quoted-grounded; if the paper does not say, write exactly: The "
        "paper does not say what happens if you ignore it.\", "
        "\"glossary\": [{\"word\": \"hard official word in the paper\", "
        "\"meaning\": \"plain meaning\"}], "
        "\"explanation\": \"" + explanation_size + "\", "
        "\"key_facts\": [{\"label\": \"...\", \"value\": \"...\"}], "
        "\"checklist\": [\"step or document to carry\"], "
        "\"legal_alerts\": [{\"severity\": \"high|medium\", "
        "\"clause\": \"exact quote from document\", "
        "\"meaning\": \"plain meaning\", "
        "\"action\": \"what to do or ask\"}], "
        "\"risky_terms\": [{\"term\": \"...\", \"meaning\": \"plain meaning\"}], "
        "\"safety\": \"" + SAFETY + "\"}\n\n"
        "DOCUMENT:\n" + text[:document_limit]
    )
    result = parse_json_reply(groq_chat(
        [{"role": "user", "content": prompt}],
        json_mode=json_mode, model=model, max_tokens=3000))
    # Incomplete AI replies (no explanation / no key facts) count as a
    # failed attempt so the retry sequence tries the next mode/model.
    if not str(result.get("explanation", "")).strip():
        raise ValueError("AI reply missing explanation")
    if not isinstance(result.get("key_facts"), list) or not result["key_facts"]:
        raise ValueError("AI reply missing key_facts")
    if language != "English":
        sample = str(result.get("explanation", "")) + " " + str(result.get("next_action", "")) + " " + " ".join(
            str(f.get("label", "")) for f in result.get("key_facts", [])
            if isinstance(f, dict)) + " " + " ".join(
            str(a.get("meaning", "")) for a in result.get("legal_alerts", [])
            if isinstance(a, dict))
        letters = [c for c in sample if c.isalpha()]
        if letters and sum(1 for c in letters if ord(c) > 127) / len(letters) < 0.3:
            raise ValueError("AI reply fields not in " + language)
    if isinstance(result.get("explanation"), str):
        result["explanation"] = result["explanation"].replace("\\n", "\n")
    result.setdefault("title", guess_title(text))
    if result.get("doc_type") not in DOC_TYPES:
        result["doc_type"] = detect_doc_type(text)
    info = deadline_info(text)
    result["deadline_date"] = info["deadline_date"]
    result["days_left"] = info["days_left"]
    result["key_facts"] = result.get("key_facts", [])[:6] if isinstance(result.get("key_facts"), list) else []
    result.setdefault("checklist", [])
    alerts = result.get("legal_alerts")
    if not isinstance(alerts, list):
        alerts = find_legal_alerts(text)
    clean_alerts = []
    for a in alerts[:max_alerts]:
        if not isinstance(a, dict) or not a.get("clause"):
            continue
        if str(a.get("severity", "")).lower() != "high":
            continue
        clean_alerts.append({
            "severity": "high",
            "clause": str(a["clause"]),
            "meaning": str(a.get("meaning", "")),
            "action": str(a.get("action", "")),
        })
    clean_alerts.sort(key=lambda a: 0 if a["severity"] == "high" else 1)
    result["legal_alerts"] = clean_alerts
    if not str(result.get("next_action", "")).strip():
        result["next_action"] = find_next_action(text)
    if not str(result.get("if_ignored", "")).strip():
        result["if_ignored"] = find_if_ignored(text)
    glossary = result.get("glossary")
    if not isinstance(glossary, list) or not glossary:
        result["glossary"] = find_glossary(text)
    else:
        result["glossary"] = [
            {"word": str(g["word"]), "meaning": str(g["meaning"])}
            for g in glossary[:max_glossary]
            if isinstance(g, dict) and g.get("word") and g.get("meaning")
        ] or find_glossary(text)
    result.setdefault("risky_terms", find_risky_terms(text))
    result["safety"] = SAFETY
    result["engine"] = "AI model (Groq)"
    return result


def chat_with_llm(text, question, language, model=None):
    prompt = (
        "Answer the question using ONLY the document below. Never invent facts. "
        "If the answer is not in the document, reply exactly: "
        "\"This is not mentioned in the paper.\"\n"
        "Otherwise answer in simple " + language + " in 1-3 sentences, then on a "
        "new line write Quote: \"<the exact line from the document you used>\"\n\n"
        "DOCUMENT:\n" + text[:12000] + "\n\nQUESTION: " + question
    )
    reply = groq_chat([{"role": "user", "content": prompt}], model=model).strip()
    quote = ""
    m = re.search(r'Quote:\s*"([^"]+)"', reply)
    if m:
        quote = m.group(1)
    return {"answer": reply, "quote": quote, "engine": "AI model (Groq)"}


def explain_document(text, language="English"):
    text = clean_text(text)
    if not text:
        raise ValueError("Please paste the paper text, upload a file, or tap a sample paper first.")
    if language not in LANGUAGES:
        language = "English"
    if os.environ.get("GROQ_API_KEY", "").strip():
        # Complex translated documents can produce malformed JSON.  Retry
        # with a shorter prompt, then a smaller model, before falling back
        # to English-only backup output.
        attempts = [
            {"compact": False, "model": None, "json_mode": True},
            {"compact": True, "model": None, "json_mode": False},
            {"compact": True, "model": "openai/gpt-oss-20b", "json_mode": False},
            {"compact": True, "model": "openai/gpt-oss-20b", "json_mode": True},
        ]
        last_error = None
        for attempt in attempts:
            try:
                return explain_with_llm(text, language, **attempt)
            except Exception as e:
                last_error = e
        result = explain_fallback(text, language)
        result["ai_error"] = ai_error_text(last_error)
        result["engine"] = "simple backup (AI call failed)"
        return result
    return explain_fallback(text, language)


def chat_document(text, question, language="English"):
    text = clean_text(text)
    if not text:
        raise ValueError("Please add a paper first, then ask your question.")
    if not clean_text(question):
        raise ValueError("Please type a question about this paper.")
    if language not in LANGUAGES:
        language = "English"
    if os.environ.get("GROQ_API_KEY", "").strip():
        for model in (None, "openai/gpt-oss-20b", None):
            try:
                out = chat_with_llm(text, question, language, model=model)
                if language != "English" and "not mentioned" not in out["answer"].lower():
                    body = out["answer"].split("Quote:")[0]
                    letters = [c for c in body if c.isalpha()]
                    if letters and sum(1 for c in letters if ord(c) > 127) / len(letters) < 0.3:
                        continue
                return out
            except Exception:
                continue
    return chat_fallback(text, question, language)


# ---------------------------------------------------------------- file extraction
def extract_text(filename, raw):
    name = (filename or "").lower()
    if name.endswith(".txt"):
        return raw.decode("utf-8", "ignore")
    if name.endswith(".docx"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", " ", xml)
    if name.endswith(".pdf"):
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ValueError("PDF reading is not installed on this server. Please paste the text instead.")
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    raise ValueError("Only PDF, DOCX or TXT files work here. Photos are read in the browser.")


# ---------------------------------------------------------------- HTTP server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page)
        elif self.path == "/manifest.json":
            body = (ROOT / "manifest.json").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/manifest+json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/icon.svg":
            body = (ROOT / "icon.svg").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            self.send_json({"status": "ok", "ai_key": bool(os.environ.get("GROQ_API_KEY", "").strip()),
                            "languages": LANGUAGES})
        else:
            self.send_json({"error": "Not found"}, 404)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            return self.send_json({"error": "Bad request"}, 400)
        try:
            if self.path == "/api/explain":
                return self.send_json(explain_document(data.get("text", ""),
                                                       data.get("language", "English")))
            if self.path == "/api/chat":
                return self.send_json(chat_document(data.get("text", ""),
                                                    data.get("question", ""),
                                                    data.get("language", "English")))
            if self.path == "/api/speak":
                audio = speak_text(data.get("text", ""), data.get("language", "English"))
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(audio)))
                self.end_headers()
                self.wfile.write(audio)
                return
            if self.path == "/api/extract":
                raw = base64.b64decode(data.get("data", ""))
                text = extract_text(data.get("filename", ""), raw)
                if len(text.strip()) < 20:
                    raise ValueError("Could not read text from that file. Please paste the text instead.")
                return self.send_json({"text": text.strip()})
            return self.send_json({"error": "Not found"}, 404)
        except ValueError as e:
            return self.send_json({"error": str(e)}, 400)
        except Exception:
            return self.send_json({"error": "Something went wrong. Please try again."}, 500)


TTS_VOICES = {
    "English": "en-IN-NeerjaNeural",
    "Hindi": "hi-IN-SwaraNeural",
    "Telugu": "te-IN-ShrutiNeural",
    "Tamil": "ta-IN-PallaviNeural",
    "Bengali": "bn-IN-TanishaaNeural",
}


def speak_text(text, language="English"):
    """Server-side read-aloud in the chosen language (Edge TTS voices),
    so audio language never depends on voices installed on the device."""
    import asyncio
    text = clean_text(text)[:1500]
    if not text:
        raise ValueError("Nothing to read aloud yet.")
    voice = TTS_VOICES.get(language, TTS_VOICES["English"])
    import edge_tts

    async def collect():
        chunks = []
        async for chunk in edge_tts.Communicate(text, voice).stream():
            if chunk["type"] == "audio":
                chunks.append(chunk["data"])
        return b"".join(chunks)

    audio = asyncio.run(collect())
    if not audio:
        raise ValueError("Read-aloud failed. Please try again.")
    return audio


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print("Official Paper Explainer running on port", port)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()

# 📄 Official Paper Explainer

### 👉 [Try the live app — official-paper-explainer.onrender.com](https://official-paper-explainer.onrender.com)

[![Live Demo](https://img.shields.io/badge/▶_Live_Demo-official--paper--explainer.onrender.com-FFD21F?style=for-the-badge&labelColor=111111)](https://official-paper-explainer.onrender.com)
[![Python](https://img.shields.io/badge/Python-3-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Tests-38_passing-2EA44F?style=for-the-badge)](#tests)
[![Languages](https://img.shields.io/badge/Languages-English_·_हिन्दी_·_తెలుగు_·_தமிழ்_·_বাংলা-FF9933?style=for-the-badge)](#features)

> **Any official paper. Explained in your language.**
>
> Electricity bill, rent agreement, government notice — drop the paper, get a simple explanation, the one next action, and the two most dangerous clauses, in English, Hindi, Telugu, Tamil or Bengali.

![Official Paper Explainer — desktop](docs/desktop.png)

---

## The problem

Official papers are written for offices, not for people.

A rent agreement hides a deposit-forfeiture clause in paragraph nine. An electricity bill buries the disconnection warning in small print. A government notice lists documents in language many families cannot read. People sign, pay late, or miss deadlines — not because they are careless, but because the paper was never written for them.

**Official Paper Explainer turns any such paper into plain words, in the language the person actually speaks at home.**

## Who it's for

- 🏠 Tenants about to sign a rent agreement
- 💡 Families reading an electricity or utility bill
- 🪪 Anyone holding a government, bank or legal notice they half-understand
- 👵 Elders and first-time readers who need it read aloud in their own language

---

## Features

### 🌐 Five languages, fully
English · हिन्दी (Hindi) · తెలుగు (Telugu) · தமிழ் (Tamil) · বাংলা (Bengali)

Not just the summary — the next action, key facts, legal alerts, checklist, chat answers and the read-aloud voice all switch to the chosen language. If an AI reply comes back in the wrong language, the app detects it and retries automatically instead of showing English.

### 📥 Drop anything
- **PDF / DOCX / TXT** upload (the chosen file name is shown on the box)
- **Photo** of a paper — read in the browser with OCR, the photo never leaves the device
- **Paste text** directly
- Or tap a built-in sample: Electricity Bill · Rent Agreement · Government Notice

### 🎯 One clear next action
Every result starts with the single most important step — *"Pay Rs. 1,764 before 20 December 2026"* — with a deadline countdown badge when the paper has a last date.

### 🔑 Key facts, short
Maximum **6 rows** — amount, last date, name, place. No 27-row tables, no noise.

### 🚨 Legal alerts — only what can hurt you
Maximum **2 HIGH RISK boxes**. No medium warnings, no clutter. Each alert shows:

- the **exact clause quoted** from your paper (never invented),
- what it means in plain words,
- what to do or ask before signing/paying.

It catches things like deposit forfeiture, eviction, lock-in traps, penal interest, disconnection and legal action. If there is no high-risk clause, it shows none — it never manufactures fear.

### ✅ Checklist
Documents to carry and steps to do, with tick boxes.

### 💬 Ask this paper
Chat with the document. Answers come **only from the paper**, with the exact quoted line shown. If the answer isn't in the paper, it honestly says *"This is not mentioned in the paper"* — it never makes things up.

### 🔊 Listen in your language
Server-generated voices for all five languages, so read-aloud works on any phone or computer — no voice pack installation needed.

### 📤 Share & print
WhatsApp share, copy summary, and clean print / save-as-PDF.

![Explained result — next action, key facts, legal alerts, checklist](docs/result.png)

<p align="center">
  <img src="docs/mobile.png" alt="Official Paper Explainer on mobile" width="320">
</p>

---

## How it works

```
You drop a paper (PDF / photo / text)
        │
        ▼
Text is extracted  ── PDF/DOCX/TXT on the server · photo OCR in your browser
        │
        ▼
AI explains it in your language  ── document-only rule: no invented facts,
        │                            missing facts say "Not mentioned"
        ▼
Quality checks  ── complete reply? right language? alerts quoted exactly?
        │           If not, automatic retry (different mode / smaller model)
        ▼
Clean result  ── next action · 6 key facts · max 2 HIGH alerts · checklist
        │
        ▼
Ask questions · Listen · Share on WhatsApp · Print
```

**Safety nets built in:**

- **Retry ladder** — complex translated documents can break strict JSON replies, so the app retries across JSON modes and models before ever giving up.
- **Language validation** — explanation, next action, key-fact labels and alert meanings are checked to actually be in the chosen language.
- **Completeness check** — partial AI replies are rejected and retried, never shown half-empty.
- **Backup engine** — if the AI is unavailable, a rule-based engine still extracts dates, amounts, deadlines, checklists and high-risk clauses in plain English, and honestly says translation needs the AI key.

## Tech stack

| Layer | Choice |
|---|---|
| Server | Python standard library HTTP server (no framework) |
| AI | Groq API — `openai/gpt-oss-120b`, with `openai/gpt-oss-20b` as retry fallback |
| PDF reading | `pypdf` · DOCX via `zipfile` |
| Photo OCR | Tesseract.js in the browser (`eng+hin+tel+tam+ben`) |
| Read-aloud | Edge TTS neural voices (en-IN, hi-IN, te-IN, ta-IN, bn-IN) |
| Frontend | Single HTML page, no build step, mobile-first |
| Hosting | Render (free tier) |

## Honest limits

- ⚖️ **This is an explanation, not legal advice.** For important decisions, check with the office that gave you the paper.
- 📷 Photo OCR is best-effort — a clear, straight, well-lit photo works far better than a blurry one.
- 🌐 Translation quality depends on the AI model; without an AI key, the backup engine explains in English and says so.
- 📜 Legal alerts quote and explain clauses **from your document only** — the app does not check outside laws or sections.

---

## Run locally

```bash
git clone https://github.com/alfrid420/official-paper-explainer.git
cd official-paper-explainer
pip install -r requirements.txt

# Optional but recommended — enables AI explanations in all 5 languages
export GROQ_API_KEY="your-groq-api-key"

python3 app.py
# Open http://localhost:8000
```

Without `GROQ_API_KEY` the app still runs with the built-in backup engine (English).

## Deploy on Render

1. Create a **Web Service** from this repo.
2. Build command: `pip install -r requirements.txt`
3. Start command: `python3 app.py`
4. Add environment variable `GROQ_API_KEY` in the Render dashboard (never commit keys to Git).
5. Deploy — `render.yaml` in this repo already describes the service.

> Note: Render's free tier sleeps when idle, so the first open after a break can take about a minute to wake.

## Tests

```bash
python3 -m unittest -v
```

**38 tests passing** — covering extraction, fallback explanations, legal-alert detection (max 2, HIGH only), deadline logic, chat honesty, malformed-JSON recovery, retry behaviour and language validation.

---

## Demo script (under 3 minutes)

1. **Problem (20s)** — "Official papers are written for offices, not people. My app explains them in your language."
2. **Sample (40s)** — Tap *Electricity Bill*, switch to **Telugu**, show the next action, 6 key facts and the HIGH RISK disconnection alert.
3. **Real document (50s)** — Upload a complex agreement PDF; show the file name on the box, the two HIGH RISK clauses quoted exactly, and the checklist.
4. **Chat (30s)** — Ask *"What happens if I leave in 1 year?"* — answer with the quoted line. Ask something not in the paper — honest "not mentioned".
5. **Listen + share (20s)** — Tap Listen (Telugu voice), show WhatsApp share.
6. **Close (20s)** — "Five languages, honest answers, no invented facts. Explanation, not legal advice."

## Hackathon context

Built for the **Edvinci AI Hackathon 2026 — PS-03: AI for Local Communities** (explain official documents in plain language and two languages, with key dates/amounts, a checklist, document-grounded chat and risky-terms warnings).

This version goes further: **five languages**, photo OCR, read-aloud voices, deadline countdown, and legal alerts limited to the two clauses that can actually hurt you.

---

<p align="center">
  <b><a href="https://official-paper-explainer.onrender.com">▶ Try the live app</a></b>
  ·
  <a href="https://github.com/alfrid420/official-paper-explainer">GitHub repo</a>
</p>

<p align="center"><i>Any official paper. Explained in your language.</i></p>

# 📄 Official Paper Explainer

**Edvinci AI Hackathon 2026 — PS-03: AI for Local Communities (Beginner)**

## The problem

Ordinary families regularly receive official papers they cannot fully read:
electricity bills, rent agreements, government notices. The important parts —
the last date, the amount, the documents to carry, the warning hidden in
hard English words like "arrears" or "eviction" — get missed, and families
pay penalties or lose benefits.

## What this app does

Upload or paste an official paper. The app explains it in **simple words**
in your language — **English, Hindi, Telugu, Tamil or Bengali** — and shows:

1. **Simple explanation** — short, plain paragraphs
2. **Important facts card** — amount, last date, dates, phone number.
   If a fact is not in the paper, it says **"Not mentioned"** — never invented
3. **🚨 Legal alerts** — clauses that can legally or financially affect
   you (eviction, penalty, disconnection, deposit forfeit, lock-in,
   auto-renewal, notice period, liability, arbitration, price increase…),
   each quoted exactly from the paper, with its plain meaning, a
   high/medium risk label, and what to do or ask before signing/paying
4. **Checklist** — what to do and which documents to carry, with tick boxes
5. **Careful words** — risky terms (penalty, disconnection, eviction,
   legal action, notice period, forfeit, liable, arrears, surcharge)
   explained in plain words
6. **Ask this paper** — chat that answers **only from the document** and
   quotes the exact line it used. If the answer is not in the paper, it
   honestly says: *"This is not mentioned in the paper."*
7. **📷 Photo upload (OCR)** — take/upload a photo of the paper; text is
   read in the browser with Tesseract.js (English + Hindi + Telugu +
   Tamil + Bengali) with a progress status, then you can check/fix the
   text before explaining
8. **Document-type badge** — Electricity bill / Rent agreement /
   Government notice / Bank notice / Legal notice / Other official paper
9. **⏰ Deadline countdown** — "X days left" badge (red if 3 days or
   less, amber if 7 or less) when a last date is found in the paper
10. **🔊 Read aloud** — speaks the explanation and key facts in the
    chosen language (en-IN / hi-IN / te-IN / ta-IN / bn-IN), with Stop
11. **Share** — **Copy summary** and **Share on WhatsApp** buttons send a
    plain-text summary (title, next action, key facts, legal alerts,
    checklist), plus **Print / Save PDF** with a clean print layout
12. **👉 Your next action** — one clear hero sentence at the top of the
    result (pay ₹X before the date / carry these documents on this date /
    read the legal alerts before signing)
13. **🙈 What happens if you ignore this?** — the consequence exactly as
    the paper states it (disconnection, penalty, eviction…), or an honest
    *"The paper does not say what happens if you ignore it."*
14. **📖 Hard-words glossary** — official terms found in the paper
    (arrears, surcharge, indemnify, jurisdiction, arbitration, liable,
    forfeit, notice period, verification, beneficiary, acknowledgement…)
    with plain meanings
15. **Accessibility + PWA basics** — A−/A+ font-size toggle (remembered),
    strong keyboard focus outlines, suggested chat questions that change
    per document type, and a web-app manifest + theme colour so the page
    can be added to a phone home screen

Three sample papers are built in (electricity bill, rent agreement,
ration-card notice) so anyone can test it in one tap. You can also paste
text, upload a **PDF / DOCX / TXT** file, or upload a **photo** of the
paper for OCR.

> ⚠️ This is an explanation, not legal advice.

## How it works (simple words)

- One Python file (`app.py`, standard library only) serves the page and
  three small APIs: `/api/explain`, `/api/chat`, `/api/extract`.
- If a **Groq API key** is set, the AI model `openai/gpt-oss-120b`
  reads the paper and returns the explanation, facts, legal alerts,
  checklist and risky words in the chosen language, under a strict rule:
  *only facts from the document, "Not mentioned" for anything missing,
  legal clauses quoted exactly, never an invented law or section*.
- If there is no key (or the AI call fails), a **rule-based backup** still
  pulls out dates, amounts (₹/Rs), phone numbers, deadlines, documents to
  carry, risky words and legal-alert clauses (sentence scan for penalty /
  eviction / disconnection / notice-period / deposit type clauses) — so
  the page never goes blank.
- Chat without the AI key finds the paper sentence that best matches your
  question and quotes it; with no match, it refuses honestly.
- PDF text is extracted with `pypdf`; DOCX is read as a zip of XML.
- Photo OCR runs fully in the browser (Tesseract.js from CDN,
  eng+hin+tel+tam+ben) and drops the recognised text into the paste box
  so the user can correct mistakes before explaining — the photo itself
  is never uploaded to the server.
- Document type is guessed by keywords in the backup engine (or returned
  by the AI model); the deadline countdown parses common Indian date
  formats (20 December 2026, 20/12/2026, 2026-12-20).

## Run locally

```bash
cd edvinci-paper-explainer
pip install -r requirements.txt        # only needed for PDF upload
GROQ_API_KEY=your_key_here python3 app.py
# open http://localhost:8000
```

Without `GROQ_API_KEY` it still runs in simple-backup mode (English).

Run the tests:

```bash
python3 -m unittest -v
```

## Deploy on Render

1. Push this folder to a public GitHub repo.
2. Render → New Web Service → connect the repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `python3 app.py`
5. Environment variable: `GROQ_API_KEY` = your free Groq key
   (from console.groq.com). Never commit the key to GitHub.

`render.yaml` in this folder already contains these settings.

## Demo script (under 3 minutes)

1. **(0:00)** "My parents get bills and notices in hard English. This app
   explains any official paper in simple words, in 5 Indian languages."
2. **(0:20)** Tap **Electricity Bill** → green **Your next action** card
   ("Pay Rs. 1,764 before 20 December 2026"), explanation, amount, due
   date, **What happens if you ignore this?** card, and the red **Legal
   alert** quoting the disconnection clause. Then tap **Rent Agreement**
   → "read the legal alerts before you sign", notice-period and deposit
   alerts, and the hard-words glossary.
3. **(0:55)** Switch language to **Telugu** (or Hindi), explain again —
   same facts, your language.
4. **(1:25)** Ask the paper: *"What happens if I miss the date?"* —
   answer with the quoted line from the bill.
5. **(1:55)** Ask something not in the paper: *"What is the school fee?"*
   → *"This is not mentioned in the paper."* It never invents.
6. **(2:20)** Tap **Ration Card notice** → document-type badge, deadline
   countdown, checklist of documents to carry. Tap **🔊 Listen** for
   read-aloud, then **Share on WhatsApp** to send the summary to family.
7. **(2:45)** Close: "Explanation, not legal advice. Built for families
   like mine."

## Honest limits

- **Photo OCR is best-effort** — photo quality matters a lot. A clear,
  straight, well-lit photo works; blurry, tilted or shadowed photos can
  misread amounts and dates, so always check the recognised text (the
  app shows it for correction) before trusting the explanation. First
  OCR use also downloads language data, so it needs internet and can
  take a little time on slow connections.
- **Explanation, not legal advice** — legal alerts only highlight clauses
  written in the paper itself; the app does not check outside law, acts
  or sections, and cannot say whether a clause is legally valid. For big
  decisions, check with the office that issued the paper or a lawyer.
- **Translation quality is best with the AI key.** Without it, the backup
  shows simple English and says clearly that translation needs the key.
- Scanned/image-only PDFs have no text to extract; upload a photo of
  the page for OCR, or paste the text instead.
- Read-aloud depends on the voices installed in the user's browser; some
  phones may not have a Telugu/Tamil/Bengali voice and will fall back to
  a default voice.

## UI design

Calm, professional, mobile-first interface: deep ink + warm paper background
with a single teal accent. A clear 1-2-3 step flow (language → add paper →
explain), paste/upload tabs, and progressive disclosure in results — next
action, explanation, key facts and legal alerts first; checklist, ignore
consequences, glossary and careful words in collapsible sections. Large tap
targets, font-size toggle, reduced-motion support, and print-friendly output.

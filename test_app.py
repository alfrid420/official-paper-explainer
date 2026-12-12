"""Tests for the Official Paper Explainer fallback (no AI key needed)."""
import os
import unittest

os.environ.pop("GROQ_API_KEY", None)  # tests must use the simple backup

from app import chat_document, explain_document, find_risky_terms

ELECTRICITY_BILL = (
    "Electricity Bill for November 2026. Consumer Name: Ramesh Kumar. "
    "Total amount to pay: Rs. 1,764. Due date: 20 December 2026. "
    "Please pay before the due date to avoid a penalty. "
    "If payment is not received, your electricity supply will be disconnected. "
    "Arrears from previous month: Rs. 340. For complaints call 1912."
)

RATION_NOTICE = (
    "Ration Card Verification Camp on 28 December 2026 at Mandal Office. "
    "Documents required: ration card, Aadhaar card, bank passbook. "
    "For help call 18004250036."
)


class TestFallbackExplain(unittest.TestCase):
    def test_facts_extracted_from_bill(self):
        out = explain_document(ELECTRICITY_BILL, "English")
        facts = {f["label"]: f["value"] for f in out["key_facts"]}
        self.assertIn("1,764", facts["Amount to pay"])
        self.assertIn("20 December 2026", facts["Last date / deadline"])
        self.assertIn("20 December 2026", facts["Dates mentioned"])
        self.assertTrue(out["explanation"])
        self.assertIn("not legal advice", out["safety"])

    def test_checklist_from_documents_list(self):
        out = explain_document(RATION_NOTICE, "English")
        joined = " | ".join(out["checklist"]).lower()
        self.assertIn("ration card", joined)
        self.assertIn("aadhaar", joined)
        self.assertIn("bank passbook", joined)

    def test_missing_facts_say_not_mentioned(self):
        out = explain_document("This is a short official note about a meeting.", "English")
        facts = {f["label"]: f["value"] for f in out["key_facts"]}
        self.assertEqual(facts["Amount to pay"], "Not mentioned")

    def test_non_english_fallback_is_honest(self):
        out = explain_document(ELECTRICITY_BILL, "Telugu")
        self.assertIn("needs the AI key", out["explanation"])

    def test_empty_text_is_an_error(self):
        with self.assertRaises(ValueError):
            explain_document("   ", "English")
        with self.assertRaises(ValueError):
            chat_document("", "What is the date?", "English")


class TestRiskyTerms(unittest.TestCase):
    def test_risky_terms_found_with_meanings(self):
        terms = {r["term"] for r in find_risky_terms(ELECTRICITY_BILL)}
        self.assertIn("penalty", terms)
        self.assertIn("arrears", terms)
        self.assertTrue(any("disconnect" in t for t in terms))
        for r in find_risky_terms(ELECTRICITY_BILL):
            self.assertTrue(r["meaning"])

    def test_no_risky_terms_in_clean_text(self):
        self.assertEqual(find_risky_terms("Please come to the office tomorrow."), [])


class TestFallbackChat(unittest.TestCase):
    def test_chat_quotes_the_paper(self):
        out = chat_document(ELECTRICITY_BILL, "What is the due date?", "English")
        self.assertIn("20 December 2026", out["answer"])
        self.assertIn("20 December 2026", out["quote"])

    def test_chat_refuses_what_is_not_in_paper(self):
        out = chat_document(ELECTRICITY_BILL,
                            "What is the school admission fee for my daughter?",
                            "English")
        self.assertEqual(out["answer"], "This is not mentioned in the paper.")
        self.assertEqual(out["quote"], "")




RENT_AGREEMENT = (
    "RENTAL AGREEMENT. Monthly rent is Rs. 12,000, to be paid on or before "
    "the 5th of every month. The tenant has paid a security deposit of "
    "Rs. 24,000. The deposit will be returned when the tenant vacates, after "
    "deducting any damage charges. Either side must give a notice period of "
    "30 days before ending this agreement. If rent is unpaid for two months, "
    "the owner may start eviction and legal action, and the tenant will be "
    "liable for all arrears."
)

PLAIN_NOTICE = (
    "NOTICE: The village library will remain open on Sunday from 10 AM to "
    "4 PM. All students are welcome to read books and use the study hall. "
    "Please keep the hall clean and return books to the front desk."
)


class TestLegalAlerts(unittest.TestCase):
    def test_rent_agreement_alerts_notice_and_deposit(self):
        out = explain_document(RENT_AGREEMENT, "English")
        alerts = out["legal_alerts"]
        self.assertTrue(alerts)
        clauses = " | ".join(a["clause"].lower() for a in alerts)
        self.assertIn("notice period", clauses)
        self.assertIn("deposit", clauses)
        self.assertTrue(any(a["severity"] == "high" for a in alerts))
        for a in alerts:
            self.assertIn(a["severity"], ("high", "medium"))
            self.assertTrue(a["meaning"])
            self.assertTrue(a["action"])
            # clause must be quoted from the document, not invented
            self.assertIn(a["clause"].split(".")[0][:40].lower(),
                          RENT_AGREEMENT.lower())

    def test_electricity_bill_disconnection_alert(self):
        out = explain_document(ELECTRICITY_BILL, "English")
        alerts = out["legal_alerts"]
        clauses = " | ".join(a["clause"].lower() for a in alerts)
        self.assertIn("disconnect", clauses)
        self.assertTrue(any(a["severity"] == "high" and
                            "disconnect" in a["clause"].lower()
                            for a in alerts))

    def test_plain_notice_has_no_legal_alerts(self):
        out = explain_document(PLAIN_NOTICE, "English")
        self.assertEqual(out["legal_alerts"], [])


if __name__ == "__main__":
    unittest.main()


from datetime import date as _date
from app import deadline_info, detect_doc_type, parse_date_value


class TestDocType(unittest.TestCase):
    def test_electricity_bill(self):
        self.assertEqual(detect_doc_type(ELECTRICITY_BILL), "Electricity bill")
        self.assertEqual(explain_document(ELECTRICITY_BILL)["doc_type"],
                         "Electricity bill")

    def test_rent_agreement(self):
        self.assertEqual(detect_doc_type(RENT_AGREEMENT), "Rent agreement")

    def test_government_notice(self):
        self.assertEqual(detect_doc_type(RATION_NOTICE), "Government notice")

    def test_bank_notice(self):
        text = ("Dear customer, your loan account EMI of Rs. 8,500 is due. "
                "Please maintain balance in your savings account.")
        self.assertEqual(detect_doc_type(text), "Bank notice")

    def test_legal_notice(self):
        text = ("LEGAL NOTICE: Under instructions from and on behalf of my "
                "client, I, the undersigned advocate, call upon you to pay.")
        self.assertEqual(detect_doc_type(text), "Legal notice")

    def test_other_paper(self):
        self.assertEqual(detect_doc_type(PLAIN_NOTICE), "Government notice")
        self.assertEqual(
            detect_doc_type("Dear parent, school annual day is on Sunday."),
            "Other official paper")


class TestDeadlineParsing(unittest.TestCase):
    def test_long_date(self):
        self.assertEqual(parse_date_value("20 December 2026"),
                         _date(2026, 12, 20))
        self.assertEqual(parse_date_value("Due date: 20 December 2026 — pay"),
                         _date(2026, 12, 20))

    def test_month_first_date(self):
        self.assertEqual(parse_date_value("December 20, 2026"),
                         _date(2026, 12, 20))

    def test_numeric_day_first(self):
        self.assertEqual(parse_date_value("20/12/2026"), _date(2026, 12, 20))
        self.assertEqual(parse_date_value("05-01-2027"), _date(2027, 1, 5))

    def test_iso_date(self):
        self.assertEqual(parse_date_value("2026-12-20"), _date(2026, 12, 20))

    def test_no_date(self):
        self.assertIsNone(parse_date_value("No date written here"))
        self.assertIsNone(parse_date_value(""))
        self.assertIsNone(parse_date_value(None))

    def test_days_left_countdown(self):
        info = deadline_info(ELECTRICITY_BILL, today=_date(2026, 12, 12))
        self.assertEqual(info["deadline_date"], "2026-12-20")
        self.assertEqual(info["days_left"], 8)
        out = explain_document(ELECTRICITY_BILL)
        self.assertEqual(out["deadline_date"], "2026-12-20")
        self.assertIsInstance(out["days_left"], int)


class TestFinalPolish(unittest.TestCase):
    def test_if_ignored_electricity_disconnection(self):
        out = explain_document(ELECTRICITY_BILL, "English")
        self.assertIn("disconnect", out["if_ignored"].lower())
        self.assertTrue(out["if_ignored"].startswith("According to the paper:"))

    def test_if_ignored_rent_eviction(self):
        out = explain_document(RENT_AGREEMENT, "English")
        self.assertIn("eviction", out["if_ignored"].lower())

    def test_if_ignored_plain_notice_honest(self):
        out = explain_document(PLAIN_NOTICE, "English")
        self.assertEqual(
            out["if_ignored"],
            "The paper does not say what happens if you ignore it.")

    def test_next_action_pay_bill(self):
        out = explain_document(ELECTRICITY_BILL, "English")
        self.assertIn("Pay", out["next_action"])
        self.assertIn("1,764", out["next_action"])
        self.assertIn("20 December 2026", out["next_action"])

    def test_next_action_rent_read_alerts_before_signing(self):
        out = explain_document(RENT_AGREEMENT, "English")
        self.assertIn("before you sign", out["next_action"].lower())

    def test_next_action_govt_carry_documents(self):
        out = explain_document(RATION_NOTICE, "English")
        self.assertIn("Carry", out["next_action"])
        self.assertIn("28 December 2026", out["next_action"])

    def test_glossary_finds_hard_words(self):
        out = explain_document(ELECTRICITY_BILL, "English")
        words = {g["word"] for g in out["glossary"]}
        self.assertIn("arrears", words)
        self.assertIn("penalty", words)
        for g in out["glossary"]:
            self.assertTrue(g["meaning"])

    def test_glossary_rent_terms(self):
        out = explain_document(RENT_AGREEMENT, "English")
        words = {g["word"] for g in out["glossary"]}
        self.assertIn("notice period", words)
        self.assertIn("security deposit", words)


class TestRobustAiJson(unittest.TestCase):
    def test_parse_trailing_commas(self):
        import app
        parsed = app.parse_json_reply(
            '{"title": "Agreement", "key_facts": [{"label": "Rent", "value": "Rs. 65,000",},],}'
        )
        self.assertEqual(parsed["title"], "Agreement")
        self.assertEqual(parsed["key_facts"][0]["value"], "Rs. 65,000")

    def test_parse_code_fences(self):
        import app
        parsed = app.parse_json_reply('```json\n{"title": "Notice"}\n```')
        self.assertEqual(parsed, {"title": "Notice"})

    def test_parse_embedded_newline_strict_false(self):
        import app
        parsed = app.parse_json_reply(
            '{"explanation": "First line\nsecond line", "title": "Agreement"}'
        )
        self.assertIn("second line", parsed["explanation"])

    def test_groq_explain_request_uses_json_mode_and_token_cap(self):
        import io
        import json
        from unittest.mock import patch
        import app

        captured = {}

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        def fake_urlopen(req, timeout=0):
            captured["payload"] = json.loads(req.data.decode())
            body = json.dumps({
                "choices": [{"message": {"content": '{"title": "Agreement"}'}}]
            }).encode()
            return FakeResponse(body)

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), \
                patch.object(app.urllib.request, "urlopen", fake_urlopen):
            reply = app.groq_chat(
                [{"role": "user", "content": "Explain"}],
                json_mode=True, max_tokens=3000)
        self.assertEqual(reply, '{"title": "Agreement"}')
        self.assertEqual(captured["payload"]["response_format"],
                         {"type": "json_object"})
        self.assertEqual(captured["payload"]["max_tokens"], 3000)

    def test_explain_retries_compact_after_bad_json(self):
        import json
        from unittest.mock import patch
        import app

        valid = json.dumps({
            "title": "Agreement",
            "doc_type": "Rent agreement",
            "next_action": "సంతకం చేసే ముందు హెచ్చరికలు చదవండి.",
            "if_ignored": "The paper does not say what happens if you ignore it.",
            "glossary": [],
            "explanation": "Simple explanation.",
            "key_facts": [{"label": "Rent", "value": "Rs. 65,000"}],
            "checklist": [],
            "legal_alerts": [],
            "risky_terms": [],
            "safety": app.SAFETY,
        })
        calls = []

        def fake_groq(messages, **kwargs):
            calls.append((messages[0]["content"], kwargs))
            if len(calls) == 1:
                return '{"explanation": "broken "quote" here"}'
            return valid

        long_text = ("Rent agreement. Monthly rent is Rs. 65,000. " * 400)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), \
                patch.object(app, "groq_chat", fake_groq):
            out = app.explain_document(long_text, "Telugu")

        self.assertEqual(out["engine"], "AI model (Groq)")
        self.assertEqual(len(calls), 2)
        self.assertEqual([call[1]["json_mode"] for call in calls], [True, False])
        self.assertTrue(all(call[1]["max_tokens"] == 3000 for call in calls))
        self.assertIn("Maximum 4 alerts", calls[1][0])
        self.assertIn("at most 5 items", calls[1][0])
        self.assertIn("at most 2 short simple paragraphs", calls[1][0])
        self.assertIn("Escape all quotes inside strings", calls[1][0])
        # Compact retry truncates the document portion to 9000 characters.
        self.assertLess(len(calls[1][0]), len(calls[0][0]))

    def test_explain_falls_back_only_after_four_attempts(self):
        from unittest.mock import patch
        import app

        calls = []

        def always_bad(messages, **kwargs):
            calls.append(kwargs)
            return "not json"

        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), \
                patch.object(app, "groq_chat", always_bad):
            out = app.explain_document(ELECTRICITY_BILL, "Telugu")

        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2]["model"], "openai/gpt-oss-20b")
        self.assertEqual(out["engine"], "simple backup (AI call failed)")
        self.assertIn("ai_error", out)

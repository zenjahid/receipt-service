# YASONTEC Technical Assessment (Set B)
## Python Backend & AI Document Automation Developer

**Time allowed: 3 hours.** Submit before your slot ends.

The assessment is self-paced. You may use documentation, Google and AI tools. However, you will be asked to **explain and modify your own code live** in the interview, so make sure you understand every change you submit.

There is more work here than most people can finish in 3 hours. **Prioritising well is part of the test.** A smaller amount of correct, well-explained work scores higher than a lot of half-working code.

---

## The situation

You have just joined the team that maintains the **Donation Receipt Service**. Donors give money for different purposes; the service receives the donation as JSON, fills a Word receipt (`templates/receipt_template.docx`) with `docxtpl`, gives it a receipt number and stores a record in SQLite. The developer who wrote it has left.

The service is used in production and has a real database (a copy is in `sample_data/legacy_receipts.db`). Donors and the finance team are unhappy: it crashes, it prints wrong amounts, and some receipts show the wrong information. **Receipts are financial documents, so mistakes here are serious.**

Your job: **understand someone else's code, find and fix the problems, and extend it safely without losing existing data or breaking existing clients.**

### Project layout

```
app/
  main.py       FastAPI app and endpoints
  models.py     Request models (Pydantic)
  services.py   Builds the receipt context and renders the Word file
  utils.py      Money, date and amount-in-words helpers
  db.py         SQLite storage and receipt numbering
templates/
  receipt_template.docx       The Word template (docxtpl tags)
sample_data/
  *.json                      Example requests
  legacy_receipts.db          Copy of the production database (old schema)
tests/                        Automated tests (several currently fail)
```

### Getting started

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload       # then open http://127.0.0.1:8000/docs
pytest
```

---

## Part 1: Understand the code (about 15 minutes)

Create `NOTES.md` and explain in 5 to 10 lines how a `POST /receipts` request travels through the code until the Word file and the database record exist. Point out anything in the design that looks risky to you.

## Part 2: Find and fix the bugs (about 70 minutes)

Problems reported so far:

1. The server does not start.
2. A donor gave 2 x 1,500 for sponsorship but the receipt says 1,500.
3. A 10% discount makes the receipt show only 10% of the amount.
4. Some receipts crash because of the date, and others show the wrong date.
5. Some amounts crash the "amount in words" line (for example 1,015 or 12).
6. A receipt without notes crashes the server, although notes are optional.
7. After receipt **YASS-R-999**, every new receipt gets the **same** number.
8. In the Word file, the **Line Total** column is empty.

**The users have not found every problem.** The code contains **more bugs that nobody has reported yet**, and at least one of them is a **security** problem. The tests and sample data may help you, but not every bug has a test. Read the code carefully.

Rules:
- Fix each bug in a **separate Git commit** with a clear message.
- All tests in `tests/` must pass. **Do not change existing tests** (not even names or values). Fix the code. You may add new tests, and you should add tests for any bug that had none.
- In `CHANGES.md`, write for every bug: **where** it was (file and function), **why** it happened (root cause, not just the symptom), and **how** you fixed it.

## Part 3: Extend the service (about 80 minutes)

Do these in any order. Partial solutions receive partial marks; explain in `CHANGES.md` what you finished and what you did not.

1. **Tax exemption line (optional field).** Add an optional `tax_certificate_no`. If provided, the receipt shows `Tax Exemption Certificate No: <value>` directly under the donor name. If not provided, the line must not appear at all: no empty line, no "None". *This requires editing the Word template.*

2. **Input validation.** Invalid requests must return HTTP 422 with a clear message, never HTTP 500 and never a receipt with nonsense in it. At minimum: `donor_name` cannot be blank; `email`, if given, must look like an email; `donation_date` must be a real `YYYY-MM-DD` date and not in the future; `payment_method` must be one of `cash`, `bkash`, `bank`; `discount_percent` between 0 and 50; every line needs `amount > 0` and `quantity >= 1`; `lines` cannot be empty. Test with `sample_data/receipt_invalid.json`.

3. **Voiding receipts, with a database migration.**
   - Add `POST /receipts/{receipt_no}/void` with a required `reason`. A voided receipt keeps its record and its number; **receipt numbers must never be reused**.
   - Store a `status` (`active` / `void`), the void reason and the time it was voided.
   - The production database (`sample_data/legacy_receipts.db`) uses the **old schema**. When the app starts with an old database, it must upgrade the schema automatically **without losing any records**. Old records become `active`.
   - Voiding an already voided or unknown receipt must return a clear error (409 / 404).

4. **Finance report.** Add `GET /reports/donations?from=YYYY-MM-DD&to=YYYY-MM-DD` that returns, for each payment method, the number of **active** receipts and their total amount in that date range. Grouping and summing must be done **in SQL**. Voided receipts must not be counted.

5. **Download.** The existing `/files` endpoint is used by the website. Make sure it is safe, and add `GET /receipts/{receipt_no}/download` that returns that receipt's `.docx` (404 if it does not exist).

### Bonus (only if everything else is done)

- **PDF:** let `POST /receipts` optionally also return a PDF.
- **AI thank-you note:** add a short, personalised thank-you sentence written by an LLM (OpenAI, Gemini, Claude or similar) from the donation data. Read the API key from an environment variable, never from the code. If no key is set, use a fixed fallback sentence so the service still works.
- **Data quality:** look carefully at the data already in `legacy_receipts.db`. If you find a problem, describe its impact in `CHANGES.md` and, if you can, write a safe one-time script to repair it **without losing any donor's record**.

---

## How to submit

Before your slot ends, reply to the assessment email with:

1. A link to your **public GitHub repository**. The commit history must show your work step by step.
2. `NOTES.md` and `CHANGES.md` in the repository.
3. One `.docx` receipt generated from `sample_data/receipt_new_fields.json`.
4. The JSON output of `GET /reports/donations?from=2026-09-01&to=2026-12-31` after the migration (start the app with a copy of `legacy_receipts.db` as `receipts.db` and create one receipt first).
5. One honest line: which AI tools you used, if any, and for what.

Late submissions may not be evaluated. Good luck!

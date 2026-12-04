# CHANGES.md

Each entry gives **where** the bug was, **why** it happened (the root cause, not the symptom), and **how** it was fixed. One Git commit per bug, in the order below.

## Part 2: the eight reported bugs

### Bug 1 — the server does not start
- **Where:** `app/services.py`, the module import and the four uses inside `build_context()`.
- **Why:** it imported `format_bdt` from `app.utils`, but the helper there is named `format_money`. The name never existed, so importing the module raised `ImportError` — uvicorn could not boot and pytest could not even collect the tests.
- **How:** renamed the import and its four call sites to `format_money`.

### Bug 2 — a 2 x 1,500 sponsorship prints 1,500
- **Where:** `app/utils.py`, `line_total()`.
- **Why:** the function is documented as "amount x quantity" but returned `line["amount"]` only. The quantity sent by the client was dropped, and since `calculate_subtotal()` sums these line totals, the subtotal, discount and payable were all wrong for any line with quantity above 1.
- **How:** return `line["amount"] * line["quantity"]`.

### Bug 3 — a 10% discount shows only 10% of the amount
- **Where:** `app/utils.py`, `apply_discount()`.
- **Why:** it returned `subtotal * discount_percent / 100`, which is the amount of the discount, not the amount left to pay. The caller stored that number as the payable, so the receipt showed the discount itself.
- **How:** return `subtotal - subtotal * discount_percent / 100`.

### Bug 4 — dates crash or show the wrong day and month
- **Where:** `app/utils.py`, `parse_date()`.
- **Why:** it parsed with the format `"%Y-%d-%m"` while the input is `YYYY-MM-DD`, so the middle number was read as the day and the last as the month. If the real month was above 12, `strptime` raised `ValueError` (a 500); otherwise the two were silently swapped.
- **How:** parse with the correct format `"%Y-%m-%d"`.

### Bug 5 — amounts like 1,015 or 12 crash the words line
- **Where:** `app/utils.py`, `_below_thousand()`.
- **Why:** the module defines a `TEENS` list but never used it. The function handled numbers below 10 and 20 and above, so 10–19 fell through to `ONES[n]`, and `ONES` only has indices 0–9 — an `IndexError`. Any amount with a 10–19 group (12, 1,015, 3,315…) crashed.
- **How:** added the missing branch: `elif n >= 10: TEENS[n - 10]`.

### Bug 6 — a receipt without notes crashes
- **Where:** `app/services.py`, `build_context()`.
- **Why:** it called `data["notes"].strip()`, but `notes` is `Optional[str] = None` in the model, so an omitted field arrives as `None`, which has no `.strip()`.
- **How:** `(data.get("notes") or "").strip()` — same pattern the email field already used.

### Bug 7 — after YASS-R-999 every receipt gets the same number
- **Where:** `app/db.py`, `next_receipt_number()`.
- **Why:** it used `MAX(receipt_no)` on a **TEXT** column. SQLite compares text, and `"YASS-R-999"` sorts above `"YASS-R-1000"`, so once 1000 was written the maximum stayed 999 and the next number was 1000 forever. Every receipt also overwrote the same `.docx`, because the number is the file name.
- **How:** compare numbers, not text: `MAX(CAST(SUBSTR(receipt_no, 8) AS INTEGER))`, where 8 is the character after the 7-character `YASS-R-` prefix. As a side effect, rows whose number does not follow the prefix are ignored instead of raising `ValueError`.

### Bug 8 — the Line Total column is empty
- **Where:** `templates/receipt_template.docx`, the table row inside the `{%tr for line in lines %}` loop.
- **Why:** the template asked for `{{ line.total }}`, but `build_context()` provides the value as `line_total`. Jinja renders an unknown variable as an empty string, so the cell printed nothing.
- **How:** renamed the template tag to `{{ line.line_total }}`.

**Test status after the eight reported fixes:** 10 of 12 tests passed; the two failures were unreported bugs, fixed below. With those fixed, all 12 original tests pass, plus 4 tests for the `/files` fix, 5 for the amount-in-words fix, 3 for receipt numbering, 3 for XML escaping, 3 for the tax line, 21 for input validation, 7 for voiding/migration, 12 for the finance report, 8 for the download endpoint, 5 for the PDF output, 10 for the data repair and 19 for the thank-you note — 112 in total.

## Part 2: unreported bugs fixed

### Unreported bug 1 — a donor's second receipt shows the first donation
- **Where:** `app/services.py`, `_CONTEXT_CACHE` and `build_context()`.
- **Why:** the whole context was cached in a module-level dictionary keyed by the donor's name, and returned on the next request. A receipt depends on the **donation**, not the donor, so the second donation was never calculated — only the receipt number changed. Two different donors with the same name also shared each other's data, and the dictionary grew without limit.
- **How:** removed the cache; every request now builds its own context.

### Unreported bug 2 — money rounds half to even instead of half up
- **Where:** `app/utils.py`, `apply_discount()` and `format_money()`.
- **Why:** `round()` works on binary floats, so `2.675` is stored just below the midpoint and rounds down to `2.67`; on an exact tie it also rounds half to even rather than up. The displayed figure and the stored figure could disagree.
- **How:** a `_round_money()` helper rounds with `Decimal(str(amount))` and `ROUND_HALF_UP`; `apply_discount()` does its arithmetic in `Decimal` and both functions round through the helper.

### Unreported bug 3 — `/files` can serve any file on the machine (security)
- **Where:** `app/main.py`, `get_file()`.
- **Why:** the caller's `name` was joined onto `OUTPUT_DIR` with no check at all. A path join is not a security check: `..` segments climb out of the folder, and an absolute path (`C:/Windows/win.ini`, `/etc/passwd`) replaces the base path entirely. Windows accepts both `/` and `\`, and the query string is URL-decoded, so encoded separators arrive the same way. `FileResponse` then served whatever existed at the resulting path — including `sample_data/legacy_receipts.db`.
- **How:** reject any name that is not a bare file name (`Path(name).name != name`), resolve the path, require it to stay inside `output/`, and return 404 (not 500) when the file is missing or the path is a directory. Four tests added in `tests/test_files_security.py`.

### Unreported bug 4 — amount in words crashes at one million and drops the paisa
- **Where:** `app/utils.py`, `amount_in_words()`.
- **Why:** the function had only a thousands group, so for one million `_below_thousand()` was called with 1000 and `ONES[10]` raised `IndexError`. It also used `int(amount)`, silently discarding paisa, so a receipt showing `1,015.50` said "One Thousand Fifteen Only" — the words contradicted the figure. Negative amounts produced `"Taka  Only"`, and very large values could raise `InvalidOperation` instead of a clear error.
- **How:** the number is split into groups of three with Thousand / Million / Billion / Trillion names; the rounded paisa (if any) are written as "and Fifty Paisa"; negative or unrepresentably large amounts raise `ValueError` instead of producing nonsense or an `IndexError`. Five tests added in `tests/test_amount_in_words_extra.py`; the original wording for whole amounts is unchanged.

### Unreported bug 5 — two simultaneous requests can receive the same number
- **Where:** `app/db.py`, `next_receipt_number()` and `save_receipt()`; used separately by `app/main.py`, `create_receipt()`.
- **Why:** the next number was read in one connection and transaction, the Word file was rendered (tens of milliseconds), and the row was inserted in a different connection. Two requests that arrived together both read the same `MAX` and both wrote it. Nothing in the schema stopped them either: `receipt_no` had no `UNIQUE` constraint. This already happened in production — the legacy database has four different donations all numbered `YASS-R-1000`, all pointing at the same file, so three donors' documents were overwritten. A test with eight simultaneous requests under the old pattern gave eight rows, all numbered `YASS-R-1`.
- **How:** a new `db.create_receipt()` does the number lookup, the rendering and the `INSERT` inside one `BEGIN IMMEDIATE` transaction. SQLite then serialises the writers, so the second request waits, re-reads the committed number and takes the next one; if rendering fails the whole transaction is rolled back and the number is not consumed. `POST /receipts` now uses it. `init_db()` adds a `UNIQUE` index on clean databases; on the legacy database the index is skipped because the duplicate rows already exist (otherwise the service would refuse to start), and it can be added once the migration has repaired them. Three tests added in `tests/test_receipt_numbering.py`.

### Unreported bug 6 — "&" or "<" in a name or note corrupts the Word receipt
- **Where:** `app/services.py`, `render_receipt()`.
- **Why:** docxtpl substitutes the context values into `word/document.xml` as raw text, and autoescaping was off. So `&` and `<` reached the XML as syntax instead of as text: `"A & B"` printed as `"A  B"`, `"P & Q"` printed as `"P  Q"`, and a value such as `"A & B <C>"` swallowed everything after the donor line — the payment method, amount payable and amount in words all disappeared from the document. Any donor whose name contains `&` received a damaged financial receipt.
- **How:** the template is rendered with `doc.render(ctx, autoescape=True)`, which escapes values before they enter the XML. The same inputs now print exactly as typed and every later field survives. Three tests added in `tests/test_document_escaping.py`.

## Part 2: further problems found (not yet fixed)

- **Smaller items:** database connections are not closed when a query raises (no `try/finally`); the database path is hard-coded and `init_db()` runs at import; `created_at` is naive local time (the finance report now filters on `donation_date`, so it no longer depends on it); API responses expose absolute server paths.

## Part 3: extensions

### Task 1 — tax exemption line (done)
- **Where:** `app/models.py` (`ReceiptRequest`), `app/services.py` (`build_context`), `templates/receipt_template.docx`.
- **What:** `tax_certificate_no` is an optional field. If a value is given, the receipt prints `Tax Exemption Certificate No: <value>` directly under the donor name. If it is missing or blank, the line does not exist at all — no empty line and no "None". Three tests added in `tests/test_tax_certificate.py`.
- **How:** the model has the new optional field, `build_context()` strips it into the context, and a `{%p if tax_certificate_no %}` block was inserted into the template right after the "Received with thanks from" paragraph, copying that paragraph's formatting. docxtpl removes the three block paragraphs entirely when the value is empty.

### Task 2 — input validation (done)
- **Where:** `app/models.py` (`Line`, `ReceiptRequest`) and `app/main.py` (validation-error handler).
- **What:** requests are checked before anything is written. `donor_name` cannot be blank (surrounding spaces are removed). `email`, if given, must look like `name@example.com`. `donation_date` must be a real, zero-padded `YYYY-MM-DD` date, not in the future and not before 1900 (a sanity bound). `payment_method` must be `cash`, `bkash` or `bank`, in any case. `discount_percent` must be between 0 and 50. Every line needs a non-blank purpose, `amount > 0` and `quantity >= 1`, and `lines` cannot be empty. Amounts are capped so the total stays below `10^15` — the largest value `amount_in_words()` can name — so an accepted request cannot reach the old 500 paths. Invalid requests return 422 with a clear message; `sample_data/receipt_invalid.json` now returns 422. Twenty-one tests added in `tests/test_validation.py`.
- **How:** Pydantic `field_validator`s and `Field` bounds on the model, plus a model-level total check and `allow_inf_nan=False`. A request containing `NaN` or `Infinity` exposed a second problem: Pydantic puts the offending value into the error details, and the default handler then failed while serialising the 422 body, producing a 500. A `RequestValidationError` handler now turns non-finite floats into strings, so the response is always a 422.

### Task 3 — voiding receipts, with automatic migration (done)
- **Where:** `app/db.py` (`init_db()`, new `void_receipt()`), `app/models.py` (`VoidRequest`), `app/main.py` (`POST /receipts/{receipt_no}/void`).
- **What:** a void keeps the row and its number; `status` becomes `void`, and the required `reason` and `voided_at` are stored. An unknown receipt returns 404, one that is already void returns 409, and a missing or blank reason returns 422. The number is never reused because numbering still counts every row, void or active. When the app starts with an old-schema database, the three new columns are added in place; every existing row survives and becomes `active`. Seven tests added in `tests/test_voiding.py`.
- **How:** the migration inspects `PRAGMA table_info` and runs `ALTER TABLE receipts ADD COLUMN ...` only for missing columns (`status` has `DEFAULT 'active'`, so old rows are active); it is idempotent. Voiding is one `UPDATE ... WHERE receipt_no = ? AND status = 'active'`, and the row count decides between 200, 409 and 404.

### Task 4 — finance report (done)
- **Where:** `app/db.py` (`init_db()`, new `donation_report()`), `app/models.py` (`parse_iso_date()`), `app/services.py` (`build_context()`), `app/utils.py` (`round_money()`), `app/main.py` (`GET /reports/donations`).
- **What:** `GET /reports/donations?from=YYYY-MM-DD&to=YYYY-MM-DD` returns, for each payment method, the number of **active** receipts and their total, plus the overall totals. Voided receipts are never counted: voiding legacy `YASS-R-997` live took cash from 2 / 1,800.00 to 1 / 300.00. Both ends of the range count. A method with nothing in the range is still listed, with a count of 0. A malformed date, or a `from` after the `to`, returns 422 with a message. Twelve tests added in `tests/test_reports.py`.
- **Why the schema had to change first:** the report is about *donations*, but the table only ever stored `created_at`. Filtering on that would put a receipt issued today for a September donation into December, and the range in the submission brief would be wrong. So `init_db()` now also adds a `donation_date` column, and the same migration fills old rows with the day they were recorded (`date(created_at)`) — the only date the legacy rows have. New receipts store the requested date. Nothing is guessed for a row whose `created_at` is unreadable; the `date()` call returns NULL there and the row is left alone.
- **How:** `donation_report()` does the counting, the grouping and the summing in a single SQL statement, as required: a `VALUES` list of the three methods is `LEFT JOIN`ed to `receipts` with `status = 'active'` and the date range in the join condition, so a voided or out-of-range row cannot reach a total, and `GROUP BY` produces one row per method. `LOWER(payment_method)` groups the legacy upper-case rows (`CASH`, `BKASH`, `BANK` — the old code stored `payment_method.upper()`) with the lower-case values, which is also why the report answers in the lower-case names the API accepts. Totals are rounded to 2 decimals with the same half-up helper the receipts use, so the report cannot show `0.30000000000000004`. An index on `donation_date` supports the range scan. `parse_iso_date()` is shared with the request model, so both reject the same input with the same message.

### Task 5 — download one receipt (done)
- **Where:** `app/main.py` (new `GET /receipts/{receipt_no}/download`, new `_output_file()` helper, `get_file()` now uses it).
- **What:** the endpoint sends the Word file belonging to a receipt number, as an attachment named `<receipt_no>.docx`. An unknown number returns 404 `receipt not found`; a receipt whose file is not on disk returns 404 `receipt file is missing` — the legacy rows are in that position, because none of their files exist in this repository. A voided receipt still downloads: the record and its document are deliberately kept. `/files` keeps working exactly as before, and its four security tests still pass. Eight tests added in `tests/test_download.py`.
- **How:** the endpoint looks the row up, then resolves the stored `file_path` through `_output_file()`, which accepts both shapes in the database — old rows hold `output/YASS-R-997.docx`, relative to the project, and new rows hold an absolute path — and refuses anything that does not resolve to a real file inside `output/`. That is the same containment rule `/files` uses, now written once, so a wrong or hostile `file_path` in a row cannot make either endpoint serve another file (three tests cover exactly that). The file name comes from the receipt number rather than from the stored path, so the download cannot be steered by column contents either.

## Bonus

### Bonus 1 — a PDF alongside the Word receipt (done)
- **Where:** new `app/pdf.py`; `app/models.py` (`ReceiptRequest.pdf`); `app/main.py` (`create_receipt()`); `requirements.txt`.
- **What:** `POST /receipts` accepts an optional `"pdf": true`. The reply then carries that receipt's `.pdf` path next to the `.docx`, and `/files?name=YASS-R-1001.pdf` serves it. Without the flag nothing changes: the reply says `"pdf": null` and no PDF is written. The `.docx` download from task 5 is untouched. Five tests added in `tests/test_pdf.py`.
- **How:** the PDF is built from the `.docx` the service has just written — python-docx walks the paragraphs and the table in document order and ReportLab lays them out — so the template stays the only place where a receipt's wording lives and the two formats cannot drift apart. Values are escaped before they reach ReportLab for the same reason the template is rendered with `autoescape`: a donor named `A & B <C>` produces a valid PDF with the name intact (one test covers it). The PDF is written inside the same transaction as the Word file and the row, so a PDF failure rolls the whole receipt back and burns no number (also tested): the endpoint answers 500 and the next receipt still gets `YASS-R-1`.
- **The new dependency, and why:** `reportlab`, a pure-Python PDF writer, is the one thing added to `requirements.txt`. Nothing standard can produce a PDF, this machine has no `docx`→PDF converter (no LibreOffice, no pandoc), and converting through Word would force everyone who runs the repository to have Word installed — the opposite of a backend service.
- **Trade-off, stated plainly:** ReportLab does not import the Word template's styling, so the PDF has its own simple layout (A4, Helvetica, the same rows and values) rather than reproducing the template font-for-font.

### Bonus 2 — a thank-you sentence written by an LLM (done)
- **Where:** new `app/notes.py`; `app/main.py` (`create_receipt()`); `app/services.py` (`build_context()` starts the key empty); `templates/receipt_template.docx` (one paragraph block); new `.env.example`; `requirements.txt`.
- **What:** every receipt now carries a short thank-you sentence, printed above "This is a system-generated receipt." and returned as `"thank_you_note"` so a website can show it without opening the file. With `OPENAI_API_KEY` set, the sentence is written from the donation; with no key it is the fixed sentence *"Thank you for your generous donation to YASONTEC. Your support helps young people build a better future."* Nineteen tests added in `tests/test_thank_you_note.py`.
- **How:** the key is read from the environment at the moment of the call, and nothing in the repository holds one. `.env.example` documents it and the two optional settings: `OPENAI_BASE_URL` points the same code at any OpenAI-compatible endpoint (a local Ollama or llama.cpp server, or another provider — change it if OpenAI itself is not the endpoint) and `OPENAI_MODEL` picks the model (default `gpt-4o-mini`). Only the donor's name, the amount, the purposes, the payment method and the date are sent — not the email and not the tax certificate number. The reply is tidied before it reaches the page: quotes and newlines removed, cut at a word boundary to 240 characters. The note is requested before `db.create_receipt()` opens its transaction, so the write lock is never held during a network call, and it is attached to the context inside the render closure.
- **Why nothing can break:** the call is optional in every sense. No key, the `openai` package not installed, no network, a timeout, an HTTP error, an empty or unreadable answer — every one of them ends at the same fixed sentence and the receipt is created exactly as before (tested, including a receipt created while the endpoint is down and one created with the package absent). The import sits inside the function so the service starts without the package; a failed call logs one warning naming the reason; and the template block is a `{%p if %}` block, so a context without a note renders the receipt with no gap where the sentence would be.
- **The new dependencies, and why:** `openai` is the official client for the OpenAI-compatible chat API, the shape most providers offer. `python-dotenv` is there only so a local `.env` works with `uvicorn --env-file .env`; the import is guarded, so the service runs without it too.
- **Trade-off, stated plainly:** a receipt now waits for the model before it is written — up to 10 seconds per attempt, with one retry. That is the price of putting the sentence on the document before the document is saved. If latency mattered more than the wording, the note could be requested after the row is committed, or filled in afterwards in the background.

### Bonus 3 — the duplicate numbers in the production data (done)
- **The problem:** `sample_data/legacy_receipts.db` holds four different donations — Rahim Uddin 4,500.00, Farzana Akter 7,500.00, Kamal Uddin 300.00 and Nusrat Jahan 1,200.00 — all numbered `YASS-R-1000` and all pointing at `output/YASS-R-1000.docx`. This is the damage the old numbering bug left behind (Part 2, bug 7): each insert overwrote the previous donor's document, so at most one of those four Word files still exists, and nothing in the data says whose it is. The rows themselves are complete, so the money can still be counted and reported; the documents cannot be trusted. It also blocked the `UNIQUE` index on `receipt_no`, leaving production open to the same collision again.
- **Where:** new `app/repair.py`, new `scripts/repair_legacy_receipts.py`; `app/db.py` (`_next_number()` became the public `next_number(conn)` so the script allocates numbers with the same rule instead of a copy of it).
- **What:** run the script and it prints, as JSON, exactly what it would change; add `--apply` and it does it. Nothing runs automatically at startup — the brief asked for a one-time script, and a repair that starts itself is not a repair anyone can review. Ten tests added in `tests/test_repair.py`.
- **How:** the oldest row of each group keeps its number and the others take the next free numbers in creation order, so the first, legitimate receipt does not move. Every other column is left untouched and the row count is checked inside the transaction before it commits. `--apply` copies the file to `<db>.backup-<timestamp>` before writing anything, and the plan is rebuilt under `BEGIN IMMEDIATE` rather than trusting the earlier read. Each renumbered row's path moves to its own number, where no file exists, so its download answers 404 instead of handing a donor someone else's receipt: before the repair, four different receipts downloaded the same single document; afterwards only `YASS-R-1000` serves a file. Once the numbers are unique the script calls `init_db()`, which is what creates the `UNIQUE` index — so the production database ends up protected against the bug that caused this. Running it a second time finds nothing to do, and the dry run is read-only even on a database that still has the old schema.
- **What it cannot do:** the rows never stored the line items, so an overwritten document cannot be recreated from the database. Rather than inventing amounts, the script's report lists the affected receipts with donor, amount and date so finance can re-issue them.

## How the two submission files were produced

Both come from the real service, not from a script. Copy the production database into place, start the app, create one receipt, then read the report:

```bash
cp sample_data/legacy_receipts.db receipts.db
uvicorn app.main:app --port 8012
curl -X POST http://127.0.0.1:8012/receipts \
     -H "Content-Type: application/json" \
     --data @sample_data/receipt_new_fields.json      # -> YASS-R-1001
curl "http://127.0.0.1:8012/reports/donations?from=2026-09-01&to=2026-12-31"
```

The receipt (`output/YASS-R-1001.docx`) shows the tax exemption line, `2 x 1,015.50` as `2,031.00`, and `BDT 12,031.00` in figures and in words. The report returns 8 active receipts and 32,281.00 in total, split across bank, bkash and cash.

## Notes on the environment

- The application runs on Python 3.14 in the project's `.venv`.
- `pip install -r requirements.txt` is enough: the only dependency added for the bonus PDF is `reportlab`.
- `receipts.db` and generated files in `output/` are ignored by Git; the sample database is read from `sample_data/legacy_receipts.db`.
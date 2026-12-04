# NOTES.md

## How a `POST /receipts` request travels through the code

1. **The request arrives** at `app/main.py` (`POST /receipts`). FastAPI reads the JSON body and turns it into a `ReceiptRequest` object, defined in `app/models.py`. At this point the data is only checked against that model, and the model is very loose, so almost anything gets through.
2. **A receipt number is made.** `db.next_receipt_number()` in `app/db.py` looks at the highest receipt number already stored and works out the next one.
3. **The values for the document are built.** `build_context(data, receipt_no)` in `app/services.py` formats each line of the donation, then works out the money step by step: subtotal, then the discount, then the amount payable — and finally the payable amount written out in words.
4. **The Word file is written.** `render_receipt(ctx)` opens `templates/receipt_template.docx`, replaces the `{{ ... }}` placeholders with those values, and saves the result as `output/<receipt_no>.docx`.
5. **The record is saved.** `db.save_receipt(...)` inserts a row into the `receipts` table with the number, donor name, payment method, total and file path, plus the time it was created.
6. **The reply is sent.** The endpoint returns the receipt number, the payable amount as text, and the path of the file it wrote.

So the whole journey is: **check the request → get a number → build the values → write the Word file → save the record → reply.** Nothing in that path is complicated. The problems are in the details of each step.

## Things in the design that look risky

- **The steps are not joined together.** Getting the number, writing the file and saving the row are three separate operations, each opening its own database connection. If one of them fails, the others still stand, so you can end up with a file but no record, or a record pointing at a file that was never written. Two requests arriving at the same moment can also be handed the same number.
- **The cache in `app/services.py` (`_CONTEXT_CACHE`).** This keeps a copy of the values it built, keyed by the donor's name, as a supposed speed-up. But a receipt's content depends on the *donation*, not on the *donor*. When the same donor gives a second time, the old values are handed back, so the new receipt shows the first donation's amounts.
- **The `/files` route in `app/main.py`.** The file name is taken from the caller and joined onto the output folder without being checked, so the caller has a say in which file gets served. That looks like a security problem to me.
- **The receipt number is used as the file name too.** Two receipts with the same number become the same file, so the older one gets overwritten. Nothing in the database prevents a number from being used twice.
- **The database is created when the app is imported** (top of `app/main.py`), using a path hard-coded in `app/db.py`. There is no way to point it at a different database, which the schema upgrade will need.
- **The models do not restrict any values.** Nothing is rejected at the door, so bad input travels all the way into the document, and a malformed date reaches the date parser and comes back as a server error instead of a clear message.
- **The time a receipt is created is stored in the server's local time**, with no timezone, even though the finance report is meant to filter by date range.

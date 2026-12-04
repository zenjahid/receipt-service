"""Repair receipt numbers that were handed out more than once.

The old numbering bug left the production database with several receipts
sharing YASS-R-1000, which also means their Word files overwrote each other.
This script renumbers the extra rows, keeps every donor's record, and lets the
UNIQUE index be created.

Run it without --apply first: it only prints what it would change.

    python scripts/repair_legacy_receipts.py --db receipts.db
    python scripts/repair_legacy_receipts.py --db receipts.db --apply
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.repair import repair_duplicate_numbers  # noqa: E402  (after sys.path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="receipts.db", help="database file to repair")
    parser.add_argument(
        "--apply", action="store_true", help="write the changes (default: only report them)"
    )
    args = parser.parse_args(argv)

    if not Path(args.db).is_file():
        parser.error(f"no such database: {args.db}")

    result = repair_duplicate_numbers(args.db, apply=args.apply)
    print(json.dumps(result, indent=2))
    if result["applied"]:
        print(
            "\nDone. The Word files of the renumbered receipts were overwritten by the old bug "
            "and cannot be recreated from the table; re-issue those receipts for their donors.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""Command line entry point for dbpeek."""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from . import __version__
from .inspect import DbError, inspect_db
from .report import build_report, render_json, render_text

PROG = "dbpeek"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Inspect a SQLite file: tables, columns, indexes, foreign keys and sample rows. Read-only.",
        epilog="Example: dbpeek app.db --sample 3 --html report.html",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    parser.add_argument("database", help="path to the SQLite file")
    parser.add_argument("--table", default=None, help="only show this table or view")
    parser.add_argument("--sample", type=int, default=5, help="rows of sample data per table (default 5, 0 to skip)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--html", dest="html_path", default=None, help="write a self-contained HTML dashboard")
    parser.add_argument("--quiet", action="store_true", help="print nothing on success")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))

    if args.sample < 0:
        print("error: --sample cannot be negative", file=sys.stderr)
        return 2

    try:
        info = inspect_db(args.database, sample_limit=args.sample, table_filter=args.table)
    except DbError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    if args.json:
        print(render_json(info))
    elif not args.quiet:
        print(render_text(info, sample_limit=args.sample))
        if args.html_path:
            print(f"\nHTML dashboard written to {args.html_path}")

    if args.html_path:
        page = build_report(info, sample_limit=args.sample)
        try:
            with open(args.html_path, "w", encoding="utf-8") as handle:
                handle.write(page)
        except OSError as error:
            print(f"error: cannot write {args.html_path}: {error}", file=sys.stderr)
            return 2

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

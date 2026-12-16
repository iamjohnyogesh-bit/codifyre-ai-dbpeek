"""Tests for the text, JSON and HTML output."""

import datetime as dt
import json
import os
import re
import sqlite3
import tempfile
import unittest

from dbpeek.inspect import DbInfo, TableInfo, Column, Index, ForeignKey, inspect_db
from dbpeek.report import build_report, human_bytes, render_json, render_text

SCHEMA = """
CREATE TABLE customers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT UNIQUE
);
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  total REAL NOT NULL
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
"""


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "shop.db")
        connection = sqlite3.connect(self.path)
        connection.executescript(SCHEMA)
        connection.execute("INSERT INTO customers (name, email) VALUES ('Ada', 'ada@example.com')")
        connection.execute("INSERT INTO orders (customer_id, total) VALUES (1, 249.5)")
        connection.commit()
        connection.close()
        self.info = inspect_db(self.path, sample_limit=2)

    def test_text_header(self):
        text = render_text(self.info)
        self.assertIn("Codifyre AI dbpeek", text)
        self.assertIn("integrity ok", text)
        self.assertIn("2 table(s)", text)

    def test_text_schema(self):
        text = render_text(self.info)
        self.assertIn("customers  [table, 1 rows", text)
        self.assertIn("email  TEXT", text)
        self.assertIn("unique index", text)
        self.assertIn("references customers(id)", text)

    def test_text_sample(self):
        text = render_text(self.info)
        self.assertIn("ada@example.com", text)

    def test_text_empty_database(self):
        empty = DbInfo(path="/tmp/x.db", size_bytes=0, page_size=4096, page_count=0,
                       sqlite_version="3.0.0", integrity="ok")
        text = render_text(empty)
        self.assertIn("0 table(s)", text)

    def test_json_shape(self):
        payload = json.loads(render_json(self.info))
        self.assertEqual(payload["integrity"], "ok")
        self.assertEqual(len(payload["tables"]), 2)
        self.assertEqual(payload["tables"][0]["name"], "customers")
        self.assertTrue(payload["tables"][0]["columns"][0]["primary_key"])

    def test_html_shell(self):
        page = build_report(self.info, generated_at=dt.datetime(2026, 12, 16, 9, 30))
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("Codifyre AI", page)
        self.assertIn("2026-12-16 09:30", page)
        self.assertIn("MIT licensed", page)

    def test_html_theme_toggle(self):
        page = build_report(self.info)
        self.assertIn('id="theme-toggle"', page)
        self.assertIn("localStorage", page)
        self.assertNotIn('<body class="light"', page)

    def test_html_no_external_assets(self):
        # The Geist font (loaded from Google Fonts) is the only external asset;
        # everything else, CSS and JS included, is inline in the one file.
        page = build_report(self.info)
        for marker in ('src="http', "@import"):
            self.assertNotIn(marker, page)
        for href in re.findall(r'<link[^>]+href="([^"]+)"', page):
            host = href.split("//")[-1].split("/")[0]
            self.assertIn(host, ("fonts.googleapis.com", "fonts.gstatic.com"), href)

    def test_html_contains_schema_and_sample(self):
        page = build_report(self.info)
        self.assertIn("customers", page)
        self.assertIn("ada@example.com", page)
        self.assertIn("idx_orders_customer", page)

    def test_html_escapes_identifiers(self):
        info = DbInfo(
            path="/tmp/x.db",
            size_bytes=10,
            page_size=4096,
            page_count=1,
            sqlite_version="3.0.0",
            integrity="ok",
            tables=[
                TableInfo(
                    name="<script>",
                    kind="table",
                    rows=1,
                    columns=[Column(name="<b>", type="TEXT", not_null=False, default=None, primary_key=False)],
                    indexes=[Index(name="i", unique=False, columns=["<b>"])],
                    foreign_keys=[ForeignKey(table="<i>", from_column="a", to_column="b")],
                    sample=[{"<b>": "<script>alert(1)</script>"}],
                )
            ],
        )
        page = build_report(info)
        # the page has its own <script> for the theme toggle; the injected value must not run
        self.assertNotIn("<script>alert(1)", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_human_bytes(self):
        self.assertEqual(human_bytes(0), "0 B")
        self.assertEqual(human_bytes(2048), "2.0 KB")
        self.assertEqual(human_bytes(5 * 1024 ** 2), "5.0 MB")


if __name__ == "__main__":
    unittest.main()

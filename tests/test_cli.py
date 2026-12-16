"""End-to-end tests for the command line interface."""

import contextlib
import io
import json
import os
import sqlite3
import tempfile
import unittest

from dbpeek.cli import main

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), total REAL);
CREATE INDEX idx_orders_customer ON orders(customer_id);
"""


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "shop.db")
        connection = sqlite3.connect(self.path)
        connection.executescript(SCHEMA)
        connection.executemany("INSERT INTO customers (name) VALUES (?)", [("Ada",), ("Grace",)])
        connection.executemany("INSERT INTO orders (customer_id, total) VALUES (?, ?)", [(1, 10.0), (2, 20.0)])
        connection.commit()
        connection.close()

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_text_output(self):
        code, out, err = self.run_cli([self.path])
        self.assertEqual(code, 0, err)
        self.assertIn("Codifyre AI dbpeek", out)
        self.assertIn("customers", out)
        self.assertIn("integrity ok", out)

    def test_json_output(self):
        code, out, err = self.run_cli([self.path, "--json"])
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertEqual(len(payload["tables"]), 2)
        self.assertEqual(payload["integrity"], "ok")

    def test_table_filter(self):
        code, out, err = self.run_cli([self.path, "--table", "orders"])
        self.assertEqual(code, 0, err)
        self.assertIn("orders", out)
        self.assertNotIn("customers  [table", out)

    def test_sample_zero(self):
        code, out, err = self.run_cli([self.path, "--sample", "0"])
        self.assertEqual(code, 0, err)
        self.assertNotIn("sample:", out)

    def test_html_output(self):
        target = os.path.join(self.tmp.name, "report.html")
        code, out, err = self.run_cli([self.path, "--html", target])
        self.assertEqual(code, 0, err)
        self.assertIn("HTML dashboard written", out)
        with open(target, encoding="utf-8") as handle:
            page = handle.read()
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("Codifyre AI", page)

    def test_quiet(self):
        code, out, err = self.run_cli([self.path, "--quiet"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_missing_file(self):
        code, out, err = self.run_cli([os.path.join(self.tmp.name, "nope.db")])
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_not_a_database(self):
        path = os.path.join(self.tmp.name, "junk.db")
        with open(path, "wb") as handle:
            handle.write(b"definitely not sqlite")
        code, out, err = self.run_cli([path])
        self.assertEqual(code, 2)
        self.assertIn("does not look like a SQLite database", err)

    def test_negative_sample(self):
        code, out, err = self.run_cli([self.path, "--sample", "-1"])
        self.assertEqual(code, 2)
        self.assertIn("--sample", err)

    def test_version_flag(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as caught:
                main(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("dbpeek 1.0.0", out.getvalue())


if __name__ == "__main__":
    unittest.main()

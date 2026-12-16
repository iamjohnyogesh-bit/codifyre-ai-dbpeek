"""Tests for the SQLite introspection."""

import os
import sqlite3
import tempfile
import unittest

from dbpeek.inspect import DbError, inspect_db

SCHEMA = """
CREATE TABLE customers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  email TEXT UNIQUE,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE orders (
  id INTEGER PRIMARY KEY,
  customer_id INTEGER NOT NULL REFERENCES customers(id),
  total REAL NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE VIEW big_orders AS SELECT * FROM orders WHERE total > 100;
"""


class DbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "shop.db")
        self.build()

    def build(self):
        connection = sqlite3.connect(self.path)
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT INTO customers (name, email) VALUES (?, ?)",
            [("Ada", "ada@example.com"), ("Grace", "grace@example.com"), ("Alan", "alan@example.com")],
        )
        connection.executemany(
            "INSERT INTO orders (customer_id, total, status) VALUES (?, ?, ?)",
            [(1, 249.5, "paid"), (1, 45.0, "pending"), (2, 1200.0, "paid"), (3, 89.99, "refunded")],
        )
        connection.commit()
        connection.close()


class InspectTests(DbCase):
    def setUp(self):
        super().setUp()
        self.info = inspect_db(self.path)

    def test_tables_and_views(self):
        names = [table.name for table in self.info.tables]
        self.assertEqual(sorted(names), ["big_orders", "customers", "orders"])
        self.assertEqual(self.info.table_count, 2)
        self.assertEqual(self.info.view_count, 1)

    def test_row_counts(self):
        by_name = {table.name: table for table in self.info.tables}
        self.assertEqual(by_name["customers"].rows, 3)
        self.assertEqual(by_name["orders"].rows, 4)
        self.assertEqual(self.info.total_rows, 7)

    def test_columns(self):
        customers = [table for table in self.info.tables if table.name == "customers"][0]
        self.assertEqual([column.name for column in customers.columns],
                         ["id", "name", "email", "created_at"])
        id_column = customers.columns[0]
        self.assertTrue(id_column.primary_key)
        self.assertEqual(customers.primary_key, ["id"])
        name_column = customers.columns[1]
        self.assertTrue(name_column.not_null)
        self.assertEqual(customers.columns[3].default, "CURRENT_TIMESTAMP")

    def test_indexes(self):
        customers = [table for table in self.info.tables if table.name == "customers"][0]
        self.assertTrue(any(index.unique for index in customers.indexes))
        orders = [table for table in self.info.tables if table.name == "orders"][0]
        named = [index for index in orders.indexes if index.name == "idx_orders_customer"]
        self.assertEqual(len(named), 1)
        self.assertEqual(named[0].columns, ["customer_id"])

    def test_foreign_keys(self):
        orders = [table for table in self.info.tables if table.name == "orders"][0]
        self.assertEqual(len(orders.foreign_keys), 1)
        key = orders.foreign_keys[0]
        self.assertEqual((key.table, key.from_column, key.to_column), ("customers", "customer_id", "id"))

    def test_sample_rows(self):
        orders = [table for table in self.info.tables if table.name == "orders"][0]
        self.assertEqual(len(orders.sample), 4)
        self.assertIn("total", orders.sample[0])

    def test_integrity(self):
        self.assertEqual(self.info.integrity, "ok")
        self.assertEqual(self.info.foreign_key_violations, 0)
        self.assertTrue(self.info.ok)

    def test_file_metadata(self):
        self.assertEqual(self.info.page_size, 4096)
        self.assertGreater(self.info.page_count, 0)
        self.assertEqual(self.info.size_bytes, os.path.getsize(self.path))
        self.assertTrue(self.info.sqlite_version)


class OptionsTests(DbCase):
    def test_sample_limit(self):
        info = inspect_db(self.path, sample_limit=2)
        orders = [table for table in info.tables if table.name == "orders"][0]
        self.assertEqual(len(orders.sample), 2)

    def test_sample_disabled(self):
        info = inspect_db(self.path, sample_limit=0)
        for table in info.tables:
            self.assertEqual(table.sample, [])

    def test_table_filter(self):
        info = inspect_db(self.path, table_filter="orders")
        self.assertEqual([table.name for table in info.tables], ["orders"])

    def test_unknown_table(self):
        with self.assertRaises(DbError):
            inspect_db(self.path, table_filter="nope")

    def test_to_dict(self):
        payload = inspect_db(self.path).to_dict()
        self.assertEqual(payload["integrity"], "ok")
        self.assertEqual(len(payload["tables"]), 3)
        self.assertIn("columns", payload["tables"][0])


class ErrorTests(unittest.TestCase):
    def test_missing_file(self):
        with self.assertRaises(DbError):
            inspect_db("/tmp/definitely-missing-dbpeek.db")

    def test_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(DbError):
                inspect_db(folder)

    def test_not_a_database(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".db", delete=False) as handle:
            handle.write(b"not a database, just text")
            path = handle.name
        self.addCleanup(os.unlink, path)
        with self.assertRaises(DbError):
            inspect_db(path)

    def test_empty_file(self):
        with tempfile.NamedTemporaryFile("wb", suffix=".db", delete=False) as handle:
            path = handle.name
        self.addCleanup(os.unlink, path)
        info = inspect_db(path)
        self.assertEqual(info.tables, [])


class ReadOnlyTests(DbCase):
    def test_file_is_not_modified(self):
        before = (os.path.getsize(self.path), os.path.getmtime(self.path))
        inspect_db(self.path)
        after = (os.path.getsize(self.path), os.path.getmtime(self.path))
        self.assertEqual(before, after)

    def test_writes_are_refused(self):
        connection = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        self.addCleanup(connection.close)
        with self.assertRaises(sqlite3.OperationalError):
            connection.execute("DELETE FROM customers")


if __name__ == "__main__":
    unittest.main()

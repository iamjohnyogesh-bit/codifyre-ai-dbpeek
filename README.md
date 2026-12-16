# Codifyre AI dbpeek

**Look inside a SQLite file without installing anything.**

`dbpeek` opens a `.db` / `.sqlite` file read-only and shows what is in it: every
table and view with its row count, every column with its type, constraints and
default, the indexes, the foreign keys, a few sample rows, and the results of
SQLite's own integrity and foreign-key checks. It can print all of that as a text
summary, as JSON, or as a self-contained HTML dashboard.

No dependencies. Python 3.9+ and the standard library (`sqlite3` is built in).

---

## Why this exists

Sooner or later someone hands you a `.db` file and asks what is in it. Opening it
means either installing a GUI browser or remembering the right `.tables`,
`.schema` and `PRAGMA` incantations. Both are fine when you do it every day and
annoying when you do it twice a year.

`dbpeek` is one command, it never writes to the file (the connection is opened
with `mode=ro`, so an accidental `UPDATE` cannot happen), and it answers the
questions you actually have: what tables exist, how many rows, what the columns
mean, what references what, and is the file healthy.

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-dbpeek.git
cd codifyre-ai-dbpeek

# summary of a database
python3 -m dbpeek app.db

# one table, three sample rows, plus a dashboard
python3 -m dbpeek app.db --table orders --sample 3 --html report.html
```

Optional: `pip install -e .` gives you a `dbpeek` console script.

## What the output looks like

Real output for a small shop database with two tables and a view:

```text
Codifyre AI dbpeek 1.0.0
File:    /tmp/demo23.db (20.0 KB)
SQLite:  3.37.2, 4096 byte pages, 5 pages
Objects: 2 table(s), 1 view(s), 7 rows
Health:  integrity ok, 0 foreign key violation(s)

big_orders  [view, 2 rows, 4 columns]
  id  INTEGER
  customer_id  INTEGER
  total  REAL
  status  TEXT
  sample: id | customer_id | total | status
          1 | 1 | 249.5 | paid
          3 | 2 | 1200.0 | paid

customers  [table, 3 rows, 4 columns]
  id  INTEGER  (pk)
  name  TEXT  (not null)
  email  TEXT
  created_at  TEXT  (default CURRENT_TIMESTAMP)
  unique index sqlite_autoindex_customers_1 on (email)
  sample: id | name | email | created_at
          1 | Ada Lovelace | ada@example.com | 2026-12-16 08:01:33
          2 | Grace Hopper | grace@example.com | 2026-12-16 08:01:33

orders  [table, 4 rows, 4 columns]
  id  INTEGER  (pk)
  customer_id  INTEGER  (not null)
  total  REAL  (not null)
  status  TEXT  (not null, default 'pending')
  index idx_orders_customer on (customer_id)
  references customers(id) from customer_id
  sample: id | customer_id | total | status
          1 | 1 | 249.5 | paid
          2 | 1 | 45.0 | pending
```

## Options

| flag | meaning |
| --- | --- |
| `database` | path to the SQLite file |
| `--table NAME` | only show this table or view |
| `--sample N` | sample rows per table (default 5, `0` to skip) |
| `--json` | machine-readable result |
| `--html FILE` | write a single-file HTML dashboard |
| `--quiet` | print nothing on success |

Exit codes: `0` the file was inspected, `2` it could not be opened as a SQLite
database or an argument was invalid.

## The HTML dashboard

`--html report.html` writes one file: cards for file size, table and view counts,
total rows, integrity, foreign-key violations and health, then one panel per table
with its columns, indexes, references and sample rows.

Light by default with a dark toggle remembered in `localStorage` inside a
`try/catch`. All CSS and JavaScript is inline; the only external request is the
Geist font from Google Fonts, which falls back to the system sans stack offline.
No build step.

Live sample: <https://iamjohnyogesh-bit.github.io/codifyre-ai-dbpeek/>

## What it reads

- **Tables and views** from `sqlite_master`, with row counts.
- **Columns** from `PRAGMA table_info`: name, declared type, NOT NULL, default, primary key.
- **Indexes** from `PRAGMA index_list` and `PRAGMA index_info`, including the unique ones SQLite creates for `UNIQUE` columns.
- **Foreign keys** from `PRAGMA foreign_key_list`.
- **Sample rows** with `SELECT * ... LIMIT n`, with `NULL` shown as `NULL` rather than a blank.
- **Health** from `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, plus page size and page count.

## Safety

The connection is opened as `file:<path>?mode=ro`, so the database is read-only at
the SQLite level. There is no write path in the code at all: no `UPDATE`, no
`INSERT`, no `VACUUM`. A test asserts the file's size and modified time are
unchanged after a run.

## Project layout

```text
dbpeek/
  __init__.py     version
  __main__.py     python -m dbpeek
  cli.py          arguments, exit codes, file output
  inspect.py      the SQLite introspection
  report.py       text, JSON and the HTML dashboard
tests/
  test_inspect.py  schema, indexes, foreign keys, samples, errors, read-only
  test_report.py   text, JSON and HTML output
  test_cli.py      end-to-end CLI behaviour
```

## Tests

40 unit and end-to-end tests on the standard library `unittest`:

```bash
python3 -m unittest discover -s tests -t . -v
```

## License

MIT. Copyright (c) 2026 Yogesh Ramasubbu. See [LICENSE](LICENSE).

---

Built by [Codifyre AI](https://github.com/iamjohnyogesh-bit).

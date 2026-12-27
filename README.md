# Catering Ledger

An inventory and accounting web app for a small catering company, built with Django. Staff record purchases, sales and write-offs in the browser; the app reports stock, unpaid supplier bills and gross margin, and exports every report to Excel.

I built it as a practice project for a friend's catering business in China. It is not in production use yet, and all data in the tests is made up. The interface and code comments are in Chinese because the users are Chinese-speaking.

## Features

- **Data entry** for purchases, sales and write-offs, with dependent dropdowns (restaurant → stall → supplier → product) powered by htmx
- **Reports** for inventory, purchases, accounts payable, and sales with gross margin, all exportable to Excel
- **Admin** pages for master data, bulk payment updates and database backups
- **Offline deployment** to a single Windows PC on the office network: one zip file with Python included, started by double-clicking a script

## Tech stack

Python 3.14 · Django 5.2 · SQLite (WAL mode) · htmx · Bootstrap · openpyxl · waitress · WhiteNoise

## Design decisions

**Money is never a float.** Amounts are stored as integer cents and quantities as integer thousandths, and handled as `Decimal` in Python. The custom fields raise an error on floats and on extra decimal places instead of rounding silently. See [`core/fields.py`](core/fields.py).

**Costs are calculated, not stored.** Each report replays a product's full history using the moving-average method. If someone corrects or backfills an old record, every later cost is right the next time the report runs. The calculation is plain Python with no Django dependency, so it is easy to unit test. See [`reports/services/costing.py`](reports/services/costing.py).

**Negative stock does not produce negative costs.** If a sale is entered before its purchase, stock drops below zero and a plain moving average can turn negative. The next purchase restarts the average from its own price instead.

**Records are never really deleted.** Deleting a purchase, sale or write-off only marks it as deleted. Suppliers, products and stalls that are in use cannot be deleted, only deactivated.

**Backups are safe while the app is running.** They use SQLite's backup API rather than copying the file, pass an integrity check before they are kept, and are pruned to the latest 30. See [`core/backup.py`](core/backup.py).

## Running it locally

You need [uv](https://docs.astral.sh/uv/). It installs the Python version pinned in `.python-version`.

```bash
uv venv .venv
uv pip sync --python .venv/bin/python requirements.txt
.venv/bin/python manage.py setup       # creates the database and asks for an admin account
.venv/bin/python manage.py runserver   # http://localhost:8000
```

Add master data at `/admin/` first (school, restaurant, supplier, product, stall), then record transactions at `/entry/purchase/`.

## Tests

```bash
.venv/bin/python manage.py test
```

51 tests cover cost calculation, money and quantity fields, model constraints, soft deletion, entry pages, reports, Excel export and backups.

## Project structure

| Folder | Contents |
|---|---|
| `core/` | Money and quantity fields, rounding, backups, custom admin site |
| `masterdata/` | Schools, restaurants, stalls, suppliers, products |
| `records/` | Purchases, sales, write-offs and their entry pages |
| `reports/` | Queries, costing, report tables, Excel export |
| `deploy/`, `scripts/` | Windows launch scripts and the packaging script |

## Limitations

The entry and report pages have no login, because the app is meant for a trusted office network. Only `/admin/` requires an account. It should not be exposed to the internet as it is.

## How it was built

Developed with [Claude Code](https://claude.com/claude-code) as an AI coding assistant, as the co-author lines in the commit history show.

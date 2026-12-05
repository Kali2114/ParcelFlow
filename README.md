# ParcelFlow

Parcel logistics management system: customers, shipments, branches and sorting hubs, staff, vehicles,
trips between facilities, scan-by-scan tracking and claims.

Individual project for the **Databases** course, University of Siedlce, 2026/27. The focus is
**hand-written SQL on MySQL**. There's no ORM and no query builder, only parameterized queries through
PyMySQL.

📄 **Full documentation (Polish, PDF):** [`docs/ParcelFlow_dokumentacja.pdf`](docs/ParcelFlow_dokumentacja.pdf).
It covers the ER diagram, the data model, normalization (1NF–3NF), ON DELETE decisions, the reports, the
EXPLAIN comparison and the requirements mapping.

## Stack

- **MySQL 8.4** in Docker Compose: 11 tables with PK/FK, UNIQUE, CHECK and justified NULLs, in 3NF
- **Python + Flask 3** with server-rendered Jinja2 templates, no JavaScript framework
- **PyMySQL**: raw SQL, `%s` parameters everywhere, whitelists for ORDER BY columns
- A dedicated DB user for the app (`SELECT, INSERT, UPDATE, DELETE` only, never root)
- pre-commit with black + flake8

## Data model

| Table | Purpose |
|---|---|
| `customers` | senders, either a person or a company (`nip` is NULL for persons) |
| `weight_tariffs` | price list: weight range → price |
| `facilities` | branches and hubs; a branch points to its hub (self-reference) |
| `employees` | staff of each facility; `supervisor_id` points to another employee (self-reference) |
| `vehicles` | trucks and vans, each based at a facility |
| `event_types` | scan types: pickup, arrival, loading, delivery… |
| `shipments` | parcels: sender, origin/destination facility, receiver, weight, price, optional COD |
| `scan_events` | tracking history: one row per scan |
| `trips` | transport runs between facilities (vehicle + driver) |
| `trip_shipments` | **N:M** between shipments and trips (one parcel rides several trips) |
| `claims` | loss, damage and delay claims with a review workflow |

All foreign keys are `ON DELETE RESTRICT`: shipments, scans and claims are financial and tracking
history, so nothing is deleted in cascade.

## Features

| Page | What it does |
|---|---|
| `/` | dashboard counters |
| `/customers` | CRUD + search by name or email (`LIKE`) |
| `/shipments` | CRUD + two filters at once (origin facility, sender) + sorting by date / weight / price, ASC/DESC |
| `/shipments/new` | **transaction**: the shipment and its first pickup scan are committed together or rolled back together |
| `/vehicles` | CRUD |
| `/trips/<id>` | trip details: add parcels to a trip and remove them (N:M) |
| `/facilities` | branches with their hub (self join) |
| `/reports` | reports R1–R5 |

Database errors (duplicate, CHECK, foreign key, NOT NULL) are mapped from MySQL error codes to readable
messages.

### Reports

| | Question | SQL technique | Parameter |
|---|---|---|---|
| R1 | shipments, revenue and avg weight per sender and origin facility | JOIN of 3 tables, GROUP BY, COUNT/SUM/AVG/MIN, HAVING | min. number of shipments |
| R2 | customers who spent more than the average customer | subquery in HAVING, two-level aggregation | – |
| R3 | customers with no shipments in a period; facilities with no staff | LEFT JOIN … IS NULL, NOT EXISTS | date range |
| R4 | current status of every parcel (its latest scan) | correlated subquery, COALESCE, CASE | event type |
| R5 | vehicle utilisation | two-stage CTE (`WITH`) | vehicle type |

## Run it

Requirements: Docker with Compose, Python 3.

```bash
cp .env.sample .env
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

docker compose up -d
# wait a few seconds for MySQL to start, then load the schema, the data and the app user:
for f in schema data app_user; do
  docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" parcelflow' < sql/$f.sql
done

flask --app app run --debug   # http://127.0.0.1:5000
```

SQL demos (RIGHT JOIN, ALTER TABLE, index + EXPLAIN before/after, GRANT/REVOKE on a test account). The
script leaves the database unchanged, so it can be run many times:

```bash
docker compose exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" -t parcelflow' < sql/demo.sql
```

Start from scratch: `docker compose down -v`, then repeat the database steps.

The passwords in `.env.sample` and `sql/app_user.sql` are local development defaults. Change them for
anything that isn't your own machine.

## Project structure

```
app.py              all routes: CRUD, N:M, filters, reports, transaction
db.py               get_connection(), connects as the app user
sql/schema.sql      CREATE TABLE for all 11 tables with constraints
sql/data.sql        demo data (~600 rows)
sql/app_user.sql    app DB user + GRANT
sql/demo.sql        RIGHT JOIN, ALTER TABLE, index + EXPLAIN, GRANT/REVOKE
templates/, static/ HTML templates and CSS
docs/               project documentation (PDF)
```

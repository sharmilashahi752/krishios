# KrishiOS

An agricultural SaaS web platform for Nepali vegetable farms: crop portfolio
optimization, a farm diary with planned-vs-actual profit, and (stage 2) leaf
disease detection and a source-citing AI assistant.

Final-year project, B.Tech IT, Lumbini Technological University.

## What works now (stage 1)

| Requirement | Where |
| --- | --- |
| FR1 SaaS: registration, organizations, roles, farms and fields | `backend/accounts`, `backend/farms` |
| FR2 Planning: suitability, LP allocation, scenarios, approval | `backend/planner` (`optimizer.py` is the model) |
| FR3 Operations: crop cycles, task schedules, daily activity log | `backend/diary` |
| FR4 Business: expenses, stock, harvests, sales, plan vs actual report | `backend/diary` (`reports.py`) |
| FR7 Admin: crop coefficients and access | Crop data page (staff) and Django admin |
| FR5 Vision, FR6 Copilot | Stage 2, not built yet |

**Roles.** Owner: everything, including people. Manager: plans, records and
reports. Worker: sees tasks, updates their own tasks, logs activities and
harvests; cannot see money. Platform admin (Django `is_staff`): edits crop
reference data. Every record is checked against the user's organization, so
one farm can never read another farm's data. Important changes go into an
audit log.

**The crop planner** maximizes `Z = Σ (p·y − c)·x` subject to land, budget,
water, labour, irrigated land, a maximum share per crop (risk spreading) and
optional minimum/maximum areas per crop, using SciPy `linprog` with HiGHS. Every
result is checked against all limits before it is shown. The page also shows
which limits are binding and the shadow price (extra profit from one more unit
of a limiting resource). Land can be entered in ropani, bigha, kattha or
hectares.

> The crop figures loaded by `seed_crops` are **placeholders for testing**,
> clearly marked "not reviewed" in the app. Replace them with values from
> agricultural guides, expert review and farmer estimates (with source and date)
> before using any result.

## Run it on your computer

You need **Python 3.11+** and **Node.js 20+**. PostgreSQL is optional for stage
1 (SQLite is used if `POSTGRES_DB` is not set).

### 1. Backend (Django REST Framework)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo        # demo farm, users and a full season of records
python manage.py runserver        # http://localhost:8000
```

Demo logins (password `krishios-demo-2026`): `sita` owner, `gita` manager,
`ram` worker, `admin` platform admin (also for http://localhost:8000/admin).

For a clean start without demo data, run `python manage.py seed_crops` and
`python manage.py createsuperuser` instead of `seed_demo`.

### 2. Frontend (Next.js + TypeScript + Tailwind)

```bash
cd frontend
npm install
cp .env.example .env.local        # Windows: copy .env.example .env.local
npm run dev                       # http://localhost:3000
```

### 3. Use PostgreSQL (recommended, and needed for stage 2)

With Docker: `docker compose up -d` in the project folder starts PostgreSQL 16
with pgvector. Without Docker, install PostgreSQL and create a `krishios`
database and user. Then copy `.env.example` to `backend/.env`, and run
`python manage.py migrate` again.

## Tests

```bash
cd backend
pytest
```

36 tests: the optimizer against hand-solved problems (including known shadow
prices) and 20 random problems that must never break a limit; tenant
isolation; role permissions; a full season from plan to approval to
expenses, harvest, sale and the plan-vs-actual numbers; inventory; and the
audit log.

## API overview

All under `/api/`, JWT auth (`POST /api/auth/token/`).

- `auth/register/`, `auth/me/`, `organizations/` (+ `members/`, `audit-log/`)
- `farms/` (+ `summary/`, `report/?plan=`), `fields/`, `land-units/`
- `crops/`, `task-templates/`, `market-prices/`
- `plans/` (`preview/`, `approve/`, `archive/`)
- `cycles/`, `tasks/`, `activities/`, `expenses/`, `inventory/`,
  `stock-movements/`, `harvests/`, `sales/`

Browse them at http://localhost:8000/api/ while signed in to the admin.

## Project layout

```
backend/   Django project (config/) and apps: accounts, farms, crops, planner, diary
frontend/  Next.js app router pages under src/app, shared UI in src/components
docker-compose.yml  PostgreSQL + pgvector
```

## Next: stage 2

- Leaf disease classifier: MobileNetV3 fine-tuned on PlantVillage + PlantDoc
  (trained on Colab/Kaggle), served from Django, with an "unsure" threshold and
  inspection history.
- RAG assistant: PyMuPDF extraction, multilingual-e5-small embeddings in
  pgvector, Gemini for answers with citations, read-only farm tools, and
  confirmation before any record changes.

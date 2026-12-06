# ScrimSync-Elarcosa-JohnJassim-G1

**ScrimSync** is a centralized esports team management and practice match (scrimmage) scheduling web platform built with Django. It streamlines squad roster coordination, player join requests, and conflict-free scrimmage matchmaking across Competitive Players, Team Managers, Tournament Organizers, and System Administrators.

---

## Core Feature: Team Roster Management & Scrimmage Matchmaking

The ScrimSync vertical slice delivers hardened squad management and scrimmage scheduling inside `apps/scrims/`:

* **Team Roster Management & Squad Join Requests:**
  * **Team Managers** can create, edit, and delete esports squads (`Team`), assign active roster members, and approve/decline incoming squad join requests (`TeamJoinRequest`).
  * **Competitive Players** can browse registered squads, submit join requests with an optional role/rank note, and track their active squad memberships (enforcing one active squad per game title).
* **Hardened Scrimmage Scheduling & Matchmaking:**
  * **Team Managers** can post open scrimmage challenges (`Scrimmage`) specifying their host squad, future date/time, server region, and match notes.
  * **Validation & Business Rules:** Prevents scheduling scrimmages in the past and enforces a **2-hour conflict detection window** for both hosting and challenging squads.
  * **Security & Data Integrity:** View-level `LoginRequiredMixin` and `UserPassesTestMixin` role/ownership checks, `POST`-only mutations with CSRF protection, atomic database transactions (`transaction.atomic()`), and custom `404` / `500` error pages.

---

## Tech Stack

* **Backend:** Python 3.12, Django 6.1
* **Database:** SQLite by default (no setup needed); PostgreSQL is optional
* **Frontend:** Django Templates, Bootstrap 5
* **Documentation:** `docs/ScrimSync-Elarcosa-JohnJassim-G1-PD3.pdf`

---

## Setup and Run

These steps work from a fresh clone. No database server or secret files are needed beyond the `.env` you create in step 4.

Windows (PowerShell). On macOS or Linux, use `source venv/bin/activate` and `cp .env.example .env` instead.

1. **Clone the repository and open the folder:**
   ```powershell
   git clone https://github.com/Jazzioh/ScrimSync-Elarcosa-JohnJassim-G1.git
   cd ScrimSync-Elarcosa-JohnJassim-G1
   git checkout main
   ```
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```
3. **Install the dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **Create your `.env` file:**
   ```powershell
   Copy-Item .env.example .env
   ```
5. **Set `SECRET_KEY`.** Generate a key, then paste it after `SECRET_KEY=` in `.env`:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```
6. **Create the database tables.** A local SQLite file (`db.sqlite3`) is created automatically:
   ```powershell
   python manage.py migrate
   ```
7. **Optional: create an admin account:**
   ```powershell
   python manage.py createsuperuser
   ```
8. **Start the server** and open http://127.0.0.1:8000/
   ```powershell
   python manage.py runserver
   ```

To use PostgreSQL instead of SQLite, fill in `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` in `.env`. Leave them empty to keep using SQLite.

---

## Running the Tests

1. Activate the virtual environment (step 2 above).
2. Make sure `.env` exists with `SECRET_KEY` set (steps 4 and 5 above).
3. Run:
   ```powershell
   python manage.py test
   ```

Expected result: **12 tests run, all passing (OK).** The tests use a temporary in-memory SQLite database, so no database setup is needed.

Test coverage for the scrims app:
- Login required for scrim pages
- Valid and invalid scrim creation (past dates, 2-hour conflicts)
- Opponent validation when accepting a challenge
- Blocked edit/delete of another manager's scrim (403)
- Role-based access (players blocked from manager pages)
- Invalid IDs return 404
- Join-request rules and avatar upload validation
- Marking an accepted scrim as completed with a result
- Roster member removal and scrim/team filtering

---

## Deployment

**Live site:** [https://scrimsync-elarcosa-johnjassim-g1.onrender.com](https://scrimsync-elarcosa-johnjassim-g1.onrender.com)

**Repository:** https://github.com/Jazzioh/ScrimSync-Elarcosa-JohnJassim-G1

The site runs on Render (web service) with a hosted PostgreSQL database on Supabase. It is deployed from the `main` branch.

### Test accounts

All demo accounts use the same test password: `ScrimDemo2026!`

| Role | Username |
|---|---|
| System Admin | `demo_admin` |
| Team Manager | `demo_manager` (also `demo_manager2`) |
| Competitive Player | `demo_player` |
| Tournament Organizer | `demo_organizer` |

These are test accounts for demonstration only.

### Deployment steps

1. **Database:** create a Supabase project and copy the Session pooler connection details (host, port, user, database, password).
2. **Web service:** on Render, create a Web Service from this repository, branch `main`.
   - Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
   - Start command: `gunicorn config.wsgi:application`
3. **Environment variables** (set in Render, never committed):
   - `SECRET_KEY`: a long random value
   - `DEBUG`: `False`
   - `DJANGO_SETTINGS_MODULE`: `config.settings.production`
   - `ALLOWED_HOSTS`: `scrimsync-elarcosa-johnjassim-g1.onrender.com`
   - `CSRF_TRUSTED_ORIGINS`: `https://scrimsync-elarcosa-johnjassim-g1.onrender.com`
   - `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_SSLMODE`: the Supabase values (`DB_SSLMODE=require`)
4. **Load demo data:** run `python manage.py seed_demo` from your own computer, with `.env` set to the hosted Supabase database values. This writes the demo data to the live database. It is safe to run more than once.
5. **Check:** open the live link in a private window, log in with each test account, and confirm the core feature works.
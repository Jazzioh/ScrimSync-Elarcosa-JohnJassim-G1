# ScrimSync-Elarcosa-JohnJassim-G1

**ScrimSync** is a centralized esports team management and practice match (scrimmage) scheduling web platform built with Django and Supabase PostgreSQL. It streamlines squad roster coordination, player join requests, conflict-free scrimmage matchmaking, and tournament brackets across Competitive Players, Team Managers, Tournament Organizers, and System Administrators.

---

## Core Feature: Team Roster Management & Scrimmage Matchmaking

The ScrimSync vertical slice delivers hardened squad management, scrimmage scheduling, and tournament operations inside `apps/scrims/`:

- **Team Roster Management & Squad Join Requests:**
  - **Team Managers** can create, edit, and delete esports squads (`Team`), assign active roster members, and approve/decline incoming squad join requests (`TeamJoinRequest`).
  - **Competitive Players** can browse registered squads, submit join requests with an optional role/rank note, and track their active squad memberships (enforcing one active squad per game title).
- **Hardened Scrimmage Scheduling & Matchmaking:**
  - **Team Managers** can post open scrimmage challenges (`Scrimmage`) specifying their host squad, future date/time, server region, and match notes.
  - **Validation & Business Rules:** Prevents scheduling scrimmages in the past and enforces a **2-hour conflict detection window** for both hosting and challenging squads.
- **Tournament Operations & Bracket Generation:**
  - **Tournament Organizers** can host tournaments with configurable team slot caps (`max_teams`), approve/reject squad registration applications, send direct invitations to eligible squads, auto-generate Round 1 brackets, and approve official match scores.
- **Security & Data Integrity:**
  - View-level `LoginRequiredMixin` and `UserPassesTestMixin` role/ownership checks, `POST`-only mutations with CSRF protection, atomic database transactions (`transaction.atomic()`), and custom `404` / `500` error pages.

---

## Tech Stack

- **Backend:** Python 3.12, Django 6.x
- **Database:** PostgreSQL (Supabase) / SQLite local fallback
- **Frontend:** Django Templates, Custom EWC Broadcast CSS/JS (`static/css/ewc.css`, `static/js/ewc.js`)
- **Documentation:** `docs/ScrimSync-Elarcosa-JohnJassim-G1-PD3.pdf`, `docs/ScrimSync-Elarcosa-JohnJassim-G1-Progress.pdf`

---

## Local Setup & Installation

1. **Clone the repository and switch to `develop`:**
   ```powershell
   git clone [https://github.com/Jazzioh/ScrimSync-Elarcosa-JohnJassim-G1.git](https://github.com/Jazzioh/ScrimSync-Elarcosa-JohnJassim-G1.git)
   cd ScrimSync-Elarcosa-JohnJassim-G1
   git checkout develop
   ```

2. **Create and activate the virtual environment:**
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Create `.env` in the project root with your own database credentials:**
   ```env
   SECRET_KEY=your-secret-key
   DEBUG=True
   ALLOWED_HOSTS=127.0.0.1,localhost

   DB_NAME=postgres
   DB_USER=postgres
   DB_PASSWORD=your_database_password
   DB_HOST=your_database_host
   DB_PORT=5432
   ```

5. **Run migrations and start the development server:**
   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   python manage.py runserver
   ```
   *(Additional Player, Team Manager, and Tournament Organizer accounts can be created at `/accounts/register/`.)*

---

## Running the Tests

1. Activate the virtual environment:
   ```powershell
   venv\Scripts\activate
   ```
2. Make sure `.env` exists in the project root with `SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `DB_HOST` set. The tests use an in-memory SQLite database, so no live Postgres connection is needed, but the settings still load these values.
3. Run:
   ```powershell
   python manage.py test
   ```

Expected result: 12 tests run, all passing.

Test coverage for the scrims app:
- Login required for scrim pages
- Valid and invalid scrim creation (past dates, 2-hour conflicts)
- Opponent validation when accepting a challenge
- Blocked edit/delete of another manager's scrim (403)
- Role-based access (players blocked from manager pages)
- Invalid IDs return 404
- Join-request rules and avatar upload validation
- Tournament slot caps, registration approvals, and bracket generation
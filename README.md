# BloodConnect 2.0 — Smart Blood Inventory and Donor Management System

**Tagline:** *Connecting Donors, Blood Banks and Hospitals.*

**BloodConnect 2.0** is a first-year Information Technology **Engineering Design & Innovation (EDI)** project developed by a team of five students at **Vishwakarma Institute of Technology (VIT), Pune**.

> **Educational Prototype Disclaimer:** Physical blood collection, infectious disease screening, cross-matching, storage, and distribution are handled **exclusively by licensed blood banks and qualified medical professionals**. This software uses 100% synthetic demonstration data and is **not** intended for clinical use or real emergencies.

---

## 1. Problem Statement

The platform addresses three major coordination challenges:

1. **Difficulty finding available blood during emergencies** — without a unified visibility layer, hospitals and families spend valuable time contacting facilities individually.
2. **Lack of centralized blood inventory information** — blood banks maintain separate stock records with varying update schedules.
3. **Lack of donor engagement and recognition** — voluntary donors rarely receive clear, verifiable appreciation records for completed donations.

---

## 2. Project Objectives & Core Features

- **Public Homepage & Search:** Live SQLite-backed platform counters (labeled as seeded demo data), blood group inventory snapshot, FAQ, contact form, Leaflet.js partner blood bank map, and privacy-safe public search.
- **Four Role-Based Portals:** Separate authenticated portals for **Donors**, **Blood Banks**, **Hospitals**, and **Administrators**.
  - Donors can register publicly.
  - Blood banks and hospitals submit institutional applications that require **Administrator approval**.
  - Administrators cannot register publicly.
- **Smart Two-Level Blood Search (Explainable Rule-Based Ranking):**
  - **Level 1:** Searches approved blood bank inventories matching the exact blood group and component type, prioritizing locality proximity, stock availability, and freshness.
  - **Level 2:** If sufficient stock is unavailable, runs an explainable rule-based ranking over **opted-in, available** donors (exact blood group match, locality, availability confirmation freshness, explicit consent).
  - Never uses AI claims, never automatically substitutes blood groups, and never performs clinical transfusion compatibility matching.
- **LifeCredits Recognition System:**
  - Issues **100 non-monetary LifeCredits** exactly once per independently verified completed donation.
  - Protected by database `UNIQUE` constraints and atomic SQLAlchemy transactions.
  - Includes a digital wallet, transaction history, and downloadable/printable appreciation certificate.
  - Strictly non-monetary (no cash, vouchers, discounts, guaranteed supply, leaderboards, or streaks).
- **Separate Donation Verification & Inventory Operations:** Verifying a completed donation does **not** automatically add units to available inventory before required laboratory testing and professional approval.
- **Atomic Inventory & Request Workflow:** Prevents negative stock and over-allocation. Tracks requests through `Pending → Under Review → Approved → Reserved → Fulfilled` (plus `Rejected` / `Cancelled` with automatic stock release).
- **In-App Notification System:** Unread badge count, dropdown summary, mark-as-read, mark-all-as-read, and history.
- **Administrator Analytics Dashboard:** Live Chart.js charts backed by `/admin/api/analytics`, user suspension/activation, institution approval workflow, audit logs, and CSV report export.

---

## 3. Technology Stack

| Layer | Technology |
| --- | --- |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Template Engine | Jinja2 |
| Backend | Python Flask 3.x |
| Database | SQLite |
| ORM | Flask-SQLAlchemy |
| Authentication | Flask-Login + Werkzeug password hashing |
| CSRF Protection | Flask-WTF |
| Charts | Chart.js |
| Icons | Lucide Icons |
| Maps | Leaflet.js + OpenStreetMap |
| Testing | pytest |

---

## 4. Folder Structure

```text
Blood_Connect/
├── app.py
├── config.py
├── extensions.py
├── models.py
├── seed.py
├── requirements.txt
├── README.md
├── .env.example
├── .gitignore
├── instance/
│   └── bloodconnect.db
├── routes/
│   ├── __init__.py
│   ├── auth.py
│   ├── public.py
│   ├── donor.py
│   ├── blood_bank.py
│   ├── hospital.py
│   ├── admin.py
│   └── notifications.py
├── services/
│   ├── __init__.py
│   ├── matching_service.py
│   ├── inventory_service.py
│   ├── credit_service.py
│   └── notification_service.py
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── find_blood.html
│   ├── about.html
│   ├── contact.html
│   ├── notifications.html
│   ├── auth/
│   │   ├── login.html
│   │   └── register.html
│   ├── donor/
│   │   ├── dashboard.html
│   │   ├── profile.html
│   │   ├── requests.html
│   │   ├── donations.html
│   │   ├── lifecredits.html
│   │   └── certificate.html
│   ├── blood_bank/
│   │   ├── dashboard.html
│   │   ├── inventory.html
│   │   ├── donations.html
│   │   └── requests.html
│   ├── hospital/
│   │   ├── dashboard.html
│   │   ├── search.html
│   │   ├── create_request.html
│   │   └── requests.html
│   ├── admin/
│   │   ├── dashboard.html
│   │   ├── users.html
│   │   ├── institutions.html
│   │   ├── inventory.html
│   │   └── reports.html
│   ├── components/
│   │   ├── navbar.html
│   │   ├── sidebar.html
│   │   └── footer.html
│   └── errors/
│       ├── 403.html
│       ├── 404.html
│       └── 500.html
├── static/
│   ├── css/
│   │   ├── style.css
│   │   ├── dashboard.css
│   │   └── responsive.css
│   ├── js/
│   │   ├── main.js
│   │   ├── dashboard.js
│   │   ├── charts.js
│   │   └── notifications.js
│   └── images/
│       └── hero-illustration.svg
└── tests/
    ├── test_auth.py
    ├── test_inventory.py
    ├── test_requests.py
    └── test_credits.py
```

---

## 5. Database Relationships

Key relational tables in SQLite (`models.py`):

- `users` (1-to-1) ↔ `donor_profiles`, `blood_banks`, `hospitals`
- `users` (1-to-many) ↔ `notifications`, `audit_logs`
- `blood_banks` (1-to-many) ↔ `blood_inventory`, `donations`, `blood_requests`
- `donor_profiles` (1-to-many) ↔ `donations`, `donor_responses`, `credit_transactions`
- `donations` (1-to-1 with `UNIQUE(donation_id)`) ↔ `credit_transactions` (prevents duplicate LifeCredits)
- `blood_requests` (1-to-many) ↔ `inventory_reservations`, `donor_responses` (`UNIQUE(donor_id, request_id)`)
- `blood_inventory` (1-to-many) ↔ `inventory_reservations` (`CHECK(available_units >= 0)`, `CHECK(reserved_units >= 0)`)
- `contact_messages` — persists public contact form inquiries locally.

---

## 6. Installation & Running Locally

### macOS / Linux

```bash
cd Blood_Connect
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python seed.py
python app.py
```

### Windows (PowerShell)

```powershell
cd Blood_Connect
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python seed.py
python app.py
```

Then open **http://127.0.0.1:5000** in your browser.

`seed.py` is **idempotent** — running it multiple times will not create duplicate records.

---

## 7. Demonstration Login Credentials

> **WARNING:** These accounts use the reserved `example.com` domain and exist **solely for educational demonstration**. Do **NOT** use them in production.

| Role | Email | Password |
| --- | --- | --- |
| **Administrator** | `admin@example.com` | `Admin@Demo2026` |
| **Donor** | `donor@example.com` | `Donor@Demo2026` |
| **Blood Bank** | `bloodbank@example.com` | `Bank@Demo2026` |
| **Hospital** | `hospital@example.com` | `Hospital@Demo2026` |

Additional pending institutions ready for testing the admin approval flow:
- Pending Blood Bank: `pimpri.bank@example.com` (same password as demo blood bank)
- Pending Hospital: `chinchwad.hospital@example.com` (same password as demo hospital)

---

## 8. Running Automated Tests

```bash
.venv/bin/python -m pytest -v
```

Test coverage includes:
- `tests/test_auth.py` — Donor registration, duplicate email prevention, admin public registration block, invalid login, role-based access control, institutional approval workflow, and login rate limiting.
- `tests/test_inventory.py` — Inventory creation, expiry date validation, and negative stock prevention.
- `tests/test_requests.py` — Reservation, fulfillment, cancellation stock release, Smart Two-Level Search, privacy-safe donor ranking, and duplicate notification prevention.
- `tests/test_credits.py` — Atomic donation verification, single LifeCredits issuance, separation from inventory stock, and repeatable seeding.

---

## 9. Deployment Guide (Free Render + Supabase PostgreSQL)

**Important:** **GitHub Pages** only hosts static HTML/CSS/JavaScript files and **cannot execute a Python Flask backend or database**.

BloodConnect 2.0 supports **SQLite locally** (default when `DATABASE_URL` is unset) and **PostgreSQL on Supabase** (automatically enabled when `DATABASE_URL` is set, with SSL enforced).

### Step 1: Create a Free Supabase Database
1. Sign up at [supabase.com](https://supabase.com) and create a new project.
2. Click **Connect** → choose **Session pooler** (recommended IPv4 URL for Render's free tier, port `5432`) and copy the URI.
3. Replace `[YOUR-PASSWORD]` with your Supabase database password (URL-encode special characters like `@`, `#`, `:`).

### Step 2: Deploy on Render
1. Push your latest commits to GitHub (`.env` and `instance/bloodconnect.db` are ignored by `.gitignore`).
2. Create a **New Web Service** on [render.com](https://render.com) connected to your GitHub repo.
3. Verify these exact settings:
   - **Root Directory:** *(leave **blank** — `requirements.txt` is in the repository root!)*
   - **Runtime:** Python 3 (`3.11.11`, pinned in `.python-version` and `render.yaml`)
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `python seed.py && gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
4. Add **Environment Variables**:
   - `SECRET_KEY` = *(long random string)*
   - `DATABASE_URL` = *(your Supabase Session Pooler URI with `sslmode=require`)*
   - `FLASK_DEBUG` = `0`
   - `SESSION_COOKIE_SECURE` = `1`
   - `SEED_DEMO_DATA` = `1` *(set to `0` if you only want empty tables created)*
5. Click **Create Web Service**. Tables are automatically created via `db.create_all()` on startup (or manually via `flask init-db`).

> Always keep `.env`, passwords, and database files out of GitHub.

---

## 10. Limitations & Future Scope

**Current Limitations**
- SQLite is suited for educational demonstrations and light concurrency; production systems should use PostgreSQL.
- Login rate limiting uses in-memory storage (resets on restart).
- SMS and external email gateways are not wired in the prototype (in-app notifications are active).
- All seeded data is synthetic.

**Future Enhancements**
- PostgreSQL + Redis-backed rate limiting & background task queue.
- Optional verified SMS/email alerts for opted-in donors.
- Integration with authorized national blood bank APIs (such as e-RaktKosh) where legally permitted.
- PDF certificate rendering with QR code verification.

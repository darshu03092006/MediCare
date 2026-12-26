# MediCare – AI-Powered Smart Hospital Appointment Booking and Management System

A full-stack hospital appointment and management platform built using Python Flask, MySQL, JavaScript, Docker and DevOps automation.

## Project Overview

MediCare helps patients book appointments, track live queues, receive notifications and access prescriptions. Doctors can manage appointments and patient queues, while administrators can monitor hospital operations through analytics and dashboards.

The project also includes rule-based doctor recommendations, a hospital assistant, automated testing, CI pipelines and infrastructure monitoring using Prometheus and Grafana.

**Technology:** Python, Flask, MySQL, HTML, CSS, JavaScript, Docker, GitHub Actions, Prometheus and Grafana.

**Purpose:** Academic BTech Computer Science project using synthetic demonstration data. Not intended for real clinical use.

## Features
Patient, doctor and admin dashboards; booking; waitlist; prescriptions (PDF); feedback; rule-based recommendations;
live token queue; notifications; rule-based assistant; analytics with CSV export; DevOps dashboard; Prometheus and Grafana.

## Architecture
```mermaid
flowchart LR
  Browser -->|HTTP and Socket.IO| Flask
  Flask --> MySQL
  Flask --> Worker[Background thread: reminders and email]
  Worker --> SMTP[SMTP, optional]
  Prometheus -->|/metrics| Flask
  Grafana --> Prometheus
```
```mermaid
erDiagram
  users ||--o| doctors : is
  doctors ||--o{ appointment_slots : offers
  users ||--o{ appointments : books
  appointment_slots ||--o{ appointments : used_by
  doctors ||--o{ waitlist_entries : has
  appointments ||--o| prescriptions : has
  prescriptions ||--o{ prescription_items : contains
  appointments ||--o| feedback : receives
  doctors ||--o{ queue_state : runs
  appointments ||--o{ queue_events : history
  users ||--o{ notifications : receives
```

## Setup on Windows (VS Code, PowerShell)
Extract the ZIP and open the `MediCare` folder in VS Code (Terminal, New Terminal).

**New database only**, in MySQL:
```sql
CREATE DATABASE medicare;
CREATE USER 'medicare'@'localhost' IDENTIFIED BY 'YourPassword123';
GRANT ALL ON medicare.* TO 'medicare'@'localhost';
```
**Existing database:** back it up first, and copy your old `.env` into this folder. Then:
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env                 # NEW setups only, then edit it
flask --app run db stamp --purge base       # resets only the migration bookmark, not your data
flask --app run db upgrade                  # creates missing tables only
python seed.py                              # adds demo data only if there are no users
python run.py                               # http://127.0.0.1:5000
```
Use the `migrations` folder from this ZIP, not an older one. `db upgrade` creates missing tables; it does not alter existing ones.
For a future model change, run `flask --app run db migrate` and review the new file before upgrading.

## Demo logins (local only; change before any real use)
Password `Demo@123`: admin@demo.com, doctor1@demo.com, patient1@demo.com.
(Existing databases keep their own accounts and passwords.)

## Demo script
1. Doctor: add slots for today, starting a few minutes from now.
2. Patient (private window): book one, open Assistant and ask "My queue token".
3. Doctor: Call next, then Mark completed, and add a prescription.
4. Patient: open Notifications, download the PDF, rate the visit.
5. Admin: open Analytics and DevOps.

## Optional settings (`.env`)
- Email: `MAIL_SERVER`, `MAIL_USERNAME`, `MAIL_PASSWORD`, `MAIL_SENDER` (STARTTLS, port 587). Without them, notifications stay in the app. Failed mail is tried 3 times.
- `HOSPITAL_INFO`: hours and contact text the assistant may quote.
- `GITHUB_REPO=owner/name` (plus `GITHUB_TOKEN` if private): CI status.
- `REDIS_URL`: shows Redis status only; the app does not need Redis.

## Testing
```powershell
python -m pytest --cov=app --cov-report=xml --junitxml=test-results.xml
```
This also fills in the test status and coverage on the DevOps page.

## Docker and monitoring (Docker Desktop, Compose 2.23.1 or newer)
Set `SECRET_KEY`, `DB_PASSWORD` (letters and digits), `METRICS_TOKEN` and `GRAFANA_PASSWORD` in `.env`, stop `python run.py`, then:
```powershell
docker compose --profile monitoring up --build -d
```
App: port 5000. Prometheus: http://127.0.0.1:9090. Grafana: http://127.0.0.1:3000 (user `admin`), dashboard "MediCare".
Docker uses its own new database, not the MySQL on your PC.

## GitHub Actions
```powershell
git add .
git commit -m "MediCare final"
git push
```

## Limitations
- Real SMTP email delivery has not been tested.
- No Celery: one background thread handles reminders and email. Run one app process only.
- Reminders and emails run only while the app is running.
- The assistant uses keyword matching; it keeps no chat history and does not use an external AI API.
- Analytics loads records into memory, which is suitable for demonstration-sized datasets.
- No revenue analytics because payment processing is not implemented.
- Request counters reset when the application restarts.
- Password reset, MFA and login rate limiting are not implemented.
- The GitHub Actions security audit currently excludes one specific Pillow vulnerability advisory pending an updated dependency.

## Common errors
- "running scripts is disabled": `Set-ExecutionPolicy -Scope Process RemoteSigned`
- MySQL "Access denied": check the password in `DATABASE_URL`.
- "Can't connect": start the MySQL service in services.msc.

## Project Repository

GitHub: https://github.com/darshu03092006/MediCare

**Repository visibility:** Private

To access the source code, the repository owner must grant collaborator access.

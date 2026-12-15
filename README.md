# 🎟️ EventPulse — Event & Workshop Registration System

A modern, full-stack, enterprise-grade **Event & Workshop Registration System** built with Python Flask, SQLite/MySQL, HTML5, CSS3, and JavaScript, designed for university academic project evaluation and real-world event operations.

---

## 🚀 Key Features Implemented

### 🛡️ 1. Secure Authentication & Role-Based Access Control (RBAC)
- **Role Separation**: Distinct interfaces and capabilities for **Students** and **Administrators**.
- **Password Hashing**: Secure PBKDF2-SHA256 password hashing via Werkzeug security.
- **Session & API Protection**: `@login_required` and `@admin_required` decorators protect administrative operations (Event CRUD, manifest deletion, data reset, CSV export).
- **Default Demonstration Credentials**:
  - **Administrator**: `admin@eventpulse.edu` / `Admin@123`
  - **Student**: `student@eventpulse.edu` / `Student@123`
  - *(1-Click Quick Demo login buttons are provided on the login modal for instant academic grading).*

### ⚡ 2. Concurrency Control & Overbooking Prevention
- **Database Transactions (`BEGIN IMMEDIATE`)**: Prevents race conditions and overbooking when multiple students attempt to register simultaneously for the last remaining seat.
- **Atomic Capacity Checks**: Validates available seat threshold inside the transaction before committing registrations.
- **Tested with Automated Concurrency Test**: Simulates 5 simultaneous threads competing for 1 remaining seat; verifies 1 succeeds and 4 are cleanly rejected.

### 📱 3. Digital QR Tickets & Gate Attendance Station
- **Unique Ticket Code Generation**: Every registration generates a unique ticket code (`TKT-XXXXXXXX`).
- **QR Code Generation**: Automatically creates high-resolution QR admission code images.
- **Digital Admission Pass Modal**: View, download, or print official passes with event details, venue, time, and QR code.
- **Gate Check-In Station**: Administrators can scan or enter ticket codes for real-time validation. Prevents duplicate check-ins and detects cancelled tickets.

### ⏳ 4. Smart Waitlist Management & Automatic Promotion
- **FIFO Waiting List**: When an event reaches full capacity, students can join the waiting list with a real-time queue position indicator.
- **Automatic Seat Promotion**: When an attendee cancels, the system automatically allocates the freed seat to the next eligible student on the waitlist, generates their ticket and QR pass, and notifies them.
- **Automatic Seat Restoration**: If no one is waiting, the available capacity counter is restored.

### 📊 5. Comprehensive Analytics Dashboard
- **Key Performance Indicators (KPIs)**: Total Events, Active Registrations, Attendance Check-In Rate (%), Total Revenue, Cancelled Registrations, and Waitlisted Count.
- **Visual Charts**:
  - *Capacity vs Registered vs Checked-In* (Bar Chart).
  - *Registrations by Domain / Category* (Doughnut Chart).
- **Live Activity Feed**: Real-time log of recent bookings and ticket issuances.
- **CSV Export**: One-click download of participant manifests.

### 📜 6. PDF Certificate Generation & Real-Time Verification
- **Automated ReportLab Engine**: Generates professional, landscape PDF certificates of completion with institution branding (*EventPulse University & Research Institute*), student name, workshop title, date, unique credential ID (`CERT-XXXXXXXX`), embedded verification QR code, and official signature.
- **Strict Eligibility Enforcement**: Certificates can **only** be generated and downloaded by attendees who were physically verified and marked as `Checked-In` at the event gate. Unattended, registered, or cancelled registrations are rejected with a clear eligibility prompt on both backend and frontend.
- **Student Dashboard Integration**: Dedicated "My Certificates" section within the student portal displaying earned certificates, credential IDs, and one-click PDF downloads.
- **Access Control & Ownership Protection**: Backend download endpoint enforces strict ownership checks (students can only download their own certificates; unauthorized requests receive 403 Forbidden).
- **Public Credential Verification Portal**: Anyone can verify certificate authenticity by entering or scanning the certificate QR code pointing to `/api/certificates/verify/<cert_code>`.

### 📧 7. Automated Email Notification System & In-App Alerts
- **Transactional Notifications**: Dispatches automated email notifications upon successful registration, waitlist entry, waitlist auto-promotion to confirmed attendee, registration cancellation, event reschedule notifications, and certificate issuance (with PDF attachment).
- **Automated Event Reminder System**: Scheduled workshop reminders for upcoming events (`/api/events/<event_id>/reminders` and `/api/reminders/send-upcoming`), filtering out cancelled events and attendees, with duplicate delivery suppression.
- **In-App Notification Center**: Bell icon in the top navigation bar with unread indicator and interactive modal displaying real-time alerts, waitlist promotions, and certificate notifications for logged-in students.
- **Duplicate Suppression & Resilient SMTP**: Enforces a 5-minute duplicate suppression window to prevent redundant notifications. Includes safe SMTP failure fallback logging.
- **Secure Environment Configuration**: SMTP credentials (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `EMAIL_ENABLED`, `REMINDER_HOURS_AHEAD`) are managed via environment variables. A template is provided in `.env.example`.
- **Safe Fallback Mode**: When `EMAIL_ENABLED=0` (default testing and evaluation mode), all notification payloads are logged securely to the `notifications` database table and server logs without attempting external network calls.

### 🎯 8. Rule-Based Event Recommendation Engine
- **Interest-Driven Recommendations**: Students can customize their learning goals with an interactive topic selector (AI, Web Development, Cloud, Cybersecurity, Design, etc.).
- **Dual-Signal Scoring**: Matches both user-selected preferences and past event registration history while giving priority boosts to workshops with open seats and top attendee ratings.
- **Clear Rationales**: Every recommendation presents a clear, human-readable rationale badge (e.g., *"Matches your interest in Artificial Intelligence"*, *"Because you attended Full-Stack workshops"*, *"Filling fast: only 4 seats remaining!"*).
- **Duplicate Suppression**: Automatically excludes events for which the student is already enrolled.

### ⭐ 9. Post-Event Feedback & Rating System
- **Verified Attendee Reviews**: Only registered students who checked into the workshop (or attended completed sessions) can submit feedback.
- **Duplicate Prevention**: Strictly prevents duplicate review submissions by verifying attendee email and user ID in the database and API.
- **Interactive Star Rating & Comments**: 5-star interactive rating widget with written student reviews.
- **Live Star Ratings on Event Cards**: Displays average rating and review counts on workshop cards (e.g., `★ 4.8 (3 reviews)`).
- **Administrator Feedback Dashboard**: Displays global satisfaction metrics, top-rated workshop leaderboards, and a live student review feed.

### 📅 10. Interactive Event Calendar
- **Monthly Calendar Grid**: Full-month calendar view with weekday headers, previous/next month overflow days, and today indicator.
- **Discipline-Specific Event Chips**: Category-color-coded event badges showing time, title, and seat capacity status (🟢 Available / 🔴 Full).
- **Live Navigation & Filtering**: Browse any month/year (`< Today >`) and filter workshops by discipline category in real time.
- **One-Click Workshop Popover**: Clicking any calendar event chip opens a details modal with complete workshop information and a direct 1-click "Register" or "Join Waitlist" action.

### 🔀 11. Smart Event Switching & Semaphore Synchronization
- **OS Semaphore Resource Pool (`threading.Semaphore`)**: Manages per-event available seats as counting semaphore permits at the OS thread layer, throttling thread admission without redundant database contention.
- **Atomic Two-Tier Synchronization (Defense-in-Depth)**: Coordinates in-memory semaphore permits with persistent SQLite `BEGIN IMMEDIATE` transaction locking. SQLite remains the authoritative gatekeeper across processes.
- **Atomic Event Switching (`POST /api/registrations/<id>/switch`)**: Allows confirmed attendees to transfer their registration to another workshop in a single atomic transaction. The source seat is released only after the destination seat is guaranteed; if the destination is full or any step fails, the original registration is 100% preserved.
- **Waitlist-Aware Seat Release**: When a student switches out of a full workshop with a waiting list, the released seat is immediately transferred to the next waiting student in FIFO order; external competitors cannot swoop in and steal the seat.
- **Live Seat Availability Badges**: Events dynamically present `Available`, `Filling Fast` (≤ 3 seats remaining or ≥ 75% capacity), and `Full` statuses. Available seat counters are guaranteed non-negative at all times.
- **Switch Confirmation Modal**: Interactive UI modal (`#modal-switch-event`) presenting source registration details, live destination workshop availability, and atomic transfer safeguards.

---

## 🛠️ Tech Stack & Database Architecture

- **Backend**: Python 3.13, Flask, Werkzeug Security, ReportLab, SQLite (default) and MySQL dual-database compatibility.
- **Frontend**: Vanilla JavaScript (ES6+), Modern Responsive CSS3 (Glassmorphic dark UI, Flexbox, CSS Grid), Chart.js, FontAwesome 6.
- **Concurrency & Synchronization**: Python `threading.Semaphore` + `threading.Lock` + SQLite `BEGIN IMMEDIATE` transaction locking.
- **QR Engine**: Python `qrcode` + `Pillow`.
- **Certificate Engine**: Python `reportlab` with dynamic PDF canvas rendering.
- **Testing**: Pytest test suite with 38 automated tests covering authentication, RBAC, concurrency, QR tickets, waitlist auto-promotion, PDF certificates, email notifications, reminder scheduling, duplicate suppression, recommendation ranking, feedback eligibility, duplicate prevention, calendar endpoints, semaphore permits consistency, and atomic event switching.

---

## 💾 Database Schema

The database supports both SQLite and MySQL seamlessly:

1. `events`: Stores workshop details, schedule, venue, capacity, pricing, and status.
2. `users`: Stores registered students and administrators with password hashes and interests.
3. `registrations`: Stores attendee bookings, pass types, unique `ticket_code`, `qr_code_path`, and `checked_in_at` timestamps.
4. `waitlist`: Stores waiting list entries with FIFO ordering (`created_at`) and promotion timestamps.
5. `feedback`: Stores post-event student ratings (1-5 stars) and reviews.
6. `certificates`: Stores generated certificate metadata and verification codes.
7. `notifications`: Stores transaction and event notification logs.

---

## 📁 Project Directory Structure

```text
Event_Workshop_Registration_System/
├── backend/
│   ├── app.py                 # Flask server, route controllers, session handling, RBAC decorators
│   ├── db_config.py           # Dual-database connectivity layer (SQLite & MySQL compatible)
│   ├── registration.py        # Core event engine: atomic registrations, event switching, waitlist FIFO, KPIs
│   ├── semaphore_service.py   # OS-level counting semaphore resource pool management & lifecycle
│   ├── certificate_service.py # ReportLab PDF canvas engine, check-in validation, QR verification
│   └── email_service.py       # Notification dispatcher, duplicate suppression, reminder scheduler
├── database/
│   ├── event_registration.db  # Primary production SQLite database instance
│   └── schema.sql             # SQL schema definitions (events, users, registrations, waitlist, etc.)
├── frontend/
│   ├── index.html             # Single-page web dashboard with 11 interactive modal dialogs
│   ├── script.js              # Vanilla JS frontend controller, state management, API client
│   ├── style.css              # Custom responsive glassmorphic dark theme (CSS Grid & Flexbox)
│   ├── certificates/          # Saved PDF certificate outputs (e.g., CERT-XXXXXXXX.pdf)
│   └── qrcodes/               # Generated high-resolution QR admission code images
├── tests/
│   └── test_registration.py   # Complete Pytest test suite (38 automated unit & integration tests)
├── documentation/             # Project requirements, architecture notes, and specifications
├── .env.example               # Template environment configuration file
├── pytest.ini                 # Pytest configuration and isolation settings
├── requirements.txt           # Python application dependencies
└── README.md                  # Comprehensive project documentation
```

---

## ⚙️ Environment Variables

The application is configured using environment variables. A template is provided in `.env.example`:

| Variable | Default Value | Description |
| :--- | :--- | :--- |
| `SECRET_KEY` | `eventpulse-secret-key-2026` | Flask session encryption key. |
| `PORT` | `5000` | Port on which the Flask server runs. |
| `DB_TYPE` | `sqlite` | Database engine selector (`sqlite` or `mysql`). |
| `DB_HOST` | `localhost` | MySQL host (used when `DB_TYPE=mysql`). |
| `DB_PORT` | `3306` | MySQL port (used when `DB_TYPE=mysql`). |
| `DB_USER` | `root` | MySQL user (used when `DB_TYPE=mysql`). |
| `DB_PASSWORD` | `password` | MySQL password (used when `DB_TYPE=mysql`). |
| `DB_NAME` | `event_registration` | MySQL database name. |
| `EMAIL_ENABLED`| `0` | Email mode: `0` = safe audit logging to DB (default); `1` = live SMTP transmission. |
| `SMTP_HOST` | `smtp.gmail.com` | Outgoing SMTP server address. |
| `SMTP_PORT` | `587` | SMTP port (typically 587 for TLS or 465 for SSL). |
| `SMTP_USER` | `organizer@eventpulse.edu`| SMTP authentication username. |
| `SMTP_PASS` | `app_password_here` | SMTP application password. |
| `REMINDER_HOURS_AHEAD` | `24` | Default forward window for upcoming event reminder scan. |

---

## 💾 Database Configuration

The application features dual-database compatibility:

### 1. SQLite (Default)
Out of the box, `DB_TYPE=sqlite`. The database file is located at `database/event_registration.db`. Zero setup is required. Concurrency control uses SQLite `BEGIN IMMEDIATE` transactions to prevent race conditions.

### 2. MySQL (Enterprise Mode)
To switch to MySQL:
1. Ensure MySQL server is running.
2. Create the database and tables using `database/schema.sql`:
   ```sql
   CREATE DATABASE event_registration;
   USE event_registration;
   SOURCE database/schema.sql;
   ```
3. Update `.env` (or set environment variables):
   ```env
   DB_TYPE=mysql
   DB_HOST=localhost
   DB_PORT=3306
   DB_USER=your_mysql_username
   DB_PASSWORD=your_mysql_password
   DB_NAME=event_registration
   ```

---

## 🔑 Default Demonstration Accounts

The database includes pre-configured demo accounts for grading:

| Role | Email Address | Password | Privileges |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin@eventpulse.edu` | `Admin@123` | Full access: Event CRUD, Gate Check-In scanner, Participant Manifest deletion, CSV export, Reset Demo Data, Feedback metrics, Reminders. |
| **Student** | `student@eventpulse.edu` | `Student@123` | Student access: Workshop registration, Waitlist, My Tickets & Passes, My Certificates download, Rating & Feedback submission, Recommendations. |

*(1-Click Demo Login buttons are also available on the Sign In modal).*

---

## 🌐 Complete REST API Endpoints

### 🔐 Authentication & Session
- `POST /api/auth/register` — Create student or administrator account.
- `POST /api/auth/login` — Authenticate and establish user session.
- `POST /api/auth/logout` — Terminate session.
- `GET /api/auth/me` — Retrieve currently logged-in user profile.
- `PUT /api/auth/profile` — Update name, organization, or learning interest topics.

### 🎟️ Events & Analytics
- `GET /api/events` — Retrieve event list with search, category, status filters, and live availability statuses (`Available`, `Filling Fast`, `Full`).
- `GET /api/events/<id>` — Retrieve single event details.
- `GET /api/events/<id>/availability` — Retrieve real-time seat availability, waitlist count, status badge, and semaphore permit count.
- `POST /api/events` — `@admin_required`: Create a new workshop.
- `PUT /api/events/<id>` — `@admin_required`: Update event details (triggers attendee reschedule notice if date/time/venue changes).
- `DELETE /api/events/<id>` — `@admin_required`: Delete an event.
- `GET /api/stats` — Global KPIs, capacity utilization, registration distribution, and revenue.

### 📝 Registrations & Waitlist
- `GET /api/registrations` — View registrations (students see own; admins see all).
- `GET /api/my-registrations` — `@login_required`: Fetch logged-in student's registrations.
- `POST /api/registrations` — Concurrency-safe workshop booking with automatic QR ticket generation.
- `POST /api/registrations/<id>/switch` — `@login_required`: Atomically switch to a different workshop using Semaphore admission synchronization and SQLite `BEGIN IMMEDIATE` transactions.
- `PATCH /api/registrations/<id>/status` — Update status (Cancelled status automatically promotes waitlisted attendee or restores seat).
- `DELETE /api/registrations/<id>` — `@admin_required`: Remove a registration.
- `GET /api/registrations/export` — `@admin_required`: Export participant manifest as CSV.
- `POST /api/waitlist` — Join FIFO waitlist when workshop reaches maximum capacity.
- `GET /api/events/<id>/waitlist` — `@admin_required`: View event waiting list.

### 📱 QR Tickets & Gate Attendance
- `GET /api/tickets/<ticket_code>` — Public ticket verification endpoint.
- `POST /api/tickets/scan` — `@admin_required`: Gate attendance check-in. Prevents duplicate check-ins.

### 📜 Certificates & Credentials
- `GET /api/certificates/<reg_id>/download` — Generate and download official ReportLab PDF certificate. Enforces ownership: students can only download their own certificate; non-checked-in registrations return 400.
- `GET /api/certificates/verify/<cert_code>` — Public certificate authenticity verification.
- `GET /api/my-certificates` — `@login_required`: Retrieve student's earned certificates.

### 📧 Notifications & Reminders
- `GET /api/notifications` — `@login_required`: Retrieve student's transaction notification history.
- `POST /api/events/<id>/reminders` — `@admin_required`: Dispatch reminder for a specific event.
- `POST /api/reminders/send-upcoming` — `@admin_required`: Batch dispatch reminders for upcoming workshops.

### 🎯 Recommendations & Feedback
- `GET /api/recommendations` — Rule-based event recommendations scored by student interests and history.
- `POST /api/events/<id>/feedback` — Verified attendee review and 1-5 star rating submission (duplicate submissions rejected).
- `GET /api/events/<id>/feedback` — View reviews and star breakdown for a workshop.
- `GET /api/admin/feedback-summary` — `@admin_required`: Global satisfaction score, leaderboards, and student reviews feed.

### 📅 Calendar
- `GET /api/calendar-events` — Full-year workshop schedule with discipline categories, timing, and capacity status.

---

## 🏃 Running the Application

### 1. Activate the Virtual Environment
```powershell
# In PowerShell:
.\venv\Scripts\Activate.ps1
```

### 2. Configure Environment (Optional)
```powershell
# Copy template if customizing SMTP:
Copy-Item .env.example .env
```

### 3. Start the Server
```powershell
.\venv\Scripts\python.exe backend\app.py
```
Open your web browser and navigate to:
👉 **`http://127.0.0.1:5000`**

---

## 🧪 Running Automated Tests

Run the full automated test suite with Pytest:
```powershell
.\venv\Scripts\pytest.exe -v
```

All 38 tests run and verify:
- Database connectivity & schema migrations
- Event CRUD operations
- Concurrency & race condition prevention under simultaneous bookings
- Digital QR ticket generation, verification, and duplicate check-in rejection
- Smart waitlist queuing and auto-promotion on cancellation
- User registration, password hashing, and role-based route protection
- ReportLab PDF certificate generation with embedded verification QR code
- Certificate eligibility enforcement (checked-in attendees only; rejection of cancelled/registered)
- Certificate download ownership authorization (student self-access only; 403 for unauthorized)
- Duplicate certificate prevention for identical registrations
- Public certificate credential verification endpoint
- Secure email notification dispatch and database fallback logging
- Duplicate notification suppression (5-minute window guard)
- SMTP connection failure resilience and audit logging
- Automated event reminders with duplicate delivery prevention
- In-app notifications endpoint retrieval
- Rule-based event recommendations and interest scoring
- Post-event feedback submission, star ratings, and duplicate review prevention
- Feedback rejection for non-registered users
- Administrator feedback analytics and leaderboard metrics
- Calendar events formatting and REST API responses
- Semaphore initialization and capacity-bounded permit synchronization
- Atomic event switching between available workshops
- Switching rejection when destination workshop is at full capacity (original registration preserved)
- Cancellation permit release back to event semaphore pool
- Simultaneous registrations under multi-threaded semaphore contention
- Concurrent Student A switch vs Student B registration (no waitlist handoff)
- Concurrent Student A switch vs Student B registration (waitlist priority enforcement)
- Switch registration ownership verification and duplicate switch prevention
- REST API responses and CSV export

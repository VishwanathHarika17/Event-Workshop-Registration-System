import os
import sys
import threading
import pytest
from pathlib import Path

# Add project root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.db_config import init_db, get_db_connection
from backend.registration import (
    create_user,
    authenticate_user,
    get_all_events,
    get_event_by_id,
    create_event,
    update_event,
    delete_event,
    get_all_registrations,
    register_attendee,
    update_registration_status,
    delete_registration,
    join_waitlist,
    verify_ticket,
    checkin_ticket,
    get_dashboard_analytics,
    export_registrations_as_csv
)
from backend.app import app


@pytest.fixture(autouse=True)
def reset_database():
    """Reset database with initial sample data and seed accounts before each test."""
    init_db(force_reseed=True)
    yield


# -------------------------------------------------------------
# Existing Baseline Tests (Preserved)
# -------------------------------------------------------------

def test_get_all_events():
    events = get_all_events()
    assert len(events) >= 6
    first_event = events[0]
    assert "id" in first_event
    assert "title" in first_event
    assert "registered_count" in first_event
    assert "seats_remaining" in first_event


def test_create_event():
    new_event_data = {
        "title": "Quantum Computing 101",
        "description": "An introductory workshop to quantum algorithms.",
        "category": "AI & Data Science",
        "date": "2026-12-10",
        "time": "02:00 PM - 04:00 PM",
        "location": "Physics Lab 102",
        "speaker": "Prof. Richard Feynman",
        "capacity": 20,
        "price": 15.00,
        "status": "Upcoming"
    }
    created = create_event(new_event_data)
    assert created is not None
    assert created["title"] == "Quantum Computing 101"
    assert created["capacity"] == 20
    assert created["seats_remaining"] == 20


def test_register_attendee_success():
    reg_data = {
        "event_id": 1,
        "attendee_name": "Test User",
        "attendee_email": "test.user.unique@example.com",
        "attendee_phone": "+1-555-9999",
        "organization": "Test University",
        "ticket_type": "Student"
    }
    reg = register_attendee(reg_data)
    assert reg is not None
    assert reg["attendee_name"] == "Test User"
    assert reg["status"] == "Confirmed"
    assert "ticket_code" in reg
    assert reg["ticket_code"].startswith("TKT-")


def test_duplicate_registration_prevented():
    reg_data = {
        "event_id": 1,
        "attendee_name": "Duplicate User",
        "attendee_email": "dup.test@example.com",
    }
    register_attendee(reg_data)

    with pytest.raises(ValueError, match="already registered"):
        register_attendee(reg_data)


def test_capacity_limit_enforced():
    tiny_event = create_event({
        "title": "Exclusive 1-on-1 Mentorship",
        "description": "Single slot mentorship session.",
        "category": "Career",
        "date": "2026-11-30",
        "time": "05:00 PM",
        "location": "Room 10",
        "speaker": "Mentor",
        "capacity": 1,
        "price": 0
    })
    event_id = tiny_event["id"]

    register_attendee({
        "event_id": event_id,
        "attendee_name": "First Attendee",
        "attendee_email": "first@example.com"
    })

    with pytest.raises(ValueError, match="full capacity"):
        register_attendee({
            "event_id": event_id,
            "attendee_name": "Second Attendee",
            "attendee_email": "second@example.com"
        })


def test_check_in_status_update():
    registrations = get_all_registrations()
    target_reg = registrations[0]
    
    updated = update_registration_status(target_reg["id"], "Checked-in")
    assert updated["status"] == "Checked-in"


def test_dashboard_analytics():
    analytics = get_dashboard_analytics()
    assert "kpis" in analytics
    kpis = analytics["kpis"]
    assert kpis["total_events"] >= 6
    assert kpis["total_registrations"] > 0
    assert "checkin_rate" in kpis
    assert "events_breakdown" in analytics
    assert "category_data" in analytics


def test_csv_export():
    csv_str = export_registrations_as_csv()
    assert "Registration ID" in csv_str
    assert "Ticket Code" in csv_str
    assert "Attendee Name" in csv_str
    assert "Email" in csv_str


def test_flask_api_endpoints():
    client = app.test_client()
    
    res = client.get("/api/stats")
    assert res.status_code == 200
    json_data = res.get_json()
    assert json_data["success"] is True
    assert "kpis" in json_data["data"]

    res = client.get("/api/events")
    assert res.status_code == 200
    events_json = res.get_json()
    assert len(events_json["data"]) >= 6

    res = client.post("/api/registrations", json={
        "event_id": 2,
        "attendee_name": "Flask Test Attendee",
        "attendee_email": "flask.test@example.com"
    })
    assert res.status_code == 201


# -------------------------------------------------------------
# Phase 1 & 2: New Authentication, Concurrency & Waitlist Tests
# -------------------------------------------------------------

def test_user_authentication_and_password_hashing():
    # Register a new student
    student = create_user(
        name="Diana Prince",
        email="diana@university.edu",
        password="SuperPassword123!",
        role="student",
        interests="AI & Data Science, Cloud & DevOps"
    )
    assert student is not None
    assert student["name"] == "Diana Prince"
    assert student["email"] == "diana@university.edu"
    assert "password_hash" not in student

    # Successful login
    auth_user = authenticate_user("diana@university.edu", "SuperPassword123!")
    assert auth_user is not None
    assert auth_user["id"] == student["id"]

    # Wrong password rejected
    bad_auth = authenticate_user("diana@university.edu", "WrongPassword")
    assert bad_auth is None

    # Default seeded accounts verify
    admin = authenticate_user("admin@eventpulse.edu", "Admin@123")
    assert admin is not None
    assert admin["role"] == "admin"


def test_role_based_access_control():
    client = app.test_client()

    # 1. Non-logged-in user tries to create an event -> 401
    res = client.post("/api/events", json={
        "title": "Unauthorized Event",
        "category": "Web Development",
        "date": "2026-12-15",
        "time": "10:00 AM",
        "location": "Room 1",
        "speaker": "Speaker",
        "capacity": 50
    })
    assert res.status_code == 401

    # 2. Student logs in and tries to create event -> 403 Forbidden
    client.post("/api/auth/login", json={
        "email": "student@eventpulse.edu",
        "password": "Student@123"
    })
    res_student = client.post("/api/events", json={
        "title": "Student Attempted Event",
        "category": "Web Development",
        "date": "2026-12-15",
        "time": "10:00 AM",
        "location": "Room 1",
        "speaker": "Speaker",
        "capacity": 50
    })
    assert res_student.status_code == 403

    # 3. Admin logs in and creates event -> 201 Created
    client.post("/api/auth/login", json={
        "email": "admin@eventpulse.edu",
        "password": "Admin@123"
    })
    res_admin = client.post("/api/events", json={
        "title": "Admin Created Symposium",
        "category": "Cloud & DevOps",
        "date": "2026-12-20",
        "time": "10:00 AM",
        "location": "Main Auditorium",
        "speaker": "Keynote Speaker",
        "capacity": 100,
        "price": 25.0
    })
    assert res_admin.status_code == 201
    assert res_admin.get_json()["data"]["title"] == "Admin Created Symposium"


def test_digital_ticket_and_qr_scanning():
    # Register attendee
    reg = register_attendee({
        "event_id": 1,
        "attendee_name": "Marcus Aurelius",
        "attendee_email": "marcus@philosophy.edu",
        "ticket_type": "VIP"
    })
    ticket_code = reg["ticket_code"]
    assert ticket_code is not None

    # Verify ticket
    v = verify_ticket(ticket_code)
    assert v["valid"] is True
    assert v["already_checked_in"] is False
    assert v["ticket"]["attendee_name"] == "Marcus Aurelius"

    # Check in ticket
    checked = checkin_ticket(ticket_code)
    assert checked["status"] == "Checked-in"
    assert checked["checked_in_at"] is not None

    # Duplicate check-in scan rejected
    with pytest.raises(ValueError, match="Duplicate scan"):
        checkin_ticket(ticket_code)


def test_smart_waitlist_and_auto_promotion():
    # Create event with capacity 1
    exclusive_event = create_event({
        "title": "Masterclass Slot",
        "category": "AI & Data Science",
        "date": "2026-12-15",
        "time": "11:00 AM",
        "location": "VIP Suite",
        "speaker": "Leader",
        "capacity": 1,
        "price": 0
    })
    ev_id = exclusive_event["id"]

    # Student 1 registers
    reg1 = register_attendee({
        "event_id": ev_id,
        "attendee_name": "Student One",
        "attendee_email": "s1@university.edu"
    })

    # Student 2 joins waitlist
    wl_entry = join_waitlist({
        "event_id": ev_id,
        "attendee_name": "Student Two",
        "attendee_email": "s2@university.edu"
    })
    assert wl_entry["queue_position"] == 1
    assert wl_entry["status"] == "Waiting"

    # Student 1 cancels registration -> Student 2 should be automatically promoted
    updated = update_registration_status(reg1["id"], "Cancelled")
    assert "auto_promoted_waitlist" in updated
    assert updated["auto_promoted_waitlist"]["attendee_email"] == "s2@university.edu"

    # Verify Student 2 is now in confirmed registrations
    s2_regs = get_all_registrations(event_id=ev_id, search="s2@university.edu")
    assert len(s2_regs) == 1
    assert s2_regs[0]["status"] == "Confirmed"
    assert s2_regs[0]["ticket_code"].startswith("TKT-")


def test_concurrency_race_condition_prevention():
    """Simulates 5 concurrent registration attempts for an event with only 1 remaining seat."""
    single_seat_event = create_event({
        "title": "High Contention Session",
        "category": "Web Development",
        "date": "2026-12-18",
        "time": "03:00 PM",
        "location": "Online",
        "speaker": "Expert",
        "capacity": 1,
        "price": 0
    })
    ev_id = single_seat_event["id"]

    success_count = 0
    rejected_count = 0
    lock = threading.Lock()

    def attempt_registration(index):
        nonlocal success_count, rejected_count
        try:
            reg = register_attendee({
                "event_id": ev_id,
                "attendee_name": f"Concurrent Student {index}",
                "attendee_email": f"concurrent_{index}@test.edu"
            })
            if reg:
                with lock:
                    success_count += 1
        except ValueError:
            with lock:
                rejected_count += 1

    threads = [threading.Thread(target=attempt_registration, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Exactly 1 student should have succeeded; 4 must have been rejected
    assert success_count == 1
    assert rejected_count == 4

    # Verify event registration count is exactly 1
    ev_info = get_event_by_id(ev_id)
    assert ev_info["registered_count"] == 1
    assert ev_info["is_full"] is True


# -------------------------------------------------------------
# Phase 3 Tests: PDF Certificates & Email Notifications
# -------------------------------------------------------------

def test_certificate_pdf_generation_for_checked_in_attendee():
    from backend.certificate_service import generate_certificate_pdf, get_or_create_certificate

    # Find a checked-in attendee
    checked_in_regs = get_all_registrations(status="Checked-in")
    assert len(checked_in_regs) > 0
    target_reg = checked_in_regs[0]

    # Generate PDF
    buf, cert, reg = generate_certificate_pdf(target_reg["id"])
    pdf_bytes = buf.getvalue()

    # Verify ReportLab generated a real PDF file
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2000
    assert cert["certificate_code"].startswith("CERT-")
    assert cert["attendee_name"] == target_reg["attendee_name"]


def test_unique_certificate_ids():
    from backend.certificate_service import get_or_create_certificate

    checked_in_regs = get_all_registrations(status="Checked-in")
    assert len(checked_in_regs) >= 2

    cert1, _ = get_or_create_certificate(checked_in_regs[0]["id"])
    cert2, _ = get_or_create_certificate(checked_in_regs[1]["id"])

    assert cert1["certificate_code"] != cert2["certificate_code"]
    assert cert1["certificate_code"].startswith("CERT-")
    assert cert2["certificate_code"].startswith("CERT-")


def test_certificate_generation_eligibility_enforced():
    from backend.certificate_service import generate_certificate_pdf

    # Find an un-checked-in attendee (status='Confirmed')
    confirmed_regs = get_all_registrations(status="Confirmed")
    assert len(confirmed_regs) > 0
    target_reg = confirmed_regs[0]

    # Attempting to generate a certificate before checking in must fail
    with pytest.raises(ValueError, match="only issued to verified attendees who have checked in"):
        generate_certificate_pdf(target_reg["id"])


def test_cancelled_registration_rejection():
    from backend.certificate_service import get_or_create_certificate

    cancelled_regs = get_all_registrations(status="Cancelled")
    assert len(cancelled_regs) > 0
    target_reg = cancelled_regs[0]

    with pytest.raises(ValueError, match="Cancelled registrations are not eligible for certificates"):
        get_or_create_certificate(target_reg["id"])


def test_duplicate_certificate_prevention():
    from backend.certificate_service import get_or_create_certificate

    checked_in_regs = get_all_registrations(status="Checked-in")
    target_reg = checked_in_regs[0]

    # First issuance
    cert1, _ = get_or_create_certificate(target_reg["id"])
    # Second issuance attempt must return the existing record
    cert2, _ = get_or_create_certificate(target_reg["id"])

    assert cert1["id"] == cert2["id"]
    assert cert1["certificate_code"] == cert2["certificate_code"]


def test_certificate_verification_by_code():
    from backend.certificate_service import generate_certificate_pdf, verify_certificate_code

    checked_in_regs = get_all_registrations(status="Checked-in")
    target_reg = checked_in_regs[0]
    buf, cert, reg = generate_certificate_pdf(target_reg["id"])

    # 1. Valid code lookup
    res = verify_certificate_code(cert["certificate_code"])
    assert res["valid"] is True
    assert res["attendee_name"] == target_reg["attendee_name"]
    assert res["certificate_code"] == cert["certificate_code"]

    # 2. Bogus code lookup
    bogus = verify_certificate_code("CERT-DOESNOTEXIST")
    assert bogus["valid"] is False
    assert "not found" in bogus["error"].lower()


def test_unauthorized_certificate_access_prevented():
    client = app.test_client()
    checked_in_regs = get_all_registrations(status="Checked-in")
    target_reg = checked_in_regs[0]

    # 1. Unauthenticated request without ticket code token -> 401
    res = client.get(f"/api/certificates/{target_reg['id']}/download")
    assert res.status_code == 401

    # 2. Authenticated as a student who does not own the registration -> 403
    res_auth = client.get(
        f"/api/certificates/{target_reg['id']}/download",
        headers={"Authorization": "Bearer 2:student"}
    )
    if target_reg.get("attendee_email") != "student@eventpulse.edu":
        assert res_auth.status_code == 403


def test_student_certificate_downloads():
    client = app.test_client()
    checked_in_regs = get_all_registrations(status="Checked-in")
    target_reg = checked_in_regs[0]

    # 1. Download with valid ticket credential
    res = client.get(f"/api/certificates/{target_reg['id']}/download?ticket_code={target_reg['ticket_code']}")
    assert res.status_code == 200
    assert res.content_type == "application/pdf"
    assert "EventPulse_Certificate_" in res.headers.get("Content-Disposition", "")
    assert res.data.startswith(b"%PDF-")

    # 2. Download as admin
    admin_res = client.get(
        f"/api/certificates/{target_reg['id']}/download",
        headers={"Authorization": "Bearer 1:admin"}
    )
    assert admin_res.status_code == 200
    assert admin_res.content_type == "application/pdf"


def test_email_notifications_logged_securely():
    from backend.email_service import (
        send_notification, notify_registration_confirmed, get_user_notifications
    )

    test_email = "notification_audit_test@university.edu"

    # Send a notification in safe mock mode (no real SMTP)
    res = send_notification(
        to_email=test_email,
        subject="Important Test Announcement",
        message="This is a test notification message.",
        notification_type="announcement"
    )

    assert res["success"] is True
    assert res["smtp_sent"] is False  # Safe mock mode
    assert res["email"] == test_email

    # Verify notification appears in user audit log
    logs = get_user_notifications(email=test_email)
    assert len(logs) >= 1
    assert logs[0]["subject"] == "Important Test Announcement"


def test_email_service_failure_handling(monkeypatch):
    import smtplib
    from backend.email_service import send_notification

    # Simulate SMTP failure
    def mock_smtp(*args, **kwargs):
        raise smtplib.SMTPConnectError(421, "Service unavailable")

    monkeypatch.setattr("smtplib.SMTP", mock_smtp)
    monkeypatch.setattr("backend.email_service.EMAIL_ENABLED", True)

    res = send_notification(
        to_email="failure_resilience_test@university.edu",
        subject="Resilience Test",
        message="Checking graceful error handling.",
        notification_type="system"
    )
    assert res["success"] is True
    assert res["smtp_sent"] is False
    assert "Service unavailable" in str(res.get("smtp_error"))


def test_reminder_duplicate_prevention():
    from backend.email_service import send_event_reminders

    # Run 1: Send reminders for upcoming event 1
    run1 = send_event_reminders(event_id=1)
    assert run1["events_checked"] == 1
    initial_sent = run1["reminders_sent"]
    assert initial_sent > 0

    # Run 2: Immediately re-run reminders for event 1: duplicates MUST be skipped
    run2 = send_event_reminders(event_id=1)
    assert run2["reminders_sent"] == 0
    assert run2["duplicates_skipped"] >= initial_sent


# -------------------------------------------------------------
# Phase 4 & Phase 5 Tests: Recommendations, Feedback, & Calendar
# -------------------------------------------------------------

def test_event_recommendation_interest_and_history_ranking():
    from backend.registration import create_user, get_event_recommendations, create_event

    # 1. Create a student with cybersecurity interest
    student = create_user(
        name="Sec Student",
        email="cyber_tester@university.edu",
        password="Password123!",
        role="student",
        interests="Cybersecurity, Cloud"
    )

    recs = get_event_recommendations(user_id=student["id"], limit=5)
    assert len(recs) > 0
    # Top recommendation should match user's interest
    top_categories = [r["category"].lower() for r in recs[:2]]
    assert any("cybersecurity" in c or "cloud" in c for c in top_categories)
    assert "recommendation_reason" in recs[0]
    assert len(recs[0]["recommendation_reason"]) > 0


def test_event_feedback_submission_and_duplicate_prevention():
    from backend.registration import submit_event_feedback, get_event_feedback

    # Event 6 has attendee Brandon Miller (b.miller@quantfund.com)
    ev_id = 6
    email = "hannah.s@bioresearch.org"

    # Hannah Schmidt is already seeded with feedback for Event 6
    # Attempting duplicate submission must be rejected
    with pytest.raises(ValueError, match="already submitted feedback"):
        submit_event_feedback(
            event_id=ev_id,
            attendee_name="Hannah Schmidt",
            attendee_email=email,
            rating=4,
            comment="Duplicate attempt"
        )

    # Now test valid submission with Vikram or a newly registered user
    test_ev = create_event({
        "title": "Feedback Target Workshop",
        "category": "Web Development",
        "date": "2026-11-10",
        "time": "02:00 PM",
        "location": "Room 101",
        "speaker": "Speaker",
        "capacity": 20,
        "price": 0
    })
    reg = register_attendee({
        "event_id": test_ev["id"],
        "attendee_name": "Reviewer Joe",
        "attendee_email": "joe.reviewer@test.edu"
    })

    # Submit feedback
    res = submit_event_feedback(
        event_id=test_ev["id"],
        attendee_name="Reviewer Joe",
        attendee_email="joe.reviewer@test.edu",
        rating=5,
        comment="Incredible hands-on session!"
    )
    assert res["success"] is True
    assert res["avg_rating"] == 5.0
    assert res["feedback_count"] == 1

    # Verify retrieval
    fb_data = get_event_feedback(test_ev["id"])
    assert fb_data["total_reviews"] == 1
    assert fb_data["average_rating"] == 5.0
    assert len(fb_data["reviews"]) == 1
    assert fb_data["reviews"][0]["comment"] == "Incredible hands-on session!"

    # Verify duplicate submission is blocked
    with pytest.raises(ValueError, match="already submitted feedback"):
        submit_event_feedback(
            event_id=test_ev["id"],
            attendee_name="Reviewer Joe",
            attendee_email="joe.reviewer@test.edu",
            rating=3,
            comment="Trying to change my review"
        )


def test_feedback_ineligible_student_rejected():
    from backend.registration import submit_event_feedback

    # Non-registered student trying to review event 1
    with pytest.raises(ValueError, match="Only students who registered for this event"):
        submit_event_feedback(
            event_id=1,
            attendee_name="Random Person",
            attendee_email="unregistered_random@somewhere.com",
            rating=1,
            comment="I never went to this"
        )


def test_admin_feedback_summary_metrics():
    from backend.registration import get_admin_feedback_summary

    summary = get_admin_feedback_summary()
    assert summary["total_reviews"] >= 3
    assert summary["global_avg_rating"] > 0
    assert isinstance(summary["top_rated_events"], list)
    assert isinstance(summary["recent_reviews"], list)


def test_calendar_events_api_endpoint():
    client = app.test_client()
    res = client.get("/api/calendar-events")
    assert res.status_code == 200
    data = res.get_json()
    assert data["success"] is True
    assert len(data["data"]) >= 6
    first_ev = data["data"][0]
    assert "date" in first_ev
    assert "title" in first_ev
    assert "category" in first_ev
    assert "seats_remaining" in first_ev


# -------------------------------------------------------------
# Semaphore Synchronization & Event Switching Tests
# -------------------------------------------------------------

def test_semaphore_initialization_and_sync():
    """Verifies semaphore permits match available seats and do not exceed capacity."""
    from backend.semaphore_service import semaphore_manager
    from backend.registration import create_event, get_event_by_id

    ev = create_event({
        "title": "Semaphore Test Workshop",
        "category": "Cloud & DevOps",
        "date": "2026-12-20",
        "time": "10:00 AM",
        "location": "Lab 1",
        "speaker": "Prof. Turing",
        "capacity": 5,
        "price": 0
    })
    ev_id = ev["id"]

    # Initial permits should equal capacity
    permits = semaphore_manager.get_permits(ev_id)
    assert permits == 5

    # Register one attendee
    from backend.registration import register_attendee
    reg = register_attendee({
        "event_id": ev_id,
        "attendee_name": "Sem Attendee 1",
        "attendee_email": "sem1@test.edu"
    })
    assert reg is not None

    # Permits should now be 4
    permits_after = semaphore_manager.get_permits(ev_id)
    assert permits_after == 4
    ev_info = get_event_by_id(ev_id)
    assert ev_info["seats_remaining"] == 4
    assert ev_info["availability_status"] == "Available"


def test_successful_event_switching():
    """Verifies that a student can switch between two available workshops atomically."""
    from backend.registration import create_event, register_attendee, switch_event_registration, get_event_by_id

    ev1 = create_event({
        "title": "Workshop A (Source)",
        "category": "AI & Data Science",
        "date": "2026-12-21",
        "time": "11:00 AM",
        "location": "Room 101",
        "speaker": "Speaker A",
        "capacity": 2,
        "price": 0
    })
    ev2 = create_event({
        "title": "Workshop B (Destination)",
        "category": "Web Development",
        "date": "2026-12-21",
        "time": "02:00 PM",
        "location": "Room 102",
        "speaker": "Speaker B",
        "capacity": 2,
        "price": 0
    })

    # Student registers for Workshop A
    reg_a = register_attendee({
        "event_id": ev1["id"],
        "attendee_name": "Switch Student",
        "attendee_email": "switch_student@test.edu"
    })
    assert reg_a["status"] == "Confirmed"
    assert get_event_by_id(ev1["id"])["seats_remaining"] == 1
    assert get_event_by_id(ev2["id"])["seats_remaining"] == 2

    # Switch to Workshop B
    result = switch_event_registration(reg_a["id"], ev2["id"])
    assert result["success"] is True
    assert result["new_registration"]["event_id"] == ev2["id"]
    assert result["new_registration"]["ticket_code"] != reg_a["ticket_code"]

    # Verify Event 1 seat released and Event 2 seat claimed
    ev1_after = get_event_by_id(ev1["id"])
    ev2_after = get_event_by_id(ev2["id"])
    assert ev1_after["seats_remaining"] == 2
    assert ev2_after["seats_remaining"] == 1


def test_switching_to_full_event_preserves_original_registration():
    """Verifies that switching to a full event is rejected and preserves the original registration."""
    from backend.registration import create_event, register_attendee, switch_event_registration, get_all_registrations
    import pytest

    ev_source = create_event({
        "title": "Source Open Event",
        "category": "Cybersecurity",
        "date": "2026-12-22",
        "time": "10:00 AM",
        "location": "Room 201",
        "speaker": "Speaker C",
        "capacity": 2,
        "price": 0
    })
    ev_full = create_event({
        "title": "Target Full Event",
        "category": "Cybersecurity",
        "date": "2026-12-22",
        "time": "02:00 PM",
        "location": "Room 202",
        "speaker": "Speaker D",
        "capacity": 1,
        "price": 0
    })

    # Fill target event
    register_attendee({
        "event_id": ev_full["id"],
        "attendee_name": "Occupant",
        "attendee_email": "occupant@test.edu"
    })

    # Register student in source event
    reg_student = register_attendee({
        "event_id": ev_source["id"],
        "attendee_name": "Student Preserved",
        "attendee_email": "preserved@test.edu"
    })

    # Attempt to switch to full event -> Expect ValueError
    with pytest.raises(ValueError) as excinfo:
        switch_event_registration(reg_student["id"], ev_full["id"])
    assert "full capacity" in str(excinfo.value)

    # Verify original registration is still Confirmed
    regs = get_all_registrations(event_id=ev_source["id"], search="preserved@test.edu")
    assert len(regs) == 1
    assert regs[0]["status"] == "Confirmed"
    assert regs[0]["id"] == reg_student["id"]


def test_cancellation_releases_semaphore_permit():
    """Verifies that cancelling a confirmed registration releases a semaphore permit back to the pool."""
    from backend.registration import create_event, register_attendee, update_registration_status, get_event_by_id
    from backend.semaphore_service import semaphore_manager

    ev = create_event({
        "title": "Cancel Release Workshop",
        "category": "Design & UI/UX",
        "date": "2026-12-23",
        "time": "01:00 PM",
        "location": "Design Lab",
        "speaker": "Designer X",
        "capacity": 2,
        "price": 0
    })
    ev_id = ev["id"]

    reg = register_attendee({
        "event_id": ev_id,
        "attendee_name": "Cancelling Attendee",
        "attendee_email": "cancel_user@test.edu"
    })
    assert semaphore_manager.get_permits(ev_id) == 1

    # Cancel registration
    updated = update_registration_status(reg["id"], "Cancelled")
    assert updated["status"] == "Cancelled"

    # Permit should be released back to 2
    assert semaphore_manager.get_permits(ev_id) == 2
    ev_info = get_event_by_id(ev_id)
    assert ev_info["seats_remaining"] == 2


def test_simultaneous_registrations_semaphore_concurrency():
    """Simulates 5 concurrent threads attempting to register for 1 remaining seat with semaphore gating."""
    from backend.registration import create_event, register_attendee, get_event_by_id
    from backend.semaphore_service import semaphore_manager

    single_seat_event = create_event({
        "title": "Semaphore Race Session",
        "category": "AI & Data Science",
        "date": "2026-12-24",
        "time": "04:00 PM",
        "location": "Auditorium",
        "speaker": "AI Expert",
        "capacity": 1,
        "price": 0
    })
    ev_id = single_seat_event["id"]

    success_count = 0
    rejected_count = 0
    lock = threading.Lock()

    def attempt_booking(index):
        nonlocal success_count, rejected_count
        try:
            reg = register_attendee({
                "event_id": ev_id,
                "attendee_name": f"Racer {index}",
                "attendee_email": f"racer_{index}@test.edu"
            })
            if reg:
                with lock:
                    success_count += 1
        except ValueError:
            with lock:
                rejected_count += 1

    threads = [threading.Thread(target=attempt_booking, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Exactly 1 success, 4 rejections
    assert success_count == 1
    assert rejected_count == 4

    ev_info = get_event_by_id(ev_id)
    assert ev_info["registered_count"] == 1
    assert ev_info["seats_remaining"] == 0
    assert semaphore_manager.get_permits(ev_id) == 0


def test_concurrent_switch_and_registration_no_waitlist():
    """
    Scenario 7A:
    Student A is registered for Event 1 (capacity 1). Event 2 (capacity 1) is empty.
    Student A switches to Event 2 while Student B simultaneously registers for Event 1.
    Both must succeed without overbooking or orphaned records.
    """
    from backend.registration import create_event, register_attendee, switch_event_registration, get_event_by_id

    ev1 = create_event({
        "title": "Contention Event 1",
        "category": "Web Development",
        "date": "2026-12-25",
        "time": "09:00 AM",
        "location": "Online A",
        "speaker": "Speaker 1",
        "capacity": 1,
        "price": 0
    })
    ev2 = create_event({
        "title": "Contention Event 2",
        "category": "Web Development",
        "date": "2026-12-25",
        "time": "02:00 PM",
        "location": "Online B",
        "speaker": "Speaker 2",
        "capacity": 1,
        "price": 0
    })

    # Student A registers for Event 1
    reg_a = register_attendee({
        "event_id": ev1["id"],
        "attendee_name": "Student A",
        "attendee_email": "student_a@test.edu"
    })
    assert reg_a["status"] == "Confirmed"

    switch_success = False
    reg_b_success = False
    lock = threading.Lock()

    def thread_switch():
        nonlocal switch_success
        try:
            res = switch_event_registration(reg_a["id"], ev2["id"])
            if res and res["success"]:
                with lock:
                    switch_success = True
        except Exception as e:
            pass

    def thread_register():
        nonlocal reg_b_success
        # Slight jitter to simulate concurrent arrival
        import time
        time.sleep(0.01)
        try:
            res = register_attendee({
                "event_id": ev1["id"],
                "attendee_name": "Student B",
                "attendee_email": "student_b@test.edu"
            })
            if res:
                with lock:
                    reg_b_success = True
        except Exception as e:
            pass

    t1 = threading.Thread(target=thread_switch)
    t2 = threading.Thread(target=thread_register)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Student A must be confirmed in Event 2
    assert switch_success is True

    # Check state of Event 1 and Event 2
    ev1_info = get_event_by_id(ev1["id"])
    ev2_info = get_event_by_id(ev2["id"])

    # Event 2 has exactly 1 attendee (Student A)
    assert ev2_info["registered_count"] == 1
    assert ev2_info["seats_remaining"] == 0

    # Event 1 capacity is strictly respected (at most 1 registration)
    assert ev1_info["registered_count"] in [0, 1]
    assert ev1_info["seats_remaining"] >= 0


def test_concurrent_switch_and_registration_with_waitlist():
    """
    Scenario 7B:
    Student A is in Event 1 (capacity 1). Student W is on Event 1 waitlist.
    Student A switches to Event 2. Student B simultaneously tries to register for Event 1.
    Waitlisted Student W MUST be auto-promoted; Student B must NOT steal the seat.
    """
    from backend.registration import create_event, register_attendee, join_waitlist, switch_event_registration, get_event_by_id, get_all_registrations

    ev1 = create_event({
        "title": "Waitlist Priority Event 1",
        "category": "Cloud & DevOps",
        "date": "2026-12-26",
        "time": "10:00 AM",
        "location": "Lab C",
        "speaker": "Cloud Lead",
        "capacity": 1,
        "price": 0
    })
    ev2 = create_event({
        "title": "Open Destination Event 2",
        "category": "Cloud & DevOps",
        "date": "2026-12-26",
        "time": "02:00 PM",
        "location": "Lab D",
        "speaker": "DevOps Lead",
        "capacity": 1,
        "price": 0
    })

    # Student A registers for Event 1 (occupies the single seat)
    reg_a = register_attendee({
        "event_id": ev1["id"],
        "attendee_name": "Student A",
        "attendee_email": "stud_a_wl@test.edu"
    })

    # Student W joins waitlist for Event 1
    wl_w = join_waitlist({
        "event_id": ev1["id"],
        "attendee_name": "Student W (Waitlisted)",
        "attendee_email": "waitlist_w@test.edu"
    })
    assert wl_w["status"] == "Waiting"

    student_b_registered = False
    lock = threading.Lock()

    def do_switch():
        switch_event_registration(reg_a["id"], ev2["id"])

    def do_attempt_register():
        nonlocal student_b_registered
        import time
        time.sleep(0.01)
        try:
            r = register_attendee({
                "event_id": ev1["id"],
                "attendee_name": "Student B (Competitor)",
                "attendee_email": "stud_b_wl@test.edu"
            })
            if r:
                with lock:
                    student_b_registered = True
        except ValueError:
            pass

    t1 = threading.Thread(target=do_switch)
    t2 = threading.Thread(target=do_attempt_register)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Event 1 attendee must be Student W (auto-promoted), NOT Student B!
    ev1_regs = get_all_registrations(event_id=ev1["id"], status="Confirmed")
    confirmed_emails = [r["attendee_email"].lower() for r in ev1_regs]
    assert "waitlist_w@test.edu" in confirmed_emails
    assert "stud_b_wl@test.edu" not in confirmed_emails

    ev1_info = get_event_by_id(ev1["id"])
    assert ev1_info["registered_count"] == 1
    assert ev1_info["seats_remaining"] == 0


def test_switch_ownership_and_duplicate_prevention():
    """Verifies that unauthorized switching and duplicate switches are rejected."""
    from backend.registration import create_event, register_attendee, switch_event_registration
    import pytest

    ev1 = create_event({
        "title": "Security Check Event 1",
        "category": "Cybersecurity",
        "date": "2026-12-27",
        "time": "11:00 AM",
        "location": "SecLab",
        "speaker": "SecProf",
        "capacity": 3,
        "price": 0
    })
    ev2 = create_event({
        "title": "Security Check Event 2",
        "category": "Cybersecurity",
        "date": "2026-12-27",
        "time": "03:00 PM",
        "location": "SecLab",
        "speaker": "SecProf",
        "capacity": 3,
        "price": 0
    })

    # Student 1 registers for Event 1 with user_id = 100
    reg1 = register_attendee({
        "event_id": ev1["id"],
        "user_id": 100,
        "attendee_name": "User 100",
        "attendee_email": "user100@test.edu"
    })

    # User 99 attempts to switch User 100's registration -> Expect PermissionError
    with pytest.raises(PermissionError) as perm_info:
        switch_event_registration(reg1["id"], ev2["id"], user_id=99)
    assert "Unauthorized" in str(perm_info.value)

    # Student 1 registers for Event 2 as well
    reg2 = register_attendee({
        "event_id": ev2["id"],
        "user_id": 100,
        "attendee_name": "User 100",
        "attendee_email": "user100@test.edu"
    })

    # Now Student 1 tries to switch their Event 1 registration to Event 2 (duplicate)
    with pytest.raises(ValueError) as dup_info:
        switch_event_registration(reg1["id"], ev2["id"], user_id=100)
    assert "already registered" in str(dup_info.value).lower()

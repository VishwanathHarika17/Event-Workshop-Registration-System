import os
import sys
from functools import wraps
from pathlib import Path
from flask import Flask, request, jsonify, session, send_from_directory, Response

# Add workspace root to sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from backend.certificate_service import generate_certificate_pdf, verify_certificate_code
from backend.email_service import get_user_notifications, send_event_reminders
from backend.semaphore_service import semaphore_manager
from backend.db_config import get_db_connection, dict_from_row, init_db
from backend.registration import (
    create_user,
    authenticate_user,
    get_user_by_id,
    update_user_profile,
    get_all_events,
    get_event_by_id,
    create_event,
    update_event,
    delete_event,
    get_all_registrations,
    register_attendee,
    update_registration_status,
    delete_registration,
    switch_event_registration,
    join_waitlist,
    get_event_waitlist,
    verify_ticket,
    checkin_ticket,
    get_dashboard_analytics,
    export_registrations_as_csv,
    submit_event_feedback,
    get_event_feedback,
    get_admin_feedback_summary,
    get_event_recommendations
)

app = Flask(__name__, static_folder=str(BASE_DIR / "frontend"))
app.secret_key = os.environ.get("SECRET_KEY", "eventpulse-secure-key-2026-production")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# Initialize and migrate database on startup
init_db(force_reseed=False)
semaphore_manager.initialize_all_events()


# -------------------------------------------------------------
# Authentication & Role Decorators
# -------------------------------------------------------------

def get_current_user():
    """Retrieves authenticated user from session or Bearer token header."""
    user = session.get("user")
    if user:
        return user

    # Support Authorization header for API testing: Bearer user_id:role or user_id
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        # Format: id or id:role
        try:
            parts = token.split(":")
            user_id = int(parts[0])
            u = get_user_by_id(user_id)
            if u:
                return u
        except Exception:
            pass

    return None


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"success": False, "error": "Authentication required. Please log in."}), 401
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"success": False, "error": "Authentication required. Please log in."}), 401
        if user.get("role") != "admin":
            return jsonify({"success": False, "error": "Access denied. Administrator privileges required."}), 403
        return f(*args, **kwargs)
    return decorated


# -------------------------------------------------------------
# Frontend Static Routes
# -------------------------------------------------------------

@app.route("/")
def serve_index():
    return send_from_directory(app.static_folder, "index.html")


@app.route("/qrcodes/<path:filename>")
def serve_qrcodes(filename):
    qr_dir = Path(app.static_folder) / "qrcodes"
    return send_from_directory(str(qr_dir), filename)


@app.route("/<path:path>")
def serve_static(path):
    file_path = Path(app.static_folder) / path
    if file_path.exists():
        return send_from_directory(app.static_folder, path)
    return send_from_directory(app.static_folder, "index.html")


# -------------------------------------------------------------
# Authentication Endpoints
# -------------------------------------------------------------

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    try:
        data = request.get_json(force=True)
        user = create_user(
            name=data.get("name"),
            email=data.get("email"),
            password=data.get("password"),
            role=data.get("role", "student"),
            organization=data.get("organization", ""),
            interests=data.get("interests", "")
        )
        session["user"] = user
        return jsonify({"success": True, "data": user, "message": "Account created successfully!"}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    try:
        data = request.get_json(force=True)
        email = data.get("email")
        password = data.get("password")

        user = authenticate_user(email, password)
        if not user:
            return jsonify({"success": False, "error": "Invalid email or password."}), 401

        session["user"] = user
        return jsonify({"success": True, "data": user, "message": f"Welcome back, {user['name']}!"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("user", None)
    return jsonify({"success": True, "message": "Logged out successfully."})


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    user = get_current_user()
    return jsonify({"success": True, "data": user})


@app.route("/api/auth/profile", methods=["PUT"])
@login_required
def api_update_profile():
    try:
        user = get_current_user()
        data = request.get_json(force=True)
        updated = update_user_profile(user["id"], data)
        session["user"] = updated
        return jsonify({"success": True, "data": updated, "message": "Profile updated successfully."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Analytics & Dashboard Endpoints
# -------------------------------------------------------------

@app.route("/api/stats", methods=["GET"])
def api_stats():
    try:
        data = get_dashboard_analytics()
        return jsonify({"success": True, "data": data})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Event Endpoints (CRUD)
# -------------------------------------------------------------

@app.route("/api/events", methods=["GET"])
def api_get_events():
    category = request.args.get("category")
    status = request.args.get("status")
    search = request.args.get("search")
    try:
        events = get_all_events(category=category, status=status, search=search)
        return jsonify({"success": True, "data": events, "count": len(events)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>", methods=["GET"])
def api_get_event(event_id):
    try:
        event = get_event_by_id(event_id)
        if not event:
            return jsonify({"success": False, "error": "Event not found"}), 404
        return jsonify({"success": True, "data": event})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>/availability", methods=["GET"])
def api_event_availability(event_id):
    try:
        event = get_event_by_id(event_id)
        if not event:
            return jsonify({"success": False, "error": "Event not found."}), 404
        return jsonify({
            "success": True,
            "data": {
                "event_id": event["id"],
                "title": event["title"],
                "capacity": event["capacity"],
                "registered_count": event["registered_count"],
                "seats_remaining": event["seats_remaining"],
                "waitlist_count": event.get("waitlist_count", 0),
                "availability_status": event.get("availability_status", "Available"),
                "semaphore_permits": event.get("semaphore_permits", event["seats_remaining"])
            }
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events", methods=["POST"])
@admin_required
def api_create_event():
    try:
        data = request.get_json(force=True)
        new_event = create_event(data)
        return jsonify({"success": True, "data": new_event, "message": "Event created successfully."}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>", methods=["PUT"])
@admin_required
def api_update_event(event_id):
    try:
        data = request.get_json(force=True)
        updated_event = update_event(event_id, data)
        if not updated_event:
            return jsonify({"success": False, "error": "Event not found"}), 404
        return jsonify({"success": True, "data": updated_event, "message": "Event updated successfully."})
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>", methods=["DELETE"])
@admin_required
def api_delete_event(event_id):
    try:
        deleted = delete_event(event_id)
        if not deleted:
            return jsonify({"success": False, "error": "Event not found"}), 404
        return jsonify({"success": True, "message": "Event deleted successfully."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Registration Endpoints
# -------------------------------------------------------------

@app.route("/api/registrations", methods=["GET"])
def api_get_registrations():
    event_id = request.args.get("event_id", type=int)
    status = request.args.get("status")
    search = request.args.get("search")
    user_id = request.args.get("user_id", type=int)

    # If current user is student and not asking for a specific public manifest, filter to their registrations
    user = get_current_user()
    if user and user.get("role") == "student" and not user_id:
        user_id = user["id"]

    try:
        registrations = get_all_registrations(event_id=event_id, status=status, search=search, user_id=user_id)
        return jsonify({"success": True, "data": registrations, "count": len(registrations)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/my-registrations", methods=["GET"])
@login_required
def api_my_registrations():
    try:
        user = get_current_user()
        registrations = get_all_registrations(user_id=user["id"])
        # Also include any matching by email
        if not registrations:
            registrations = get_all_registrations(search=user["email"])
        return jsonify({"success": True, "data": registrations, "count": len(registrations)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/registrations", methods=["POST"])
def api_create_registration():
    try:
        data = request.get_json(force=True)
        user = get_current_user()
        if user:
            data.setdefault("user_id", user["id"])
            data.setdefault("attendee_name", user["name"])
            data.setdefault("attendee_email", user["email"])
            if user.get("organization"):
                data.setdefault("organization", user["organization"])

        reg = register_attendee(data)
        return jsonify({"success": True, "data": reg, "message": "Registration successful! Your digital ticket is ready."}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/registrations/<int:reg_id>/status", methods=["PATCH"])
def api_update_registration_status(reg_id):
    try:
        data = request.get_json(force=True)
        new_status = data.get("status")
        if not new_status:
            return jsonify({"success": False, "error": "Field 'status' is required"}), 400

        user = get_current_user()
        # If user is student, they can only cancel their own registration
        if user and user.get("role") == "student":
            if new_status != "Cancelled":
                return jsonify({"success": False, "error": "Students can only cancel their own registrations."}), 403

        updated = update_registration_status(reg_id, new_status)
        if not updated:
            return jsonify({"success": False, "error": "Registration not found"}), 404

        msg = f"Status updated to '{new_status}'"
        if updated.get("auto_promoted_waitlist"):
            promoted = updated["auto_promoted_waitlist"]
            msg += f". Auto-promoted waitlisted student: {promoted['attendee_name']} ({promoted['attendee_email']})!"

        return jsonify({"success": True, "data": updated, "message": msg})
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/registrations/<int:reg_id>", methods=["DELETE"])
@admin_required
def api_delete_registration(reg_id):
    try:
        deleted = delete_registration(reg_id)
        if not deleted:
            return jsonify({"success": False, "error": "Registration not found"}), 404
        return jsonify({"success": True, "message": "Registration deleted successfully."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/registrations/<int:reg_id>/switch", methods=["POST"])
@login_required
def api_switch_registration(reg_id):
    """
    Atomically switches an authenticated student's registration to a different workshop.
    Demonstrates Semaphore synchronization and SQLite BEGIN IMMEDIATE transactions.
    """
    try:
        data = request.get_json(force=True) if request.data else {}
        target_event_id = data.get("target_event_id")
        if not target_event_id:
            return jsonify({"success": False, "error": "Field 'target_event_id' is required."}), 400

        user = get_current_user()
        user_id = None if user.get("role") == "admin" else user["id"]

        result = switch_event_registration(reg_id, target_event_id, user_id=user_id)
        return jsonify({
            "success": True,
            "data": result,
            "message": result["message"]
        }), 200
    except PermissionError as pe:
        return jsonify({"success": False, "error": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/registrations/export", methods=["GET"])
@admin_required
def api_export_registrations():
    try:
        csv_data = export_registrations_as_csv()
        return Response(
            csv_data,
            mimetype="text/csv",
            headers={"Content-disposition": "attachment; filename=event_registrations.csv"}
        )
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Smart Waitlist Endpoints
# -------------------------------------------------------------

@app.route("/api/waitlist", methods=["POST"])
def api_join_waitlist():
    try:
        data = request.get_json(force=True)
        user = get_current_user()
        if user:
            data.setdefault("user_id", user["id"])
            data.setdefault("attendee_name", user["name"])
            data.setdefault("attendee_email", user["email"])
            if user.get("organization"):
                data.setdefault("organization", user["organization"])

        result = join_waitlist(data)
        return jsonify({"success": True, "data": result, "message": result["message"]}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>/waitlist", methods=["GET"])
@admin_required
def api_get_waitlist(event_id):
    try:
        waitlist = get_event_waitlist(event_id)
        return jsonify({"success": True, "data": waitlist, "count": len(waitlist)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# QR Ticket Validation & Attendance Scanning
# -------------------------------------------------------------

@app.route("/api/tickets/<ticket_code>", methods=["GET"])
def api_verify_ticket(ticket_code):
    try:
        result = verify_ticket(ticket_code)
        return jsonify({"success": True, "data": result})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/tickets/scan", methods=["POST"])
@admin_required
def api_scan_ticket():
    try:
        data = request.get_json(force=True)
        ticket_code = data.get("ticket_code")
        if not ticket_code:
            return jsonify({"success": False, "error": "Ticket code is required."}), 400

        updated_reg = checkin_ticket(ticket_code)
        return jsonify({
            "success": True,
            "data": updated_reg,
            "message": f"Verified & Checked-in: {updated_reg['attendee_name']} for {updated_reg['event_title']}!"
        })
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Certificate Generation & Verification
# -------------------------------------------------------------

@app.route("/api/certificates/<int:registration_id>/download", methods=["GET"])
def api_download_certificate(registration_id):
    try:
        user = get_current_user()

        # Query registration to enforce ownership security
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, user_id, attendee_email, ticket_code FROM registrations WHERE id = ?", (registration_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return jsonify({"success": False, "error": "Registration record not found."}), 404

        reg_info = dict_from_row(row)
        req_ticket_code = request.args.get("ticket_code")

        # Security Check: Students must only access their own certificates
        if user:
            is_authorized = (
                user.get("role") == "admin" or 
                (reg_info.get("user_id") and reg_info["user_id"] == user["id"]) or 
                (reg_info.get("attendee_email", "").lower() == user["email"].lower())
            )
            if not is_authorized:
                return jsonify({"success": False, "error": "Unauthorized. You may only download your own certificate."}), 403
        elif req_ticket_code:
            # Unauthenticated access via valid ticket credential token
            if req_ticket_code.strip() != (reg_info.get("ticket_code") or "").strip():
                return jsonify({"success": False, "error": "Invalid ticket credential code for this certificate."}), 403
        else:
            return jsonify({"success": False, "error": "Authentication or valid ticket credential required to download certificate."}), 401

        buffer, cert, reg = generate_certificate_pdf(registration_id)
        return Response(
            buffer.getvalue(),
            mimetype="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=EventPulse_Certificate_{cert['certificate_code']}.pdf"}
        )
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/certificates/verify/<string:certificate_code>", methods=["GET"])
def api_verify_certificate(certificate_code):
    try:
        res = verify_certificate_code(certificate_code)
        return jsonify({"success": True, "data": res})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/my-certificates", methods=["GET"])
@login_required
def api_my_certificates():
    try:
        user = get_current_user()
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                c.id, c.certificate_code, c.registration_id, c.event_id, c.attendee_name, c.issued_at,
                e.title AS event_title, e.category AS event_category, e.date AS event_date,
                e.speaker AS event_speaker
            FROM certificates c
            JOIN events e ON c.event_id = e.id
            JOIN registrations r ON c.registration_id = r.id
            WHERE c.user_id = ? OR LOWER(r.attendee_email) = ?
            ORDER BY c.issued_at DESC;
        """, (user["id"], user["email"].strip().lower()))
        rows = cursor.fetchall()
        conn.close()
        certs = [dict_from_row(r) for r in rows]
        return jsonify({"success": True, "data": certs, "count": len(certs)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Event Reminders & Notification Endpoints
# -------------------------------------------------------------

@app.route("/api/events/<int:event_id>/reminders", methods=["POST"])
@admin_required
def api_send_single_event_reminders(event_id):
    """Sends event reminders for a specific workshop."""
    try:
        results = send_event_reminders(event_id=event_id)
        return jsonify({"success": True, "data": results, "message": f"Reminders processed: {results['reminders_sent']} sent, {results['duplicates_skipped']} skipped."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/reminders/send-upcoming", methods=["POST"])
@admin_required
def api_send_all_upcoming_reminders():
    """Sends event reminders for all active upcoming workshops."""
    try:
        results = send_event_reminders()
        return jsonify({"success": True, "data": results, "message": f"Upcoming reminders processed: {results['reminders_sent']} sent, {results['duplicates_skipped']} duplicates skipped."})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/notifications", methods=["GET"])
@login_required
def api_notifications():
    try:
        user = get_current_user()
        notes = get_user_notifications(user_id=user["id"], email=user["email"])
        return jsonify({"success": True, "data": notes, "count": len(notes)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Phase 4: Event Recommendations & Feedback Routes
# -------------------------------------------------------------

@app.route("/api/recommendations", methods=["GET"])
def api_recommendations():
    """Returns rule-based event recommendations tailored to student interests & history."""
    try:
        user = get_current_user()
        limit = int(request.args.get("limit", 6))
        user_id = user["id"] if user else None
        recs = get_event_recommendations(user_id=user_id, limit=limit)
        return jsonify({"success": True, "data": recs, "count": len(recs)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>/feedback", methods=["POST"])
def api_submit_feedback(event_id):
    """Submits student rating and review for an event with duplicate prevention."""
    try:
        data = request.get_json(force=True)
        user = get_current_user()

        attendee_name = data.get("attendee_name") or (user["name"] if user else "")
        attendee_email = data.get("attendee_email") or (user["email"] if user else "")
        rating = data.get("rating")
        comment = data.get("comment", "")
        user_id = user["id"] if user else None

        res = submit_event_feedback(
            event_id=event_id,
            attendee_name=attendee_name,
            attendee_email=attendee_email,
            rating=rating,
            comment=comment,
            user_id=user_id
        )
        return jsonify({"success": True, "data": res, "message": res["message"]}), 201
    except ValueError as ve:
        return jsonify({"success": False, "error": str(ve)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/events/<int:event_id>/feedback", methods=["GET"])
def api_get_feedback(event_id):
    """Retrieves all reviews and star breakdown for an event."""
    try:
        res = get_event_feedback(event_id)
        return jsonify({"success": True, "data": res})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/admin/feedback-summary", methods=["GET"])
@admin_required
def api_admin_feedback_summary():
    """Generates overall feedback statistics for administrators."""
    try:
        res = get_admin_feedback_summary()
        return jsonify({"success": True, "data": res})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Phase 5: Interactive Calendar API
# -------------------------------------------------------------

@app.route("/api/calendar-events", methods=["GET"])
def api_calendar_events():
    """Returns all events structured for calendar rendering."""
    try:
        category = request.args.get("category")
        status = request.args.get("status")
        events = get_all_events(category=category, status=status)
        calendar_data = []
        for ev in events:
            calendar_data.append({
                "id": ev["id"],
                "title": ev["title"],
                "category": ev["category"],
                "date": ev["date"],
                "time": ev["time"],
                "location": ev["location"],
                "speaker": ev["speaker"],
                "capacity": ev["capacity"],
                "seats_remaining": ev["seats_remaining"],
                "is_full": ev["is_full"],
                "status": ev["status"],
                "avg_rating": ev.get("avg_rating", 0),
                "price": ev.get("price", 0)
            })
        return jsonify({"success": True, "data": calendar_data, "count": len(calendar_data)})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# -------------------------------------------------------------
# Demo Data Management
# -------------------------------------------------------------

@app.route("/api/reset-demo", methods=["POST"])
@admin_required
def api_reset_demo():
    try:
        init_db(force_reseed=True)
        return jsonify({"success": True, "message": "Demo data and default accounts reset successfully!"})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug_mode = os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    print(f"Starting Event Registration Dashboard on http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=debug_mode)

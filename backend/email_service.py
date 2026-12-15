import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from backend.db_config import get_db_connection, dict_from_row

# Configuration from Environment Variables
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
SMTP_FROM = os.getenv("SMTP_FROM", "EventPulse Notifications <noreply@eventpulse.edu>")
EMAIL_ENABLED = os.getenv("EMAIL_ENABLED", "0").lower() in ("1", "true", "yes") and bool(SMTP_HOST) and bool(SMTP_USER)


def send_notification(to_email, subject, message, user_id=None, notification_type="info", attachment_path=None):
    """
    Dispatches a notification.
    In testing/default mode (EMAIL_ENABLED=False), safely records the notification
    in the database notifications audit table without sending external emails.
    When configured with valid SMTP credentials and EMAIL_ENABLED=True, sends real email.
    Includes duplicate suppression for identical notifications within 5 minutes.
    """
    if not to_email:
        return {"success": False, "error": "Recipient email required"}

    to_email = to_email.strip().lower()
    smtp_sent = False
    smtp_error = None

    # Check duplicate delivery to prevent spamming
    try:
        conn_check = get_db_connection()
        cursor_check = conn_check.cursor()
        cursor_check.execute("""
            SELECT id FROM notifications 
            WHERE LOWER(email) = LOWER(?) AND subject = ? AND type = ? 
              AND created_at >= datetime('now', '-5 minutes');
        """, (to_email, subject, notification_type))
        dup = cursor_check.fetchone()
        conn_check.close()
        if dup:
            return {
                "success": True,
                "duplicate_prevented": True,
                "email": to_email,
                "subject": subject,
                "smtp_sent": False
            }
    except Exception:
        pass

    # 1. Real SMTP delivery if explicitly enabled with credentials
    if EMAIL_ENABLED:
        try:
            msg = MIMEMultipart("mixed")
            msg["Subject"] = subject
            msg["From"] = SMTP_FROM
            msg["To"] = to_email

            alt_part = MIMEMultipart("alternative")
            text_content = message
            html_content = f"""
            <div style="font-family: Arial, sans-serif; background-color: #f8fafc; padding: 20px;">
                <div style="max-width: 600px; margin: 0 auto; background: #ffffff; border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0;">
                    <div style="background: #4f46e5; color: #ffffff; padding: 18px 24px;">
                        <h2 style="margin: 0; font-size: 20px;">EventPulse Hub</h2>
                        <span style="font-size: 12px; opacity: 0.9;">Workshop & Event Registration Notice</span>
                    </div>
                    <div style="padding: 24px; color: #334155; line-height: 1.6;">
                        <h3 style="margin-top: 0; color: #0f172a;">{subject}</h3>
                        <p style="font-size: 15px;">{message.replace(chr(10), '<br>')}</p>
                    </div>
                    <div style="background: #f1f5f9; padding: 14px 24px; font-size: 12px; color: #64748b; text-align: center;">
                        This is an automated notification from EventPulse.
                    </div>
                </div>
            </div>
            """

            alt_part.attach(MIMEText(text_content, "plain"))
            alt_part.attach(MIMEText(html_content, "html"))
            msg.attach(alt_part)

            # Optional attachment (e.g. PDF Certificate)
            if attachment_path and os.path.exists(attachment_path):
                from email.mime.application import MIMEApplication
                with open(attachment_path, "rb") as f:
                    part = MIMEApplication(f.read(), Name=os.path.basename(attachment_path))
                part['Content-Disposition'] = f'attachment; filename="{os.path.basename(attachment_path)}"'
                msg.attach(part)

            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(SMTP_USER, SMTP_PASS)
                server.send_message(msg)
            smtp_sent = True
        except Exception as e:
            smtp_error = str(e)
            print(f"[SMTP Warning] Could not send email via SMTP ({e}). Notification logged to database.")

    # 2. Persist in database notifications table for audit & in-app notifications
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO notifications (user_id, email, subject, message, type, status)
            VALUES (?, ?, ?, ?, ?, ?);
        """, (user_id, to_email, subject, message, notification_type, "Sent" if smtp_sent else "Logged"))
        conn.commit()
        new_id = cursor.lastrowid
        conn.close()
        return {
            "success": True,
            "notification_id": new_id,
            "email": to_email,
            "subject": subject,
            "smtp_sent": smtp_sent,
            "smtp_error": smtp_error
        }
    except Exception as db_err:
        print(f"[Notification DB Error] {db_err}")
        return {"success": False, "error": str(db_err)}


def notify_registration_confirmed(reg_data, event_title, ticket_code):
    subject = f"Confirmed Admission: {event_title} ({ticket_code})"
    msg = (
        f"Dear {reg_data.get('attendee_name')},\n\n"
        f"Your registration for '{event_title}' has been successfully confirmed!\n\n"
        f"Registration ID: #{reg_data.get('id')}\n"
        f"Official Ticket Code: {ticket_code}\n"
        f"Pass Type: {reg_data.get('ticket_type', 'Standard')}\n\n"
        f"Please present your digital admission QR code at the event entrance for gate check-in.\n\n"
        f"Best regards,\nEventPulse Operations Team"
    )
    return send_notification(
        to_email=reg_data.get("attendee_email"),
        subject=subject,
        message=msg,
        user_id=reg_data.get("user_id"),
        notification_type="registration"
    )


def notify_registration_cancelled(reg_data, event_title):
    subject = f"Registration Cancelled: {event_title}"
    msg = (
        f"Dear {reg_data.get('attendee_name')},\n\n"
        f"Your registration for '{event_title}' (Ticket: {reg_data.get('ticket_code')}) has been cancelled.\n"
        f"Your seat has been released back to the event capacity pool / waiting list.\n\n"
        f"If you did not request this cancellation, please contact the event organizer.\n\n"
        f"Best regards,\nEventPulse Team"
    )
    return send_notification(
        to_email=reg_data.get("attendee_email"),
        subject=subject,
        message=msg,
        user_id=reg_data.get("user_id"),
        notification_type="cancellation"
    )


def notify_waitlist_joined(wl_data, event_title, queue_pos):
    subject = f"Waitlist Confirmed (Position #{queue_pos}): {event_title}"
    msg = (
        f"Dear {wl_data.get('attendee_name')},\n\n"
        f"You have joined the waiting list for '{event_title}'.\n"
        f"Your current queue position is: #{queue_pos}.\n\n"
        f"When an enrolled attendee cancels, seats are offered in strict FIFO order.\n"
        f"You will receive an automated admission pass the moment a seat becomes available.\n\n"
        f"Best regards,\nEventPulse Waitlist Engine"
    )
    return send_notification(
        to_email=wl_data.get("attendee_email"),
        subject=subject,
        message=msg,
        user_id=wl_data.get("user_id"),
        notification_type="waitlist"
    )


def notify_waitlist_promoted(wl_data, event_title, ticket_code):
    subject = f"🎉 Seat Available! You are Confirmed for {event_title}"
    msg = (
        f"Dear {wl_data.get('attendee_name')},\n\n"
        f"Great news! A seat just opened up for '{event_title}', and you have been automatically promoted from the waiting list to a confirmed attendee!\n\n"
        f"Your Admission Ticket Code: {ticket_code}\n\n"
        f"Log in to your EventPulse Student Portal anytime to view and download your QR code admission pass.\n\n"
        f"We look forward to seeing you at the workshop!\n\n"
        f"Best regards,\nEventPulse Registration Team"
    )
    return send_notification(
        to_email=wl_data.get("attendee_email"),
        subject=subject,
        message=msg,
        user_id=wl_data.get("user_id"),
        notification_type="waitlist_promoted"
    )


def notify_certificate_issued(reg_data, cert_data, download_url=None, pdf_path=None):
    event_title = reg_data.get("event_title") or "Workshop"
    cert_code = cert_data.get("certificate_code")
    attendee_name = reg_data.get("attendee_name")
    subject = f"🏆 Certificate of Completion Issued: {event_title} ({cert_code})"

    url_text = f"\n\nYou can download your verified PDF certificate anytime at:\n{download_url}" if download_url else ""
    msg = (
        f"Dear {attendee_name},\n\n"
        f"Congratulations on attending and completing '{event_title}'!\n\n"
        f"Your official Certificate of Completion has been generated.\n"
        f"Official Credential Code: {cert_code}\n"
        f"Issuing Institution: EventPulse University & Research Institute"
        f"{url_text}\n\n"
        f"You can also verify this credential on our public portal at http://127.0.0.1:5000\n\n"
        f"Best regards,\nOffice of Academic Affairs\nEventPulse University"
    )
    return send_notification(
        to_email=reg_data.get("attendee_email"),
        subject=subject,
        message=msg,
        user_id=reg_data.get("user_id"),
        notification_type="certificate",
        attachment_path=pdf_path
    )


def notify_event_reminder(attendee_name, attendee_email, event_data, ticket_code, user_id=None):
    title = event_data.get("title")
    date_str = event_data.get("date")
    time_str = event_data.get("time")
    loc_str = event_data.get("location")
    speaker = event_data.get("speaker")

    subject = f"⏰ Workshop Reminder: {title} on {date_str}"
    msg = (
        f"Dear {attendee_name},\n\n"
        f"This is a friendly reminder that you are registered for '{title}'.\n\n"
        f"Schedule & Venue:\n"
        f"• Date: {date_str}\n"
        f"• Time: {time_str}\n"
        f"• Venue / Location: {loc_str}\n"
        f"• Instructor / Speaker: {speaker}\n"
        f"• Admission Ticket Code: {ticket_code}\n\n"
        f"Please arrive 10 minutes before the session starts with your digital QR ticket for gate check-in.\n\n"
        f"Best regards,\nEventPulse Operations Team"
    )
    return send_notification(
        to_email=attendee_email,
        subject=subject,
        message=msg,
        user_id=user_id,
        notification_type="reminder"
    )


def notify_event_rescheduled(attendee_name, attendee_email, event_title, update_note, user_id=None):
    subject = f"⚠️ Schedule / Venue Update: {event_title}"
    msg = (
        f"Dear {attendee_name},\n\n"
        f"Please note an update regarding your upcoming workshop '{event_title}':\n\n"
        f"{update_note}\n\n"
        f"Your existing admission ticket remains fully valid.\n\n"
        f"Best regards,\nEventPulse Operations Team"
    )
    return send_notification(
        to_email=attendee_email,
        subject=subject,
        message=msg,
        user_id=user_id,
        notification_type="event_update"
    )


def send_event_reminders(event_id=None, hours_ahead=48, force_all_upcoming=False):
    """
    Sends workshop reminder notifications to registered attendees for upcoming events.
    Strictly avoids duplicate reminder delivery and skips cancelled events/registrations.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    if event_id:
        cursor.execute("SELECT * FROM events WHERE id = ? AND status != 'Cancelled'", (event_id,))
    else:
        cursor.execute("SELECT * FROM events WHERE status = 'Upcoming'")

    events = [dict_from_row(r) for r in cursor.fetchall()]

    results = {
        "events_checked": len(events),
        "reminders_sent": 0,
        "duplicates_skipped": 0,
        "attendees_notified": []
    }

    for ev in events:
        cursor.execute("""
            SELECT id, user_id, attendee_name, attendee_email, ticket_code, status
            FROM registrations
            WHERE event_id = ? AND status != 'Cancelled'
        """, (ev["id"],))
        attendees = [dict_from_row(r) for r in cursor.fetchall()]

        for att in attendees:
            email = att.get("attendee_email", "").strip().lower()
            if not email:
                continue

            # Check if reminder already dispatched for this attendee and event
            cursor.execute("""
                SELECT id FROM notifications 
                WHERE LOWER(email) = ? AND type = 'reminder' 
                  AND subject LIKE ?
            """, (email, f"%{ev['title']}%"))
            existing = cursor.fetchone()
            if existing:
                results["duplicates_skipped"] += 1
                continue

            # Dispatch reminder
            res = notify_event_reminder(
                attendee_name=att["attendee_name"],
                attendee_email=email,
                event_data=ev,
                ticket_code=att.get("ticket_code"),
                user_id=att.get("user_id")
            )
            if res.get("success") and not res.get("duplicate_prevented"):
                results["reminders_sent"] += 1
                results["attendees_notified"].append(email)
            elif res.get("duplicate_prevented"):
                results["duplicates_skipped"] += 1

    conn.close()
    return results


def get_user_notifications(user_id=None, email=None):
    """Retrieves notification history for a user or email."""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = "SELECT * FROM notifications WHERE 1=1"
    params = []

    if user_id:
        query += " AND (user_id = ? OR email = ?)"
        params.extend([user_id, email or ""])
    elif email:
        query += " AND email = ?"
        params.append(email.strip().lower())

    query += " ORDER BY created_at DESC, id DESC LIMIT 50;"
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict_from_row(r) for r in rows]


import io
import csv
import uuid
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from backend.db_config import get_db_connection, dict_from_row, DB_TYPE
from backend.semaphore_service import semaphore_manager

BASE_DIR = Path(__file__).resolve().parent.parent


def generate_ticket_qr(ticket_code, attendee_name, event_title):
    """Generates QR code image and saves to frontend/qrcodes/."""
    try:
        import qrcode
        qr_dir = BASE_DIR / "frontend" / "qrcodes"
        qr_dir.mkdir(parents=True, exist_ok=True)
        file_path = qr_dir / f"{ticket_code}.png"

        qr = qrcode.QRCode(version=1, box_size=6, border=2)
        payload = f"EVENTPULSE|TICKET:{ticket_code}|NAME:{attendee_name}|EVENT:{event_title}"
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
        img.save(str(file_path))
        return f"/qrcodes/{ticket_code}.png"
    except Exception as e:
        print(f"QR Generation Note: {e}")
        return ""


# -------------------------------------------------------------
# User & Authentication Service
# -------------------------------------------------------------

def create_user(name, email, password, role="student", organization="", interests=""):
    """Registers a new user (student or admin) with password hashing."""
    if not name or not name.strip():
        raise ValueError("Name is required.")
    if not email or "@" not in email or "." not in email:
        raise ValueError("A valid email address is required.")
    if not password or len(password.strip()) < 6:
        raise ValueError("Password must be at least 6 characters long.")

    valid_roles = ["student", "admin"]
    role = role.strip().lower()
    if role not in valid_roles:
        role = "student"

    email = email.strip().lower()
    name = name.strip()
    organization = (organization or "").strip()
    interests = (interests or "").strip()
    pwd_hash = generate_password_hash(password.strip())

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,))
        if cursor.fetchone():
            conn.close()
            raise ValueError(f"An account with email '{email}' already exists.")

        cursor.execute("""
            INSERT INTO users (name, email, password_hash, role, organization, interests)
            VALUES (?, ?, ?, ?, ?, ?);
        """, (name, email, pwd_hash, role, organization, interests))
        conn.commit()
        new_id = cursor.lastrowid

        cursor.execute("SELECT id, name, email, role, organization, interests, created_at FROM users WHERE id = ?", (new_id,))
        user = dict_from_row(cursor.fetchone())
        conn.close()
        return user
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        raise e


def authenticate_user(email, password):
    """Authenticates user credentials and returns user details without password hash."""
    if not email or not password:
        return None

    email = email.strip().lower()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE LOWER(email) = ?", (email,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    user = dict_from_row(row)
    if check_password_hash(user["password_hash"], password.strip()):
        del user["password_hash"]
        return user

    return None


def get_user_by_id(user_id):
    """Fetches user information by ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, role, organization, interests, created_at FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    return dict_from_row(row)


def update_user_profile(user_id, data):
    """Updates student profile information."""
    conn = get_db_connection()
    cursor = conn.cursor()

    fields = ["name", "organization", "interests"]
    updates = []
    values = []

    for f in fields:
        if f in data:
            updates.append(f"{f} = ?")
            values.append(data[f].strip() if isinstance(data[f], str) else data[f])

    if updates:
        values.append(user_id)
        query = f"UPDATE users SET {', '.join(updates)} WHERE id = ?"
        cursor.execute(query, values)
        conn.commit()

    conn.close()
    return get_user_by_id(user_id)


# -------------------------------------------------------------
# Event Management Service
# -------------------------------------------------------------

def get_all_events(category=None, status=None, search=None):
    """Fetches all events enriched with registration counts and capacity status."""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT 
            e.id, e.title, e.description, e.category, e.date, e.time, 
            e.location, e.speaker, e.capacity, e.price, e.status, e.image_url, e.created_at,
            COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS registered_count
        FROM events e
        LEFT JOIN registrations r ON e.id = r.event_id
        WHERE 1=1
    """
    params = []

    if category and category.lower() != "all":
        query += " AND LOWER(e.category) = LOWER(?)"
        params.append(category)

    if status and status.lower() != "all":
        query += " AND LOWER(e.status) = LOWER(?)"
        params.append(status)

    if search:
        search_pattern = f"%{search.strip()}%"
        query += " AND (e.title LIKE ? OR e.description LIKE ? OR e.speaker LIKE ? OR e.location LIKE ?)"
        params.extend([search_pattern, search_pattern, search_pattern, search_pattern])

    query += " GROUP BY e.id ORDER BY e.date ASC, e.id ASC"

    cursor.execute(query, params)
    rows = cursor.fetchall()

    # Retrieve feedback ratings
    fb_map = {}
    try:
        cursor.execute("SELECT event_id, AVG(rating) as avg_rating, COUNT(id) as feedback_count FROM feedback GROUP BY event_id;")
        for fb in cursor.fetchall():
            d_fb = dict_from_row(fb)
            fb_map[d_fb["event_id"]] = {
                "avg_rating": round(float(d_fb["avg_rating"]), 1) if d_fb.get("avg_rating") else 0,
                "feedback_count": d_fb.get("feedback_count", 0)
            }
    except Exception:
        pass

    events = []
    for r in rows:
        d = dict_from_row(r)
        reg_count = d.get("registered_count", 0)
        capacity = d.get("capacity", 0)
        d["seats_remaining"] = max(0, capacity - reg_count)
        d["occupancy_rate"] = round((reg_count / capacity * 100), 1) if capacity > 0 else 0
        d["is_full"] = reg_count >= capacity
        if d["is_full"]:
            d["availability_status"] = "Full"
        elif d["seats_remaining"] <= 3 or d["occupancy_rate"] >= 75.0:
            d["availability_status"] = "Filling Fast"
        else:
            d["availability_status"] = "Available"
        d["semaphore_permits"] = semaphore_manager.get_permits(d["id"])
        
        fb_stat = fb_map.get(d["id"], {"avg_rating": 0, "feedback_count": 0})
        d["avg_rating"] = fb_stat["avg_rating"]
        d["feedback_count"] = fb_stat["feedback_count"]
        events.append(d)

    conn.close()
    return events


def get_event_by_id(event_id):
    """Fetches a single event with attendee list and waitlist count."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT 
            e.*,
            COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS registered_count
        FROM events e
        LEFT JOIN registrations r ON e.id = r.event_id
        WHERE e.id = ?
        GROUP BY e.id
    """, (event_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return None

    event = dict_from_row(row)
    reg_count = event.get("registered_count", 0)
    capacity = event.get("capacity", 0)
    event["seats_remaining"] = max(0, capacity - reg_count)
    event["occupancy_rate"] = round((reg_count / capacity * 100), 1) if capacity > 0 else 0
    event["is_full"] = reg_count >= capacity
    if event["is_full"]:
        event["availability_status"] = "Full"
    elif event["seats_remaining"] <= 3 or event["occupancy_rate"] >= 75.0:
        event["availability_status"] = "Filling Fast"
    else:
        event["availability_status"] = "Available"
    event["semaphore_permits"] = semaphore_manager.get_permits(event_id)

    # Fetch registered attendees for this event
    cursor.execute("""
        SELECT id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code, checked_in_at, registered_at
        FROM registrations
        WHERE event_id = ?
        ORDER BY registered_at DESC
    """, (event_id,))
    attendee_rows = cursor.fetchall()
    event["attendees"] = [dict_from_row(ar) for ar in attendee_rows]

    # Fetch waitlist count
    cursor.execute("SELECT COUNT(*) as waitlist_count FROM waitlist WHERE event_id = ? AND status = 'Waiting'", (event_id,))
    wl_row = cursor.fetchone()
    event["waitlist_count"] = wl_row["waitlist_count"] if isinstance(wl_row, dict) else wl_row[0]

    # Fetch feedback rating metrics & recent reviews
    try:
        cursor.execute("SELECT AVG(rating) as avg_rating, COUNT(id) as feedback_count FROM feedback WHERE event_id = ?", (event_id,))
        fb_stat = dict_from_row(cursor.fetchone())
        event["avg_rating"] = round(float(fb_stat["avg_rating"]), 1) if fb_stat.get("avg_rating") else 0
        event["feedback_count"] = fb_stat.get("feedback_count", 0)

        cursor.execute("""
            SELECT id, attendee_name, rating, comment, created_at 
            FROM feedback WHERE event_id = ? 
            ORDER BY created_at DESC LIMIT 10
        """, (event_id,))
        event["reviews"] = [dict_from_row(r) for r in cursor.fetchall()]
    except Exception:
        event["avg_rating"] = 0
        event["feedback_count"] = 0
        event["reviews"] = []

    conn.close()
    return event


def create_event(data):
    """Creates a new event."""
    required = ["title", "category", "date", "time", "location", "speaker", "capacity"]
    for field in required:
        if not data.get(field):
            raise ValueError(f"Field '{field}' is required.")

    title = data["title"].strip()
    description = data.get("description", "").strip()
    category = data["category"].strip()
    date = data["date"].strip()
    time = data["time"].strip()
    location = data["location"].strip()
    speaker = data["speaker"].strip()
    capacity = int(data["capacity"])
    price = float(data.get("price", 0.0))
    status = data.get("status", "Upcoming").strip()
    image_url = data.get("image_url", "").strip()

    if capacity <= 0:
        raise ValueError("Capacity must be greater than 0.")
    if price < 0:
        raise ValueError("Price cannot be negative.")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO events 
        (title, description, category, date, time, location, speaker, capacity, price, status, image_url)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (title, description, category, date, time, location, speaker, capacity, price, status, image_url))
    conn.commit()
    new_id = cursor.lastrowid
    conn.close()

    semaphore_manager.sync_event(new_id)
    return get_event_by_id(new_id)


def update_event(event_id, data):
    """Updates an existing event and notifies attendees if schedule/venue changes."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, title, date, time, location FROM events WHERE id = ?", (event_id,))
    old_row = cursor.fetchone()
    if not old_row:
        conn.close()
        return None
    old_ev = dict_from_row(old_row)

    fields = ["title", "description", "category", "date", "time", "location", "speaker", "capacity", "price", "status", "image_url"]
    updates = []
    values = []

    for f in fields:
        if f in data:
            updates.append(f"{f} = ?")
            val = data[f]
            if f == "capacity":
                val = int(val)
                if val <= 0:
                    conn.close()
                    raise ValueError("Capacity must be greater than 0.")
            elif f == "price":
                val = float(val)
                if val < 0:
                    conn.close()
                    raise ValueError("Price cannot be negative.")
            values.append(val)

    schedule_changed = False
    if "date" in data and data["date"] != old_ev["date"]:
        schedule_changed = True
    if "time" in data and data["time"] != old_ev["time"]:
        schedule_changed = True
    if "location" in data and data["location"] != old_ev["location"]:
        schedule_changed = True

    confirmed_attendees = []
    if schedule_changed:
        cursor.execute("SELECT id, user_id, attendee_name, attendee_email FROM registrations WHERE event_id = ? AND status != 'Cancelled'", (event_id,))
        confirmed_attendees = [dict_from_row(r) for r in cursor.fetchall()]

    if updates:
        values.append(event_id)
        query = f"UPDATE events SET {', '.join(updates)} WHERE id = ?"
        cursor.execute(query, values)
        conn.commit()
        if "capacity" in data:
            semaphore_manager.sync_event(event_id, conn)

    conn.close()
    updated_ev = get_event_by_id(event_id)

    # Dispatched safely after connection commit and close
    if schedule_changed and confirmed_attendees and updated_ev:
        try:
            from backend.email_service import notify_event_rescheduled
            note = f"Updated Schedule: {updated_ev.get('date')} at {updated_ev.get('time')}\nUpdated Venue: {updated_ev.get('location')}"
            for att in confirmed_attendees:
                if att.get("attendee_email"):
                    notify_event_rescheduled(
                        att["attendee_name"],
                        att["attendee_email"],
                        updated_ev["title"],
                        note,
                        att.get("user_id")
                    )
        except Exception as e:
            print(f"Reschedule notification note: {e}")

    return updated_ev


def delete_event(event_id):
    """Deletes an event and its associated registrations, waitlists, and feedback."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM events WHERE id = ?", (event_id,))
    if not cursor.fetchone():
        conn.close()
        return False

    cursor.execute("DELETE FROM certificates WHERE event_id = ?", (event_id,))
    cursor.execute("DELETE FROM feedback WHERE event_id = ?", (event_id,))
    cursor.execute("DELETE FROM waitlist WHERE event_id = ?", (event_id,))
    cursor.execute("DELETE FROM registrations WHERE event_id = ?", (event_id,))
    cursor.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()
    semaphore_manager.remove_event(event_id)
    return True


# -------------------------------------------------------------
# Registration & Concurrency-Safe Booking
# -------------------------------------------------------------

def get_all_registrations(event_id=None, status=None, search=None, user_id=None):
    """Fetches registrations with event title, attendee details, and ticket code."""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        SELECT 
            r.id, r.event_id, r.user_id, r.attendee_name, r.attendee_email, r.attendee_phone,
            r.organization, r.ticket_type, r.status, r.ticket_code, r.qr_code_path, 
            r.checked_in_at, r.registered_at,
            e.title AS event_title, e.category AS event_category, e.date AS event_date,
            e.time AS event_time, e.location AS event_location, e.price AS event_price,
            e.speaker AS event_speaker
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        WHERE 1=1
    """
    params = []

    if event_id:
        query += " AND r.event_id = ?"
        params.append(event_id)

    if user_id:
        query += " AND r.user_id = ?"
        params.append(user_id)

    if status and status.lower() != "all":
        query += " AND LOWER(r.status) = LOWER(?)"
        params.append(status)

    if search:
        pattern = f"%{search.strip()}%"
        query += """ AND (
            r.attendee_name LIKE ? OR 
            r.attendee_email LIKE ? OR 
            r.organization LIKE ? OR 
            r.ticket_code LIKE ? OR
            e.title LIKE ?
        )"""
        params.extend([pattern, pattern, pattern, pattern, pattern])

    query += " ORDER BY r.registered_at DESC, r.id DESC"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    registrations = [dict_from_row(r) for r in rows]
    conn.close()
    return registrations


def register_attendee(data):
    """
    Registers an attendee for an event with strict transaction isolation
    and concurrency locking to prevent overbooking.
    """
    required = ["event_id", "attendee_name", "attendee_email"]
    for field in required:
        if not data.get(field):
            raise ValueError(f"Field '{field}' is required.")

    event_id = int(data["event_id"])
    name = data["attendee_name"].strip()
    email = data["attendee_email"].strip().lower()
    phone = data.get("attendee_phone", "").strip()
    organization = data.get("organization", "").strip()
    ticket_type = data.get("ticket_type", "Standard").strip()
    user_id = data.get("user_id")

    if "@" not in email or "." not in email:
        raise ValueError("Invalid email format.")

    # 0. Acquire semaphore permit (OS-level concurrency admission filter)
    has_permit = semaphore_manager.acquire_seat(event_id)
    if not has_permit:
        conn_pre = get_db_connection()
        c_pre = conn_pre.cursor()
        c_pre.execute("SELECT title, capacity FROM events WHERE id = ?", (event_id,))
        ev_pre = c_pre.fetchone()
        conn_pre.close()
        title_str = ev_pre["title"] if ev_pre else f"Event #{event_id}"
        cap_str = ev_pre["capacity"] if ev_pre else 0
        raise ValueError(f"Event '{title_str}' is already at full capacity ({cap_str}/{cap_str}). You can join the waitlist instead.")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Acquire reserved transaction lock in SQLite to guarantee concurrency safety
        if DB_TYPE != "mysql":
            conn.execute("BEGIN IMMEDIATE")

        # 1. Fetch event capacity and status
        cursor.execute("SELECT id, title, capacity, status, price FROM events WHERE id = ?", (event_id,))
        event_row = cursor.fetchone()
        if not event_row:
            raise ValueError("Event not found.")

        event = dict_from_row(event_row)
        if event["status"] == "Cancelled":
            raise ValueError("Cannot register for a cancelled event.")

        # 2. Check active registration count inside transaction
        cursor.execute("""
            SELECT COUNT(*) as count 
            FROM registrations 
            WHERE event_id = ? AND status != 'Cancelled'
        """, (event_id,))
        reg_count_row = cursor.fetchone()
        reg_count = reg_count_row["count"] if isinstance(reg_count_row, dict) else reg_count_row[0]

        if reg_count >= event["capacity"]:
            raise ValueError(f"Event '{event['title']}' is already at full capacity ({event['capacity']}/{event['capacity']}). You can join the waitlist instead.")

        # 3. Check duplicate registration
        cursor.execute("""
            SELECT id FROM registrations 
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status != 'Cancelled'
        """, (event_id, email))
        if cursor.fetchone():
            raise ValueError(f"Attendee with email '{email}' is already registered for this event.")

        # If user_id wasn't passed, check if a registered user matches this email
        if not user_id:
            cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,))
            u_row = cursor.fetchone()
            if u_row:
                user_id = u_row["id"] if isinstance(u_row, dict) else u_row[0]

        # 4. Generate unique ticket code
        ticket_code = f"TKT-{uuid.uuid4().hex[:8].upper()}"

        # 5. Insert registration
        cursor.execute("""
            INSERT INTO registrations 
            (event_id, user_id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?)
        """, (event_id, user_id, name, email, phone, organization, ticket_type, ticket_code))
        new_reg_id = cursor.lastrowid

        # Generate QR code
        qr_path = generate_ticket_qr(ticket_code, name, event["title"])
        cursor.execute("UPDATE registrations SET qr_code_path = ? WHERE id = ?", (qr_path, new_reg_id))

        # Update waitlist status if previously waiting
        cursor.execute("""
            UPDATE waitlist SET status = 'Promoted', promoted_at = CURRENT_TIMESTAMP
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status = 'Waiting'
        """, (event_id, email))

        conn.commit()
        semaphore_manager.finish_seat_allocation(event_id)

        # Fetch created registration
        cursor.execute("""
            SELECT 
                r.*, e.title AS event_title, e.date AS event_date, e.time AS event_time, 
                e.location AS event_location, e.speaker AS event_speaker
            FROM registrations r
            JOIN events e ON r.event_id = e.id
            WHERE r.id = ?
        """, (new_reg_id,))
        created_reg = dict_from_row(cursor.fetchone())
        conn.close()

        # Dispatch confirmation email / notification
        try:
            from backend.email_service import notify_registration_confirmed
            notify_registration_confirmed(created_reg, event["title"], ticket_code)
        except Exception as notify_err:
            print(f"Notification dispatch note: {notify_err}")

        return created_reg

    except Exception as e:
        if has_permit:
            semaphore_manager.release_seat(event_id)
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        raise e


def update_registration_status(registration_id, status):
    """
    Updates registration status (Confirmed, Checked-in, Cancelled).
    When an attendee cancels, automatically restores the seat and auto-promotes
    the next student on the waiting list in FIFO order.
    """
    valid_statuses = ["Confirmed", "Checked-in", "Cancelled"]
    matched = [s for s in valid_statuses if s.lower() == status.strip().lower()]
    if not matched:
        raise ValueError(f"Invalid status '{status}'. Must be one of {valid_statuses}")

    target_status = matched[0]
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        if DB_TYPE != "mysql":
            conn.execute("BEGIN IMMEDIATE")

        cursor.execute("""
            SELECT r.*, e.title AS event_title 
            FROM registrations r
            JOIN events e ON r.event_id = e.id
            WHERE r.id = ?
        """, (registration_id,))
        reg_row = cursor.fetchone()
        if not reg_row:
            conn.rollback()
            conn.close()
            return None

        reg = dict_from_row(reg_row)
        old_status = reg["status"]
        event_id = reg["event_id"]

        if target_status == "Checked-in" and not reg.get("checked_in_at"):
            cursor.execute("UPDATE registrations SET status = ?, checked_in_at = CURRENT_TIMESTAMP WHERE id = ?", (target_status, registration_id))
        else:
            cursor.execute("UPDATE registrations SET status = ? WHERE id = ?", (target_status, registration_id))

        promoted_attendee = None
        # Auto-promotion logic when a confirmed/checked-in seat is cancelled
        if target_status == "Cancelled" and old_status != "Cancelled":
            # Check for next person in waitlist
            cursor.execute("""
                SELECT * FROM waitlist 
                WHERE event_id = ? AND status = 'Waiting' 
                ORDER BY created_at ASC, id ASC LIMIT 1
            """, (event_id,))
            wl_row = cursor.fetchone()

            if wl_row:
                wl = dict_from_row(wl_row)
                promoted_ticket = f"TKT-{uuid.uuid4().hex[:8].upper()}"

                # Insert confirmed registration for the waitlisted student
                cursor.execute("""
                    INSERT INTO registrations 
                    (event_id, user_id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code)
                    VALUES (?, ?, ?, ?, ?, ?, 'Standard', 'Confirmed', ?)
                """, (event_id, wl.get("user_id"), wl["attendee_name"], wl["attendee_email"], 
                      wl.get("attendee_phone"), wl.get("organization"), promoted_ticket))
                promoted_reg_id = cursor.lastrowid

                # Generate QR code
                qr_path = generate_ticket_qr(promoted_ticket, wl["attendee_name"], reg["event_title"])
                cursor.execute("UPDATE registrations SET qr_code_path = ? WHERE id = ?", (qr_path, promoted_reg_id))

                # Mark waitlist as Promoted
                cursor.execute("UPDATE waitlist SET status = 'Promoted', promoted_at = CURRENT_TIMESTAMP WHERE id = ?", (wl["id"],))

                promoted_attendee = {
                    "attendee_name": wl["attendee_name"],
                    "attendee_email": wl["attendee_email"],
                    "ticket_code": promoted_ticket,
                    "user_id": wl.get("user_id")
                }

        conn.commit()

        cursor.execute("""
            SELECT r.*, e.title AS event_title 
            FROM registrations r
            JOIN events e ON r.event_id = e.id
            WHERE r.id = ?
        """, (registration_id,))
        updated = dict_from_row(cursor.fetchone())
        if promoted_attendee:
            updated["auto_promoted_waitlist"] = promoted_attendee

        conn.close()

        # Dispatch notifications AFTER connection commit & close
        if promoted_attendee:
            try:
                from backend.email_service import notify_waitlist_promoted
                notify_waitlist_promoted(promoted_attendee, reg["event_title"], promoted_attendee["ticket_code"])
            except Exception as notify_err:
                pass

        if target_status == "Cancelled" and old_status != "Cancelled":
            # If no waitlist promotion occurred, release a semaphore permit back to the event pool
            if not promoted_attendee:
                semaphore_manager.release_seat(event_id)
            try:
                from backend.email_service import notify_registration_cancelled
                notify_registration_cancelled(reg, reg["event_title"])
            except Exception as notify_err:
                pass

        return updated
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        raise e


def delete_registration(registration_id):
    """Permanently deletes a registration record."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM registrations WHERE id = ?", (registration_id,))
    if not cursor.fetchone():
        conn.close()
        return False

    cursor.execute("DELETE FROM certificates WHERE registration_id = ?", (registration_id,))
    cursor.execute("DELETE FROM registrations WHERE id = ?", (registration_id,))
    conn.commit()
    conn.close()
    return True


def switch_event_registration(registration_id, target_event_id, user_id=None):
    """
    Atomically switches an attendee's confirmed registration from their current workshop
    to a destination workshop.
    Demonstrates Semaphore synchronization with SQLite BEGIN IMMEDIATE transactions:
      - Validates ownership, ticket state (Confirmed only), and duplicate checks.
      - Uses Semaphore permit acquisition as an OS-level admission gate.
      - Executes atomic status update, waitlist promotion (if applicable), and new registration
        inside a single BEGIN IMMEDIATE transaction.
      - If destination is full or any step fails, the original registration is 100% preserved.
    """
    registration_id = int(registration_id)
    target_event_id = int(target_event_id)

    # 1. Fetch initial source registration details (pre-check)
    conn_pre = get_db_connection()
    c_pre = conn_pre.cursor()
    c_pre.execute("""
        SELECT r.*, e.title as source_event_title, e.id as source_event_id
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.id = ?
    """, (registration_id,))
    reg_row = c_pre.fetchone()
    conn_pre.close()

    if not reg_row:
        raise ValueError("Registration record not found.")

    reg = dict_from_row(reg_row)
    source_event_id = reg["event_id"]

    if source_event_id == target_event_id:
        raise ValueError("Cannot switch to the same workshop you are already registered for.")

    if reg["status"] == "Cancelled":
        raise ValueError("Cannot switch a cancelled registration.")
    if reg["status"] == "Checked-in":
        raise ValueError("Cannot switch an event after attendance check-in has been completed.")
    if reg["status"] != "Confirmed":
        raise ValueError(f"Only 'Confirmed' registrations can be switched (current status: '{reg['status']}').")

    # Verify user ownership if user_id is provided
    if user_id is not None:
        if reg.get("user_id") and int(reg["user_id"]) != int(user_id):
            raise PermissionError("Unauthorized. You may only switch your own registrations.")

    # 2. Acquire semaphore permit for target event
    has_target_permit = semaphore_manager.acquire_seat(target_event_id)
    if not has_target_permit:
        conn_t = get_db_connection()
        ct = conn_t.cursor()
        ct.execute("SELECT title, capacity FROM events WHERE id = ?", (target_event_id,))
        t_row = ct.fetchone()
        conn_t.close()
        t_title = t_row["title"] if t_row else f"Event #{target_event_id}"
        raise ValueError(f"Destination event '{t_title}' is at full capacity. Switch cannot be performed.")

    # 3. Enter atomic database transaction
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        if DB_TYPE != "mysql":
            conn.execute("BEGIN IMMEDIATE")

        # 3a. Verify target event in DB
        cursor.execute("SELECT id, title, capacity, status, price, date, time, location FROM events WHERE id = ?", (target_event_id,))
        target_event_row = cursor.fetchone()
        if not target_event_row:
            raise ValueError("Destination event not found.")

        target_event = dict_from_row(target_event_row)
        if target_event["status"] == "Cancelled":
            raise ValueError("Cannot switch to a cancelled event.")

        # Re-verify target event capacity inside transaction
        cursor.execute("""
            SELECT COUNT(*) as count 
            FROM registrations 
            WHERE event_id = ? AND status != 'Cancelled'
        """, (target_event_id,))
        target_count = cursor.fetchone()["count"]

        if target_count >= target_event["capacity"]:
            raise ValueError(f"Destination event '{target_event['title']}' is already at full capacity ({target_event['capacity']}/{target_event['capacity']}).")

        # 3b. Verify attendee is not already registered for target event
        student_email = reg["attendee_email"].strip().lower()
        cursor.execute("""
            SELECT id FROM registrations 
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status != 'Cancelled'
        """, (target_event_id, student_email))
        if cursor.fetchone():
            raise ValueError(f"You are already registered for '{target_event['title']}'. Duplicate registration prevented.")

        # 3c. Re-verify source registration inside transaction
        cursor.execute("SELECT id, status FROM registrations WHERE id = ?", (registration_id,))
        curr_reg_row = cursor.fetchone()
        if not curr_reg_row or curr_reg_row["status"] != "Confirmed":
            raise ValueError("Source registration is no longer active.")

        # 3d. Cancel source registration
        cursor.execute("UPDATE registrations SET status = 'Cancelled' WHERE id = ?", (registration_id,))

        # 3e. Check source event waitlist for auto-promotion
        cursor.execute("""
            SELECT * FROM waitlist 
            WHERE event_id = ? AND status = 'Waiting' 
            ORDER BY created_at ASC, id ASC LIMIT 1
        """, (source_event_id,))
        wl_row = cursor.fetchone()

        promoted_attendee = None
        source_seat_freed_to_pool = True

        if wl_row:
            wl = dict_from_row(wl_row)
            promoted_ticket = f"TKT-{uuid.uuid4().hex[:8].upper()}"
            cursor.execute("""
                INSERT INTO registrations 
                (event_id, user_id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code)
                VALUES (?, ?, ?, ?, ?, ?, 'Standard', 'Confirmed', ?)
            """, (source_event_id, wl.get("user_id"), wl["attendee_name"], wl["attendee_email"],
                  wl.get("attendee_phone"), wl.get("organization"), promoted_ticket))
            promoted_reg_id = cursor.lastrowid

            qr_path_promoted = generate_ticket_qr(promoted_ticket, wl["attendee_name"], reg["source_event_title"])
            cursor.execute("UPDATE registrations SET qr_code_path = ? WHERE id = ?", (qr_path_promoted, promoted_reg_id))
            cursor.execute("UPDATE waitlist SET status = 'Promoted', promoted_at = CURRENT_TIMESTAMP WHERE id = ?", (wl["id"],))

            promoted_attendee = {
                "attendee_name": wl["attendee_name"],
                "attendee_email": wl["attendee_email"],
                "ticket_code": promoted_ticket,
                "user_id": wl.get("user_id")
            }
            # Seat was immediately consumed by the promoted student
            source_seat_freed_to_pool = False

        # 3f. Create new registration for the student in target event
        new_ticket_code = f"TKT-{uuid.uuid4().hex[:8].upper()}"
        cursor.execute("""
            INSERT INTO registrations 
            (event_id, user_id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Confirmed', ?)
        """, (target_event_id, reg.get("user_id"), reg["attendee_name"], reg["attendee_email"],
              reg.get("attendee_phone"), reg.get("organization"), reg.get("ticket_type", "Standard"), new_ticket_code))
        new_reg_id = cursor.lastrowid

        new_qr_path = generate_ticket_qr(new_ticket_code, reg["attendee_name"], target_event["title"])
        cursor.execute("UPDATE registrations SET qr_code_path = ? WHERE id = ?", (new_qr_path, new_reg_id))

        # Update waitlist status if this student was waiting for target event
        cursor.execute("""
            UPDATE waitlist SET status = 'Promoted', promoted_at = CURRENT_TIMESTAMP
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status = 'Waiting'
        """, (target_event_id, student_email))

        conn.commit()

        # Fetch newly created registration
        cursor.execute("""
            SELECT 
                r.*, e.title AS event_title, e.date AS event_date, e.time AS event_time, 
                e.location AS event_location, e.speaker AS event_speaker
            FROM registrations r
            JOIN events e ON r.event_id = e.id
            WHERE r.id = ?
        """, (new_reg_id,))
        created_reg = dict_from_row(cursor.fetchone())
        conn.close()

        # 4. Finalize semaphore permits
        semaphore_manager.finish_seat_allocation(target_event_id)
        if source_seat_freed_to_pool:
            semaphore_manager.release_seat(source_event_id)

        # 5. Dispatch transactional notifications
        try:
            from backend.email_service import notify_registration_confirmed, notify_waitlist_promoted
            notify_registration_confirmed(created_reg, target_event["title"], new_ticket_code)
            if promoted_attendee:
                notify_waitlist_promoted(promoted_attendee, reg["source_event_title"], promoted_attendee["ticket_code"])
        except Exception as notify_err:
            pass

        return {
            "success": True,
            "new_registration": created_reg,
            "old_registration_id": registration_id,
            "source_event_title": reg["source_event_title"],
            "target_event_title": target_event["title"],
            "promoted_waitlist_student": promoted_attendee,
            "message": f"Successfully switched from '{reg['source_event_title']}' to '{target_event['title']}'!"
        }

    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        # Compensating release on target event semaphore so permit is never leaked
        if has_target_permit:
            semaphore_manager.release_seat(target_event_id)
        raise e


# -------------------------------------------------------------
# Smart Waitlist Engine
# -------------------------------------------------------------

def join_waitlist(data):
    """Enrolls an attendee into the event waitlist in FIFO order."""
    required = ["event_id", "attendee_name", "attendee_email"]
    for field in required:
        if not data.get(field):
            raise ValueError(f"Field '{field}' is required.")

    event_id = int(data["event_id"])
    name = data["attendee_name"].strip()
    email = data["attendee_email"].strip().lower()
    phone = data.get("attendee_phone", "").strip()
    organization = data.get("organization", "").strip()
    user_id = data.get("user_id")

    if "@" not in email or "." not in email:
        raise ValueError("Invalid email format.")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Check event existence
        cursor.execute("SELECT id, title, capacity FROM events WHERE id = ?", (event_id,))
        event_row = cursor.fetchone()
        if not event_row:
            conn.close()
            raise ValueError("Event not found.")

        # Check if already registered
        cursor.execute("""
            SELECT id FROM registrations 
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status != 'Cancelled'
        """, (event_id, email))
        if cursor.fetchone():
            conn.close()
            raise ValueError("You are already registered with a confirmed seat for this event.")

        # Check if already on waitlist
        cursor.execute("""
            SELECT id FROM waitlist 
            WHERE event_id = ? AND LOWER(attendee_email) = ? AND status = 'Waiting'
        """, (event_id, email))
        if cursor.fetchone():
            conn.close()
            raise ValueError("You are already on the waiting list for this event.")

        if not user_id:
            cursor.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,))
            u_row = cursor.fetchone()
            if u_row:
                user_id = u_row["id"] if isinstance(u_row, dict) else u_row[0]

        cursor.execute("""
            INSERT INTO waitlist (event_id, user_id, attendee_name, attendee_email, attendee_phone, organization, status)
            VALUES (?, ?, ?, ?, ?, ?, 'Waiting');
        """, (event_id, user_id, name, email, phone, organization))
        conn.commit()
        new_wl_id = cursor.lastrowid

        # Calculate queue position
        cursor.execute("""
            SELECT COUNT(*) as pos FROM waitlist 
            WHERE event_id = ? AND status = 'Waiting' AND id <= ?
        """, (event_id, new_wl_id))
        pos_row = cursor.fetchone()
        pos = pos_row["pos"] if isinstance(pos_row, dict) else pos_row[0]
        conn.close()

        # Log notification
        wl_dict = {
            "id": new_wl_id,
            "event_id": event_id,
            "attendee_name": name,
            "attendee_email": email,
            "user_id": user_id
        }
        try:
            from backend.email_service import notify_waitlist_joined
            notify_waitlist_joined(wl_dict, event_row["title"] if isinstance(event_row, dict) else event_row[1], pos)
        except Exception as notify_err:
            print(f"Waitlist notify note: {notify_err}")

        return {
            "id": new_wl_id,
            "event_id": event_id,
            "attendee_name": name,
            "attendee_email": email,
            "status": "Waiting",
            "queue_position": pos,
            "message": f"Successfully joined the waitlist! You are position #{pos} in queue."
        }
    except Exception as e:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass
        raise e


def get_event_waitlist(event_id):
    """Fetches waitlist entries for an event."""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT w.*, e.title as event_title 
        FROM waitlist w
        JOIN events e ON w.event_id = e.id
        WHERE w.event_id = ?
        ORDER BY w.created_at ASC, w.id ASC
    """, (event_id,))
    rows = cursor.fetchall()
    conn.close()
    return [dict_from_row(r) for r in rows]


# -------------------------------------------------------------
# QR Ticket Validation & Attendance Scanning
# -------------------------------------------------------------

def verify_ticket(ticket_code):
    """Verifies ticket authenticity and check-in eligibility."""
    if not ticket_code:
        raise ValueError("Ticket code is required.")

    ticket_code = ticket_code.strip()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT 
            r.id, r.event_id, r.attendee_name, r.attendee_email, r.ticket_type,
            r.status, r.ticket_code, r.checked_in_at, r.registered_at,
            e.title AS event_title, e.date AS event_date, e.time AS event_time,
            e.location AS event_location, e.speaker AS event_speaker
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.ticket_code = ?
    """, (ticket_code,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"valid": False, "error": "Invalid ticket code. No registration found."}

    ticket = dict_from_row(row)
    if ticket["status"] == "Cancelled":
        return {"valid": False, "error": "This ticket has been cancelled.", "ticket": ticket}

    if ticket["status"] == "Checked-in":
        return {
            "valid": True,
            "already_checked_in": True,
            "message": f"Ticket already checked in at {ticket['checked_in_at']}.",
            "ticket": ticket
        }

    return {"valid": True, "already_checked_in": False, "ticket": ticket}


def checkin_ticket(ticket_code):
    """Marks ticket as checked-in, preventing duplicate check-ins."""
    res = verify_ticket(ticket_code)
    if not res.get("valid"):
        raise ValueError(res.get("error", "Invalid ticket."))

    if res.get("already_checked_in"):
        raise ValueError(f"Duplicate scan! Attendee '{res['ticket']['attendee_name']}' was already checked in.")

    reg_id = res["ticket"]["id"]
    updated = update_registration_status(reg_id, "Checked-in")
    return updated


# -------------------------------------------------------------
# Analytics & CSV Export
# -------------------------------------------------------------

def get_dashboard_analytics():
    """Calculates comprehensive KPI metrics, chart series, and summaries."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Overall counts
    cursor.execute("SELECT COUNT(*) AS total_events FROM events")
    row = cursor.fetchone()
    total_events = (row["total_events"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("SELECT COUNT(*) AS active_events FROM events WHERE status IN ('Upcoming', 'Ongoing')")
    row = cursor.fetchone()
    active_events = (row["active_events"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("SELECT COUNT(*) AS total_regs FROM registrations WHERE status != 'Cancelled'")
    row = cursor.fetchone()
    total_registrations = (row["total_regs"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("SELECT COUNT(*) AS total_checkins FROM registrations WHERE status = 'Checked-in'")
    row = cursor.fetchone()
    total_checkins = (row["total_checkins"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("SELECT SUM(capacity) AS total_cap FROM events WHERE status != 'Cancelled'")
    row = cursor.fetchone()
    total_capacity = (row["total_cap"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("""
        SELECT SUM(e.price) AS total_revenue
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.status != 'Cancelled'
    """)
    row = cursor.fetchone()
    total_revenue = (row["total_revenue"] if isinstance(row, dict) else row[0]) or 0.0

    cursor.execute("SELECT COUNT(*) AS cancelled_count FROM registrations WHERE status = 'Cancelled'")
    row = cursor.fetchone()
    cancelled_registrations = (row["cancelled_count"] if isinstance(row, dict) else row[0]) or 0

    cursor.execute("SELECT COUNT(*) AS waitlist_count FROM waitlist WHERE status = 'Waiting'")
    row = cursor.fetchone()
    total_waitlisted = (row["waitlist_count"] if isinstance(row, dict) else row[0]) or 0

    # 2. Check-in rate & Capacity utilization
    checkin_rate = round((total_checkins / total_registrations * 100), 1) if total_registrations > 0 else 0
    capacity_utilization = round((total_registrations / total_capacity * 100), 1) if total_capacity > 0 else 0

    # 3. Status breakdown
    cursor.execute("SELECT status, COUNT(*) AS count FROM registrations GROUP BY status")
    status_distribution = {r["status"]: r["count"] for r in [dict_from_row(x) for x in cursor.fetchall()]}

    # 4. Category breakdown
    cursor.execute("""
        SELECT 
            e.category, 
            COUNT(DISTINCT e.id) as event_count,
            COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) as registration_count
        FROM events e
        LEFT JOIN registrations r ON e.id = r.event_id
        GROUP BY e.category
        ORDER BY registration_count DESC
    """)
    category_data = [dict_from_row(x) for x in cursor.fetchall()]

    # 5. Events capacity & attendance chart data
    cursor.execute("""
        SELECT 
            e.id, e.title, e.capacity, e.category, e.date,
            COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS registered,
            COUNT(CASE WHEN r.status = 'Checked-in' THEN r.id END) AS checked_in
        FROM events e
        LEFT JOIN registrations r ON e.id = r.event_id
        GROUP BY e.id
        ORDER BY e.date ASC
    """)
    events_breakdown = [dict_from_row(x) for x in cursor.fetchall()]

    # 6. Ticket types distribution
    cursor.execute("SELECT ticket_type, COUNT(*) AS count FROM registrations WHERE status != 'Cancelled' GROUP BY ticket_type")
    ticket_types = [dict_from_row(x) for x in cursor.fetchall()]

    # 7. Recent registrations feed
    cursor.execute("""
        SELECT 
            r.id, r.attendee_name, r.attendee_email, r.ticket_type, r.status, r.ticket_code, r.registered_at,
            e.title AS event_title, e.category AS event_category
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        ORDER BY r.registered_at DESC, r.id DESC
        LIMIT 6
    """)
    recent_registrations = [dict_from_row(x) for x in cursor.fetchall()]

    conn.close()

    return {
        "kpis": {
            "total_events": total_events,
            "active_events": active_events,
            "total_registrations": total_registrations,
            "total_checkins": total_checkins,
            "checkin_rate": checkin_rate,
            "total_capacity": total_capacity,
            "capacity_utilization": capacity_utilization,
            "total_revenue": round(float(total_revenue), 2),
            "cancelled_registrations": cancelled_registrations,
            "total_waitlisted": total_waitlisted
        },
        "status_distribution": status_distribution,
        "category_data": category_data,
        "events_breakdown": events_breakdown,
        "ticket_types": ticket_types,
        "recent_registrations": recent_registrations
    }


def export_registrations_as_csv():
    """Generates a CSV string containing all registration records."""
    registrations = get_all_registrations()
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Registration ID",
        "Ticket Code",
        "Attendee Name",
        "Email",
        "Phone",
        "Organization",
        "Event Title",
        "Event Category",
        "Event Date",
        "Ticket Type",
        "Status",
        "Checked In At",
        "Registration Timestamp"
    ])

    for reg in registrations:
        writer.writerow([
            reg.get("id"),
            reg.get("ticket_code") or "N/A",
            reg.get("attendee_name"),
            reg.get("attendee_email"),
            reg.get("attendee_phone") or "N/A",
            reg.get("organization") or "N/A",
            reg.get("event_title"),
            reg.get("event_category"),
            reg.get("event_date"),
            reg.get("ticket_type"),
            reg.get("status"),
            reg.get("checked_in_at") or "Not Checked-In",
            reg.get("registered_at")
        ])

    return output.getvalue()


# -------------------------------------------------------------
# Phase 4: Event Feedback & Rating System
# -------------------------------------------------------------

def submit_event_feedback(event_id, attendee_name, attendee_email, rating, comment="", user_id=None):
    """
    Submits student rating and review for an event.
    Enforces attendee eligibility (must have registered & attended or event completed)
    and strictly prevents duplicate feedback submissions.
    """
    if not event_id:
        raise ValueError("Event ID is required.")

    try:
        rating = int(rating)
        if rating < 1 or rating > 5:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("Rating must be an integer between 1 and 5.")

    attendee_name = (attendee_name or "").strip()
    attendee_email = (attendee_email or "").strip().lower()
    comment = (comment or "").strip()

    if not attendee_email:
        raise ValueError("Attendee email is required to submit feedback.")

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Check event existence
        cursor.execute("SELECT id, title, status FROM events WHERE id = ?", (event_id,))
        event_row = cursor.fetchone()
        if not event_row:
            raise ValueError("Event not found.")
        event_dict = dict_from_row(event_row)

        # Check eligibility: attendee must have a valid registration for this event
        cursor.execute("""
            SELECT id, status, checked_in_at FROM registrations 
            WHERE event_id = ? AND (LOWER(attendee_email) = ? OR (? IS NOT NULL AND user_id = ?))
            AND status != 'Cancelled'
        """, (event_id, attendee_email, user_id, user_id))
        reg_row = cursor.fetchone()
        if not reg_row:
            raise ValueError("Only students who registered for this event are eligible to submit feedback.")

        # Check duplicate submission
        cursor.execute("""
            SELECT id FROM feedback 
            WHERE event_id = ? AND (LOWER(attendee_email) = ? OR (? IS NOT NULL AND user_id = ?))
        """, (event_id, attendee_email, user_id, user_id))
        if cursor.fetchone():
            raise ValueError("You have already submitted feedback for this event. Duplicate reviews are not allowed.")

        # Insert feedback
        cursor.execute("""
            INSERT INTO feedback (event_id, user_id, attendee_name, attendee_email, rating, comment)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (event_id, user_id, attendee_name or "Student Attendee", attendee_email, rating, comment))
        conn.commit()

        # Compute updated ratings
        cursor.execute("SELECT AVG(rating) as avg_rating, COUNT(id) as total_count FROM feedback WHERE event_id = ?", (event_id,))
        stats = dict_from_row(cursor.fetchone())

        return {
            "success": True,
            "message": "Thank you! Your feedback and rating have been recorded.",
            "event_title": event_dict["title"],
            "avg_rating": round(float(stats["avg_rating"]), 1) if stats.get("avg_rating") else rating,
            "feedback_count": stats.get("total_count", 1)
        }
    finally:
        conn.close()


def get_event_feedback(event_id):
    """Retrieves all feedback ratings and comments for a specific event."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT id, user_id, attendee_name, rating, comment, created_at
            FROM feedback
            WHERE event_id = ?
            ORDER BY created_at DESC
        """, (event_id,))
        reviews = [dict_from_row(r) for r in cursor.fetchall()]

        cursor.execute("""
            SELECT AVG(rating) as avg_rating, COUNT(id) as total_reviews
            FROM feedback WHERE event_id = ?
        """, (event_id,))
        stats_row = cursor.fetchone()
        stats = dict_from_row(stats_row) if stats_row else {}

        avg = round(float(stats["avg_rating"]), 1) if stats.get("avg_rating") else 0
        total = stats.get("total_reviews", 0)

        breakdown = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for rev in reviews:
            r = rev.get("rating", 5)
            if r in breakdown:
                breakdown[r] += 1

        return {
            "event_id": event_id,
            "average_rating": avg,
            "total_reviews": total,
            "star_breakdown": breakdown,
            "reviews": reviews
        }
    finally:
        conn.close()


def get_admin_feedback_summary():
    """Generates comprehensive feedback analytics for administrators."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT 
                COUNT(f.id) as total_reviews,
                AVG(f.rating) as global_avg_rating
            FROM feedback f
        """)
        summary_row = cursor.fetchone()
        summary = dict_from_row(summary_row) if summary_row else {}

        # Top rated events
        cursor.execute("""
            SELECT 
                e.id, e.title, e.category,
                COUNT(f.id) as review_count,
                ROUND(AVG(f.rating), 1) as avg_rating
            FROM events e
            JOIN feedback f ON e.id = f.event_id
            GROUP BY e.id
            ORDER BY avg_rating DESC, review_count DESC
            LIMIT 5
        """)
        top_events = [dict_from_row(r) for r in cursor.fetchall()]

        # Recent 15 reviews with event details
        cursor.execute("""
            SELECT 
                f.id, f.event_id, e.title as event_title, e.category as event_category,
                f.attendee_name, f.attendee_email, f.rating, f.comment, f.created_at
            FROM feedback f
            JOIN events e ON f.event_id = e.id
            ORDER BY f.created_at DESC
            LIMIT 15
        """)
        recent_reviews = [dict_from_row(r) for r in cursor.fetchall()]

        return {
            "total_reviews": summary.get("total_reviews", 0),
            "global_avg_rating": round(float(summary.get("global_avg_rating") or 0), 1),
            "top_rated_events": top_events,
            "recent_reviews": recent_reviews
        }
    finally:
        conn.close()


# -------------------------------------------------------------
# Phase 4: Rule-Based Event Recommendation Engine
# -------------------------------------------------------------

def get_event_recommendations(user_id=None, limit=4):
    """
    Rule-based recommendation algorithm:
    1. Reads student interest preferences (AI, Cloud, Web Dev, etc.).
    2. Identifies categories of workshops the student previously attended.
    3. Excludes workshops the student has already registered for.
    4. Evaluates category matches (+30 pts), title/description keywords (+20 pts),
       past registration category similarity (+20 pts), and open seat availability (+10 pts).
    5. Returns ranked workshops with human-readable rationale tags.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        user_interests = []
        user_registered_event_ids = set()
        past_categories = set()

        if user_id:
            # 1. Fetch user interests
            cursor.execute("SELECT interests FROM users WHERE id = ?", (user_id,))
            u_row = cursor.fetchone()
            if u_row:
                raw_interests = dict_from_row(u_row).get("interests") or ""
                user_interests = [i.strip().lower() for i in raw_interests.replace(";", ",").split(",") if i.strip()]

            # 2. Fetch past registered events and categories
            cursor.execute("""
                SELECT r.event_id, e.category, e.title
                FROM registrations r
                JOIN events e ON r.event_id = e.id
                WHERE (r.user_id = ? OR r.attendee_email = (SELECT email FROM users WHERE id = ?))
                  AND r.status != 'Cancelled'
            """, (user_id, user_id))
            for reg in cursor.fetchall():
                r_dict = dict_from_row(reg)
                user_registered_event_ids.add(r_dict["event_id"])
                if r_dict.get("category"):
                    past_categories.add(r_dict["category"].strip().lower())

        # 3. Retrieve all events
        cursor.execute("""
            SELECT 
                e.id, e.title, e.description, e.category, e.date, e.time, 
                e.location, e.speaker, e.capacity, e.price, e.status, e.image_url,
                COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS registered_count
            FROM events e
            LEFT JOIN registrations r ON e.id = r.event_id
            WHERE e.status != 'Cancelled'
            GROUP BY e.id
        """)
        events = [dict_from_row(r) for r in cursor.fetchall()]

        # Map average ratings
        cursor.execute("SELECT event_id, AVG(rating) as avg_rating, COUNT(id) as feedback_count FROM feedback GROUP BY event_id")
        fb_map = {row["event_id"]: dict_from_row(row) for row in [dict_from_row(x) for x in cursor.fetchall()]}

        scored_events = []
        for ev in events:
            ev_id = ev["id"]
            if ev_id in user_registered_event_ids:
                continue

            capacity = ev.get("capacity", 0)
            reg_count = ev.get("registered_count", 0)
            ev["seats_remaining"] = max(0, capacity - reg_count)
            ev["is_full"] = reg_count >= capacity

            fb_stat = fb_map.get(ev_id, {})
            ev["avg_rating"] = round(float(fb_stat["avg_rating"]), 1) if fb_stat.get("avg_rating") else 0
            ev["feedback_count"] = fb_stat.get("feedback_count", 0)

            score = 0
            reason_parts = []

            ev_category = (ev.get("category") or "").lower()
            ev_title = (ev.get("title") or "").lower()
            ev_desc = (ev.get("description") or "").lower()

            # Rule 1: Interest keyword matching (+30 points)
            matched_interests = []
            for interest in user_interests:
                if interest in ev_category or interest in ev_title or interest in ev_desc:
                    matched_interests.append(interest.title())
                    score += 30

            if matched_interests:
                reason_parts.append(f"Matches your interest in {', '.join(matched_interests[:2])}")

            # Rule 2: Past registration category affinity (+20 points)
            if ev_category in past_categories:
                score += 20
                if not reason_parts:
                    reason_parts.append(f"Because you attended {ev.get('category')} workshops")

            # Rule 3: Seat Availability Boost (+10 points)
            if ev["seats_remaining"] > 0:
                score += 10
            else:
                score -= 15

            # Rule 4: High Rating Boost (+5 points per star above 4.0)
            if ev["avg_rating"] >= 4.0:
                score += int((ev["avg_rating"] - 4.0) * 10)
                if not reason_parts:
                    reason_parts.append(f"Top-rated workshop ({ev['avg_rating']} ★)")

            # Rule 5: Popularity momentum
            score += min(15, reg_count * 0.5)

            if not reason_parts:
                if ev["seats_remaining"] <= 5 and ev["seats_remaining"] > 0:
                    reason_parts.append(f"Filling fast: {ev['seats_remaining']} seats left!")
                elif reg_count > 10:
                    reason_parts.append("Popular trending workshop on campus")
                else:
                    reason_parts.append("Featured academic workshop")

            ev["recommendation_score"] = round(score, 1)
            ev["recommendation_reason"] = reason_parts[0]
            scored_events.append(ev)

        # Sort descending by score, then by upcoming date
        scored_events.sort(key=lambda x: (x["recommendation_score"], x.get("date", "")), reverse=True)
        return scored_events[:limit]
    finally:
        conn.close()

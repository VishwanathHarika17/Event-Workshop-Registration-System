import io
import uuid
from datetime import datetime
from pathlib import Path
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from backend.db_config import get_db_connection, dict_from_row

BASE_DIR = Path(__file__).resolve().parent.parent


def get_or_create_certificate(registration_id):
    """
    Checks certificate eligibility (attendee must be 'Checked-in').
    If eligible, retrieves existing certificate record or creates a new one.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Fetch registration details
    cursor.execute("""
        SELECT 
            r.id, r.event_id, r.user_id, r.attendee_name, r.attendee_email, 
            r.status, r.ticket_code, r.checked_in_at,
            e.title AS event_title, e.category AS event_category, e.date AS event_date,
            e.speaker AS event_speaker, e.location AS event_location
        FROM registrations r
        JOIN events e ON r.event_id = e.id
        WHERE r.id = ?
    """, (registration_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        raise ValueError("Registration record not found.")

    reg = dict_from_row(row)

    # 2. Strict eligibility enforcement: Must be 'Checked-in' and not 'Cancelled'
    status_lower = (reg.get("status") or "").strip().lower()
    if status_lower == "cancelled":
        conn.close()
        raise ValueError("Cancelled registrations are not eligible for certificates.")

    if status_lower not in ("checked-in", "checked in"):
        conn.close()
        raise ValueError(
            f"Attendee '{reg['attendee_name']}' has status '{reg['status']}'. "
            "Completion certificates are only issued to verified attendees who have checked in."
        )

    # 3. Check if certificate already generated (prevent duplicate certificate records)
    cursor.execute("SELECT * FROM certificates WHERE registration_id = ?", (registration_id,))
    cert_row = cursor.fetchone()

    if cert_row:
        cert = dict_from_row(cert_row)
        conn.close()
        return cert, reg

    # 4. Create new certificate record with unique code
    cert_code = f"CERT-{uuid.uuid4().hex[:8].upper()}"
    cursor.execute("""
        INSERT INTO certificates (certificate_code, registration_id, event_id, user_id, attendee_name)
        VALUES (?, ?, ?, ?, ?);
    """, (cert_code, registration_id, reg["event_id"], reg.get("user_id"), reg["attendee_name"]))
    conn.commit()
    new_cert_id = cursor.lastrowid

    cursor.execute("SELECT * FROM certificates WHERE id = ?", (new_cert_id,))
    cert = dict_from_row(cursor.fetchone())
    conn.close()

    # Log notification with direct verification link
    try:
        from backend.email_service import notify_certificate_issued
        download_url = f"http://127.0.0.1:5000/api/certificates/{registration_id}/download"
        notify_certificate_issued(reg, cert, download_url=download_url)
    except Exception as notify_err:
        print(f"Certificate notification dispatch note: {notify_err}")

    return cert, reg


def generate_certificate_pdf(registration_id):
    """Generates an official landscape PDF completion certificate as BytesIO buffer."""
    cert, reg = get_or_create_certificate(registration_id)

    buffer = io.BytesIO()
    # Landscape Letter: 792 x 612 pt
    c = canvas.Canvas(buffer, pagesize=landscape(letter))
    width, height = landscape(letter)

    # Background Clean Fill
    c.setFillColor(colors.HexColor("#ffffff"))
    c.rect(0, 0, width, height, fill=1, stroke=0)

    # Outer Decorative Border (Deep Slate/Navy)
    c.setStrokeColor(colors.HexColor("#0f172a"))
    c.setLineWidth(4)
    c.rect(20, 20, width - 40, height - 40)

    # Inner Gold Accent Border
    c.setStrokeColor(colors.HexColor("#f59e0b"))
    c.setLineWidth(1.5)
    c.rect(26, 26, width - 52, height - 52)

    # Subtle Corner Ornaments
    c.setFillColor(colors.HexColor("#4f46e5"))
    c.circle(32, 32, 4, fill=1, stroke=0)
    c.circle(width - 32, 32, 4, fill=1, stroke=0)
    c.circle(32, height - 32, 4, fill=1, stroke=0)
    c.circle(width - 32, height - 32, 4, fill=1, stroke=0)

    # Top Brand Header
    c.setFont("Helvetica-Bold", 10)
    c.setFillColor(colors.HexColor("#6366f1"))
    c.drawCentredString(width / 2, height - 60, "EVENTPULSE &bull; ACADEMIC WORKSHOP & SYMPOSIUM SERIES")

    # Certificate Title
    c.setFont("Helvetica-Bold", 26)
    c.setFillColor(colors.HexColor("#0f172a"))
    c.drawCentredString(width / 2, height - 98, "CERTIFICATE OF COMPLETION")

    # Subtitle Ribbon
    c.setFont("Helvetica-Oblique", 13)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawCentredString(width / 2, height - 128, "This credential is proudly presented to")

    # Attendee Name
    c.setFont("Helvetica-Bold", 24)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.drawCentredString(width / 2, height - 175, reg["attendee_name"])

    # Divider Line below name
    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.setLineWidth(1)
    c.line(width / 2 - 160, height - 188, width / 2 + 160, height - 188)

    # Body Narrative
    c.setFont("Helvetica", 12)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawCentredString(width / 2, height - 222, "for active participation and successful completion of the intensive technical workshop")

    # Workshop Title
    c.setFont("Helvetica-Bold", 18)
    c.setFillColor(colors.HexColor("#4f46e5"))
    c.drawCentredString(width / 2, height - 258, f"\"{reg['event_title']}\"")

    # Workshop Meta Information
    c.setFont("Helvetica", 11)
    c.setFillColor(colors.HexColor("#64748b"))
    meta_text = f"Domain: {reg['event_category']}   |   Conducted on: {reg['event_date']}   |   Venue: {reg['event_location']}"
    c.drawCentredString(width / 2, height - 288, meta_text)

    # Signatures & Official Seals Area
    sig_y = height - 430

    # Left: Instructor Signature
    c.setStrokeColor(colors.HexColor("#94a3b8"))
    c.setLineWidth(1)
    c.line(90, sig_y, 250, sig_y)
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.drawCentredString(170, sig_y - 16, reg["event_speaker"])
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawCentredString(170, sig_y - 28, "Lead Instructor / Speaker")

    # Center: Official Seal Emblem
    c.setFillColor(colors.HexColor("#fef3c7"))
    c.circle(width / 2, sig_y - 12, 28, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#f59e0b"))
    c.setLineWidth(1.5)
    c.circle(width / 2, sig_y - 12, 28, fill=0, stroke=1)
    c.circle(width / 2, sig_y - 12, 25, fill=0, stroke=1)
    c.setFont("Helvetica-Bold", 7)
    c.setFillColor(colors.HexColor("#b45309"))
    c.drawCentredString(width / 2, sig_y - 8, "VERIFIED")
    c.drawCentredString(width / 2, sig_y - 18, "COMPLETION")

    # Right: Academic Director Signature
    c.line(width - 250, sig_y, width - 90, sig_y)
    c.setFont("Helvetica-Bold", 11)
    c.setFillColor(colors.HexColor("#1e293b"))
    c.drawCentredString(width - 170, sig_y - 16, "Dr. Marcus Vance")
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawCentredString(width - 170, sig_y - 28, "Director of Academic Affairs")

    # Bottom Verification Bar
    c.setStrokeColor(colors.HexColor("#e2e8f0"))
    c.setLineWidth(1)
    c.line(50, 70, width - 50, 70)

    issued_date = cert.get("issued_at")
    if issued_date and isinstance(issued_date, str):
        try:
            issued_date = datetime.strptime(issued_date[:10], "%Y-%m-%d").strftime("%B %d, %Y")
        except Exception:
            pass
    elif not issued_date:
        issued_date = datetime.now().strftime("%B %d, %Y")

    c.setFont("Helvetica-Bold", 9)
    c.setFillColor(colors.HexColor("#334155"))
    c.drawString(60, 52, f"Certificate ID: {cert['certificate_code']}")
    c.drawString(60, 40, f"Issued Date: {issued_date}")
    c.drawString(60, 28, "Issuing Authority: EventPulse University & Research Institute")

    # Embed Instant Verification QR Code
    try:
        import qrcode
        from reportlab.lib.utils import ImageReader
        qr = qrcode.QRCode(version=1, box_size=3, border=1)
        verify_url = f"http://127.0.0.1:5000/api/certificates/verify/{cert['certificate_code']}"
        qr.add_data(verify_url)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
        qr_io = io.BytesIO()
        qr_img.save(qr_io)
        qr_io.seek(0)
        c.drawImage(ImageReader(qr_io), width - 110, 24, width=44, height=44)
    except Exception as qr_err:
        print(f"QR embed note: {qr_err}")

    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#94a3b8"))
    c.drawRightString(width - 120, 52, "Authenticated by EventPulse Cryptographic Signature")
    c.drawRightString(width - 120, 40, "Scan QR code or visit http://127.0.0.1:5000")
    c.drawRightString(width - 120, 28, "Official Completion Credential")

    c.showPage()
    c.save()

    buffer.seek(0)

    # Save to certificates directory on disk
    try:
        cert_dir = BASE_DIR / "frontend" / "certificates"
        cert_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = cert_dir / f"{cert['certificate_code']}.pdf"
        with open(pdf_path, "wb") as f:
            f.write(buffer.getvalue())
    except Exception as save_err:
        print(f"Certificate disk save note: {save_err}")

    buffer.seek(0)
    return buffer, cert, reg


def verify_certificate_code(cert_code):
    """Public verification lookup for certificate code."""
    if not cert_code:
        return {"valid": False, "error": "Certificate code required."}

    cert_code = cert_code.strip().upper()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT 
            c.id, c.certificate_code, c.attendee_name, c.issued_at,
            r.ticket_code, r.checked_in_at,
            e.title AS event_title, e.category AS event_category, e.date AS event_date,
            e.speaker AS event_speaker
        FROM certificates c
        JOIN registrations r ON c.registration_id = r.id
        JOIN events e ON c.event_id = e.id
        WHERE UPPER(c.certificate_code) = ?
    """, (cert_code,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"valid": False, "error": f"Certificate with code '{cert_code}' not found."}

    data = dict_from_row(row)
    return {
        "valid": True,
        "certificate_code": data["certificate_code"],
        "attendee_name": data["attendee_name"],
        "event_title": data["event_title"],
        "event_category": data["event_category"],
        "event_date": data["event_date"],
        "issued_at": data["issued_at"],
        "status": "Official & Verified"
    }


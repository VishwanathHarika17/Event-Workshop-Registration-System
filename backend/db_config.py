import os
import sqlite3
import uuid
from pathlib import Path
from werkzeug.security import generate_password_hash

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DB_DIR = BASE_DIR / "database"
DB_PATH = DB_DIR / "event_registration.db"
SCHEMA_PATH = DB_DIR / "schema.sql"

DB_TYPE = os.getenv("DB_TYPE", "sqlite").lower()
MYSQL_HOST = os.getenv("DB_HOST", "localhost")
MYSQL_PORT = int(os.getenv("DB_PORT", 3306))
MYSQL_USER = os.getenv("DB_USER", "root")
MYSQL_PASSWORD = os.getenv("DB_PASSWORD", "")
MYSQL_DATABASE = os.getenv("DB_NAME", "event_registration")


class SQLiteConnectionWrapper:
    """Wrapper around sqlite3 to provide unified dictionary cursor interface and transactions."""
    def __init__(self, conn):
        self.conn = conn

    def cursor(self):
        return self.conn.cursor()

    def execute(self, *args, **kwargs):
        return self.conn.execute(*args, **kwargs)

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()


def get_db_connection():
    """Returns a database connection based on configured DB_TYPE."""
    if DB_TYPE == "mysql":
        import mysql.connector
        conn = mysql.connector.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=MYSQL_PASSWORD,
            database=MYSQL_DATABASE,
            dictionary=True
        )
        return conn
    else:
        DB_DIR.mkdir(parents=True, exist_ok=True)
        # Timeout 30.0 prevents database is locked errors under concurrent requests
        conn = sqlite3.connect(str(DB_PATH), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return SQLiteConnectionWrapper(conn)


def dict_from_row(row):
    """Converts a database row to a standard dictionary."""
    if row is None:
        return None
    if isinstance(row, dict):
        return dict(row)
    return {k: row[k] for k in row.keys()}


def init_db(force_reseed=False):
    """Initializes tables, migrates missing columns, and seeds demo data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Read and execute schema
    if SCHEMA_PATH.exists():
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            schema_sql = f.read()

        for statement in schema_sql.split(";"):
            stmt = statement.strip()
            if stmt:
                try:
                    cursor.execute(stmt)
                except Exception as e:
                    pass
        conn.commit()

    # Safe Schema Migrations for SQLite
    if DB_TYPE != "mysql":
        try:
            cursor.execute("PRAGMA table_info(registrations);")
            columns = [col["name"] for col in [dict_from_row(r) for r in cursor.fetchall()]]
            
            if "ticket_code" not in columns:
                cursor.execute("ALTER TABLE registrations ADD COLUMN ticket_code VARCHAR(100);")
            if "qr_code_path" not in columns:
                cursor.execute("ALTER TABLE registrations ADD COLUMN qr_code_path VARCHAR(255);")
            if "checked_in_at" not in columns:
                cursor.execute("ALTER TABLE registrations ADD COLUMN checked_in_at TIMESTAMP;")
            if "user_id" not in columns:
                cursor.execute("ALTER TABLE registrations ADD COLUMN user_id INTEGER;")
            
            conn.commit()
        except Exception as e:
            print(f"Migration note: {e}")

    # Backfill missing ticket_code on existing registrations
    try:
        cursor.execute("SELECT id FROM registrations WHERE ticket_code IS NULL OR ticket_code = '';")
        unindexed = cursor.fetchall()
        for row in unindexed:
            d = dict_from_row(row)
            tkt = f"TKT-{uuid.uuid4().hex[:8].upper()}"
            cursor.execute("UPDATE registrations SET ticket_code = ? WHERE id = ?;", (tkt, d["id"]))
        conn.commit()
    except Exception as e:
        print(f"Ticket code backfill note: {e}")

    # Seed Default Users (Admin & Students)
    seed_default_users(conn)

    # Check if events exist
    cursor.execute("SELECT COUNT(*) as count FROM events;")
    result = cursor.fetchone()
    count = result["count"] if isinstance(result, dict) else result[0]

    if count == 0 or force_reseed:
        if force_reseed:
            cursor.execute("DELETE FROM notifications;")
            cursor.execute("DELETE FROM certificates;")
            cursor.execute("DELETE FROM feedback;")
            cursor.execute("DELETE FROM waitlist;")
            cursor.execute("DELETE FROM registrations;")
            cursor.execute("DELETE FROM events;")
            cursor.execute("DELETE FROM users;")
            try:
                cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('events', 'registrations', 'waitlist', 'feedback', 'certificates', 'notifications', 'users');")
            except Exception:
                pass
            conn.commit()
            seed_default_users(conn)
        seed_sample_data(conn)

    conn.close()


def seed_default_users(conn):
    """Seeds default administrator and student accounts if they do not exist."""
    cursor = conn.cursor()

    default_users = [
        (
            "System Administrator",
            "admin@eventpulse.edu",
            generate_password_hash("Admin@123"),
            "admin",
            "EventPulse University",
            "Administration, Security, Cloud"
        ),
        (
            "Alex Morgan",
            "student@eventpulse.edu",
            generate_password_hash("Student@123"),
            "student",
            "Stanford University",
            "AI & Data Science, Web Development"
        ),
        (
            "Sarah Jenkins",
            "sarah.j@techcorp.io",
            generate_password_hash("Student@123"),
            "student",
            "TechCorp Solutions",
            "Cloud & DevOps, Cybersecurity"
        )
    ]

    for name, email, pwd_hash, role, org, interests in default_users:
        cursor.execute("SELECT id FROM users WHERE LOWER(email) = LOWER(?);", (email,))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO users (name, email, password_hash, role, organization, interests)
                VALUES (?, ?, ?, ?, ?, ?);
            """, (name, email.lower(), pwd_hash, role, org, interests))

    conn.commit()


def seed_sample_data(conn):
    """Inserts initial events and registrations for a working dashboard."""
    cursor = conn.cursor()

    events_data = [
        (
            "Full-Stack AI Application Development",
            "Hands-on workshop on building LLM-powered applications using Python, LangChain, and modern web frameworks.",
            "AI & Data Science",
            "2026-11-15",
            "10:00 AM - 01:00 PM",
            "Tech Auditorium Hall A",
            "Dr. Priya Sharma",
            30,
            0.00,
            "Upcoming",
            "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?w=800&auto=format&fit=crop&q=80"
        ),
        (
            "Modern UI/UX Design Systems with Figma",
            "Master component libraries, auto-layout, design tokens, and user research workflows.",
            "Design & UI/UX",
            "2026-11-18",
            "02:00 PM - 05:00 PM",
            "Design Lab Room 204",
            "Alex Chen",
            25,
            29.99,
            "Upcoming",
            "https://images.unsplash.com/photo-1581291518857-4e27b48ff24e?w=800&auto=format&fit=crop&q=80"
        ),
        (
            "Cloud-Native Microservices on Kubernetes",
            "Learn container orchestration, helm charts, service meshes, and deployment pipelines.",
            "Cloud & DevOps",
            "2026-11-22",
            "11:00 AM - 03:00 PM",
            "Online (Zoom Meeting)",
            "Marcus Johnson",
            40,
            49.00,
            "Upcoming",
            "https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=800&auto=format&fit=crop&q=80"
        ),
        (
            "Practical Ethical Hacking & Web Defense",
            "Exploit prevention, OWASP Top 10 vulnerabilities walkthrough, and securing APIs.",
            "Cybersecurity",
            "2026-11-25",
            "01:00 PM - 04:30 PM",
            "Cyber Security Lab B",
            "Sophia Patel",
            20,
            19.99,
            "Upcoming",
            "https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=800&auto=format&fit=crop&q=80"
        ),
        (
            "Next.js & React 19 Production Masterclass",
            "Server components, streaming SSR, performance tuning, and scalable state patterns.",
            "Web Development",
            "2026-12-01",
            "09:30 AM - 12:30 PM",
            "Virtual Workshop Room",
            "David Kim",
            35,
            0.00,
            "Upcoming",
            "https://images.unsplash.com/photo-1633356122544-f134324a6cee?w=800&auto=format&fit=crop&q=80"
        ),
        (
            "High-Performance Python for Data Engineering",
            "Vectorization with NumPy/Polars, async pipelines, and memory optimization techniques.",
            "AI & Data Science",
            "2026-10-20",
            "10:00 AM - 01:00 PM",
            "Seminar Hall 3",
            "Elena Rostova",
            25,
            35.00,
            "Completed",
            "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?w=800&auto=format&fit=crop&q=80"
        )
    ]

    event_ids = []
    for ev in events_data:
        cursor.execute("""
            INSERT INTO events 
            (title, description, category, date, time, location, speaker, capacity, price, status, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
        """, ev)
        event_ids.append(cursor.lastrowid)

    conn.commit()

    if len(event_ids) < 6:
        return

    # Seed registrations using actual generated event_ids and unique ticket codes
    sample_registrations = [
        # Event 0
        (event_ids[0], "Aarav Mehta", "aarav.mehta@example.com", "+1-555-0101", "Stanford University", "Student", "Confirmed"),
        (event_ids[0], "Sarah Jenkins", "sarah.j@techcorp.io", "+1-555-0102", "TechCorp Solutions", "VIP", "Checked-in"),
        (event_ids[0], "Rohan Verma", "rohan.v@datasystems.com", "+1-555-0103", "Data Systems Inc", "Standard", "Confirmed"),
        (event_ids[0], "Emily Watson", "emily.watson@mit.edu", "+1-555-0104", "MIT AI Lab", "Student", "Checked-in"),
        (event_ids[0], "Carlos Mendez", "carlos.m@fintech.net", "+1-555-0105", "FinTech Global", "Standard", "Confirmed"),
        (event_ids[0], "Anita Roy", "anita.roy@cloudworks.com", "+1-555-0106", "CloudWorks", "Standard", "Cancelled"),

        # Event 1
        (event_ids[1], "Jessica Taylor", "jessica.t@designhub.co", "+1-555-0201", "DesignHub Studios", "VIP", "Checked-in"),
        (event_ids[1], "Kevin Zhao", "kevin.zhao@uxagency.org", "+1-555-0202", "PixelCraft Agency", "Standard", "Confirmed"),
        (event_ids[1], "Ananya Gupta", "ananya.g@columbia.edu", "+1-555-0203", "Columbia University", "Student", "Confirmed"),
        (event_ids[1], "Liam O'Connor", "liam.oc@freelance.io", "+1-555-0204", "Independent Designer", "Standard", "Confirmed"),

        # Event 2
        (event_ids[2], "Michael Chang", "m.chang@devopsguru.net", "+1-555-0301", "CloudMatrix", "Standard", "Confirmed"),
        (event_ids[2], "Fatima Al-Mansoor", "fatima.m@enterprise.com", "+1-555-0302", "Global Enterprise", "VIP", "Checked-in"),
        (event_ids[2], "Lucas Silva", "lucas.silva@innovate.org", "+1-555-0303", "Innovatech Labs", "Standard", "Confirmed"),
        (event_ids[2], "Zoe Martin", "zoe.m@startuphq.io", "+1-555-0304", "StartupHQ", "Student", "Confirmed"),
        (event_ids[2], "Deepak Joshi", "deepak.j@telecom.net", "+1-555-0305", "Apex Telecom", "Standard", "Confirmed"),

        # Event 3
        (event_ids[3], "Tariq Owens", "tariq.o@secops.co", "+1-555-0401", "SecOps Defense", "VIP", "Checked-in"),
        (event_ids[3], "Mei-Ling Zhou", "ml.zhou@cyberwatch.org", "+1-555-0402", "CyberWatch Institute", "Standard", "Confirmed"),
        (event_ids[3], "Oliver Brown", "oliver.b@security.edu", "+1-555-0403", "Berkeley Cyber Club", "Student", "Confirmed"),

        # Event 4
        (event_ids[4], "Nisha Patel", "nisha.p@frontendforge.com", "+1-555-0501", "Frontend Forge", "Standard", "Confirmed"),
        (event_ids[4], "Daniel Evans", "daniel.e@webcraft.dev", "+1-555-0502", "WebCraft Agency", "VIP", "Checked-in"),
        (event_ids[4], "Kavya Iyer", "kavya.i@techacademy.edu", "+1-555-0503", "Tech Academy", "Student", "Confirmed"),

        # Event 5
        (event_ids[5], "Brandon Miller", "b.miller@quantfund.com", "+1-555-0601", "Alpha Quant Capital", "VIP", "Checked-in"),
        (event_ids[5], "Hannah Schmidt", "hannah.s@bioresearch.org", "+1-555-0602", "BioInformatics Lab", "Standard", "Checked-in"),
        (event_ids[5], "Vikram Singhania", "vikram.s@dataminds.ai", "+1-555-0603", "DataMinds AI", "Standard", "Checked-in")
    ]

    for reg in sample_registrations:
        tkt = f"TKT-{uuid.uuid4().hex[:8].upper()}"
        cursor.execute("""
            INSERT INTO registrations 
            (event_id, attendee_name, attendee_email, attendee_phone, organization, ticket_type, status, ticket_code)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
        """, (*reg, tkt))

    # Seed sample feedback for the completed event
    sample_feedback = [
        (event_ids[5], "Brandon Miller", "b.miller@quantfund.com", 5, "Outstanding workshop! Vectorization techniques using Polars sped up our data pipelines dramatically."),
        (event_ids[5], "Hannah Schmidt", "hannah.s@bioresearch.org", 5, "Elena explained async Python memory profiling with incredible clarity. Highly recommended!"),
        (event_ids[5], "Vikram Singhania", "vikram.s@dataminds.ai", 4, "Very practical code walk-throughs and memory benchmarking. Excellent session.")
    ]
    for fb in sample_feedback:
        try:
            cursor.execute("""
                INSERT INTO feedback (event_id, attendee_name, attendee_email, rating, comment)
                VALUES (?, ?, ?, ?, ?);
            """, fb)
        except Exception:
            pass

    conn.commit()
    print("Database seeded successfully with events, registrations, feedback, and default users.")


if __name__ == "__main__":
    init_db(force_reseed=False)
    print("Database verified successfully at:", DB_PATH)

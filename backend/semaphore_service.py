import threading
from backend.db_config import get_db_connection, dict_from_row


class EventSeatSemaphore:
    """
    Thread-safe semaphore representation for a single event's available seats.
    Preserves in-flight requests and avoids unsafe object recreation during reconciliation.
    """
    def __init__(self, event_id, capacity, initial_seats_remaining):
        self.event_id = event_id
        self.capacity = capacity
        self._lock = threading.Lock()
        self._sem = threading.Semaphore(max(0, initial_seats_remaining))
        self._permits = max(0, initial_seats_remaining)
        self._in_flight = 0

    def try_acquire(self):
        """
        Attempts to acquire a permit non-blocking.
        Returns True if acquired; False if exhausted.
        """
        with self._lock:
            if self._sem.acquire(blocking=False):
                self._permits = max(0, self._permits - 1)
                self._in_flight += 1
                return True
            return False

    def release_permit(self):
        """
        Releases a permit back to the semaphore pool (e.g. on registration cancellation,
        event switch release, or compensating rollback), capped at event capacity.
        """
        with self._lock:
            if self._permits < self.capacity:
                self._sem.release()
                self._permits += 1
            if self._in_flight > 0:
                self._in_flight -= 1

    def finish_in_flight(self):
        """
        Marks an in-flight operation as committed without returning the permit.
        """
        with self._lock:
            if self._in_flight > 0:
                self._in_flight -= 1

    def get_permits(self):
        with self._lock:
            return max(0, self._permits)

    def reconcile(self, new_capacity, actual_seats_remaining):
        """
        Reconciles permits with persistent database state without replacing the semaphore object
        or disrupting in-flight operations.
        """
        with self._lock:
            self.capacity = new_capacity
            # Target available permits accounting for any active in-flight requests
            target_permits = max(0, actual_seats_remaining - self._in_flight)
            diff = target_permits - self._permits
            if diff > 0:
                for _ in range(diff):
                    self._sem.release()
                self._permits = target_permits
            elif diff < 0:
                for _ in range(abs(diff)):
                    self._sem.acquire(blocking=False)
                self._permits = max(0, target_permits)


class EventSemaphoreManager:
    """
    Central registry managing per-event EventSeatSemaphore instances.
    Provides coordinated lifecycle, in-flight tracking, and authoritative database fallback.
    """
    def __init__(self):
        self._registry_lock = threading.Lock()
        self._semaphores = {}

    def get_or_create(self, event_id, conn=None):
        """
        Retrieves or creates an EventSeatSemaphore for event_id, initializing from the database.
        """
        with self._registry_lock:
            if event_id in self._semaphores:
                return self._semaphores[event_id]

            close_conn = False
            if conn is None:
                conn = get_db_connection()
                close_conn = True

            cursor = conn.cursor()
            cursor.execute("""
                SELECT 
                    e.id, e.capacity,
                    COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS reg_count
                FROM events e
                LEFT JOIN registrations r ON e.id = r.event_id
                WHERE e.id = ?
                GROUP BY e.id
            """, (event_id,))
            row = cursor.fetchone()
            if close_conn:
                conn.close()

            if not row:
                # Default fallback
                sem = EventSeatSemaphore(event_id, 50, 50)
            else:
                d = dict_from_row(row)
                capacity = d.get("capacity", 50)
                reg_count = d.get("reg_count", 0)
                seats_remaining = max(0, capacity - reg_count)
                sem = EventSeatSemaphore(event_id, capacity, seats_remaining)

            self._semaphores[event_id] = sem
            return sem

    def acquire_seat(self, event_id):
        """
        Acquires a seat permit. If in-memory semaphore is exhausted, performs a database fallback check
        to ensure external changes are honored before rejecting.
        """
        sem = self.get_or_create(event_id)
        if sem.try_acquire():
            return True

        # Fallback check against authoritative database to prevent rejection due to stale semaphore
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                e.capacity,
                COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) as reg_count
            FROM events e
            LEFT JOIN registrations r ON e.id = r.event_id
            WHERE e.id = ?
            GROUP BY e.id
        """, (event_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            d = dict_from_row(row)
            cap = d.get("capacity", 0)
            reg_count = d.get("reg_count", 0)
            actual_seats = max(0, cap - reg_count)
            # If database has available seats that weren't reflected, reconcile and retry acquire
            if actual_seats > sem._in_flight:
                sem.reconcile(cap, actual_seats)
                return sem.try_acquire()

        return False

    def release_seat(self, event_id):
        """Releases a seat permit back to the semaphore pool."""
        sem = self.get_or_create(event_id)
        sem.release_permit()

    def finish_seat_allocation(self, event_id):
        """Finalizes a successful seat booking without returning the permit."""
        sem = self.get_or_create(event_id)
        sem.finish_in_flight()

    def get_permits(self, event_id):
        """Returns the current available permits for an event."""
        sem = self.get_or_create(event_id)
        return sem.get_permits()

    def sync_event(self, event_id, conn=None):
        """Reconciles semaphore state with the database."""
        close_conn = False
        if conn is None:
            conn = get_db_connection()
            close_conn = True

        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                e.id, e.capacity,
                COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS reg_count
            FROM events e
            LEFT JOIN registrations r ON e.id = r.event_id
            WHERE e.id = ?
            GROUP BY e.id
        """, (event_id,))
        row = cursor.fetchone()
        if close_conn:
            conn.close()

        if row:
            d = dict_from_row(row)
            cap = d.get("capacity", 0)
            reg_count = d.get("reg_count", 0)
            actual_seats = max(0, cap - reg_count)
            sem = self.get_or_create(event_id)
            sem.reconcile(cap, actual_seats)

    def initialize_all_events(self):
        """Initializes semaphores for all existing events at application boot."""
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT 
                e.id, e.capacity,
                COUNT(CASE WHEN r.status != 'Cancelled' THEN r.id END) AS reg_count
            FROM events e
            LEFT JOIN registrations r ON e.id = r.event_id
            GROUP BY e.id
        """)
        rows = cursor.fetchall()
        conn.close()

        with self._registry_lock:
            for r in rows:
                d = dict_from_row(r)
                ev_id = d["id"]
                capacity = d.get("capacity", 50)
                reg_count = d.get("reg_count", 0)
                seats_remaining = max(0, capacity - reg_count)
                if ev_id in self._semaphores:
                    self._semaphores[ev_id].reconcile(capacity, seats_remaining)
                else:
                    self._semaphores[ev_id] = EventSeatSemaphore(ev_id, capacity, seats_remaining)

    def remove_event(self, event_id):
        with self._registry_lock:
            self._semaphores.pop(event_id, None)


# Global singleton instance
semaphore_manager = EventSemaphoreManager()


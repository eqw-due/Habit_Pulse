import sqlite3
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path

    def connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL UNIQUE,
                    username TEXT,
                    first_name TEXT,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS habits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    why_text TEXT,
                    target_value INTEGER,
                    target_period TEXT,
                    allowed_failures_per_week INTEGER DEFAULT 0,
                    reminder_time TEXT NOT NULL,
                    hp_current INTEGER,
                    hp_max INTEGER,
                    streak_current INTEGER NOT NULL DEFAULT 0,
                    streak_best INTEGER NOT NULL DEFAULT 0,
                    success_count INTEGER NOT NULL DEFAULT 0,
                    fail_count INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    habit_id INTEGER NOT NULL,
                    log_date TEXT NOT NULL,
                    result TEXT NOT NULL,
                    source TEXT NOT NULL,
                    actual_value INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(habit_id, log_date),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (habit_id) REFERENCES habits(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS achievements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    earned_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, code),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS notification_sends (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    habit_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    event_date TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(habit_id, event_type, event_date),
                    FOREIGN KEY (habit_id) REFERENCES habits(id) ON DELETE CASCADE
                );
                """
            )
            habit_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(habits)").fetchall()
            }
            if "why_text" not in habit_columns:
                conn.execute("ALTER TABLE habits ADD COLUMN why_text TEXT")

            log_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(logs)").fetchall()
            }
            if "actual_value" not in log_columns:
                conn.execute("ALTER TABLE logs ADD COLUMN actual_value INTEGER")

    def ensure_user(self, telegram_id: int, username: str | None, first_name: str | None) -> dict[str, Any]:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO users (telegram_id, username, first_name)
                VALUES (?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    username = excluded.username,
                    first_name = excluded.first_name
                """,
                (telegram_id, username, first_name),
            )
            row = conn.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (telegram_id,),
            ).fetchone()
        return dict(row)

    def create_habit(
        self,
        *,
        user_id: int,
        title: str,
        kind: str,
        reminder_time: str,
        why_text: str | None = None,
        target_value: int | None = None,
        target_period: str | None = None,
        allowed_failures_per_week: int = 0,
        hp_max: int | None = None,
    ) -> dict[str, Any]:
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO habits (
                    user_id, title, kind, target_value, target_period,
                    allowed_failures_per_week, reminder_time, hp_current, hp_max, why_text
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    title,
                    kind,
                    target_value,
                    target_period,
                    allowed_failures_per_week,
                    reminder_time,
                    hp_max,
                    hp_max,
                    why_text,
                ),
            )
            row = conn.execute(
                "SELECT * FROM habits WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
        return dict(row)

    def get_habit(self, habit_id: int) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
        return dict(row) if row else None

    def list_user_habits(self, telegram_id: int, status: str | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT h.*, u.telegram_id
            FROM habits h
            JOIN users u ON u.id = h.user_id
            WHERE u.telegram_id = ?
        """
        params: list[Any] = [telegram_id]
        if status:
            query += " AND h.status = ?"
            params.append(status)
        query += " ORDER BY h.created_at DESC"

        with self.connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def list_active_habits(self) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT h.*, u.telegram_id
                FROM habits h
                JOIN users u ON u.id = h.user_id
                WHERE h.status = 'active'
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def count_habits(self, user_id: int, *, status: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM habits WHERE user_id = ?"
        params: list[Any] = [user_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        with self.connection() as conn:
            return int(conn.execute(query, params).fetchone()[0])

    def award_achievement(self, user_id: int, code: str, title: str, description: str) -> bool:
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO achievements (user_id, code, title, description)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, code, title, description),
            )
        return cursor.rowcount > 0

    def list_achievements(self, user_id: int) -> list[dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT code, title, description, earned_at FROM achievements WHERE user_id = ? ORDER BY earned_at",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_user_by_habit(self, habit_id: int) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT u.*
                FROM users u
                JOIN habits h ON h.user_id = u.id
                WHERE h.id = ?
                """,
                (habit_id,),
            ).fetchone()
        return dict(row) if row else None

    def create_log(
        self,
        *,
        user_id: int,
        habit_id: int,
        log_date: str,
        result: str,
        source: str,
        actual_value: int | None = None,
    ) -> bool:
        try:
            with self.connection() as conn:
                conn.execute(
                    """
                    INSERT INTO logs (user_id, habit_id, log_date, result, source, actual_value)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, habit_id, log_date, result, source, actual_value),
                )
            return True
        except sqlite3.IntegrityError:
            return False

    def log_exists(self, habit_id: int, log_date: str) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM logs WHERE habit_id = ? AND log_date = ?",
                (habit_id, log_date),
            ).fetchone()
        return row is not None

    def get_log(self, habit_id: int, log_date: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM logs WHERE habit_id = ? AND log_date = ?",
                (habit_id, log_date),
            ).fetchone()
        return dict(row) if row else None

    def add_value_to_log(
        self,
        *,
        user_id: int,
        habit_id: int,
        log_date: str,
        amount: int,
    ) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM logs WHERE habit_id = ? AND log_date = ?",
                (habit_id, log_date),
            ).fetchone()
            if not row:
                conn.execute(
                    """
                    INSERT INTO logs (user_id, habit_id, log_date, result, source, actual_value)
                    VALUES (?, ?, ?, 'progress', 'value', ?)
                    """,
                    (user_id, habit_id, log_date, amount),
                )
            else:
                row_dict = dict(row)
                if row_dict["source"] != "value" or row_dict["result"] in ("success", "fail"):
                    return None
                conn.execute(
                    """
                    UPDATE logs
                    SET actual_value = COALESCE(actual_value, 0) + ?
                    WHERE habit_id = ? AND log_date = ?
                    """,
                    (amount, habit_id, log_date),
                )
            updated = conn.execute(
                "SELECT * FROM logs WHERE habit_id = ? AND log_date = ?",
                (habit_id, log_date),
            ).fetchone()
        return dict(updated) if updated else None

    def update_log_result(self, habit_id: int, log_date: str, result: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE logs
                SET result = ?
                WHERE habit_id = ? AND log_date = ?
                """,
                (result, habit_id, log_date),
            )
            row = conn.execute(
                "SELECT * FROM logs WHERE habit_id = ? AND log_date = ?",
                (habit_id, log_date),
            ).fetchone()
        return dict(row) if row else None

    def habit_value_stats(self, habit_id: int) -> dict[str, int]:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT
                    COUNT(actual_value) AS entries_count,
                    SUM(actual_value) AS total_value,
                    MAX(CASE WHEN log_date = DATE('now') THEN actual_value END) AS today_value
                FROM logs
                WHERE habit_id = ? AND actual_value IS NOT NULL
                """,
                (habit_id,),
            ).fetchone()
        return {
            "entries_count": int(row["entries_count"] or 0),
            "total_value": int(row["total_value"] or 0),
            "today_value": int(row["today_value"] or 0),
        }


    def notification_sent(self, habit_id: int, event_type: str, event_date: str) -> bool:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT 1
                FROM notification_sends
                WHERE habit_id = ? AND event_type = ? AND event_date = ?
                """,
                (habit_id, event_type, event_date),
            ).fetchone()
        return row is not None

    def mark_notification_sent(self, habit_id: int, event_type: str, event_date: str) -> bool:
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT OR IGNORE INTO notification_sends (habit_id, event_type, event_date)
                VALUES (?, ?, ?)
                """,
                (habit_id, event_type, event_date),
            )
        return cursor.rowcount > 0

    def update_habit_after_log(
        self,
        *,
        habit_id: int,
        streak_current: int,
        streak_best: int,
        success_count: int,
        fail_count: int,
        hp_current: int | None,
        status: str,
        completed: bool,
    ) -> dict[str, Any]:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE habits
                SET streak_current = ?,
                    streak_best = ?,
                    success_count = ?,
                    fail_count = ?,
                    hp_current = ?,
                    status = ?,
                    completed_at = CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE completed_at END
                WHERE id = ?
                """,
                (
                    streak_current,
                    streak_best,
                    success_count,
                    fail_count,
                    hp_current,
                    status,
                    1 if completed else 0,
                    habit_id,
                ),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
        return dict(row)

    def complete_habit(self, habit_id: int) -> dict[str, Any] | None:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE habits
                SET status = 'completed', completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (habit_id,),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
        return dict(row) if row else None

    def delete_habit(self, habit_id: int) -> dict[str, Any] | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
            if not row:
                return None
            conn.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
        return dict(row)

    def update_habit_reminder_time(self, habit_id: int, reminder_time: str) -> dict[str, Any] | None:
        with self.connection() as conn:
            conn.execute(
                """
                UPDATE habits
                SET reminder_time = ?
                WHERE id = ?
                """,
                (reminder_time, habit_id),
            )
            row = conn.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
        return dict(row) if row else None

    def user_summary(self, telegram_id: int) -> dict[str, Any]:
        with self.connection() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE telegram_id = ?",
                (telegram_id,),
            ).fetchone()
            if not user:
                raise ValueError("User not found")

            stats = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_count,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
                    MAX(streak_current) AS current_best_streak,
                    MAX(streak_best) AS best_streak,
                    SUM(success_count) AS success_total,
                    SUM(fail_count) AS fail_total
                FROM habits
                WHERE user_id = ?
                """,
                (user["id"],),
            ).fetchone()

        return {
            "user": dict(user),
            "active_count": int(stats["active_count"] or 0),
            "completed_count": int(stats["completed_count"] or 0),
            "current_best_streak": int(stats["current_best_streak"] or 0),
            "best_streak": int(stats["best_streak"] or 0),
            "success_total": int(stats["success_total"] or 0),
            "fail_total": int(stats["fail_total"] or 0),
        }

    def user_progress_by_user_id(self, user_id: int) -> dict[str, Any]:
        with self.connection() as conn:
            stats = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) AS active_count,
                    SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_count,
                    COUNT(*) AS total_count,
                    MAX(streak_current) AS current_best_streak,
                    MAX(streak_best) AS best_streak,
                    SUM(success_count) AS success_total,
                    SUM(fail_count) AS fail_total
                FROM habits
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()

        return {
            "active_count": int(stats["active_count"] or 0),
            "completed_count": int(stats["completed_count"] or 0),
            "total_count": int(stats["total_count"] or 0),
            "current_best_streak": int(stats["current_best_streak"] or 0),
            "best_streak": int(stats["best_streak"] or 0),
            "success_total": int(stats["success_total"] or 0),
            "fail_total": int(stats["fail_total"] or 0),
        }

"""Export a read-only duration snapshot from an explicitly selected SQLite account."""

import argparse
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    task: UUID
    started_at: AwareDatetime
    completed_at: AwareDatetime
    estimate_seconds: int = Field(strict=True, ge=60, le=86400)
    actual_seconds: int = Field(strict=True, gt=0)


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    captured_at: AwareDatetime
    rows: list[Observation]

    @model_validator(mode="after")
    def validate_timeline(self):
        keys = {row.task for row in self.rows}
        if len(keys) != len(self.rows) or any(
            not row.started_at < row.completed_at <= self.captured_at for row in self.rows
        ):
            raise ValueError("Duplicate observations or invalid timeline.")
        return self


def utc_timestamp(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value)
    return timestamp.replace(tzinfo=UTC) if timestamp.tzinfo is None else timestamp.astimezone(UTC)


def capture(database: Path, account: UUID, participant: str) -> Snapshot:
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as conn:
        if conn.execute("SELECT 1 FROM users WHERE id = ?", (str(account),)).fetchone() is None:
            raise ValueError("Unknown pilot account.")
        rows = conn.execute("""
            WITH entries AS (
                SELECT e.*, ROW_NUMBER() OVER (
                    PARTITION BY e.task_id ORDER BY e.started_at, e.id
                ) AS position, t.completed_at
                FROM tasks t JOIN task_time_entries e ON e.task_id = t.id AND e.user_id = t.user_id
                WHERE t.user_id = ? AND t.status = 'COMPLETED' AND t.completed_at IS NOT NULL
            )
            SELECT task_id, MIN(started_at), completed_at,
                   MAX(CASE WHEN position = 1 THEN estimate_minutes END), SUM(duration_seconds)
            FROM entries
            GROUP BY task_id, completed_at
            HAVING SUM(duration_seconds) > 0
                AND MIN(started_at) < completed_at
                AND SUM(CASE WHEN source != 'TIMED' OR corrected_seconds IS NOT NULL
                             OR stopped_at IS NULL OR stopped_at > completed_at THEN 1 ELSE 0 END) = 0
            ORDER BY MIN(started_at), task_id
        """, (str(account),)).fetchall()
        captured_at = datetime.now(UTC)
    return Snapshot(captured_at=captured_at, rows=[
        Observation(participant=participant, task=task, started_at=utc_timestamp(start),
                    completed_at=utc_timestamp(end), estimate_seconds=estimate * 60,
                    actual_seconds=actual)
        for task, start, end, estimate, actual in rows
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("account", type=UUID)
    parser.add_argument("participant", help="Use a stable pseudonym, such as p01.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--also", action="append", default=[], metavar="ACCOUNT_UUID=PSEUDONYM")
    args = parser.parse_args()
    try:
        accounts = [(args.account, args.participant)]
        for pair in args.also:
            account, participant = pair.split("=", 1)
            accounts.append((UUID(account), participant))
        if len({account for account, _ in accounts}) != len(accounts) or len({label for _, label in accounts}) != len(accounts):
            raise ValueError("Use one unique pseudonym per account.")
        snapshots = [capture(args.database, account, label) for account, label in accounts]
        snapshot = Snapshot(captured_at=max(item.captured_at for item in snapshots),
                            rows=[row for item in snapshots for row in item.rows])
        with args.output.open("x", encoding="utf-8") as output:
            output.write(snapshot.model_dump_json(indent=2) + "\n")
    except (OSError, ValueError, sqlite3.Error):
        parser.exit(2, "Could not export. Check the migrated database, account, pseudonym and unused output path.\n")
    print(f"Exported {len(snapshot.rows)} eligible tasks.")


if __name__ == "__main__":
    main()

"""Parameterized MySQL data-access layer using mysql-connector-python."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

import mysql.connector
from mysql.connector import pooling

from sales_logic import (
    STAGE_ORDER,
    clamp_probability,
    compute_pipeline_summary,
    is_valid_email,
    is_valid_iso_date,
)

BASE_DIR = Path(__file__).resolve().parent
_POOL: pooling.MySQLConnectionPool | None = None


def _get_pool() -> pooling.MySQLConnectionPool:
    global _POOL
    if _POOL is None:
        _POOL = pooling.MySQLConnectionPool(
            pool_name="ai_sales_agent_pool",
            pool_size=5,
            host=os.getenv("MYSQL_HOST", "127.0.0.1"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE", "ai_sales_agent"),
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            autocommit=False,
        )
    return _POOL


@contextmanager
def get_cursor(*, dictionary: bool = True) -> Iterator[tuple[Any, Any]]:
    """Yield (conn, cursor) from the MySQL pool with automatic commit/rollback."""
    conn = _get_pool().get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def _serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, (date, datetime)):
            out[key] = value.isoformat()
        else:
            out[key] = value
    return out


def list_accounts(query: str = "") -> list[dict[str, Any]]:
    cleaned = query.strip()
    with get_cursor() as (_, cur):
        if cleaned:
            like = f"%{cleaned}%"
            cur.execute(
                """
                SELECT id, name, industry, segment, city, contact_name, contact_email, notes, created_at
                FROM accounts
                WHERE name LIKE %s OR industry LIKE %s OR city LIKE %s OR contact_name LIKE %s
                ORDER BY name ASC
                """,
                (like, like, like, like),
            )
        else:
            cur.execute(
                """
                SELECT id, name, industry, segment, city, contact_name, contact_email, notes, created_at
                FROM accounts
                ORDER BY name ASC
                """
            )
        return [_serialize_row(r) for r in cur.fetchall()]


def create_account(
    *,
    name: str,
    industry: str = "",
    segment: str = "Mid-Market",
    city: str = "",
    contact_name: str = "",
    contact_email: str = "",
    notes: str = "",
) -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Account name is required.")
    if segment not in ("Enterprise", "Mid-Market", "SMB"):
        segment = "Mid-Market"
    if not is_valid_email(contact_email):
        raise ValueError("Invalid contact email address.")

    with get_cursor() as (_, cur):
        cur.execute(
            """
            INSERT INTO accounts (name, industry, segment, city, contact_name, contact_email, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (clean_name, industry.strip(), segment, city.strip(), contact_name.strip(), contact_email.strip(), notes.strip()),
        )
        new_id = cur.lastrowid
        cur.execute(
            """
            SELECT id, name, industry, segment, city, contact_name, contact_email, notes, created_at
            FROM accounts WHERE id = %s
            """,
            (new_id,),
        )
        return _serialize_row(cur.fetchone())


def list_products(query: str = "") -> list[dict[str, Any]]:
    cleaned = query.strip()
    with get_cursor() as (_, cur):
        if cleaned:
            like = f"%{cleaned}%"
            cur.execute(
                """
                SELECT id, sku, name, category, unit_price, billing_unit, description
                FROM products
                WHERE sku LIKE %s OR name LIKE %s OR category LIKE %s OR description LIKE %s
                ORDER BY unit_price DESC
                """,
                (like, like, like, like),
            )
        else:
            cur.execute(
                """
                SELECT id, sku, name, category, unit_price, billing_unit, description
                FROM products
                ORDER BY unit_price DESC
                """
            )
        return [_serialize_row(r) for r in cur.fetchall()]


def list_deals(*, query: str = "", stage: str = "") -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if stage and stage in STAGE_ORDER:
        clauses.append("d.stage = %s")
        params.append(stage)
    if query.strip():
        like = f"%{query.strip()}%"
        clauses.append("(d.title LIKE %s OR a.name LIKE %s OR a.city LIKE %s)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_cursor() as (_, cur):
        cur.execute(
            f"""
            SELECT
              d.id, d.account_id, a.name AS account_name, a.city AS account_city,
              d.title, d.stage, d.amount, d.probability,
              d.expected_close_date, d.owner_name, d.next_step, d.created_at, d.updated_at
            FROM deals d
            INNER JOIN accounts a ON a.id = d.account_id
            {where_sql}
            ORDER BY
              FIELD(d.stage, 'Negotiation', 'Proposal', 'Qualified', 'Lead', 'Closed Won', 'Closed Lost'),
              d.expected_close_date ASC,
              d.id DESC
            """,
            tuple(params),
        )
        return [_serialize_row(r) for r in cur.fetchall()]


def find_account_by_name(name: str) -> dict[str, Any] | None:
    like = f"%{name.strip()}%"
    with get_cursor() as (_, cur):
        cur.execute(
            """
            SELECT id, name, industry, segment, city, contact_name, contact_email, notes
            FROM accounts
            WHERE name LIKE %s
            ORDER BY CASE WHEN LOWER(name) = LOWER(%s) THEN 0 ELSE 1 END, id ASC
            LIMIT 1
            """,
            (like, name.strip()),
        )
        row = cur.fetchone()
        return _serialize_row(row) if row else None


def create_deal(
    *,
    account_id: int,
    title: str,
    stage: str = "Proposal",
    amount: float | int = 0,
    probability: int | None = None,
    expected_close_date: str | None = None,
    owner_name: str = "Aarav Sharma",
    next_step: str = "",
) -> dict[str, Any]:
    if stage not in STAGE_ORDER:
        raise ValueError(f"Invalid deal stage: {stage}")
    clean_amount = max(0, round(float(amount)))
    clean_prob = clamp_probability(stage, probability)
    close_date = expected_close_date if is_valid_iso_date(expected_close_date) else None

    with get_cursor() as (_, cur):
        cur.execute(
            """
            INSERT INTO deals (account_id, title, stage, amount, probability, expected_close_date, owner_name, next_step)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (account_id, title.strip(), stage, clean_amount, clean_prob, close_date, owner_name.strip(), next_step.strip()),
        )
        new_id = cur.lastrowid
        cur.execute(
            """
            SELECT
              d.id, d.account_id, a.name AS account_name, a.city AS account_city,
              d.title, d.stage, d.amount, d.probability,
              d.expected_close_date, d.owner_name, d.next_step, d.created_at, d.updated_at
            FROM deals d
            INNER JOIN accounts a ON a.id = d.account_id
            WHERE d.id = %s
            """,
            (new_id,),
        )
        return _serialize_row(cur.fetchone())


def update_deal_stage(
    *,
    deal_id: int | None = None,
    account_or_title: str = "",
    stage: str,
    next_step: str | None = None,
) -> dict[str, Any]:
    if stage not in STAGE_ORDER:
        raise ValueError(f"Invalid deal stage: {stage}")
    prob = clamp_probability(stage, None)

    with get_cursor() as (_, cur):
        target_id = deal_id
        if target_id is None and account_or_title.strip():
            like = f"%{account_or_title.strip()}%"
            cur.execute(
                """
                SELECT d.id
                FROM deals d
                INNER JOIN accounts a ON a.id = d.account_id
                WHERE d.title LIKE %s OR a.name LIKE %s
                ORDER BY d.updated_at DESC
                LIMIT 1
                """,
                (like, like),
            )
            match = cur.fetchone()
            if not match:
                raise ValueError(f"No matching deal found for '{account_or_title}'.")
            target_id = int(match["id"])

        if target_id is None:
            raise ValueError("Specify deal_id or account_or_title.")

        if next_step is not None:
            cur.execute(
                "UPDATE deals SET stage = %s, probability = %s, next_step = %s WHERE id = %s",
                (stage, prob, next_step.strip(), target_id),
            )
        else:
            cur.execute(
                "UPDATE deals SET stage = %s, probability = %s WHERE id = %s",
                (stage, prob, target_id),
            )

        cur.execute(
            """
            SELECT
              d.id, d.account_id, a.name AS account_name, a.city AS account_city,
              d.title, d.stage, d.amount, d.probability,
              d.expected_close_date, d.owner_name, d.next_step, d.created_at, d.updated_at
            FROM deals d
            INNER JOIN accounts a ON a.id = d.account_id
            WHERE d.id = %s
            """,
            (target_id,),
        )
        updated = cur.fetchone()
        if not updated:
            raise ValueError(f"Deal #{target_id} not found.")
        return _serialize_row(updated)


def list_activities(status: str = "") -> list[dict[str, Any]]:
    with get_cursor() as (_, cur):
        if status in ("Open", "Completed"):
            cur.execute(
                """
                SELECT
                  act.id, act.account_id, a.name AS account_name,
                  act.deal_id, d.title AS deal_title,
                  act.activity_type, act.subject, act.due_date, act.status, act.notes
                FROM activities act
                LEFT JOIN accounts a ON a.id = act.account_id
                LEFT JOIN deals d ON d.id = act.deal_id
                WHERE act.status = %s
                ORDER BY act.due_date ASC, act.id DESC
                """,
                (status,),
            )
        else:
            cur.execute(
                """
                SELECT
                  act.id, act.account_id, a.name AS account_name,
                  act.deal_id, d.title AS deal_title,
                  act.activity_type, act.subject, act.due_date, act.status, act.notes
                FROM activities act
                LEFT JOIN accounts a ON a.id = act.account_id
                LEFT JOIN deals d ON d.id = act.deal_id
                ORDER BY FIELD(act.status, 'Open', 'Completed'), act.due_date ASC, act.id DESC
                """
            )
        return [_serialize_row(r) for r in cur.fetchall()]


def log_activity(
    *,
    subject: str,
    activity_type: str = "Follow-up",
    due_date: str | None = None,
    notes: str = "",
    account_id: int | None = None,
    deal_id: int | None = None,
) -> dict[str, Any]:
    allowed_types = ("Call", "Email", "Meeting", "Follow-up", "WhatsApp")
    clean_type = activity_type if activity_type in allowed_types else "Follow-up"
    clean_due = due_date if is_valid_iso_date(due_date) else None

    with get_cursor() as (_, cur):
        cur.execute(
            """
            INSERT INTO activities (account_id, deal_id, activity_type, subject, due_date, status, notes)
            VALUES (%s, %s, %s, %s, %s, 'Open', %s)
            """,
            (account_id, deal_id, clean_type, subject.strip(), clean_due, notes.strip()),
        )
        new_id = cur.lastrowid
        cur.execute(
            """
            SELECT
              act.id, act.account_id, a.name AS account_name,
              act.deal_id, d.title AS deal_title,
              act.activity_type, act.subject, act.due_date, act.status, act.notes
            FROM activities act
            LEFT JOIN accounts a ON a.id = act.account_id
            LEFT JOIN deals d ON d.id = act.deal_id
            WHERE act.id = %s
            """,
            (new_id,),
        )
        return _serialize_row(cur.fetchone())


def complete_activity(activity_id: int) -> dict[str, Any]:
    with get_cursor() as (_, cur):
        cur.execute("UPDATE activities SET status = 'Completed' WHERE id = %s", (activity_id,))
        cur.execute(
            """
            SELECT
              act.id, act.account_id, a.name AS account_name,
              act.deal_id, d.title AS deal_title,
              act.activity_type, act.subject, act.due_date, act.status, act.notes
            FROM activities act
            LEFT JOIN accounts a ON a.id = act.account_id
            LEFT JOIN deals d ON d.id = act.deal_id
            WHERE act.id = %s
            """,
            (activity_id,),
        )
        row = cur.fetchone()
        if not row:
            raise ValueError(f"Activity #{activity_id} not found.")
        return _serialize_row(row)


def list_messages() -> list[dict[str, Any]]:
    with get_cursor() as (_, cur):
        cur.execute(
            "SELECT id, role, content, steps_json, created_at FROM agent_messages ORDER BY id ASC"
        )
        messages: list[dict[str, Any]] = []
        for row in cur.fetchall():
            steps_raw = row.get("steps_json")
            steps = json.loads(steps_raw) if isinstance(steps_raw, str) else (steps_raw or [])
            messages.append(
                {
                    "id": row["id"],
                    "role": row["role"],
                    "content": row["content"],
                    "steps": steps,
                    "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
                }
            )
        return messages


def append_message(role: str, content: str, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if role not in ("user", "assistant"):
        raise ValueError("Invalid message role.")
    steps_payload = json.dumps(steps) if steps is not None else None
    with get_cursor() as (_, cur):
        cur.execute(
            "INSERT INTO agent_messages (role, content, steps_json) VALUES (%s, %s, %s)",
            (role, content, steps_payload),
        )
        new_id = cur.lastrowid
        return {"id": new_id, "role": role, "content": content, "steps": steps or []}


def get_workspace_snapshot() -> dict[str, Any]:
    deals = list_deals()
    return {
        "accounts": list_accounts(),
        "products": list_products(),
        "deals": deals,
        "activities": list_activities(),
        "summary": compute_pipeline_summary(deals),
        "messages": list_messages(),
    }


def _run_sql_script(conn: Any, sql_path: Path) -> None:
    content = sql_path.read_text(encoding="utf-8")
    statements = [stmt.strip() for stmt in content.split(";") if stmt.strip()]
    cur = conn.cursor()
    try:
        for stmt in statements:
            # Skip comment-only blocks safely
            lines = [line for line in stmt.splitlines() if not line.strip().startswith("--")]
            executable = "\n".join(lines).strip()
            if executable:
                cur.execute(executable)
        conn.commit()
    finally:
        cur.close()


def reset_to_seed_data() -> None:
    """Re-apply seed.sql cleanly using parameterized MySQL server credentials."""
    conn = mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "ai_sales_agent"),
        charset="utf8mb4",
    )
    try:
        _run_sql_script(conn, BASE_DIR / "seed.sql")
    finally:
        conn.close()

"""Initialize the MySQL schema and load Indian B2B sample data."""

from __future__ import annotations

import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

from db import _run_sql_script

BASE_DIR = Path(__file__).resolve().parent


def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    host = os.getenv("MYSQL_HOST", "127.0.0.1")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_USER", "root")
    password = os.getenv("MYSQL_PASSWORD", "")

    conn = mysql.connector.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        charset="utf8mb4",
    )
    try:
        _run_sql_script(conn, BASE_DIR / "schema.sql")
        _run_sql_script(conn, BASE_DIR / "seed.sql")
        print("MySQL schema and Indian B2B sample data loaded successfully.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

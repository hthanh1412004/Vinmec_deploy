"""Áp dụng migration PostgreSQL bằng DATABASE_URL; không in thông tin kết nối."""

import argparse
import hashlib
import os
from pathlib import Path
import sys

MIGRATIONS = Path(__file__).resolve().parent / "migrations"


def migrate(connection, *, status=False, folder=MIGRATIONS):
    """Một transaction, khóa liên tiến trình, checksum chống sửa migration đã chạy."""
    files = sorted(folder.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    versions = [path.name[:4] for path in files]
    if not files or len(versions) != len(set(versions)):
        raise ValueError("Thiếu migration hoặc trùng số phiên bản.")
    with connection.transaction():
        connection.execute("SET LOCAL lock_timeout = '5s'")
        connection.execute("SET LOCAL statement_timeout = '60s'")
        connection.execute("SELECT pg_advisory_xact_lock(752031, 1)")
        exists = connection.execute(
            "SELECT to_regclass('ksk.schema_migrations')"
        ).fetchone()[0]
        if exists is None and not status:
            connection.execute("CREATE SCHEMA IF NOT EXISTS ksk")
            connection.execute("REVOKE ALL ON SCHEMA ksk FROM PUBLIC")
            connection.execute("""
                CREATE TABLE ksk.schema_migrations (
                    ten text PRIMARY KEY,
                    sha256 text NOT NULL,
                    ap_dung_luc timestamptz NOT NULL DEFAULT now()
                )
            """)
        applied = dict(connection.execute(
            "SELECT ten, sha256 FROM ksk.schema_migrations ORDER BY ten"
        ).fetchall()) if exists is not None else {}
        available = {path.name for path in files}
        if set(applied) - available:
            raise ValueError("DB có migration không có trong mã nguồn này.")
        result = []
        for path in files:
            sql = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            if path.name in applied:
                if applied[path.name] != digest:
                    raise ValueError(f"Migration đã áp dụng bị sửa: {path.name}")
                result.append((path.name, "da_ap_dung"))
            elif status:
                result.append((path.name, "chua_ap_dung"))
            else:
                if applied and path.name < max(applied):
                    raise ValueError("Không chèn migration trước phiên bản đã áp dụng.")
                connection.execute(sql)
                connection.execute(
                    "INSERT INTO ksk.schema_migrations (ten, sha256) VALUES (%s, %s)",
                    (path.name, digest),
                )
                result.append((path.name, "vua_ap_dung"))
        return result


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="chỉ xem phiên bản, không tạo schema")
    args = parser.parse_args()
    url = os.environ.get("DATABASE_URL")
    if not url:
        parser.exit(1, "Chưa đặt DATABASE_URL. Xem database/README.md.\n")
    try:
        import psycopg
    except ImportError:
        parser.exit(1, "Cài thư viện: python -m pip install -r database/requirements.txt\n")
    try:
        with psycopg.connect(url, autocommit=True, connect_timeout=10) as connection:
            result = migrate(connection, status=args.status)
    except ValueError as error:
        parser.exit(1, f"Không áp dụng migration: {error}\n")
    except psycopg.Error as error:
        # Không in exception/DSN: lỗi DB có thể chứa hostname, tài khoản hoặc dữ liệu.
        code = error.sqlstate or "ket_noi"
        parser.exit(1, f"PostgreSQL báo lỗi ({code}); transaction đã được hủy.\n")
    for name, state in result:
        print(f"{name}: {state}")


if __name__ == "__main__":
    sys.exit(main())

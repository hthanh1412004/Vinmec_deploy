"""Tạo role backend ít quyền bằng kết nối owner, rồi cấp quyền từ grant_app.sql."""

import os
from pathlib import Path
import sys


def provision(connection, role, password):
    from psycopg import sql
    if not role or not password or len(password) < 16:
        raise ValueError("Cần tên role app và mật khẩu riêng ít nhất 16 ký tự.")
    with connection.transaction():
        me = connection.execute("SELECT current_user").fetchone()[0]
        if role == me:
            raise ValueError("Role backend phải khác owner.")
        existing = connection.execute("SELECT rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
        if existing and any(existing):
            raise ValueError("Role đã có quyền quản trị; từ chối dùng làm role app.")
        member = connection.execute("SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member WHERE r.rolname=%s", (role,)).fetchone()
        if member:
            raise ValueError("Role app đang kế thừa role khác; cần DBA kiểm tra.")
        if not existing:
            connection.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION").format(sql.Identifier(role)))
        connection.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
        grants = (Path(__file__).with_name("grant_app.sql")).read_text(encoding="utf-8")
        # Transaction do Python quản lý, bỏ BEGIN/COMMIT của script psql.
        grants = grants.replace("BEGIN;", "").replace("COMMIT;", "")
        connection.execute(grants.replace(':"app_role"', sql.Identifier(role).as_string(connection)))


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    import psycopg
    try:
        url = os.environ["DATABASE_URL"]
        password = os.environ["KSK_APP_DB_PASSWORD"]
        with psycopg.connect(url, autocommit=True, connect_timeout=10) as con:
            provision(con, os.environ.get("KSK_APP_DB_ROLE", "ksk_app"), password)
    except (KeyError, ValueError, psycopg.Error):
        raise SystemExit("Chưa tạo/cấp quyền role app: kiểm tra kết nối owner, tên role và bí mật cấu hình.") from None
    print("Đã tạo/cập nhật role app và cấp quyền; không dùng role owner để chạy web.")


if __name__ == "__main__":
    main()

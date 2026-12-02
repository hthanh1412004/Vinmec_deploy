"""Khởi tạo bản demo Render, rồi chạy web bằng role DB ít quyền."""

import base64
import os
import sys
from urllib.parse import urlparse


def configuration():
    public_url = (os.environ.get("KSK_PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")
    parsed = urlparse(public_url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment or parsed.username:
        raise ValueError("Cần URL HTTPS công khai, không kèm đường dẫn hoặc tài khoản.")
    key = base64.b64decode(os.environ.get("KSK_KHOA_DU_LIEU", ""), validate=True)
    if len(key) != 32:
        raise ValueError("Cần khóa dữ liệu 32 byte dạng base64.")
    owner_url = os.environ["MIGRATION_DATABASE_URL"]
    role = os.environ.get("KSK_APP_DB_ROLE", "ksk_app")
    password = os.environ["KSK_APP_DB_PASSWORD"]
    if not owner_url or not role or len(password) < 16:
        raise ValueError("Thiếu cấu hình DB hoặc mật khẩu role app quá ngắn.")
    port = int(os.environ.get("PORT", "8000"))
    if not 1 <= port <= 65535:
        raise ValueError("PORT không hợp lệ.")
    os.environ["KSK_PUBLIC_URL"] = public_url
    return owner_url, role, password, port


def ensure_account(server, username, password, role, company=None):
    existing = next((account for account in server.doc_tai_khoan()
                     if account["ten_dang_nhap"].casefold() == username.casefold()), None)
    if existing is None:
        server.dat_tai_khoan(username, company, password, vai_tro=role)
    elif existing.get("vai_tro") != role or existing.get("cong_ty_ma") != company:
        raise ValueError("Tên tài khoản bootstrap đã được sử dụng cho vai trò/công ty khác.")


def initialize(owner_url, role, password):
    import psycopg
    from psycopg.conninfo import make_conninfo
    from database.migrate import migrate
    from database.provision import provision

    with psycopg.connect(owner_url, autocommit=True, connect_timeout=10) as connection:
        migrate(connection)
        provision(connection, role, password)
    os.environ["DATABASE_URL"] = make_conninfo(owner_url, user=role, password=password)
    import server

    store = server.postgres_store()
    store.chuan_bi_ma_hoa()
    # Chỉ seed DB mới; restart không ghi đè danh mục đã được vận hành.
    with store.atomic() as connection:
        if not connection.execute("SELECT 1 FROM cong_ty LIMIT 1").fetchone():
            store.seed(server.doc_cau_hinh())
        ensure_account(server, os.environ.get("KSK_ADMIN_USER", "benhvien.admin"),
                       os.environ["KSK_ADMIN_PASSWORD"], "benh_vien")
        if os.environ.get("KSK_COMPANY_CODE"):
            ensure_account(server, os.environ["KSK_COMPANY_USER"], os.environ["KSK_COMPANY_PASSWORD"],
                           "cong_ty", os.environ["KSK_COMPANY_CODE"])
    import demo
    demo.prepare(server)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        owner_url, role, password, port = configuration()
        initialize(owner_url, role, password)
    except Exception:
        # Không in exception: có thể chứa DSN, mật khẩu hoặc dữ liệu SQL.
        raise SystemExit("Không khởi tạo được Render: kiểm tra biến môi trường, DB, quyền role và khóa dữ liệu.") from None
    for name in ("MIGRATION_DATABASE_URL", "KSK_APP_DB_PASSWORD", "KSK_ADMIN_PASSWORD", "KSK_COMPANY_PASSWORD"):
        os.environ.pop(name, None)
    print("Đã khởi tạo DB; khởi động web với một worker.", flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "asgi:app", "--host", "0.0.0.0",
                            "--port", str(port), "--workers", "1", "--no-access-log", "--limit-concurrency", "32"])


if __name__ == "__main__":
    main()

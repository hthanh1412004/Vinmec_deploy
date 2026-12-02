"""Danh mục, kiểm tra DB và chuyển SQLite. Chỉ đọc nguồn; không tự sửa/xóa nguồn."""

import argparse
from contextlib import closing
import base64
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import sys

APP = Path(__file__).resolve().parents[1]


def load_server():
    spec = importlib.util.spec_from_file_location("ksk_manage_server", APP / "server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    return server


def read_sqlite(server, path):
    path = Path(path).resolve(strict=True)
    # SQLite xử lý cả WAL đang có; transaction đọc giữ snapshot nhất quán.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
        con.row_factory = sqlite3.Row
        con.execute("BEGIN")
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        raw = {table: [dict(row) for row in con.execute('SELECT * FROM "' + table.replace('"', '""') + '"')]
               for table in tables}
    required = {"khai_bao", "danh_sach_kham", "thong_tin"}
    if not required <= raw.keys():
        raise ValueError("SQLite không đúng cấu trúc prototype hiện tại.")
    mh = server.mo_dun_ma_hoa()
    source_key = os.environ.get("KSK_KHOA_NGUON")
    if source_key:
        key = base64.b64decode(source_key, validate=True)
    elif (path.parent / mh.TEN_FILE_KHOA).exists():
        key = mh._mo_boc((path.parent / mh.TEN_FILE_KHOA).read_bytes())
    else:
        key = base64.b64decode(os.environ.get("KSK_KHOA_DU_LIEU", ""), validate=True)
    if len(key) != 32:
        raise ValueError("Cần khóa nguồn 32 byte: KSK_KHOA_NGUON hoặc file khóa nguồn hợp lệ.")
    # Bổ sung cột tùy chọn trong bộ nhớ, không ALTER nguồn SQLite.
    rows = []
    for row in raw["khai_bao"]:
        row = {name: row.get(name) for name in server._KB_COT}
        rows.append(server._dong_sang_kb(row))
    records = mh.giai_ma_db({"khai_bao": rows}, key)["khai_bao"]
    people = [server._dong_sang_nguoi(row) for row in raw["danh_sach_kham"]]
    people = mh.giai_ma_ds({"nguoi": people}, key)["nguoi"]
    settings = {r["khoa"]: json.loads(r["gia_tri"]) for r in raw["thong_tin"]}
    if any(rec.get("dong_y_su_dung_thong_tin") is not True or not rec.get("thoi_gian_gui") for rec in records):
        raise ValueError("Có bản khai thiếu căn cứ đồng ý hoặc thời gian gửi; cần xác minh trước khi nhập.")
    if any(rec.get("loai_khach") == "le" and rec.get("trang_thai") in ("da_duyet", "tu_choi")
           and not (rec.get("xu_ly") or {}).get("duyet" if rec["trang_thai"] == "da_duyet" else "tu_choi") for rec in records):
        raise ValueError("Khách lẻ thiếu lịch sử duyệt/từ chối; cần xác minh trước khi nhập.")
    fingerprint = hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return {"raw": raw, "records": records, "people": people, "settings": settings, "key": key, "sha256": fingerprint}


def import_sqlite(store, source, accounts=None):
    """Một transaction; dữ liệu chưa ánh xạ vẫn được lưu nguyên bản trong nhap_cu mã hóa."""
    raw, records, people = source["raw"], source["records"], source["people"]
    with store.atomic() as con:
        if con.execute("SELECT 1 FROM nhap_nguon WHERE sha256=%s", (source["sha256"],)).fetchone():
            raise ValueError("Nguồn SQLite này đã nhập; không nhập lại.")
        for table in ("dang_ky", "oh_lan", "nhat_ky", "thong_bao"):
            if con.execute(f"SELECT EXISTS(SELECT 1 FROM {table}) AS co").fetchone()["co"]:
                raise ValueError("Đích đã có dữ liệu nghiệp vụ; cần DB trống để tránh gộp sai.")
        store.seed(store.s["doc_cau_hinh"]())
        companies = {c["ma"]: c["ten"] for c in store.s["doc_cau_hinh"]().get("cong_ty", [])}
        for record in records:
            c = record.get("cong_ty")
            if c:
                companies[c["ma"]] = c["ten"]
        for code, name in companies.items():
            con.execute("INSERT INTO cong_ty(ma,ten) VALUES (%s,%s) ON CONFLICT(ma) DO NOTHING", (code, name))
        if accounts is not None:
            store.ghi_tai_khoan(accounts)
        periods = {(p["cong_ty"], p["dot"]) for p in people}
        periods |= {(r["cong_ty"]["ma"], r["dot_kham"]) for r in records if r.get("cong_ty")}
        for company, period in periods:
            con.execute("INSERT INTO dot_kham(cong_ty_id,ma,ten) VALUES (%s,%s,%s) ON CONFLICT(cong_ty_id,ma) DO NOTHING",
                        (store.company(con, company), period, period))
        invitation_key = source["settings"].get("khoa_ma_kham")
        if people and not invitation_key:
            raise ValueError("Nguồn thiếu khóa tạo mã khám; không tạo khóa thay thế.")
        if people:
            con.execute("""INSERT INTO thiet_lap(khoa,du_lieu_ma_hoa,khoa_id) VALUES ('khoa_ma_kham',%s,%s)
                ON CONFLICT(khoa) DO UPDATE SET du_lieu_ma_hoa=excluded.du_lieu_ma_hoa,khoa_id=excluded.khoa_id""",
                (store.enc(invitation_key, "pg/setting/khoa_ma_kham"), store.key_id))
        # Đặt trước khi nhập lời mời chưa khai để không cấp trúng mã KS/KL đã có ở nguồn.
        for sequence, prefix, counter in (("so_dang_ky_doan", "KS-", "so_tiep_theo"), ("so_dang_ky_le", "KL-", "so_tiep_theo_le")):
            maximum = max([int(r["ma"][3:]) for r in records if r["ma"].startswith(prefix)]
                          + [int(source["settings"].get(counter, 1)) - 1])
            con.execute("SELECT setval(%s::regclass,%s,%s)", ("ksk." + sequence, max(maximum, 1), maximum > 0))
        if people:
            store.ghi_ds({"nguoi": people, "khoa": invitation_key})
        for rec in records:
            exists = con.execute("SELECT id FROM dang_ky WHERE ma=%s", (rec["ma"],)).fetchone()
            if not exists:
                c = rec.get("cong_ty")
                cid = store.company(con, c["ma"]) if c else None
                did = store.period(con, cid, rec["dot_kham"]) if cid else None
                con.execute("INSERT INTO dang_ky(ma,loai_khach,cong_ty_id,dot_kham_id) VALUES (%s,%s,%s,%s)",
                            (rec["ma"], "le" if rec.get("loai_khach") == "le" else "doan", cid, did))
            store.ghi_ban_ghi(rec)
        for row in raw.get("xac_nhan", []):
            store.save_confirmation(row["ma"], row["trang_thai"], row.get("goi"), row["cong_ty"], row["tai_khoan"], row["thoi_gian"])
        for row in raw.get("nhat_ky", []):
            store.ghi_nhat_ky(row["loai"], json.loads(row["du_lieu"]))
        for row in raw.get("bao_sai", []):
            con.execute("UPDATE dang_ky SET bao_sai_luc=%s WHERE ma=%s", (row["luc"], row["ma"]))
        mh = store.s["mo_dun_ma_hoa"]()

        def decrypt(value, context):
            if value is None:
                return None
            value = json.loads(value)
            return mh.giai_ma(value, context, source["key"]) if mh.da_ma_hoa(value) else value

        mapped_rpa = 0
        known_codes = {r["ma"] for r in records}
        for run in raw.get("oh_lan", []):
            rows = [r for r in raw.get("oh_dong", []) if r.get("lan_id") == run["lan_id"] and r.get("ma") in known_codes]
            if not rows:
                continue
            data = {"id": run["lan_id"], "tai_khoan": run["tai_khoan"], "ngay": run["ngay_dang_ky"],
                    "bat_dau": run["bat_dau"], "trang_thai": "dang_noi", "loai_khach": run.get("loai_khach"),
                    "dong": [{"ma": r["ma"], "loai": "cho", "ho_ten": r.get("ho_ten"), "cong_ty": r.get("cong_ty")} for r in rows]}
            sent = [{"ma": r["ma"], "line": r.get("dong"), "values": decrypt(r.get("du_lieu_gui"), "oh_dong/du_lieu_gui")} for r in rows]
            store.oh_ghi_lan_moi(data, run.get("ten_lan"), sent)
            for row in rows:
                reason = decrypt(row.get("ly_do"), "oh_dong/ly_do") or ""
                if row.get("pid") and "PID " not in reason:
                    reason += " · PID " + row["pid"]
                status = row.get("ket_qua") or "cho"
                if status in ("tao", "cap_nhat", "khong_doi") and not row.get("pid"):
                    raise ValueError("Lịch sử OH báo thành công nhưng thiếu PID; cần xác minh nguồn.")
                store.oh_cap_nhat_dong(run["lan_id"], row["ma"], status, reason)
                mapped_rpa += 1
            # Lượt đang chạy không thể tiếp tục từ tiến trình cũ; không tự chạy lại RPA.
            status = run["trang_thai"] if run["trang_thai"] not in ("dang_noi", "dang_chay") else "loi"
            store.oh_ket_thuc_lan(run["lan_id"], status, run.get("thong_bao") or "", dung_cac_dong=True)
            con.execute("UPDATE oh_lan SET ket_thuc=%s WHERE ma_lan=%s", (run.get("ket_thuc"), run["lan_id"]))
        mapped_changes = 0
        for row in raw.get("oh_thay_doi", []):
            if row.get("lan_id") and row.get("ma") in known_codes:
                linked = con.execute("""SELECT 1 FROM oh_dong o JOIN oh_lan l ON l.id=o.lan_id
                    JOIN dang_ky d ON d.id=o.dang_ky_id WHERE l.ma_lan=%s AND d.ma=%s""", (row["lan_id"], row["ma"])).fetchone()
                if linked:
                    store.oh_ghi_thay_doi(row["lan_id"], row["ma"], decrypt(row["du_lieu"], "oh_thay_doi/du_lieu"),
                                        nguon=row.get("nguon") or "sqlite", loai_khach=row.get("loai_khach"))
                    mapped_changes += 1
        for row in raw.get("zalo_tin", []):
            message = decrypt(row["du_lieu"], "zalo_tin")
            person = next((p for p in people if p.get("ma") == message.get("ma")), None)
            if person:
                store.save_message(person, message)
        # Lưu mọi dòng nguồn, kể cả bản ghi RPA rời và thiết lập chưa ánh xạ.
        source_id = con.execute("INSERT INTO nhap_nguon(sha256) VALUES (%s) RETURNING id", (source["sha256"],)).fetchone()["id"]
        archived = 0
        for table, rows in raw.items():
            for index, row in enumerate(rows):
                con.execute("INSERT INTO nhap_cu(nguon_id,bang,dong,du_lieu_ma_hoa,khoa_id) VALUES (%s,%s,%s,%s,%s)",
                            (source_id, table, index, store.enc(row, "pg/import/" + table), store.key_id))
                archived += 1
        for sequence, prefix, counter in (("so_dang_ky_doan", "KS-", "so_tiep_theo"), ("so_dang_ky_le", "KL-", "so_tiep_theo_le")):
            # Tên sequence là hằng số nội bộ, không lấy từ dữ liệu nguồn.
            maximum = con.execute("SELECT max(substring(ma from 4)::bigint) AS n FROM dang_ky WHERE ma LIKE %s", (prefix + "%",)).fetchone()["n"]
            maximum = max(maximum or 0, int(source["settings"].get(counter, 1)) - 1)
            con.execute("SELECT setval(%s::regclass,%s,%s)", ("ksk." + sequence, max(maximum, 1), maximum > 0))
        stored = con.execute("SELECT count(*) AS n FROM ban_khai").fetchone()["n"]
        if stored != len(records):
            raise ValueError("Số bản khai sau chuyển không khớp; hủy toàn bộ lượt nhập.")
        return {"ban_khai": stored, "nguoi_moi": len(people), "dong_nguon_luu_doi_chieu": archived,
                "rpa_dong_anh_xa": mapped_rpa, "rpa_thay_doi_anh_xa": mapped_changes,
                "rpa_dong_chi_doi_chieu": len(raw.get("oh_dong", [])) - mapped_rpa}


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="kiểm tra schema và khóa giải mã")
    sub.add_parser("seed-config", help="nhập công ty, đợt và gói từ cấu hình đang chỉ định")
    source_parser = sub.add_parser("import-sqlite")
    source_parser.add_argument("--source", required=True)
    source_parser.add_argument("--accounts", help="JSON tài khoản nguồn; không in hash ra console")
    source_parser.add_argument("--apply", action="store_true", help="thực hiện nhập; mặc định chỉ đọc/kiểm tra nguồn")
    archive_parser = sub.add_parser("export-archive", help="xuất bản đối chiếu (có dữ liệu cá nhân), cần role owner")
    archive_parser.add_argument("--source-id", type=int, required=True)
    archive_parser.add_argument("--output", required=True)
    args = parser.parse_args()
    server = load_server()
    try:
        if args.command == "import-sqlite":
            source = read_sqlite(server, args.source)
            if not args.apply:
                print(json.dumps({"chi_kiem_tra": True, "so_dong": {t: len(r) for t, r in source["raw"].items()}}, ensure_ascii=False))
                return
        store = server.postgres_store()
        if store is None:
            raise ValueError("Chưa đặt DATABASE_URL.")
        if args.command == "seed-config":
            store.seed(server.doc_cau_hinh())
            print("Đã nhập danh mục từ cấu hình; hãy kiểm tra các gói còn ghi giả lập.")
        elif args.command == "check":
            store.chuan_bi_ma_hoa()
            print("ĐẠT: kết nối PostgreSQL, schema và khóa giải mã.")
        elif args.command == "export-archive":
            output = Path(args.output)
            with store.connection() as con:
                rows = con.execute("SELECT * FROM nhap_cu WHERE nguon_id=%s ORDER BY bang,dong", (args.source_id,)).fetchall()
                if not rows:
                    raise ValueError("Không có nguồn đối chiếu này.")
                data = {}
                for row in rows:
                    data.setdefault(row["bang"], []).append(store.dec(row["du_lieu_ma_hoa"], "pg/import/" + row["bang"], row["khoa_id"]))
            # Không ghi đè một bản xuất đang có.
            with output.open("x", encoding="utf-8") as stream:
                json.dump(data, stream, ensure_ascii=False)
            print("Đã xuất bản đối chiếu; file có dữ liệu cá nhân, chỉ lưu nơi được phân quyền.")
        else:
            accounts = json.loads(Path(args.accounts).read_text(encoding="utf-8"))["tai_khoan"] if args.accounts else None
            print(json.dumps(import_sqlite(store, source, accounts), ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error, server.mo_dun_ma_hoa().LoiKhoa) as error:
        # Không in SQL/DSN hoặc nội dung bản khai khi kiểm tra thất bại.
        parser.exit(1, f"Không hoàn tất ({type(error).__name__}); nguồn SQLite không bị sửa.\n")


if __name__ == "__main__":
    main()

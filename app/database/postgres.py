"""Repository cho schema ksk; giữ hợp đồng dữ liệu của giao diện prototype."""

from contextlib import contextmanager
from functools import wraps
import base64
import copy
import hashlib
import hmac
import json
import os
import re
import sqlite3
import threading


class StorageError(sqlite3.DatabaseError):
    """Giữ tương thích nhánh báo lỗi lưu trữ, không lộ DSN hoặc dữ liệu SQL."""


def iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


class Store:
    def __init__(self, namespace, url):
        import psycopg
        from psycopg.rows import dict_row
        self.driver, self.row_factory = psycopg, dict_row
        self.s, self.url = namespace, url
        self.local = threading.local()
        self.key_id = os.environ.get("KSK_KHOA_ID", "primary-v1")
        self.key()  # PostgreSQL không tự sinh khóa mới trên máy khác.

    def key(self):
        try:
            value = base64.b64decode(os.environ.get("KSK_KHOA_DU_LIEU", ""), validate=True)
        except ValueError:
            value = b""
        if len(value) != 32:
            raise StorageError("PostgreSQL cần KSK_KHOA_DU_LIEU: khóa 32 byte ở dạng base64.")
        return value

    def enc(self, value, context):
        return self.s["mo_dun_ma_hoa"]().ma_hoa(value, context, self.key()).encode("ascii")

    def dec(self, value, context, key_id=None):
        if value is None:
            return None
        if key_id is not None and key_id != self.key_id:
            raise StorageError("Không có khóa giải mã đúng KSK_KHOA_ID; cần khôi phục khóa phù hợp.")
        return self.s["mo_dun_ma_hoa"]().giai_ma(bytes(value).decode("ascii"), context, self.key())

    def digest(self, value):
        key = hmac.new(self.key(), b"ksk/invitation-index/v1", hashlib.sha256).digest()
        return hmac.new(key, value.encode("utf-8"), hashlib.sha256).digest() if value else None

    @contextmanager
    def connection(self):
        current = getattr(self.local, "connection", None)
        if current is not None:
            yield current
            return
        try:
            with self.driver.connect(self.url, row_factory=self.row_factory, connect_timeout=10) as con:
                self.local.connection = con
                try:
                    con.execute("SET LOCAL search_path = ksk, pg_catalog")
                    con.execute("SET LOCAL statement_timeout = '30s'")
                    con.execute("SET LOCAL lock_timeout = '10s'")
                    yield con
                finally:
                    self.local.connection = None
        except self.driver.Error as error:
            raise StorageError(f"PostgreSQL không hoàn tất thao tác ({error.sqlstate or 'ket_noi'}).") from None

    @contextmanager
    def atomic(self):
        # Khóa DB trước các khóa trong bộ nhớ: cùng thứ tự ở mọi luồng/tiến trình.
        with self.connection() as con:
            con.execute("SELECT pg_advisory_xact_lock(752031, 2)")
            yield con

    def setting(self, name, factory=None):
        with self.atomic() as con:
            row = con.execute("SELECT * FROM thiet_lap WHERE khoa=%s", (name,)).fetchone()
            if row:
                return self.dec(row["du_lieu_ma_hoa"], "pg/setting/" + name, row["khoa_id"])
            if factory is None:
                return None
            value = factory()
            con.execute("INSERT INTO thiet_lap VALUES (%s,%s,%s)",
                        (name, self.enc(value, "pg/setting/" + name), self.key_id))
            return value

    def company(self, con, code):
        row = con.execute("SELECT id FROM cong_ty WHERE ma=%s AND hoat_dong", (code,)).fetchone()
        if not row:
            raise ValueError("Công ty chưa có trong PostgreSQL; chạy database/manage.py seed-config.")
        return row["id"]

    def period(self, con, company_id, name):
        row = con.execute("SELECT id FROM dot_kham WHERE cong_ty_id=%s AND ma=%s",
                          (company_id, name)).fetchone()
        if not row:
            raise ValueError("Đợt khám chưa có trong PostgreSQL; chạy seed-config hoặc nhập danh mục.")
        return row["id"]

    def account(self, con, username, required=False):
        row = con.execute("SELECT id FROM tai_khoan WHERE lower(ten_dang_nhap)=lower(%s) AND hoat_dong",
                          (username or "",)).fetchone()
        if required and not row:
            raise ValueError("Tài khoản thao tác chưa có hoặc đã ngừng hoạt động.")
        return row["id"] if row else None

    def package(self, con, code):
        row = con.execute("SELECT id FROM goi_kham WHERE ma=%s AND hoat_dong", (code,)).fetchone()
        if not row:
            raise ValueError("Gói khám chưa có trong PostgreSQL.")
        return row["id"]

    def registration(self, con, code):
        row = con.execute("SELECT * FROM dang_ky WHERE ma=%s", (code,)).fetchone()
        if not row:
            raise ValueError("Không có mã đăng ký trong PostgreSQL.")
        return row

    def seed(self, config):
        """Nhập danh mục đã chỉ định; không dùng như migration hoặc tự chạy lúc khởi động."""
        with self.atomic() as con:
            for company in config.get("cong_ty", []):
                cid = con.execute("""INSERT INTO cong_ty(ma,ten) VALUES (%s,%s)
                    ON CONFLICT(ma) DO UPDATE SET ten=excluded.ten RETURNING id""",
                    (company["ma"], company["ten"])).fetchone()["id"]
                name = config.get("dot_kham")
                if name:
                    con.execute("""INSERT INTO dot_kham(cong_ty_id,ma,ten) VALUES (%s,%s,%s)
                        ON CONFLICT(cong_ty_id,ma) DO UPDATE SET ten=excluded.ten""", (cid, name, name))
            packages = [{"ma": code, "ten": name, "mau_phieu": code}
                        for code, name in self.s["GOI_KHAM"].items()] + config.get("goi_kham_le", [])
            for item in packages:
                con.execute("""INSERT INTO goi_kham(ma,ten,mau_phieu) VALUES (%s,%s,%s)
                    ON CONFLICT(ma) DO UPDATE SET ten=excluded.ten,mau_phieu=excluded.mau_phieu""",
                    (item["ma"], item["ten"], item.get("mau_phieu")))

    def doc_tai_khoan(self):
        with self.connection() as con:
            rows = con.execute("""SELECT t.*, c.ma AS cong_ty_ma FROM tai_khoan t
                LEFT JOIN cong_ty c ON c.id=t.cong_ty_id WHERE t.hoat_dong ORDER BY t.id""").fetchall()
        return [{**json.loads(r["mat_khau_bam"]), "ten_dang_nhap": r["ten_dang_nhap"],
                 "vai_tro": r["vai_tro"], "cong_ty_ma": r["cong_ty_ma"]} for r in rows]

    def ghi_tai_khoan(self, accounts):
        with self.atomic() as con:
            ids = []
            for account in accounts:
                role = account.get("vai_tro", "cong_ty")
                cid = self.company(con, account["cong_ty_ma"]) if role == "cong_ty" else None
                encoded = json.dumps({key: account[key] for key in ("muoi", "lan", "bam")})
                row = con.execute("""INSERT INTO tai_khoan(ten_dang_nhap,vai_tro,cong_ty_id,mat_khau_bam)
                    VALUES (%s,%s,%s,%s) ON CONFLICT(lower(ten_dang_nhap)) DO UPDATE SET
                    vai_tro=excluded.vai_tro,cong_ty_id=excluded.cong_ty_id,mat_khau_bam=excluded.mat_khau_bam,
                    hoat_dong=true,cap_nhat_luc=now() RETURNING id""",
                    (account["ten_dang_nhap"], role, cid, encoded)).fetchone()
                ids.append(row["id"])
            con.execute("UPDATE tai_khoan SET hoat_dong=false WHERE NOT(id=ANY(%s::bigint[]))", (ids,))

    def doc_ds(self):
        import secrets
        key = self.setting("khoa_ma_kham", lambda: secrets.token_hex(32))
        with self.connection() as con:
            rows = con.execute("""SELECT d.*, EXISTS(SELECT 1 FROM ban_khai b WHERE b.dang_ky_id=d.id) AS da_khai
                FROM dang_ky d WHERE nguoi_id IS NOT NULL AND moi_hoat_dong ORDER BY id""").fetchall()
        people = []
        for row in rows:
            person = self.dec(row["thong_tin_moi_ma_hoa"], "pg/invite/" + row["nguoi_id"], row["khoa_moi_id"])
            person["ma_dk"] = row["ma"] if row["da_khai"] else None
            people.append(person)
        return {"nguoi": people, "khoa": key}

    def ghi_ds(self, data):
        with self.atomic() as con:
            old_key = self.setting("khoa_ma_kham", lambda: data["khoa"])
            if not hmac.compare_digest(old_key, data["khoa"]):
                raise ValueError("Không thay khóa mã khám của danh sách đã tồn tại.")
            ids = []
            for person in data["nguoi"]:
                cid = self.company(con, person["cong_ty"])
                did = self.period(con, cid, person["dot"])
                user = self.account(con, person.get("them_boi"))
                values = (cid, did, person["id"], self.digest(person.get("ma")), self.digest(person.get("chuoi")),
                          self.enc(person, "pg/invite/" + person["id"]), self.key_id, user, person.get("them_luc"))
                row = con.execute("SELECT id FROM dang_ky WHERE nguoi_id=%s", (person["id"],)).fetchone()
                if row:
                    con.execute("""UPDATE dang_ky SET cong_ty_id=%s,dot_kham_id=%s,nguoi_id=%s,
                        ma_kham_hash=%s,chuoi_hash=%s,thong_tin_moi_ma_hoa=%s,khoa_moi_id=%s,
                        tao_boi=%s,tao_luc=COALESCE(%s,tao_luc),moi_hoat_dong=true WHERE id=%s""",
                        (*values, row["id"]))
                else:
                    con.execute("""INSERT INTO dang_ky(loai_khach,cong_ty_id,dot_kham_id,nguoi_id,
                        ma_kham_hash,chuoi_hash,thong_tin_moi_ma_hoa,khoa_moi_id,tao_boi,tao_luc,ma)
                        VALUES ('doan',%s,%s,%s,%s,%s,%s,%s,%s,COALESCE(%s,now()),%s)""",
                        (*values, person.get("ma_dk")))
                ids.append(person["id"])
            con.execute("UPDATE dang_ky SET moi_hoat_dong=false WHERE nguoi_id IS NOT NULL AND NOT(nguoi_id=ANY(%s::text[]))", (ids,))

    def _read(self, con, code=None):
        rows = con.execute("""SELECT b.*,d.ma,d.trang_thai,d.xu_ly_ma_hoa,d.khoa_xu_ly_id
            FROM ban_khai_moi_nhat b JOIN dang_ky d ON d.id=b.dang_ky_id
            WHERE (%s::text IS NULL OR d.ma=%s) ORDER BY d.id""", (code, code)).fetchall()
        result = []
        for row in rows:
            rec = self.dec(row["du_lieu_ma_hoa"], "pg/record/" + row["ma"], row["khoa_id"])
            state = self.dec(row["xu_ly_ma_hoa"], "pg/state/" + row["ma"], row["khoa_xu_ly_id"]) or {}
            if row["trang_thai"] is not None:
                rec["trang_thai"] = row["trang_thai"]
            rec.update(state)
            result.append(rec)
        return result

    def doc_ban_ghi(self, code):
        with self.connection() as con:
            rows = self._read(con, code)
        return rows[0] if rows else None

    def doc_db(self):
        with self.connection() as con:
            return {"phien_ban": 1, "so_tiep_theo": 1, "khai_bao": self._read(con)}

    def ghi_db(self, data):
        with self.atomic() as con:
            current = {r["ma"] for r in self._read(con)}
            incoming = {r["ma"] for r in data.get("khai_bao", [])}
            if current - incoming:
                raise ValueError("PostgreSQL không xóa bản khai/lịch sử bằng cách ghi lại danh sách.")
            for rec in data["khai_bao"]:
                self.ghi_ban_ghi(rec)

    @staticmethod
    def clinical(rec):
        return {k: v for k, v in rec.items() if k not in ("xu_ly", "trang_thai", "goi_kham")}

    def ghi_ban_ghi(self, rec, so_tiep_theo=None, khoa_dem="so_tiep_theo"):
        with self.atomic() as con:
            dk = self.registration(con, rec["ma"])
            if dk["loai_khach"] == "doan":
                cid = self.company(con, rec["cong_ty"]["ma"])
                did = self.period(con, cid, rec["dot_kham"])
                if (cid, did) != (dk["cong_ty_id"], dk["dot_kham_id"]):
                    # Gỡ mã mời cũ để công ty cũ không mở lại hồ sơ đã chuyển.
                    con.execute("""UPDATE dang_ky SET cong_ty_id=%s,dot_kham_id=%s,
                        nguoi_id=NULL,ma_kham_hash=NULL,chuoi_hash=NULL,thong_tin_moi_ma_hoa=NULL,khoa_moi_id=NULL
                        WHERE id=%s""", (cid, did, dk["id"]))
            con.execute("SELECT id FROM dang_ky WHERE id=%s FOR UPDATE", (dk["id"],))
            old = con.execute("SELECT * FROM ban_khai_moi_nhat WHERE dang_ky_id=%s", (dk["id"],)).fetchone()
            old_data = self.dec(old["du_lieu_ma_hoa"], "pg/record/" + rec["ma"], old["khoa_id"]) if old else None
            is_new = old_data is None or self.clinical(old_data) != self.clinical(rec)
            if is_new:
                if rec.get("dong_y_su_dung_thong_tin") is not True:
                    raise ValueError("Bản khai thiếu căn cứ đồng ý sử dụng thông tin; cần xác minh trước khi nhập.")
                editor = (rec.get("sua_lan_cuoi") or {}).get("tai_khoan")
                row = con.execute("""INSERT INTO ban_khai(dang_ky_id,phien_ban,du_lieu_ma_hoa,khoa_id,
                    dong_y,dong_y_luc,noi_dung_dong_y_phien_ban,nguon,sua_boi,gui_luc)
                    VALUES (%s,%s,%s,%s,true,%s,%s,%s,%s,%s) RETURNING id""",
                    (dk["id"], old["phien_ban"] + 1 if old else 1, self.enc(rec, "pg/record/" + rec["ma"]),
                     self.key_id, rec["thoi_gian_gui"], os.environ.get("KSK_DONG_Y_PHIEN_BAN", "prototype-v1"),
                     "benh_vien" if editor and not editor.startswith("(") else "khach",
                     self.account(con, editor), (rec.get("sua_lan_cuoi") or {}).get("thoi_gian") or rec["thoi_gian_gui"]))
                bid = row.fetchone()["id"]
            else:
                bid = old["id"]
            state = {k: rec[k] for k in ("xu_ly", "goi_kham") if k in rec}
            con.execute("UPDATE dang_ky SET trang_thai=%s,xu_ly_ma_hoa=%s,khoa_xu_ly_id=%s WHERE id=%s",
                        (rec.get("trang_thai"), self.enc(state, "pg/state/" + rec["ma"]), self.key_id, dk["id"]))
            if dk["loai_khach"] == "le":
                action = (rec.get("xu_ly") or {}).get("duyet") if rec.get("trang_thai") == "da_duyet" else (rec.get("xu_ly") or {}).get("tu_choi") if rec.get("trang_thai") == "tu_choi" else None
                if action:
                    status = rec["trang_thai"]
                    previous = con.execute("SELECT trang_thai FROM duyet_khach_le WHERE ban_khai_id=%s ORDER BY id DESC LIMIT 1", (bid,)).fetchone()
                    if not previous or previous["trang_thai"] != status:
                        con.execute("""INSERT INTO duyet_khach_le(dang_ky_id,ban_khai_id,trang_thai,goi_kham_id,
                            da_thu_tien,tai_khoan_id,thoi_gian) VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                            (dk["id"], bid, status, self.package(con, rec["goi_kham"]) if status == "da_duyet" else None,
                             bool(action.get("da_thu_tien")), self.account(con, action.get("tai_khoan"), True), action["luc"]))

    def submit(self, payload, *, walkin=False):
        cfg = self.s["doc_cau_hinh"]()
        with self.atomic() as con:
            person = None
            if not walkin and (payload.get("ma_kham") or self.s["BAT_BUOC_MA"]):
                person, error = self.s["tim_nguoi"](payload.get("ma_kham"))
                if not person:
                    return None, {"ma_kham": error}
                payload = {**payload, "cong_ty_ma": person["cong_ty"]}
            rec, errors = self.s["kiem_tra"](payload, cfg, "le" if walkin else "doan")
            if errors:
                return None, errors
            if person:
                dk = con.execute("SELECT * FROM dang_ky WHERE nguoi_id=%s FOR UPDATE", (person["id"],)).fetchone()
            else:
                cid = self.company(con, rec["cong_ty"]["ma"]) if not walkin else None
                did = self.period(con, cid, rec["dot_kham"]) if cid else None
                dk = con.execute("INSERT INTO dang_ky(loai_khach,cong_ty_id,dot_kham_id) VALUES (%s,%s,%s) RETURNING *",
                                 ("le" if walkin else "doan", cid, did)).fetchone()
            rec["ma"] = dk["ma"]
            if person:
                rec["ma_kham"] = person["ma"]
                old = self.doc_ban_ghi(dk["ma"])
                if old:
                    rec["so_lan_gui"] = int(old.get("so_lan_gui", 1)) + 1
                    rec["sua_lan_cuoi"] = {"thoi_gian": self.s["_gio"](), "tai_khoan": "(nhân viên khai lại)", "truong": []}
            if walkin:
                rec.update(trang_thai="cho_duyet", xu_ly={})
            self.ghi_ban_ghi(rec)
            if walkin:
                self.ghi_nhat_ky("le", {"thoi_gian": rec["thoi_gian_gui"], "ma": rec["ma"], "viec": "khai_bao"})
            return rec["ma"], {}

    def luu_khai_bao(self, payload):
        return self.submit(payload if isinstance(payload, dict) else {})

    def luu_khai_bao_le(self, payload):
        return self.submit(payload if isinstance(payload, dict) else {}, walkin=True)

    def doc_xac_nhan(self):
        with self.connection() as con:
            rows = con.execute("""SELECT DISTINCT ON(x.dang_ky_id) d.ma,x.trang_thai,g.ma AS goi,c.ma AS cong_ty,
                t.ten_dang_nhap AS tai_khoan,x.thoi_gian FROM xac_nhan x
                JOIN ban_khai_moi_nhat b ON b.id=x.ban_khai_id JOIN dang_ky d ON d.id=x.dang_ky_id
                JOIN cong_ty c ON c.id=d.cong_ty_id JOIN tai_khoan t ON t.id=x.tai_khoan_id
                LEFT JOIN goi_kham g ON g.id=x.goi_kham_id ORDER BY x.dang_ky_id,x.id DESC""").fetchall()
        return {r["ma"]: {**r, "thoi_gian": iso(r["thoi_gian"])} for r in rows}

    def save_confirmation(self, code, status, package, company, user, at):
        with self.atomic() as con:
            dk = self.registration(con, code)
            if dk["cong_ty_id"] != self.company(con, company):
                raise ValueError("Mã đăng ký không thuộc công ty này.")
            bid = con.execute("SELECT id FROM ban_khai_moi_nhat WHERE dang_ky_id=%s", (dk["id"],)).fetchone()["id"]
            con.execute("""INSERT INTO xac_nhan(dang_ky_id,ban_khai_id,trang_thai,goi_kham_id,tai_khoan_id,thoi_gian)
                VALUES (%s,%s,%s,%s,%s,%s)""", (dk["id"], bid, status, self.package(con, package) if status == "xac_nhan" else None,
                self.account(con, user, True), at))

    def ghi_nhat_ky(self, kind, data, con=None):
        from psycopg.types.json import Jsonb
        with self.connection() as connection:
            row = connection.execute("SELECT id FROM dang_ky WHERE ma=%s", (data.get("ma"),)).fetchone()
            connection.execute("""INSERT INTO nhat_ky(dang_ky_id,tai_khoan_id,hanh_dong,thoi_gian,metadata,loai,du_lieu_ma_hoa,khoa_id)
                VALUES (%s,%s,%s,COALESCE(%s,now()),%s,%s,%s,%s)""",
                (row["id"] if row else None, self.account(connection, data.get("tai_khoan") or data.get("ten")),
                 data.get("viec") or kind, data.get("thoi_gian") or data.get("luc"), Jsonb({}), kind,
                 self.enc(data, "pg/audit"), self.key_id))
            if kind == "kiosk" and row and data.get("viec") in ("in", "bao_sai") and data.get("may"):
                connection.execute("""INSERT INTO kiosk_su_kien(dang_ky_id,loai,ma_thiet_bi,thoi_gian)
                    VALUES (%s,%s,%s,COALESCE(%s,now()))""",
                    (row["id"], data["viec"], data["may"], data.get("thoi_gian")))

    def doc_nhat_ky(self, kind, ma=None):
        with self.connection() as con:
            return [self.dec(r["du_lieu_ma_hoa"], "pg/audit", r["khoa_id"]) if r["du_lieu_ma_hoa"] else r["metadata"] for r in con.execute("""SELECT n.* FROM nhat_ky n
                LEFT JOIN dang_ky d ON d.id=n.dang_ky_id WHERE n.loai=%s
                AND (%s::text IS NULL OR d.ma=%s) ORDER BY n.id""", (kind, ma, ma))]

    def bao_sai(self):
        with self.connection() as con:
            return {r["ma"]: iso(r["bao_sai_luc"]) for r in con.execute("SELECT ma,bao_sai_luc FROM dang_ky WHERE bao_sai_luc IS NOT NULL")}

    def dat_bao_sai(self, code, enabled):
        with self.atomic() as con:
            con.execute("UPDATE dang_ky SET bao_sai_luc=CASE WHEN %s THEN now() ELSE NULL END WHERE ma=%s", (enabled, code))

    def doc_hop_thu(self):
        with self.connection() as con:
            return [self.dec(r["du_lieu_ma_hoa"], "pg/message", r["khoa_id"]) for r in con.execute("SELECT * FROM thong_bao WHERE mo_phong ORDER BY id")]

    def save_message(self, person, message):
        with self.atomic() as con:
            dk = con.execute("SELECT id FROM dang_ky WHERE nguoi_id=%s", (person["id"],)).fetchone()
            con.execute("""INSERT INTO thong_bao(dang_ky_id,kenh,mo_phong,trang_thai,du_lieu_ma_hoa,khoa_id,gui_luc)
                VALUES (%s,'zalo',true,'da_gui',%s,%s,%s)""", (dk["id"], self.enc(message, "pg/message"), self.key_id, message["luc"]))

    def ma_ghep_quay(self):
        import secrets
        return self.setting("ma_ghep_quay", lambda: secrets.token_urlsafe(12))

    def chuan_bi_ma_hoa(self):
        with self.connection() as con:
            if con.execute("SELECT has_table_privilege(current_user,'ksk.schema_migrations','INSERT') AS co").fetchone()["co"]:
                raise StorageError("Không dùng role owner/quản trị để chạy app; đặt DATABASE_URL của role app ít quyền.")
            # Kiểm tra khóa ngay khi khởi động, kể cả DB mới chưa có bản khai.
            if self.setting("kiem_tra_khoa", lambda: "ksk-key-check-v1") != "ksk-key-check-v1":
                raise StorageError("Khóa kiểm tra không khớp.")
            con.execute("SELECT 1 FROM oh_dong LIMIT 1")
        self.doc_db()
        self.doc_ds()

    def nhap_file_rpa_cu(self):
        # PostgreSQL chỉ nhận dữ liệu cũ qua công cụ chuyển có kiểm tra, không tự di chuyển file.
        return None

    def oh_ghi_lan_moi(self, run, name, sent):
        sent = {r["ma"]: r for r in sent}
        with self.atomic() as con:
            rid = con.execute("""INSERT INTO oh_lan(ma_lan,tai_khoan_id,trang_thai,bat_dau,ten_lan,
                ngay_dang_ky,loai_khach,so_nguoi,thong_bao_ma_hoa,khoa_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (run["id"], self.account(con, run["tai_khoan"], True), run["trang_thai"], run["bat_dau"], name,
                 run["ngay"], run.get("loai_khach"), len(run["dong"]), self.enc("", "pg/run"), self.key_id)).fetchone()["id"]
            for index, row in enumerate(run["dong"], 1):
                dk = self.registration(con, row["ma"])
                bid = con.execute("SELECT id FROM ban_khai_moi_nhat WHERE dang_ky_id=%s", (dk["id"],)).fetchone()["id"]
                data = {"nguon": "web", "ho_ten": row.get("ho_ten"), "cong_ty": row.get("cong_ty"),
                        "du_lieu_gui": (sent.get(row["ma"]) or {}).get("values"), "ly_do": row.get("chi_tiet") or ""}
                code, group = self.s["ma_loi"](data["ly_do"]) if row["loai"] == "loi" else (None, None)
                line = (sent.get(row["ma"]) or {}).get("line")
                if not line:
                    line = max((g.get("line") or 1 for g in sent.values()), default=1) + index
                con.execute("""INSERT INTO oh_dong(lan_id,dang_ky_id,ban_khai_id,dong,ket_qua,
                    ma_loi,nhom_loi,du_lieu_ma_hoa,khoa_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (rid, dk["id"], bid, line, row["loai"], code, group, self.enc(data, "pg/oh-row"), self.key_id))

    def oh_cap_nhat_dong(self, run, code, status, message):
        with self.atomic() as con:
            row = con.execute("""SELECT o.* FROM oh_dong o JOIN oh_lan l ON l.id=o.lan_id
                JOIN dang_ky d ON d.id=o.dang_ky_id WHERE l.ma_lan=%s AND d.ma=%s FOR UPDATE OF o""", (run, code)).fetchone()
            if not row:
                raise ValueError("Không có dòng RPA trong lượt này.")
            data = self.dec(row["du_lieu_ma_hoa"], "pg/oh-row", row["khoa_id"])
            data["ly_do"] = message
            pid_match = re.search(r"PID (\w+)", message or "")
            pid = pid_match.group(1) if pid_match else row["pid"]
            error, group = self.s["ma_loi"](message) if status in ("loi", "can_dien") else (None, None)
            con.execute("""UPDATE oh_dong SET ket_qua=%s,pid=%s,ma_loi=%s,nhom_loi=%s,
                du_lieu_ma_hoa=%s,cap_nhat_luc=now() WHERE id=%s""",
                (status, pid, error, group, self.enc(data, "pg/oh-row"), row["id"]))

    def oh_error_code(self, run, code, error, group):
        with self.atomic() as con:
            con.execute("""UPDATE oh_dong o SET ma_loi=%s,nhom_loi=%s FROM oh_lan l,dang_ky d
                WHERE l.id=o.lan_id AND d.id=o.dang_ky_id AND l.ma_lan=%s AND d.ma=%s""", (error, group, run, code))

    def oh_ghi_thay_doi(self, run, code, entry, nguon="web", con=None, loai_khach=None):
        with self.atomic() as connection:
            row = connection.execute("""SELECT o.id FROM oh_dong o JOIN oh_lan l ON l.id=o.lan_id
                JOIN dang_ky d ON d.id=o.dang_ky_id WHERE l.ma_lan=%s AND d.ma=%s""", (run, code)).fetchone()
            if not row:
                raise ValueError("Nhật ký RPA không gắn được với dòng/lượt; cần kiểm tra nguồn.")
            connection.execute("""INSERT INTO oh_thay_doi(oh_dong_id,hanh_dong,du_lieu_ma_hoa,khoa_id,thoi_gian)
                VALUES (%s,%s,%s,%s,COALESCE(%s,now()))""", (row["id"], entry.get("action") or "khac",
                self.enc({"entry": entry, "nguon": nguon, "loai_khach": loai_khach}, "pg/oh-change"), self.key_id, entry.get("at")))

    def oh_ket_thuc_lan(self, run, status, thong_bao="", dung_cac_dong=False):
        with self.atomic() as con:
            con.execute("""UPDATE oh_lan SET trang_thai=%s,thong_bao_ma_hoa=%s,
                ket_thuc=CASE WHEN %s='dang_chay' THEN NULL ELSE now() END WHERE ma_lan=%s""",
                (status, self.enc(thong_bao, "pg/run"), status, run))
            if dung_cac_dong:
                con.execute("""UPDATE oh_dong SET ket_qua='dung',cap_nhat_luc=now() WHERE lan_id=
                    (SELECT id FROM oh_lan WHERE ma_lan=%s) AND ket_qua IN ('cho','dang')""", (run,))

    def doc_oh_lan(self, lan_id=None):
        with self.connection() as con:
            rows = con.execute("""SELECT l.*,t.ten_dang_nhap AS tai_khoan FROM oh_lan l
                JOIN tai_khoan t ON t.id=l.tai_khoan_id WHERE (%s::text IS NULL OR l.ma_lan=%s) ORDER BY l.id""", (lan_id, lan_id)).fetchall()
        return [{"lan_id": r["ma_lan"], "ten_lan": r["ten_lan"], "tai_khoan": r["tai_khoan"],
                 "bat_dau": iso(r["bat_dau"]), "ket_thuc": iso(r["ket_thuc"]), "ngay_dang_ky": iso(r["ngay_dang_ky"]),
                 "trang_thai": r["trang_thai"], "so_nguoi": r["so_nguoi"], "loai_khach": r["loai_khach"],
                 "thong_bao": self.dec(r["thong_bao_ma_hoa"], "pg/run", r["khoa_id"])} for r in rows]

    def doc_oh_dong(self, lan_id=None, ma=None):
        with self.connection() as con:
            rows = con.execute("""SELECT o.*,l.ma_lan,d.ma FROM oh_dong o JOIN oh_lan l ON l.id=o.lan_id
                JOIN dang_ky d ON d.id=o.dang_ky_id WHERE (%s::text IS NULL OR l.ma_lan=%s)
                AND (%s::text IS NULL OR d.ma=%s) ORDER BY o.id""", (lan_id, lan_id, ma, ma)).fetchall()
        result = []
        for row in rows:
            data = self.dec(row["du_lieu_ma_hoa"], "pg/oh-row", row["khoa_id"])
            result.append({**data, "stt": row["id"], "lan_id": row["ma_lan"], "ma": row["ma"], "dong": row["dong"],
                           "ket_qua": row["ket_qua"], "pid": row["pid"], "ma_loi": row["ma_loi"],
                           "nhom_loi": row["nhom_loi"], "cap_nhat_luc": iso(row["cap_nhat_luc"])})
        return result

    def doc_oh_thay_doi(self, lan_id=None, ma=None, ngay=None):
        with self.connection() as con:
            rows = con.execute("""SELECT c.*,l.ma_lan,d.ma,o.dong,o.pid FROM oh_thay_doi c
                JOIN oh_dong o ON o.id=c.oh_dong_id JOIN oh_lan l ON l.id=o.lan_id JOIN dang_ky d ON d.id=o.dang_ky_id
                WHERE (%s::text IS NULL OR l.ma_lan=%s) AND (%s::text IS NULL OR d.ma=%s)
                AND (%s::date IS NULL OR (c.thoi_gian AT TIME ZONE 'Asia/Ho_Chi_Minh')::date=%s::date) ORDER BY c.id""",
                (lan_id, lan_id, ma, ma, ngay, ngay)).fetchall()
        result = []
        for row in rows:
            data = self.dec(row["du_lieu_ma_hoa"], "pg/oh-change", row["khoa_id"])
            result.append({"stt": row["id"], "lan_id": row["ma_lan"], "ma": row["ma"], "dong": row["dong"],
                           "pid": row["pid"], "hanh_dong": row["hanh_dong"], "thoi_gian": iso(row["thoi_gian"]),
                           "du_lieu": data["entry"], "nguon": data["nguon"], "loai_khach": data["loai_khach"]})
        return result


def install(namespace):
    """Định tuyến ở ranh giới lưu trữ; chế độ SQLite cũ được giữ để chuyển dữ liệu/kiểm thử."""
    cache = {}

    def get_store():
        url = os.environ.get("DATABASE_URL")
        if not url:
            return None
        if cache.get("url") != url:
            cache["store"] = Store(namespace, url)
            cache["url"] = url
        return cache["store"]

    namespace["postgres_store"] = get_store
    methods = ("doc_tai_khoan", "ghi_tai_khoan", "doc_ds", "ghi_ds", "doc_ban_ghi", "doc_db", "ghi_db",
               "ghi_ban_ghi", "luu_khai_bao", "luu_khai_bao_le", "doc_xac_nhan", "ghi_nhat_ky", "doc_nhat_ky",
               "bao_sai", "dat_bao_sai", "doc_hop_thu", "ma_ghep_quay", "chuan_bi_ma_hoa", "nhap_file_rpa_cu",
               "oh_ghi_lan_moi", "oh_cap_nhat_dong", "oh_ghi_thay_doi", "oh_ket_thuc_lan", "doc_oh_lan", "doc_oh_dong", "doc_oh_thay_doi")
    for name in methods:
        original = namespace[name]

        @wraps(original)
        def dispatch(*args, _name=name, _original=original, **kwargs):
            store = get_store()
            return getattr(store, _name)(*args, **kwargs) if store else _original(*args, **kwargs)
        namespace[name] = dispatch

    # Bao trọn read-modify-write; không giữ transaction khi chờ desktop RPA.
    for name in ("them_danh_sach", "gui_zalo_cong_ty", "luu_xac_nhan", "sua_ho_so", "dat_tai_khoan", "_le_ghi"):
        original = namespace[name]

        @wraps(original)
        def atomic_call(*args, _original=original, **kwargs):
            store = get_store()
            if store:
                with store.atomic():
                    return _original(*args, **kwargs)
            return _original(*args, **kwargs)
        namespace[name] = atomic_call

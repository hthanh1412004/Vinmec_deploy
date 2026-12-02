"""Tích hợp thật: TEST_DATABASE_URL phải trỏ DB quản trị thử nghiệm có quyền tạo DB/role.

Tự tạo DB và role có tên ngẫu nhiên, chỉ dùng fixture giả, dọn đúng DB/role đã tạo.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import importlib.util
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import shutil
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
import unittest
from uuid import uuid4

APP = Path(__file__).resolve().parents[2]


@unittest.skipUnless(os.environ.get("TEST_DATABASE_URL"), "Cần TEST_DATABASE_URL của PostgreSQL thử nghiệm")
class PostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        cls.driver, cls.sql = psycopg, sql
        cls.admin_url = os.environ["TEST_DATABASE_URL"]
        cls.name = "ksk_test_" + uuid4().hex
        cls.role = cls.name + "_app"
        cls.owner_url = make_conninfo(cls.admin_url, dbname=cls.name)
        cls.app_url = make_conninfo(cls.owner_url, user=cls.role)
        cls.saved = {k: os.environ.get(k) for k in ("DATABASE_URL", "KSK_KHOA_DU_LIEU", "KSK_KHOA_ID")}
        (APP / "database/runtime").mkdir(parents=True, exist_ok=True)
        cls.addClassCleanup(cls.cleanup)
        with psycopg.connect(cls.admin_url, autocommit=True) as con:
            con.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(cls.name)))
            con.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(cls.role)))
        os.environ.update(DATABASE_URL=cls.app_url, KSK_KHOA_DU_LIEU="YWJjZGVmZ2hpamtsbW5vcHFyc3R1dnd4eXowMTIzNDU=", KSK_KHOA_ID="test-v1")
        spec = importlib.util.spec_from_file_location("ksk_pg_test_server", APP / "server.py")
        cls.sv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.sv)
        from database.migrate import migrate
        with psycopg.connect(cls.owner_url, autocommit=True) as con:
            cls.first_migration = migrate(con)
            cls.second_migration = migrate(con)
            grant = (APP / "database/grant_app.sql").read_text(encoding="utf-8").replace(':"app_role"', sql.Identifier(cls.role).as_string(con))
            con.execute(grant)
        cls.store = cls.sv.postgres_store()

    @classmethod
    def cleanup(cls):
        for name, value in cls.saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        with cls.driver.connect(cls.admin_url, autocommit=True) as con:
            con.execute(cls.sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(cls.sql.Identifier(cls.name)))
            con.execute(cls.sql.SQL("DROP ROLE IF EXISTS {}").format(cls.sql.Identifier(cls.role)))

    def setUp(self):
        with self.driver.connect(self.owner_url, autocommit=True) as con:
            tables = [r[0] for r in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='ksk' AND tablename<>'schema_migrations'")]
            con.execute(self.sql.SQL("TRUNCATE {} RESTART IDENTITY CASCADE").format(
                self.sql.SQL(",").join(self.sql.Identifier("ksk", name) for name in tables)))
        self.store.seed(self.sv.doc_cau_hinh())
        self.company = self.sv.doc_cau_hinh()["cong_ty"][0]["ma"]
        self.sv.dat_tai_khoan("test.company", self.company, "Example-Password-2026!")
        self.sv.dat_tai_khoan("test.hospital", None, "Example-Password-2026!", vai_tro="benh_vien")

    def payload(self, walkin=False):
        cfg = self.sv.doc_cau_hinh()
        addresses = self.sv.doc_dia_chi()
        province = next(iter(addresses))
        address = {"tinh": province, "phuong_xa": addresses[province][0], "so_nha": ""}
        return {"dong_y": True, "cong_ty_ma": self.company, "doi_tuong": "lao_dong",
                "goi_kham": cfg["goi_kham_le"][0]["ma"], "da_kiem_tra_cccd": True,
                "ca_nhan": {"ho_ten": "TRẦN THỊ KIỂM THỬ", "gioi_tinh": "Nữ", "ngay_sinh": "1990-05-12", "so_dien_thoai": "0912345678"},
                "giay_to": {"cccd": "001190000001", "ngay_cap": "2021-01-01", "noi_cap": cfg["noi_cap_cccd"][0], "thuong_tru": address},
                "bo_sung": {"dan_toc": cfg["dan_toc"][0], "nghe_nghiep": "Kế toán", "noi_o_giong_thuong_tru": True},
                "gia_dinh": {"khong": True, "benh": []},
                "ban_than": {"tra_loi": {str(i+1): "khong" for i in range(len(cfg["tien_su_ban_than"]["cau_hoi"]))}}}

    def invite(self):
        added, duplicates, errors = self.sv.them_danh_sach(self.company, "test.company", [
            {"ho_ten": "TRẦN THỊ KIỂM THỬ", "gioi_tinh": "Nữ", "ngay_sinh": "1990-05-12", "sdt": "0912345678"}])
        self.assertFalse(errors)
        return self.sv.doc_ds()["nguoi"][0]

    def submit(self):
        person = self.invite()
        payload = {**self.payload(), "ma_kham": person["ma"]}
        code, errors = self.sv.luu_khai_bao(payload)
        self.assertEqual(errors, {})
        return code, payload

    def test_migrations_and_permissions(self):
        self.assertTrue(all(state == "vua_ap_dung" for _, state in self.first_migration))
        self.assertTrue(all(state == "da_ap_dung" for _, state in self.second_migration))
        with self.driver.connect(self.app_url) as con:
            self.assertEqual(con.execute("SELECT has_table_privilege(current_user,'ksk.ban_khai','UPDATE'),has_table_privilege(current_user,'ksk.nhat_ky','DELETE')").fetchone(), (False, False))
        with self.driver.connect(self.owner_url) as con:
            con.execute((APP / "database/tests/constraints.sql").read_text(encoding="utf-8"))

    def test_accounts_authenticate_and_disable(self):
        self.assertIsNotNone(self.sv.xac_thuc("TEST.COMPANY", "Example-Password-2026!"))
        self.assertIsNone(self.sv.xac_thuc("test.company", "sai"))
        self.sv.ghi_tai_khoan([t for t in self.sv.doc_tai_khoan() if t["vai_tro"] == "benh_vien"])
        self.assertIsNone(self.sv.xac_thuc("test.company", "Example-Password-2026!"))

    def test_company_submit_revision_confirmation(self):
        code, payload = self.submit()
        self.assertTrue(code.startswith("KS-"))
        self.assertEqual(self.sv.doc_ds()["nguoi"][0]["ma_dk"], code)
        self.assertEqual(self.sv.luu_xac_nhan(self.company, "test.company", [{"ma": code, "trang_thai": "xac_nhan", "goi": "coban"}]), (1, None))
        self.assertEqual(self.sv.doc_xac_nhan()[code]["goi"], "coban")
        again, errors = self.sv.luu_khai_bao(payload)
        self.assertEqual((again, errors), (code, {}))
        self.assertNotIn(code, self.sv.doc_xac_nhan())
        with self.driver.connect(self.owner_url) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM ksk.ban_khai").fetchone()[0], 2)
            raw = con.execute("SELECT du_lieu_ma_hoa FROM ksk.ban_khai LIMIT 1").fetchone()[0]
            self.assertNotIn(b"001190000001", bytes(raw))

    def test_walkin_status_does_not_create_clinical_revision(self):
        code, errors = self.sv.luu_khai_bao_le(self.payload(True))
        self.assertEqual(errors, {})
        self.assertTrue(code.startswith("KL-"))
        rec = self.sv.doc_ban_ghi(code)
        rec["trang_thai"] = "da_duyet"
        rec["xu_ly"] = {"duyet": {"tai_khoan": "test.hospital", "luc": self.sv._gio(), "da_thu_tien": True}}
        self.sv.ghi_ban_ghi(rec)
        self.assertEqual(self.sv.doc_ban_ghi(code)["trang_thai"], "da_duyet")
        self.assertEqual(len(self.sv.ds_khach_le()["khach"]), 1)
        with self.driver.connect(self.owner_url) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM ksk.ban_khai").fetchone()[0], 1)
            self.assertEqual(con.execute("SELECT count(*) FROM ksk.duyet_khach_le").fetchone()[0], 1)

    def test_rpa_roundtrip_and_audit(self):
        code, payload = self.submit()
        run = {"id": "run-test", "ngay": "2026-12-03", "tai_khoan": "test.hospital", "bat_dau": self.sv._gio(),
               "trang_thai": "dang_noi", "dong": [{"ma": code, "loai": "cho", "ho_ten": "KIỂM THỬ", "cong_ty": self.company}]}
        self.sv.oh_ghi_lan_moi(run, "test.xlsx", [{"ma": code, "line": 2, "values": {"Phone": "0912345678"}}])
        self.sv.oh_cap_nhat_dong(run["id"], code, "tao", "Đã tạo · PID TEST001")
        self.sv.oh_ghi_thay_doi(run["id"], code, {"action": "create", "pid": "TEST001", "before": {}, "after": {"Phone": "0912345678"}})
        self.sv.oh_ket_thuc_lan(run["id"], "xong")
        self.assertEqual(self.sv.doc_oh_dong(run["id"])[0]["pid"], "TEST001")
        self.assertEqual(self.sv.doc_oh_dong(run["id"])[0]["dong"], 2)
        self.assertEqual(self.sv.doc_oh_thay_doi(run["id"])[0]["du_lieu"]["pid"], "TEST001")
        self.assertEqual(self.sv.doc_oh_lan(run["id"])[0]["trang_thai"], "xong")
        self.sv.dat_bao_sai(code, True)
        self.assertIn(code, self.sv.bao_sai())
        self.sv.dat_bao_sai(code, False)
        self.assertNotIn(code, self.sv.bao_sai())

    def test_parallel_submissions_have_distinct_codes(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.sv.luu_khai_bao_le(self.payload(True)), range(8)))
        self.assertTrue(all(not errors for _, errors in results))
        self.assertEqual(len({code for code, _ in results}), 8)

    def test_wrong_key_fails_and_rollback_is_atomic(self):
        code, _ = self.submit()
        with self.assertRaises(ValueError):
            with self.store.atomic():
                self.sv.dat_bao_sai(code, True)
                raise ValueError("kiem thu rollback")
        self.assertNotIn(code, self.sv.bao_sai())
        original = os.environ["KSK_KHOA_DU_LIEU"]
        try:
            os.environ["KSK_KHOA_DU_LIEU"] = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
            with self.assertRaises(self.sv.mo_dun_ma_hoa().LoiKhoa):
                self.sv.doc_ban_ghi(code)
        finally:
            os.environ["KSK_KHOA_DU_LIEU"] = original

    def test_sqlite_import_is_readonly_and_preserves_codes(self):
        from database.manage import read_sqlite, import_sqlite
        from database.postgres import Store
        runtime = APP / "database/runtime"
        path = runtime / ("source-test-" + uuid4().hex + ".db")
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        rec, errors = self.sv.kiem_tra(self.payload(), self.sv.doc_cau_hinh())
        self.assertFalse(errors)
        rec["ma"] = "KS-0099"
        rec["ma_kham"] = "MKBCDEFG"
        with closing(sqlite3.connect(path)) as con:
            con.executescript(self.sv.CSDL_SCHEMA)
            for table, columns in self.sv._COT_THEM.items():
                for name, kind in columns:
                    con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            self.sv._kb_ghi_dong(con, rec, 0)
            person = {"cong_ty": self.company, "dot": rec["dot_kham"], "ho_ten": "TRẦN THỊ KIỂM THỬ",
                      "gioi_tinh": "Nữ", "ngay_sinh": "1990-05-12", "sdt": "0912345678",
                      "them_luc": rec["thoi_gian_gui"], "them_boi": "test.company"}
            self.sv._ds_ghi_tat_ca(con, [
                {**person, "id": "source-pending", "ma": "MKABCDEG", "chuoi": "abcdefghijkl", "ma_dk": None},
                {**person, "id": "source-submitted", "ma": "MKBCDEFG", "chuoi": "bcdefghijklm", "ma_dk": "KS-0099"}])
            self.sv.tt_ghi(con, "khoa_ma_kham", "1" * 64)
            self.sv.tt_ghi(con, "so_tiep_theo", 150)
            con.commit()
        before = path.read_bytes()
        source = read_sqlite(self.sv, path)
        owner_store = Store(vars(self.sv), self.owner_url)
        result = import_sqlite(owner_store, source)
        self.assertEqual(result["ban_khai"], 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.sv.doc_ban_ghi("KS-0099")["ca_nhan"], rec["ca_nhan"])
        next_code, errors = self.sv.luu_khai_bao_le(self.payload(True))
        self.assertEqual(errors, {})
        self.assertEqual(next_code, "KL-0001")
        with self.driver.connect(self.owner_url) as con:
            self.assertEqual(con.execute("SELECT nextval('ksk.so_dang_ky_doan')").fetchone()[0], 151)
            self.assertEqual(con.execute("SELECT count(*) FROM ksk.nhap_cu").fetchone()[0], sum(len(rows) for rows in source["raw"].values()))
        with self.assertRaisesRegex(ValueError, "đã nhập"):
            import_sqlite(owner_store, source)

    def test_http_routes_use_postgres(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), self.sv.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/api/cau-hinh", timeout=10) as response:
                self.assertEqual(response.status, 200)
            code, payload = self.submit()
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            request = Request(base + "/api/khai-bao", data=body, headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=10) as response:
                self.assertEqual(json.load(response)["ma"], code)
            login = Request(base + "/api/quan-ly/dang-nhap", data=json.dumps({"ten_dang_nhap": "test.company", "mat_khau": "Example-Password-2026!"}).encode(),
                            headers={"Content-Type": "application/json", "Origin": base})
            with urlopen(login, timeout=10) as response:
                cookie = response.headers["Set-Cookie"].split(";")[0]
            with urlopen(Request(base + "/api/quan-ly/danh-sach", headers={"Cookie": cookie}), timeout=10) as response:
                self.assertEqual(json.load(response)["ban_ghi"][0]["id"], code)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_asgi_bridge_and_health(self):
        import asgi
        old_config = asgi.server.doc_cau_hinh
        old_url = os.environ.get("KSK_PUBLIC_URL")
        config = {**old_config(), "cho_mat_khau_rong": False}
        asgi.server.doc_cau_hinh = lambda: config
        os.environ["KSK_PUBLIC_URL"] = "https://ksk.example.invalid"
        try:
            asgi.startup()
            async def call(path, headers=None):
                events = []
                scope = {"type": "http", "method": "GET", "path": path, "raw_path": path.encode(),
                         "query_string": b"", "client": ("203.0.113.7", 12345),
                         "headers": headers or [(b"host", b"ksk.example.invalid")]}
                async def receive():
                    return {"type": "http.request", "body": b"", "more_body": False}
                async def send(event):
                    events.append(event)
                await asgi.app(scope, receive, send)
                return events
            self.assertEqual(asyncio.run(call("/healthz"))[0]["status"], 200)
            self.assertEqual(asyncio.run(call("/api/cau-hinh"))[0]["status"], 200)
            self.assertEqual(asyncio.run(call("/api/mo-phong/trang-thai", [(b"host", b"ksk.example.invalid"), (b"x-forwarded-for", b"127.0.0.1")]))[0]["status"], 403)
            self.assertEqual(asyncio.run(call("/", [(b"host", b"sai.example.invalid")]))[0]["status"], 400)
            import uvicorn
            config_http = uvicorn.Config(asgi.app, host="127.0.0.1", port=0, access_log=False, log_level="warning")
            socket = config_http.bind_socket()
            http_server = uvicorn.Server(config_http)
            http_thread = threading.Thread(target=http_server.run, kwargs={"sockets": [socket]}, daemon=True)
            http_thread.start()
            try:
                deadline = time.monotonic() + 10
                while not http_server.started and http_thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertTrue(http_server.started)
                url = f"http://127.0.0.1:{socket.getsockname()[1]}/api/cau-hinh"
                with urlopen(Request(url, headers={"Host": "ksk.example.invalid"}), timeout=5) as response:
                    self.assertEqual(response.status, 200)
            finally:
                http_server.should_exit = True
                http_thread.join(timeout=10)
                socket.close()
        finally:
            asgi.server.doc_cau_hinh = old_config
            if old_url is None:
                os.environ.pop("KSK_PUBLIC_URL", None)
            else:
                os.environ["KSK_PUBLIC_URL"] = old_url

    def test_provision_role_keeps_least_privilege(self):
        from database.provision import provision
        with self.driver.connect(self.owner_url, autocommit=True) as con:
            provision(con, self.role, "Example-DB-Password-2026!")
            owner_name = con.execute("SELECT current_user").fetchone()[0]
            with self.assertRaises(ValueError):
                provision(con, owner_name, "Example-DB-Password-2026!")
        with self.driver.connect(self.app_url) as con:
            self.assertFalse(con.execute("SELECT has_table_privilege(current_user,'ksk.nhap_cu','SELECT')").fetchone()[0])

    def test_export_excel_and_fill_docx(self):
        code, _ = self.submit()
        self.sv.luu_xac_nhan(self.company, "test.company", [{"ma": code, "trang_thai": "xac_nhan", "goi": "coban"}])
        rec = self.sv.doc_ban_ghi(code)
        hospital = self.sv.du_lieu_benh_vien(rec["thoi_gian_gui"][:10])
        self.assertEqual(hospital["ban_ghi"][0]["id"], code)
        files = self.sv.tao_file_rpa(rec["thoi_gian_gui"][:10], [self.company])
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0][2].startswith(b"PK"))
        output = (APP / "database/runtime" / ("forms-test-" + uuid4().hex)).resolve()
        self.assertTrue(output.is_relative_to((APP / "database/runtime").resolve()))
        original = self.sv.WEB_BUNG
        self.sv.WEB_BUNG = output
        try:
            path, _ = self.sv.tao_phieu(rec, "coban")
            self.assertTrue(path.read_bytes().startswith(b"PK"))
        finally:
            self.sv.WEB_BUNG = original
            if output.exists():
                shutil.rmtree(output)


if __name__ == "__main__":
    unittest.main(verbosity=2)

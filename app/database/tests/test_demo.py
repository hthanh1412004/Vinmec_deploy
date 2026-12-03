"""Cổng demo phải đóng mặc định và không nhận tên tài khoản tùy ý."""

import importlib
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

APP = Path(__file__).resolve().parents[2]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
demo = importlib.import_module("demo")
asgi = importlib.import_module("asgi")


class DemoTests(unittest.TestCase):
    def execute(self, method, path, body=b""):
        return asgi.execute({"method": method, "path": path, "query_string": b"", "client": ("203.0.113.5", 1234),
                             "headers": [(b"host", b"example.com"), (b"origin", b"https://example.com")]}, body)

    def test_demo_routes_closed_by_default(self):
        with patch.dict(os.environ, {"KSK_DEMO_MODE": "0"}):
            for method, path in [("GET", "/demo"), ("GET", "/api/demo/thong-tin"), ("POST", "/api/demo/dang-nhap"), ("POST", "/api/demo/ma-kham")]:
                with self.subTest(path=path):
                    self.assertEqual(self.execute(method, path, b'{"vai_tro":"bac_si"}')[0], 404)

    def test_root_serves_management_page(self):
        for mode in ("0", "1"):
            with self.subTest(mode=mode), patch.dict(os.environ, {"KSK_DEMO_MODE": mode}):
                status, _, body = self.execute("GET", "/")
                self.assertEqual(status, 200)
                self.assertIn(b"quan-ly.js", body)
                status, _, body = asgi.execute({"method": "GET", "path": "/", "query_string": b"m=sample-invitation", "headers": [], "client": ("203.0.113.5", 1234)}, b"")
                self.assertEqual(status, 200)
                self.assertIn(b'app.js', body)

    def test_patient_entry_serves_code_screen_app(self):
        status, _, body = self.execute("GET", "/khai-bao")
        self.assertEqual(status, 200)
        self.assertIn(b'src="/app.js"', body)

    def test_demo_code_only_advertised_in_demo_mode(self):
        for mode in ("0", "1"):
            with self.subTest(mode=mode), patch.dict(os.environ, {"KSK_DEMO_MODE": mode}):
                status, _, body = self.execute("GET", "/api/cau-hinh")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["ma_demo"], demo.PATIENT_CODE if mode == "1" else None)

    def test_demo_code_creates_isolated_blank_forms(self):
        handler, server = Mock(), Mock()
        server.them_danh_sach.side_effect = [(["first"], [], {}), (["second"], [], {})]
        server.doc_ds.side_effect = [{"nguoi": [{"id": "first", "ma": "MK000001", "chuoi": "private-token-1"}]},
                                     {"nguoi": [{"id": "second", "ma": "MK000002", "chuoi": "private-token-2"}]}]
        results = []
        for _ in range(2):
            demo.start_form(handler, server, {"ma": "demo0001"})
            results.append(handler._json.call_args.args[0])
        for result in results:
            self.assertTrue(result["demo"])
            self.assertFalse(result["da_khai"])
            for field in ("ho_ten", "gioi_tinh", "ngay_sinh", "sdt"):
                self.assertEqual(result[field], "")
        self.assertNotEqual(results[0]["chuoi"], results[1]["chuoi"])
        self.assertNotEqual(results[0]["ma"], results[1]["ma"])

    def test_bad_demo_code_does_not_create_invitation(self):
        for code in ("WRONG001", None, {"ma": demo.PATIENT_CODE}):
            with self.subTest(code=code):
                handler, server = Mock(), Mock()
                demo.start_form(handler, server, {"ma": code})
                self.assertEqual(handler._json.call_args.args[1], 400)
                server.them_danh_sach.assert_not_called()

    def test_demo_form_rejects_cross_origin_and_limits_requests(self):
        handler, server = Mock(), Mock()
        handler._cung_nguon.return_value = False
        demo.start_form(handler, server, {"ma": demo.PATIENT_CODE})
        self.assertEqual(handler._json.call_args.args[1], 403)
        server.them_danh_sach.assert_not_called()
        handler._cung_nguon.return_value = True
        server.ma_kham_cho_phep.return_value = False
        demo.start_form(handler, server, {"ma": demo.PATIENT_CODE})
        self.assertEqual(handler._json.call_args.args[1], 429)
        server.them_danh_sach.assert_not_called()

    def test_quick_login_rejects_cross_origin(self):
        handler, server = Mock(), Mock()
        handler._cung_nguon.return_value = False
        demo.login(handler, server, {"vai_tro": "bac_si"})
        self.assertEqual(handler._json.call_args.args[1], 403)
        server.tao_phien.assert_not_called()

    def test_quick_login_cannot_choose_arbitrary_account(self):
        for role in ["admin", {"ten": "benhvien.admin"}, None]:
            with self.subTest(role=role):
                handler, server = Mock(), Mock()
                demo.login(handler, server, {"vai_tro": role})
                self.assertEqual(handler._json.call_args.args[1], 400)
                server.tao_phien.assert_not_called()

    def test_quick_login_checks_account_scope(self):
        handler, server = Mock(), Mock()
        server.doc_tai_khoan.return_value = [{"ten_dang_nhap": "nhansu.demo", "vai_tro": "benh_vien", "cong_ty_ma": None}]
        demo.login(handler, server, {"vai_tro": "cong_ty"})
        self.assertEqual(handler._json.call_args.args[1], 503)
        server.tao_phien.assert_not_called()

    def test_valid_demo_login_uses_normal_secure_session(self):
        handler, server = Mock(), Mock()
        account = {"ten_dang_nhap": "bacsi.demo", "vai_tro": "benh_vien", "cong_ty_ma": None}
        server.doc_tai_khoan.return_value = [account]
        server.tao_phien.return_value = "demo-session"
        demo.login(handler, server, {"vai_tro": "bac_si", "ten_dang_nhap": "some-other-account"})
        server.tao_phien.assert_called_once_with(account)
        handler._cookie_phien.assert_called_once_with("demo-session")
        self.assertEqual(handler._json.call_args.args[0]["tai_khoan"], "bacsi.demo")

    def test_all_synthetic_payloads_pass_business_validation(self):
        server = asgi.server
        for index, person in enumerate(demo.PEOPLE):
            with self.subTest(index=index):
                payload = demo.sample_payload(server, person, index)
                _, errors = server.kiem_tra(payload, server.doc_cau_hinh())
                self.assertEqual(errors, {})
                self.assertIsNone(server.kiem_tra_cccd(payload["giay_to"]["cccd"], person["ngay_sinh"], person["gioi_tinh"]))


if __name__ == "__main__":
    unittest.main()

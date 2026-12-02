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
            for method, path in [("GET", "/demo"), ("GET", "/api/demo/thong-tin"), ("POST", "/api/demo/dang-nhap")]:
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

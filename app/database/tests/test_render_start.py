"""Kiểm tra cấu hình bootstrap và bảo toàn tài khoản khi redeploy."""

import base64
import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location("render_start", Path(__file__).resolve().parents[2] / "render_start.py")
render_start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(render_start)


class RenderStartTests(unittest.TestCase):
    def environment(self):
        return {
            "RENDER_EXTERNAL_URL": "https://example.onrender.com",
            "KSK_KHOA_DU_LIEU": base64.b64encode(bytes(range(32))).decode(),
            "MIGRATION_DATABASE_URL": "postgresql://owner:fake@db/ksk",
            "KSK_APP_DB_PASSWORD": "fake-password-for-tests",
        }

    def test_public_url_and_port_from_render(self):
        with patch.dict(os.environ, self.environment(), clear=True):
            owner, role, password, port = render_start.configuration()
            self.assertEqual(os.environ["KSK_PUBLIC_URL"], "https://example.onrender.com")
            self.assertEqual((role, port), ("ksk_app", 8000))

    def test_custom_domain_overrides_render_url(self):
        with patch.dict(os.environ, {**self.environment(), "KSK_PUBLIC_URL": "https://demo.example.com/", "PORT": "10000"}, clear=True):
            self.assertEqual(render_start.configuration()[-1], 10000)
            self.assertEqual(os.environ["KSK_PUBLIC_URL"], "https://demo.example.com")

    def test_bad_key_url_or_port_fails_before_database(self):
        changes = [{"KSK_KHOA_DU_LIEU": "invalid"}, {"KSK_PUBLIC_URL": "http://demo.example.com"},
                   {"KSK_PUBLIC_URL": "https://demo.example.com/path"}, {"PORT": "0"},
                   {"KSK_APP_DB_PASSWORD": "short"}]
        for change in changes:
            with self.subTest(change=change), patch.dict(os.environ, {**self.environment(), **change}, clear=True):
                with self.assertRaises(ValueError):
                    render_start.configuration()

    def test_existing_account_password_is_preserved(self):
        server = Mock()
        server.doc_tai_khoan.return_value = [{"ten_dang_nhap": "BENHVIEN.ADMIN", "vai_tro": "benh_vien", "cong_ty_ma": None}]
        render_start.ensure_account(server, "benhvien.admin", "another-password", "benh_vien")
        server.dat_tai_khoan.assert_not_called()

    def test_conflicting_account_does_not_gain_privileges(self):
        server = Mock()
        server.doc_tai_khoan.return_value = [{"ten_dang_nhap": "benhvien.admin", "vai_tro": "cong_ty", "cong_ty_ma": "VINFAST"}]
        with self.assertRaises(ValueError):
            render_start.ensure_account(server, "benhvien.admin", "password", "benh_vien")
        server.dat_tai_khoan.assert_not_called()

    def test_new_company_account_is_scoped_to_company(self):
        server = Mock()
        server.doc_tai_khoan.return_value = []
        render_start.ensure_account(server, "quanly.demo", "password", "cong_ty", "VINFAST")
        server.dat_tai_khoan.assert_called_once_with("quanly.demo", "VINFAST", "password", vai_tro="cong_ty")

    def test_web_process_does_not_inherit_bootstrap_credentials(self):
        env = {**self.environment(), "KSK_ADMIN_PASSWORD": "admin-test", "KSK_COMPANY_PASSWORD": "company-test"}
        with patch.dict(os.environ, env, clear=True), patch.object(render_start, "initialize") as initialize, patch.object(render_start.os, "execv") as execute:
            render_start.main()
            initialize.assert_called_once()
            for name in ("MIGRATION_DATABASE_URL", "KSK_APP_DB_PASSWORD", "KSK_ADMIN_PASSWORD", "KSK_COMPANY_PASSWORD"):
                self.assertNotIn(name, os.environ)
            args = execute.call_args.args[1]
            self.assertEqual(args[args.index("--workers") + 1], "1")


if __name__ == "__main__":
    unittest.main()

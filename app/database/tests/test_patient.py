"""Tra mã phải trả thông tin hiện tại sau khi người khám đã chỉnh bản khai."""

import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))
asgi = importlib.import_module("asgi")


class PatientLookupTests(unittest.TestCase):
    def lookup(self, record):
        invitation = {"ma": "MKABCDEF", "ma_dk": "KS-9001" if record else None, "cong_ty": "VINFAST",
                      "ho_ten": "TÊN TRÊN LỜI MỜI", "ngay_sinh": "1990-01-01", "gioi_tinh": "Nam", "sdt": "0900000000"}
        with patch.object(asgi.server, "tim_nguoi", return_value=(invitation, None)), patch.object(asgi.server, "tim_ban_ghi", return_value=record), patch.object(asgi.server, "ma_kham_cho_phep", return_value=True):
            status, _, body = asgi.execute({"method": "GET", "path": "/api/ma-kham", "query_string": b"ma=MKABCDEF",
                                           "headers": [], "client": ("203.0.113.10", 1234)}, b"")
        self.assertEqual(status, 200)
        return json.loads(body)

    def test_submitted_identity_replaces_old_invitation_identity(self):
        record = {"ma": "KS-9001", "thoi_gian_gui": "2026-12-03T09:00:00+07:00",
                  "ca_nhan": {"ho_ten": "TÊN ĐÃ ĐIỀU CHỈNH", "ngay_sinh": "1992-02-03", "gioi_tinh": "Nữ", "so_dien_thoai": "0900000001"},
                  "tien_su_ban_than": {"private": "not in lookup response"}}
        result = self.lookup(record)
        self.assertEqual((result["ho_ten"], result["ngay_sinh"], result["gioi_tinh"], result["sdt"]),
                         ("TÊN ĐÃ ĐIỀU CHỈNH", "1992-02-03", "Nữ", "0900000001"))
        self.assertTrue(result["da_khai"])
        self.assertNotIn("tien_su_ban_than", result)

    def test_unsubmitted_invitation_still_prefills_original_identity(self):
        result = self.lookup(None)
        self.assertEqual(result["ho_ten"], "TÊN TRÊN LỜI MỜI")
        self.assertFalse(result["da_khai"])


if __name__ == "__main__":
    unittest.main()

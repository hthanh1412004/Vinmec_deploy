# -*- coding: utf-8 -*-
"""Xem / xuất các lượt "Tạo danh sách" (đưa vào OH) đã lưu trong cơ sở dữ liệu (data/ksk.db).

Trong CSDL, giá trị đã điền, lý do lỗi và nhật ký thay đổi trước / sau đều được mã hóa; công cụ này giải mã bằng khóa của máy
(tools/ma_hoa_du_lieu.py) và xuất ra bản đọc được khi cần đối soát. File xuất ra có thông tin cá nhân: chỉ lưu nơi được phép,
xóa khi dùng xong.

Chạy (từ thư mục prototype_app):
    python tools/xuat_nhat_ky_oh.py lan                                  # liệt kê các lượt: mã lượt, ngày, ai chạy, kết quả
    python tools/xuat_nhat_ky_oh.py loi --lan <mã lượt>                  # ds lỗi (Lỗi / Cần điền tay) của một lượt -> .xlsx
    python tools/xuat_nhat_ky_oh.py thay-doi --ngay 28-11-2026           # báo cáo thay đổi trước / sau trên OH của một ngày -> .xlsx
    python tools/xuat_nhat_ky_oh.py thay-doi --lan <mã lượt>             # ... của một lượt
Thêm --out <thư mục> để chọn nơi lưu (mặc định web bung\\<hôm nay>\\), --db <file> nếu CSDL không ở data/ksk.db.
"""
import argparse
import importlib.util
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[1]


def nap_server(db):
    spec = importlib.util.spec_from_file_location("ksk_server", APP / "server.py")
    sv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sv)
    if db:
        sv.DB_FILE = Path(db).resolve()
    if not sv.csdl_file().exists():
        sys.exit(f"Chưa có cơ sở dữ liệu: {sv.csdl_file()}")
    return sv


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lenh", choices=["lan", "loi", "thay-doi"])
    ap.add_argument("--lan", help="mã lượt (cột đầu của lệnh 'lan')")
    ap.add_argument("--ngay", help="ngày DD-MM-YYYY (lệnh thay-doi)")
    ap.add_argument("--out", help="thư mục lưu file (mặc định web bung\\<hôm nay>\\)")
    ap.add_argument("--db", help="file CSDL (mặc định data/ksk.db)")
    a = ap.parse_args()
    sv = nap_server(a.db)
    mh = sv.mo_dun_ma_hoa()
    try:
        if a.lenh == "lan":
            ds = sv.doc_oh_lan()
            if not ds:
                print("Chưa có lượt nào.")
            for lan in ds:
                kq = Counter(d["ket_qua"] for d in sv.doc_oh_dong(lan["lan_id"]))
                print(f"{lan['lan_id']}  ngày đăng ký {lan['ngay_dang_ky']}  chạy lúc {str(lan['bat_dau'])[:16].replace('T', ' ')}  "
                      f"bởi {lan['tai_khoan']}  [{lan['trang_thai']}]  {lan['so_nguoi']} người: "
                      + ", ".join(f"{k} {v}" for k, v in sorted(kq.items())) + (f"  ({lan['thong_bao']})" if lan["thong_bao"] else ""))
            cu = sv.doc_oh_dong(lan_id=None)
            cu = [d for d in cu if d["lan_id"] is None]
            td = [d for d in sv.doc_oh_thay_doi() if d["lan_id"] is None]
            if cu or td:
                print(f"(Nhập từ file cũ: {len(cu)} dòng ds lỗi, {len(td)} dòng nhật ký thay đổi — không gắn với lượt nào)")
            return
        out = Path(a.out) if a.out else APP / "web bung" / date.today().strftime("%d-%m-%Y")
        out.mkdir(parents=True, exist_ok=True)
        if a.lenh == "loi":
            if not a.lan:
                sys.exit("Cần --lan <mã lượt> (xem lệnh 'lan').")
            kq = sv.excel_loi_oh(a.lan)
            if not kq:
                sys.exit("Lượt này không có dòng Lỗi / Cần điền tay (hoặc sai mã lượt).")
            ra = out / kq[0]
            ra.write_bytes(kq[1])
            print(f"Đã xuất ds lỗi -> {ra}")
            return
        ngay = datetime.strptime(a.ngay, "%d-%m-%Y").date().isoformat() if a.ngay else None
        if not ngay and not a.lan:
            sys.exit("Cần --ngay DD-MM-YYYY hoặc --lan <mã lượt>.")
        dong = sv.doc_oh_thay_doi(lan_id=a.lan, ngay=ngay)
        if not dong:
            sys.exit("Không có nhật ký thay đổi phù hợp.")
        sys.path.insert(0, str(APP / "RPA"))
        from rpa_tool import audit_trail
        bc = audit_trail.write_change_report(out, [d["du_lieu"] for d in dong])
        ra = bc.with_name(f"bao_cao_thay_doi_{a.lan or a.ngay}.xlsx")
        bc.replace(ra)
        print(f"Đã xuất {len(dong)} hồ sơ -> {ra}")
    except mh.LoiKhoa as e:
        sys.exit(f"Không giải mã được: {e}")


if __name__ == "__main__":
    main()

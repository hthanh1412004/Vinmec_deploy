# -*- coding: utf-8 -*-
"""Quản lý tài khoản đăng nhập trang quản lý (/quan-ly): tài khoản công ty khách hàng và tài khoản bệnh viện.

Tài khoản công ty gắn với MỘT công ty và chỉ xem được người của công ty đó. Tài khoản BỆNH VIỆN xem mọi công ty
và xuất file Excel cho RPA (file có đủ CCCD, số điện thoại) nên chỉ cấp cho người được phép. Tài khoản lưu ở data/tai_khoan.json
(chỉ chứa mã băm mật khẩu, đã được .gitignore bỏ qua).

Chạy (từ thư mục prototype_app):
    python tools/tao_tai_khoan.py tao --cong-ty VINFAST --ten quanly.vinfast              hỏi mật khẩu (không hiện trên màn hình)
    python tools/tao_tai_khoan.py tao --cong-ty VINFAST --ten quanly.vinfast --ngau-nhien  tự sinh mật khẩu và in ra MỘT lần
    python tools/tao_tai_khoan.py tao ...  (tên đã có) -> đổi mật khẩu/công ty của tài khoản đó
    python tools/tao_tai_khoan.py tao --benh-vien --ten benhvien.admin                    tài khoản bệnh viện
    python tools/tao_tai_khoan.py ds                                                       liệt kê (không in mật khẩu)
    python tools/tao_tai_khoan.py xoa --ten quanly.vinfast

Mã công ty (VINFAST, VINCOM...) xem trong data/cau_hinh.json. Mật khẩu tối thiểu 10 ký tự.
Server đọc file tài khoản mỗi lần có người đăng nhập, nên không cần khởi động lại server.
"""
import argparse
import getpass
import importlib.util
import secrets
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
KY_TU = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"  # bỏ ký tự dễ nhầm: 0 O 1 l I


def nap_server():
    spec = importlib.util.spec_from_file_location("ksk_server", APP / "server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)  # server.py không chạy gì khi được nạp như thư viện
    return m


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tai-khoan", help="file tài khoản (mặc định data/tai_khoan.json)")
    sub = ap.add_subparsers(dest="lenh", required=True)
    t = sub.add_parser("tao", help="tạo tài khoản hoặc đổi mật khẩu")
    t.add_argument("--ten", required=True, help="tên đăng nhập, ví dụ quanly.vinfast")
    loai = t.add_mutually_exclusive_group(required=True)
    loai.add_argument("--cong-ty", help="mã công ty, ví dụ VINFAST")
    loai.add_argument("--benh-vien", action="store_true", help="tài khoản bệnh viện (mọi công ty, xuất file cho RPA)")
    t.add_argument("--ngau-nhien", action="store_true", help="tự sinh mật khẩu thay vì hỏi")
    sub.add_parser("ds", help="liệt kê tài khoản")
    x = sub.add_parser("xoa", help="xóa tài khoản")
    x.add_argument("--ten", required=True)
    a = ap.parse_args()

    sv = nap_server()
    if a.tai_khoan:
        sv.TAI_KHOAN_FILE = Path(a.tai_khoan).resolve()

    if a.lenh == "ds":
        ds = sv.doc_tai_khoan()
        if not ds:
            print("Chưa có tài khoản nào.")
        for t_ in ds:
            vai = "BỆNH VIỆN" if t_.get("vai_tro") == "benh_vien" else f"công ty: {t_.get('cong_ty_ma')}"
            print(f"{t_['ten_dang_nhap']:30s} {vai}")
        return
    if a.lenh == "xoa":
        ds = sv.doc_tai_khoan()
        con = [t_ for t_ in ds if t_["ten_dang_nhap"].lower() != a.ten.strip().lower()]
        if len(con) == len(ds):
            sys.exit(f"Không có tài khoản: {a.ten}")
        sv.ghi_tai_khoan(con)
        print(f"Đã xóa tài khoản {a.ten}. (Phiên đang đăng nhập của tài khoản này hết hạn khi server khởi động lại hoặc sau thời gian không thao tác.)")
        return

    if a.ngau_nhien:
        mk = "".join(secrets.choice(KY_TU) for _ in range(14))
    else:
        mk = getpass.getpass("Mật khẩu (ít nhất 10 ký tự): ")
        if mk != getpass.getpass("Nhập lại mật khẩu: "):
            sys.exit("Hai lần nhập không giống nhau.")
    try:
        moi = sv.dat_tai_khoan(a.ten, None if a.benh_vien else a.cong_ty.upper(), mk,
                               vai_tro="benh_vien" if a.benh_vien else "cong_ty")
    except ValueError as e:
        sys.exit(str(e))
    vai = "bệnh viện" if a.benh_vien else f"công ty {moi['cong_ty_ma']}"
    dich = "PostgreSQL" if sv.postgres_store() else str(sv.TAI_KHOAN_FILE)
    print(f"Đã lưu tài khoản {moi['ten_dang_nhap']} ({vai}) vào {dich}")
    if a.ngau_nhien:
        print(f"Mật khẩu (chỉ hiện lần này, hãy chuyển cho người quản lý công ty): {mk}")


if __name__ == "__main__":
    main()

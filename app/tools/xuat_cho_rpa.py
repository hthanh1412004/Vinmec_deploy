# -*- coding: utf-8 -*-
"""Xuất các bản khai báo trong cơ sở dữ liệu (data/ksk.db) ra file Excel đúng định dạng RPA_OHDemo đọc.

Cách dùng thường ngày là trang bệnh viện (/quan-ly), không cần lệnh này. Công cụ này làm cùng việc từ dòng lệnh:
tạo file Excel đúng định dạng RPA đọc; trong RPA_OHDemo bấm "Chọn file…" để chọn file rồi "Chạy RPA".
Chỉ ĐỌC dữ liệu khai báo, không sửa gì trong đó và không đụng vào OH. Các trường nhạy cảm trong file đã mã hóa được giải
bằng khóa cạnh file dữ liệu (xem tools/ma_hoa_du_lieu.py); file Excel xuất ra là dạng thường để RPA đọc.

Chạy (từ thư mục prototype_app):
    python tools/xuat_cho_rpa.py                    # các bản khai báo của hôm nay -> web bung\\<hôm nay>\\
    python tools/xuat_cho_rpa.py --ngay 25-11-2026  # một ngày khác
    python tools/xuat_cho_rpa.py --tat-ca           # mọi bản khai báo đang có
    python tools/xuat_cho_rpa.py --out D:\\thu-muc  # lưu chỗ khác (ví dụ để thử, không cho RPA thấy)

Mỗi lần xuất ghi một file mới. Chạy RPA lại với hồ sơ đã có không tạo trùng, nhưng nếu ai đã sửa tay trên OH
thì RPA ghi đè bằng dữ liệu đăng ký.
Sau khi ghi, công cụ chạy thử bộ kiểm tra của RPA (nếu thấy Prototype/RPA) để báo trước dòng nào RPA sẽ từ chối.
"""
import argparse
import importlib.util
import json
import sys
from datetime import date, datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
RPA = APP / "RPA"  # bản sao RPA nằm ngay trong prototype_app
if not (RPA / "shared" / "excel.py").exists():  # dự phòng: RPA ở thư mục gốc repo
    RPA = APP.parent / "Prototype" / "RPA"

# Cột theo file danh sách bung mà RPA đang đọc (cần có "Patient ID" và "National ID" để RPA nhận ra hàng tiêu đề).
HEADER = ["Patient ID", "Title", "Patient Given Name", "Patient Middle Name", "Patient Last Name", "Date Of Birth", "Sex",
          "Patient Address", "Business Phone Number", "Nationality", "Policy Name", "National ID", "Visit Date Time",
          "Mã khai báo (app)"]


def tach_ten(ho_ten):
    """'NGUYỄN VĂN AN' -> (họ, đệm, tên): họ = chữ đầu, tên = chữ cuối, còn lại là tên đệm.
    Họ kép hoặc tên một chữ sẽ tách chưa chắc đúng: RPA đối chiếu theo họ tên đầy đủ nên người duyệt nên soát."""
    t = ho_ten.split()
    if len(t) < 2:
        return t[0] if t else "", "", ""
    return t[0], " ".join(t[1:-1]), t[-1]


def dia_chi(a):
    """Số nhà, phường/xã, tỉnh/thành — đúng quy ước RPA (cấp cuối = tỉnh, áp chót = phường/xã)."""
    return ", ".join(p for p in (a.get("so_nha_duong", "").strip(), a.get("phuong_xa", ""), a.get("tinh", "")) if p)


def dong(rec, quoc_tich):
    cn, gt = rec["ca_nhan"], rec["giay_to"]
    ho, dem, ten = tach_ten(cn["ho_ten"])
    y, m, d = cn["ngay_sinh"].split("-")
    cong_ty = "Khách lẻ" if rec.get("loai_khach") == "le" else rec["cong_ty"]["ten"]     # khách lẻ không có công ty
    return ["", "", ten, dem, ho, f"{d}/{m}/{y}", cn["gioi_tinh"], dia_chi(gt["thuong_tru"]),
            cn.get("so_dien_thoai", ""), quoc_tich, cong_ty, gt["cccd"], "", rec["ma"]]


def mo_dun_ma_hoa():
    spec = importlib.util.spec_from_file_location("ksk_ma_hoa_du_lieu", Path(__file__).resolve().parent / "ma_hoa_du_lieu.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def doc_ban_ghi(db_path, ngay, tat_ca):
    db_path = Path(db_path).resolve()
    csdl = db_path if db_path.suffix.lower() in (".db", ".sqlite", ".sqlite3") else db_path.with_name("ksk.db")
    mh = mo_dun_ma_hoa()
    try:
        if csdl.exists():                                   # cơ sở dữ liệu SQLite: đọc bằng lớp lưu trữ của server
            spec = importlib.util.spec_from_file_location("ksk_server", APP / "server.py")
            sv = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(sv)
            sv.DB_FILE = db_path
            db = sv.doc_db()
        else:                                               # dữ liệu cũ dạng file JSON
            with open(db_path, encoding="utf-8") as f:
                db = json.load(f)
            mh.giai_ma_db(db, mh.khoa(db_path.parent, tao_moi=False) if mh.file_co_ban_ma(db_path) else None)
    except mh.LoiKhoa as e:
        sys.exit(f"Không đọc được dữ liệu đã mã hóa: {e}")
    ds = [r for r in db.get("khai_bao", []) if r.get("loai_khach") != "le"]   # khách lẻ: RPA nhập từng người sau khi lễ tân duyệt
    if tat_ca:
        return ds
    iso = ngay.strftime("%Y-%m-%d")
    return [r for r in ds if str(r.get("thoi_gian_gui", ""))[:10] == iso]


def ghi_excel(rows, folder):
    from openpyxl import Workbook
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = folder / f"DS_app_{now:%Y%m%d_%H%M}.xlsx"
    if path.exists():
        path = folder / f"DS_app_{now:%Y%m%d_%H%M%S}.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(HEADER)
    for r in rows:
        ws.append(r)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, str) and c.value:
                c.data_type = "s"  # giữ nguyên chuỗi, kể cả số 0 đầu của CCCD và số điện thoại
    tmp = path.with_name("~" + path.name + ".tmp")
    wb.save(tmp)
    tmp.replace(path)
    return path


def kiem_tra_bang_rpa(path):
    """Chạy đúng hàm đọc/kiểm tra của RPA trên file vừa ghi. Trả về (số dòng RPA nhận, [(mã, lý do)]) hoặc None."""
    if not (RPA / "shared" / "excel.py").exists():
        return None
    sys.path.insert(0, str(RPA))
    try:
        from shared.excel import ohdemo_record, read_daily
        from shared.identity import ReviewRequired
    except Exception as exc:  # thiếu openpyxl... : bỏ qua bước kiểm tra, không làm hỏng việc xuất
        print(f"(Bỏ qua kiểm tra bằng RPA: {type(exc).__name__}: {exc})")
        return None
    _, rows = read_daily(path)
    ok, bad = 0, []
    for r in rows:
        ma = r["values"].get("Mã khai báo (app)")
        try:
            rec = ohdemo_record(r)
        except ReviewRequired as e:
            bad.append((ma, str(e)))
            continue
        parts = rec["address_parts"]
        if not parts or not parts[1]:
            bad.append((ma, "Địa chỉ: RPA không tách được Phường/Xã (RPA sẽ để 'Cần điền tay' phần địa chỉ)"))
            continue
        ok += 1
    return ok, bad


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(APP / "data" / "ksk.db"), help="cơ sở dữ liệu SQLite (mặc định data/ksk.db; file khai_bao.json cũ vẫn đọc được)")
    ap.add_argument("--ngay", help="DD-MM-YYYY (mặc định hôm nay)")
    ap.add_argument("--tat-ca", action="store_true", help="xuất mọi bản khai báo, bất kể ngày")
    ap.add_argument("--out", help="thư mục lưu file (mặc định: prototype_app\\web bung\\<ngày>)")
    ap.add_argument("--quoc-tich", default="Việt Nam", help='giá trị cột Nationality (mặc định "Việt Nam"; app chưa hỏi quốc tịch)')
    a = ap.parse_args()

    ngay = datetime.strptime(a.ngay, "%d-%m-%Y").date() if a.ngay else date.today()
    try:
        ban_ghi = doc_ban_ghi(a.db, ngay, a.tat_ca)
    except FileNotFoundError:
        sys.exit(f"Chưa có file khai báo: {a.db}")
    ten_ngay = "tất cả các ngày" if a.tat_ca else ngay.strftime("%d-%m-%Y")
    if not ban_ghi:
        sys.exit(f"Không có bản khai báo nào của {ten_ngay}; không tạo file.")
    folder = Path(a.out) if a.out else APP / "web bung" / ngay.strftime("%d-%m-%Y")
    path = ghi_excel([dong(r, a.quoc_tich) for r in ban_ghi], folder)
    print(f"Đã xuất {len(ban_ghi)} bản khai báo ({ten_ngay}) -> {path}")

    kq = kiem_tra_bang_rpa(path)
    if kq is None:
        return
    ok, bad = kq
    print(f"Kiểm tra bằng bộ lọc của RPA: {ok}/{len(ban_ghi)} dòng RPA sẽ nhận, {len(bad)} dòng sẽ vào 'ds lỗi.xlsx' / 'Cần điền tay'.")
    for ma, ly_do in bad:
        print(f"  - {ma}: {ly_do}")
    if bad:
        print("Sửa dữ liệu rồi xuất lại, hoặc để người duyệt điền tay các dòng này.")


if __name__ == "__main__":
    main()

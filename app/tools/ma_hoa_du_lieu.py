# -*- coding: utf-8 -*-
"""Mã hóa các trường nhạy cảm trong file dữ liệu (AES-256-GCM) và quản lý khóa mã hóa.

Trường được mã hóa (trong cơ sở dữ liệu data/ksk.db lưu dạng "mh1:<base64>", server tự giải mã khi đọc, tự mã hóa khi ghi):
- bảng khai_bao: ngày sinh, số điện thoại, giấy tờ (CCCD, ngày cấp, nơi cấp, địa chỉ thường trú),
  thông tin bổ sung (dân tộc, nghề nghiệp, nơi ở hiện tại), tiền sử bệnh gia đình và tiền sử bệnh bản thân.
- bảng danh_sach_kham: ngày sinh, số điện thoại trong danh sách công ty nhập; bảng zalo_tin: cả nội dung tin.
Giữ dạng thường để tra cứu, lọc: mã, thời gian, đợt, công ty, họ tên, giới tính, tuổi, mã khám, trạng thái.

Khóa (32 byte ngẫu nhiên, tạo một lần):
- biến môi trường KSK_KHOA_DU_LIEU (base64) nếu có: dùng khi khóa do kho khóa của máy chủ cấp;
- nếu không: file khoa_du_lieu.bin cạnh file dữ liệu, bọc bằng Windows DPAPI (chỉ đúng tài khoản Windows trên
  đúng máy mở được). Chép thư mục data sang máy khác cũng không đọc được dữ liệu.

MẤT KHÓA LÀ MẤT DỮ LIỆU. Chạy từ thư mục prototype_app:
    python tools/ma_hoa_du_lieu.py xuat-khoa     # in khóa (base64) để cất bản sao lưu nơi an toàn, không để trong repo
    python tools/ma_hoa_du_lieu.py nhap-khoa     # khôi phục khóa trên máy mới / tài khoản Windows mới (dán khóa đã cất)
    python tools/ma_hoa_du_lieu.py kiem-tra      # kiểm tra giải mã được toàn bộ dữ liệu
Thêm --data <thư mục> nếu dữ liệu không nằm ở data/.
"""
import argparse
import base64
import copy
import getpass
import json
import os
import sys
from pathlib import Path

TIEN_TO = "mh1:"
TEN_FILE_KHOA = "khoa_du_lieu.bin"
BIEN_MOI_TRUONG = "KSK_KHOA_DU_LIEU"
_DAU_DPAPI, _DAU_THO = b"KSK1-DPAPI\n", b"KSK1-THO\n"
_ENTROPY = b"Vinmec KSK - khoa du lieu khai bao"

TRUONG_KHAI_BAO = (("ca_nhan", "ngay_sinh"), ("ca_nhan", "so_dien_thoai"), ("giay_to",), ("bo_sung",),
                   ("tien_su_gia_dinh",), ("tien_su_ban_than",),
                   ("noi_lam_viec_hoc_tap",), ("nguoi_giam_ho",))      # khách lẻ: nơi làm việc / học tập, người giám hộ
TRUONG_DANH_SACH = (("ngay_sinh",), ("sdt",))


class LoiKhoa(Exception):
    """Thiếu khóa, sai khóa hoặc dữ liệu mã hóa bị sửa."""


# ---------------------------------------------------------------- Windows DPAPI (không cần thư viện ngoài)

def _dpapi(du_lieu, bao_ve):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b):
        buf = ctypes.create_string_buffer(b, len(b))
        return Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    vao, _giu1 = blob(du_lieu)
    ent, _giu2 = blob(_ENTROPY)
    ra = Blob()
    if bao_ve:
        ok = crypt32.CryptProtectData(ctypes.byref(vao), "KSK khoa du lieu", ctypes.byref(ent), None, None, 0x1, ctypes.byref(ra))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(vao), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(ra))
    if not ok:
        raise LoiKhoa(f"Windows DPAPI từ chối (mã lỗi {ctypes.get_last_error()}): file khóa được tạo bằng tài khoản Windows "
                      "hoặc máy khác. Khôi phục khóa đã sao lưu:  python tools/ma_hoa_du_lieu.py nhap-khoa")
    try:
        return ctypes.string_at(ra.pbData, ra.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(ra.pbData, ctypes.c_void_p))


def _boc(khoa):
    if os.name == "nt":
        return _DAU_DPAPI + _dpapi(khoa, True)
    return _DAU_THO + khoa                       # ngoài Windows: file chỉ chủ sở hữu đọc được (chmod 600)


def _mo_boc(noi_dung):
    if noi_dung.startswith(_DAU_DPAPI):
        return _dpapi(noi_dung[len(_DAU_DPAPI):], False)
    if noi_dung.startswith(_DAU_THO):
        return noi_dung[len(_DAU_THO):]
    raise LoiKhoa("File khóa không đúng định dạng")


def _ghi_file_khoa(p, khoa, ghi_de=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_name(p.name + ".tmp")
    with open(tam, "wb") as f:
        f.write(_boc(khoa))
        f.flush()
        os.fsync(f.fileno())
    if os.name != "nt":
        os.chmod(tam, 0o600)
    if ghi_de:
        os.replace(tam, p)
    else:
        try:
            os.link(tam, p)                      # không ghi đè khóa đang có (hai tiến trình cùng tạo khóa)
        except FileExistsError:
            raise
        except OSError:                          # ổ đĩa không hỗ trợ liên kết cứng
            if p.exists():
                raise FileExistsError(p) from None
            os.replace(tam, p)
        finally:
            if tam.exists():
                tam.unlink()


# ---------------------------------------------------------------- khóa

_BO_NHO = {}


def file_khoa(thu_muc):
    return Path(thu_muc).resolve() / TEN_FILE_KHOA


def _tu_bien_moi_truong():
    v = os.environ.get(BIEN_MOI_TRUONG, "").strip()
    if not v:
        return None
    try:
        k = base64.b64decode(v, validate=True)
    except ValueError:
        k = b""
    if len(k) != 32:
        raise LoiKhoa(f"{BIEN_MOI_TRUONG} phải là 32 byte viết dạng base64")
    return k


def co_khoa(thu_muc):
    return _tu_bien_moi_truong() is not None or file_khoa(thu_muc).exists()


def khoa(thu_muc, tao_moi=True):
    """Khóa 32 byte cho dữ liệu trong `thu_muc`. Chưa có thì tạo (khi tao_moi)."""
    k = _tu_bien_moi_truong()
    if k:
        return k
    p = file_khoa(thu_muc)
    if p in _BO_NHO:
        return _BO_NHO[p]
    if not p.exists():
        if not tao_moi:
            raise LoiKhoa(f"Không thấy khóa mã hóa: {p}")
        co_ma = [f.name for mau in ("*.json", "*.db", "*.db-wal") for f in p.parent.glob(mau) if file_co_ban_ma(f)]
        if co_ma:                                # dữ liệu đã mã hóa mà mất file khóa: không tạo khóa mới đè lên
            raise LoiKhoa(f"Thiếu file khóa {p} trong khi {', '.join(co_ma)} đã được mã hóa. Khôi phục khóa đã sao lưu:"
                          "  python tools/ma_hoa_du_lieu.py nhap-khoa")
        try:
            _ghi_file_khoa(p, os.urandom(32))
        except FileExistsError:
            pass                                 # tiến trình khác vừa tạo: dùng khóa đó
    k = _mo_boc(p.read_bytes())
    if len(k) != 32:
        raise LoiKhoa("File khóa hỏng")
    _BO_NHO[p] = k
    return k


# ---------------------------------------------------------------- mã hóa giá trị / bản ghi

def _aes(k):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        raise SystemExit("Cần thư viện cryptography để mã hóa dữ liệu:  pip install cryptography") from None
    return AESGCM(k)


def da_ma_hoa(v):
    return isinstance(v, str) and v.startswith(TIEN_TO)


def ma_hoa(gia_tri, ngu_canh, k):
    """Giá trị JSON bất kỳ -> "mh1:<base64(nonce 12 byte + bản mã + thẻ xác thực)>". ngu_canh ràng buộc vào bản mã
    (đổi chỗ giá trị sang trường khác thì giải mã báo lỗi)."""
    nonce = os.urandom(12)
    ban_ro = json.dumps(gia_tri, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return TIEN_TO + base64.b64encode(nonce + _aes(k).encrypt(nonce, ban_ro, ngu_canh.encode("utf-8"))).decode("ascii")


def giai_ma(chuoi, ngu_canh, k):
    try:
        tho = base64.b64decode(chuoi[len(TIEN_TO):], validate=True)
        return json.loads(_aes(k).decrypt(tho[:12], tho[12:], ngu_canh.encode("utf-8")).decode("utf-8"))
    except SystemExit:
        raise
    except Exception:
        raise LoiKhoa(f"Không giải mã được trường {ngu_canh}: sai khóa hoặc dữ liệu đã bị sửa") from None


def _duyet(ban_ghi, cac_truong, loai, lam):
    """Gọi lam(giá trị, ngữ cảnh) cho từng trường nhạy cảm có trong bản ghi, thay bằng kết quả."""
    if not isinstance(ban_ghi, dict):
        return
    for duong in cac_truong:
        cha = ban_ghi
        for k in duong[:-1]:
            cha = cha.get(k) if isinstance(cha, dict) else None
        if isinstance(cha, dict) and cha.get(duong[-1]) is not None:
            cha[duong[-1]] = lam(cha[duong[-1]], loai + "/" + ".".join(duong))


def _ma_hoa_list(ds, cac_truong, loai, k):
    ra = copy.deepcopy(ds)
    for r in ra:
        _duyet(r, cac_truong, loai, lambda v, nc: v if da_ma_hoa(v) else ma_hoa(v, nc, k))
    return ra


def _giai_ma_list(ds, cac_truong, loai, k):
    for r in ds:
        _duyet(r, cac_truong, loai, lambda v, nc: giai_ma(v, nc, k) if da_ma_hoa(v) else v)


def _con_ban_ro(ds, cac_truong, loai):
    thay = []

    def dem(v, nc):
        if not da_ma_hoa(v):
            thay.append(nc)
        return v
    for r in ds:
        _duyet(r, cac_truong, loai, dem)
    return len(thay)


def ma_hoa_db(db, k):
    """Bản sao của db khai báo (đã giải mã) với các trường nhạy cảm được mã hóa, để ghi ra file."""
    return {**db, "khai_bao": _ma_hoa_list(db.get("khai_bao", []), TRUONG_KHAI_BAO, "khai_bao", k)}


def giai_ma_db(db, k):
    """Giải mã tại chỗ db khai báo vừa đọc từ file (trường chưa mã hóa - dữ liệu cũ - giữ nguyên)."""
    _giai_ma_list(db.get("khai_bao", []), TRUONG_KHAI_BAO, "khai_bao", k)
    return db


def ma_hoa_ds(d, k):
    return {**d, "nguoi": _ma_hoa_list(d.get("nguoi", []), TRUONG_DANH_SACH, "danh_sach", k)}


def giai_ma_ds(d, k):
    _giai_ma_list(d.get("nguoi", []), TRUONG_DANH_SACH, "danh_sach", k)
    return d


def so_truong_chua_ma_hoa_db(db):
    return _con_ban_ro(db.get("khai_bao", []), TRUONG_KHAI_BAO, "khai_bao")


def so_truong_chua_ma_hoa_ds(d):
    return _con_ban_ro(d.get("nguoi", []), TRUONG_DANH_SACH, "danh_sach")


def file_co_ban_ma(p):
    try:
        return f'"{TIEN_TO}'.encode() in Path(p).read_bytes()
    except FileNotFoundError:
        return False


# ---------------------------------------------------------------- dòng lệnh

def _main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lenh", choices=["xuat-khoa", "nhap-khoa", "kiem-tra"])
    ap.add_argument("--data", default=str(Path(__file__).resolve().parents[1] / "data"), help="thư mục dữ liệu (mặc định data/)")
    a = ap.parse_args()
    thu_muc = Path(a.data)
    if a.lenh == "xuat-khoa":
        k = khoa(thu_muc, tao_moi=False)
        print("Khóa mã hóa dữ liệu (base64). Cất ở nơi an toàn (két, kho khóa của IT); KHÔNG gửi qua chat/email, KHÔNG để trong repo:")
        print(base64.b64encode(k).decode())
    elif a.lenh == "nhap-khoa":
        p = file_khoa(thu_muc)
        if p.exists():
            sys.exit(f"Đã có khóa ở {p}. Muốn thay thì tự đổi tên file đó trước (dữ liệu mã hóa bằng khóa cũ sẽ không đọc được).")
        v = (getpass.getpass("Dán khóa base64 (không hiện trên màn hình): ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
        try:
            k = base64.b64decode(v, validate=True)
        except ValueError:
            k = b""
        if len(k) != 32:
            sys.exit("Khóa không hợp lệ (cần 32 byte dạng base64).")
        _ghi_file_khoa(p, k)
        print(f"Đã lưu khóa vào {p} (bọc bằng tài khoản Windows hiện tại). Chạy 'kiem-tra' để xác nhận.")
    else:
        k = khoa(thu_muc, tao_moi=False)
        tong = 0
        if (thu_muc / "ksk.db").exists():                  # cơ sở dữ liệu SQLite: đọc bằng chính lớp lưu trữ của server
            import importlib.util
            spec = importlib.util.spec_from_file_location("ksk_server", Path(__file__).resolve().parents[1] / "server.py")
            sv = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(sv)
            sv.DB_FILE = thu_muc / "khai_bao.json"
            nguon = (("ksk.db, bảng khai_bao", sv._doc_kb_tho, giai_ma_db, so_truong_chua_ma_hoa_db),
                     ("ksk.db, bảng danh_sach_kham", sv._doc_ds_tho, giai_ma_ds, so_truong_chua_ma_hoa_ds))
        else:                                               # dữ liệu cũ dạng file JSON
            def tu_file(ten):
                return lambda: json.loads((thu_muc / ten).read_text(encoding="utf-8")) if (thu_muc / ten).exists() else None
            nguon = (("khai_bao.json", tu_file("khai_bao.json"), giai_ma_db, so_truong_chua_ma_hoa_db),
                     ("danh_sach_kham.json", tu_file("danh_sach_kham.json"), giai_ma_ds, so_truong_chua_ma_hoa_ds))
        for ten, doc, giai, dem in nguon:
            d = doc()
            if d is None:
                print(f"{ten}: chưa có")
                continue
            con = dem(d)
            giai(d, k)
            n = len(d.get("khai_bao", d.get("nguoi", [])))
            print(f"{ten}: giải mã được {n} bản ghi" + (f"; còn {con} trường CHƯA mã hóa (chạy server một lần để mã hóa)" if con else ""))
            tong += con
        print("Kết quả: đạt" if not tong else "Kết quả: còn trường chưa mã hóa")
        sys.exit(1 if tong else 0)


if __name__ == "__main__":
    try:
        _main()
    except LoiKhoa as e:
        sys.exit(f"LỖI: {e}")

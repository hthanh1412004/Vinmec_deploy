# -*- coding: utf-8 -*-
"""Máy chủ cho app "Khai báo thông tin khám sức khỏe".

Chạy:  python server.py            (chỉ máy này truy cập: http://127.0.0.1:8000)
       python server.py --dien-thoai     (thêm cổng HTTPS 8443 cho điện thoại / kiosk cùng mạng)
Không mở HTTP (không mã hóa) ra mạng: --host khác 127.0.0.1 bị từ chối, trừ khi thêm --cho-phep-http-lan (chỉ để thử
với dữ liệu giả lập). Dùng thật: --dien-thoai với chứng chỉ do IT cấp (--chung-chi, --khoa-chung-chi), trang quản lý
từ máy khác đặt sau reverse proxy HTTPS (--sau-proxy).

- Giao diện: thư mục web/
- Cấu hình (công ty, danh sách chọn, 22 câu hỏi): data/cau_hinh.json
- Cơ sở dữ liệu: SQLite data/ksk.db — khai báo (mã KS-0001, KS-0002, ...), danh sách khám, xác nhận, nhật ký...;
  các trường nhạy cảm được mã hóa AES-256-GCM, khóa ở data/khoa_du_lieu.bin (xem tools/ma_hoa_du_lieu.py).
  Lần đầu chạy tự nhập dữ liệu từ các file JSON cũ (data/khai_bao.json...) rồi chuyển chúng vào data/da_chuyen_sang_csdl/.
- Địa chỉ Tỉnh/Phường-xã: đọc từ mapping địa chỉ/du-lieu/tat-ca.csv (34 tỉnh, 3.321 xã sau sáp nhập 2025)

- Trang quản lý cho công ty khách hàng: http://127.0.0.1:8000/quan-ly (đăng nhập bằng tài khoản do tools/tao_tai_khoan.py tạo,
  lưu ở data/tai_khoan.json — chỉ chứa mã băm mật khẩu)
  Tài khoản BỆNH VIỆN: chọn công ty + ngày đăng ký, xuất file Excel cho RPA (lưu vào web bung/<hôm nay>/ hoặc thư mục tự chọn);
  mặc định chỉ đăng nhập được trên chính máy chạy server.
- Điện thoại cùng mạng: python server.py --dien-thoai  (thêm cổng HTTPS 8443 + mã ghép đôi, chỉ có trang khai báo)
- Trang bệnh viện: tìm theo mã khai báo, nhận mã vạch do điện thoại quét (mã ghép riêng cho điện thoại quét),
  in phiếu khám bằng form của In_Phieu (lưu web bung/<hôm nay>/phieu_in/ rồi mở trong Word).
- Nút "Tạo danh sách" (bệnh viện, chỉ trên máy chạy server): mở tools/rpa_web.py để điền thẳng vào OH đang mở.
- Kiosk tự phục vụ /kiosk: khách quét mã vạch, xem thông tin chính, tự in trang 1 của phiếu khám (danh mục phòng khám).
  Trên máy chạy server: http://127.0.0.1:8000/kiosk ; máy kiosk khác (cần --dien-thoai): đường dẫn kiosk in khi khởi động.
- Mô phỏng quầy tự in /user (chỉ máy chạy server): màn hình 1 = hình từ camera điện thoại (làm máy quét),
  màn hình 2 = kiosk; máy chủ đọc mã vạch trong khung hình rồi đưa sang kiosk.
- Khách lẻ khám tổng quát (cần --dien-thoai): /quay hiện mã QR động (token dùng 1 lần) → khách tự khai trên điện thoại
  (mã KL-xxxx) → lễ tân duyệt ở tab "Khách lẻ chờ duyệt" → RPA nhập OH từng khách → kiosk in phiếu.

Cần Python 3 và thư viện cryptography (mã hóa dữ liệu, HTTPS); in phiếu, đọc mã vạch cần thêm thư viện (xem README).
"""
import argparse
import base64
import csv
import hashlib
import importlib.util
import hmac
import io
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
import unicodedata
import webbrowser
import zipfile
from datetime import date, datetime, timedelta, timezone
from http.cookies import SimpleCookie
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
DATA = Path(os.environ.get("KSK_DATA_DIR", str(BASE / "data"))).resolve()
CFG_FILE = Path(os.environ.get("KSK_CONFIG_FILE", str(BASE / "data" / "cau_hinh.json"))).resolve()
DB_FILE = DATA / "khai_bao.json"
_ADDR_REL = Path("mapping địa chỉ") / "du-lieu" / "tat-ca.csv"
# Ưu tiên bản nằm trong prototype_app (chạy độc lập); nếu thiếu thì dùng bản ở thư mục cha của repo.
ADDR_CSV = next((p for p in (BASE / _ADDR_REL, BASE.parent / _ADDR_REL) if p.exists()), BASE / _ADDR_REL)

MAX_BODY = 256 * 1024
MAX_ANH = 3 * 1024 * 1024        # ảnh camera gửi lên để đọc mã vạch
DB_LOCK = threading.Lock()

mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("text/javascript", ".js")  # Windows có thể trả text/plain
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/json; charset=utf-8", ".json")


# ---------------------------------------------------------------- dữ liệu

def doc_cau_hinh():
    with open(CFG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    if os.environ.get("KSK_PUBLIC_URL"):
        cfg["dia_chi_cong_khai"] = os.environ["KSK_PUBLIC_URL"].rstrip("/")
    return cfg


_addr_cache = {"mtime": None, "data": {}}


def doc_dia_chi():
    """{tỉnh: [xã, ...]} từ file CSV; nạp lại khi file đổi."""
    mtime = ADDR_CSV.stat().st_mtime
    if _addr_cache["mtime"] != mtime:
        tmp = {}
        with open(ADDR_CSV, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                tinh, xa = r["tinh_moi"].strip(), r["xa_moi"].strip()
                if tinh and xa:
                    tmp.setdefault(tinh, set()).add(xa)
        _addr_cache["data"] = {t: sorted(x) for t, x in sorted(tmp.items())}
        _addr_cache["mtime"] = mtime
    return _addr_cache["data"]


# Các trường nhạy cảm (ngày sinh, SĐT, CCCD, địa chỉ, dân tộc, tiền sử bệnh...) được mã hóa AES-256-GCM trong file;
# trong bộ nhớ luôn là dạng thường. Khóa: file khoa_du_lieu.bin cạnh file dữ liệu (Windows DPAPI) hoặc biến môi trường
# KSK_KHOA_DU_LIEU. Chi tiết, sao lưu / khôi phục khóa: tools/ma_hoa_du_lieu.py.
_mod = {}


def mo_dun_ma_hoa():
    if "ma_hoa" not in _mod:
        spec = importlib.util.spec_from_file_location("ksk_ma_hoa_du_lieu", BASE / "tools" / "ma_hoa_du_lieu.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _mod["ma_hoa"] = m
    return _mod["ma_hoa"]


def khoa_du_lieu():
    return mo_dun_ma_hoa().khoa(DB_FILE.parent)


# ---------------------------------------------------------------- cơ sở dữ liệu SQLite
# Toàn bộ dữ liệu nghiệp vụ và nhật ký nằm trong MỘT file SQLite (mặc định data/ksk.db): khai báo, danh sách khám do công
# ty nhập, xác nhận + gói khám, khách báo sai ở kiosk, hộp thư Zalo giả lập, nhật ký (xuất, đưa vào OH, sửa, đăng nhập,
# kiosk, xác nhận), các lượt đưa vào OH (giá trị đã điền, kết quả, ds lỗi, nhật ký thay đổi trước/sau của RPA) và thông
# tin chung (số đếm mã KS, khóa tạo mã khám). Lần đầu mở file mới: tự nhập dữ liệu từ các file
# JSON/JSONL cũ rồi chuyển các file đó vào thư mục da_chuyen_sang_csdl/ (để đối chiếu; không còn được đọc).
# Vẫn là file riêng: cấu hình (cau_hinh.json), tài khoản (tai_khoan.json), mã ghép kiosk (kiosk.json), chứng chỉ, khóa mã hóa.
# Mỗi lần dùng mở một kết nối ngắn (an toàn khi nhiều luồng), chế độ WAL; ghi trong giao dịch (lỗi giữa chừng thì không ghi gì).

CSDL_LOCK = threading.Lock()
_CSDL_SAN_SANG = set()
CSDL_SCHEMA = """
CREATE TABLE IF NOT EXISTS thong_tin (
    khoa      TEXT PRIMARY KEY,
    gia_tri   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS khai_bao (           -- một dòng = một bản khai (mã đăng ký KS-xxxx)
    ma                TEXT PRIMARY KEY,
    thu_tu            INTEGER NOT NULL,
    thoi_gian_gui     TEXT,
    dot_kham          TEXT,
    cong_ty_ma        TEXT,
    cong_ty_ten       TEXT,
    dong_y            INTEGER,
    ho_ten            TEXT,
    gioi_tinh         TEXT,
    tuoi              INTEGER,
    ngay_sinh         TEXT,                     -- JSON, mã hóa
    so_dien_thoai     TEXT,                     -- JSON, mã hóa
    giay_to           TEXT,                     -- JSON, mã hóa: CCCD, ngày cấp, nơi cấp, thường trú
    bo_sung           TEXT,                     -- JSON, mã hóa: dân tộc, nghề nghiệp, nơi ở hiện tại
    tien_su_gia_dinh  TEXT,                     -- JSON, mã hóa
    tien_su_ban_than  TEXT,                     -- JSON, mã hóa
    ma_kham           TEXT,
    so_lan_gui        INTEGER,
    sua_lan_cuoi      TEXT,                     -- JSON: lúc nào, tài khoản nào
    khac              TEXT                      -- JSON: trường khác (nếu có)
);
CREATE INDEX IF NOT EXISTS ix_khai_bao_cong_ty ON khai_bao (cong_ty_ma, thoi_gian_gui);
CREATE INDEX IF NOT EXISTS ix_khai_bao_ma_kham ON khai_bao (ma_kham);
CREATE TABLE IF NOT EXISTS danh_sach_kham (     -- người công ty nhập + mã khám riêng
    stt        INTEGER PRIMARY KEY,
    id         TEXT,
    cong_ty    TEXT,
    dot        TEXT,
    ho_ten     TEXT,
    gioi_tinh  TEXT,
    ngay_sinh  TEXT,                            -- JSON, mã hóa
    sdt        TEXT,                            -- JSON, mã hóa
    ma         TEXT,
    chuoi      TEXT,
    ma_dk      TEXT,
    them_luc   TEXT,
    them_boi   TEXT,
    zalo       TEXT,                            -- JSON: trạng thái gửi tin mời
    khac       TEXT
);
CREATE INDEX IF NOT EXISTS ix_ds_ma ON danh_sach_kham (ma);
CREATE INDEX IF NOT EXISTS ix_ds_cong_ty ON danh_sach_kham (cong_ty, dot);
CREATE TABLE IF NOT EXISTS xac_nhan (           -- công ty xác nhận / loại + gói khám
    ma          TEXT PRIMARY KEY,
    trang_thai  TEXT NOT NULL,
    goi         TEXT,
    cong_ty     TEXT,
    tai_khoan   TEXT,
    thoi_gian   TEXT
);
CREATE TABLE IF NOT EXISTS bao_sai (            -- khách báo thông tin chưa đúng ở kiosk
    ma   TEXT PRIMARY KEY,
    luc  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS zalo_tin (           -- hộp thư Zalo giả lập
    stt      INTEGER PRIMARY KEY AUTOINCREMENT,
    id       TEXT,
    sdt      TEXT,                                -- đã che (033****678)
    luc      TEXT,
    du_lieu  TEXT NOT NULL                        -- JSON, mã hóa (có số điện thoại, họ tên trong nội dung tin)
);
CREATE TABLE IF NOT EXISTS nhat_ky (            -- loai: xuat | oh | sua | dang_nhap | kiosk | xac_nhan (không chứa CCCD, tiền sử bệnh)
    stt        INTEGER PRIMARY KEY AUTOINCREMENT,
    loai       TEXT NOT NULL,
    thoi_gian  TEXT,
    ma         TEXT,
    tai_khoan  TEXT,
    du_lieu    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_nhat_ky_loai_ma ON nhat_ky (loai, ma);
CREATE TABLE IF NOT EXISTS oh_lan (             -- mỗi lần bấm "Tạo danh sách" (một lượt RPA đưa vào OH)
    lan_id        TEXT PRIMARY KEY,
    ten_lan       TEXT,                         -- DS_app_OH_<ngày>_<giờ>.xlsx (tên lượt, không có file này)
    ngay_dang_ky  TEXT,
    tai_khoan     TEXT,
    bat_dau       TEXT,
    ket_thuc      TEXT,
    trang_thai    TEXT,                         -- dang_noi | dang_chay | xong | loi | khong_noi_duoc
    thong_bao     TEXT,
    so_nguoi      INTEGER
);
CREATE TABLE IF NOT EXISTS oh_dong (            -- từng người trong một lượt: giá trị đã điền vào OH, kết quả, lý do lỗi (= ds lỗi)
    stt           INTEGER PRIMARY KEY AUTOINCREMENT,
    lan_id        TEXT,                         -- NULL: nhập từ file ds lỗi cũ (xem cột nguon)
    nguon         TEXT,
    ma            TEXT,                         -- mã khai báo KS-xxxx
    dong          INTEGER,                      -- số dòng trong lượt (như dòng Excel)
    ho_ten        TEXT,
    cong_ty       TEXT,
    du_lieu_gui   TEXT,                         -- JSON, mã hóa: đúng các cột đã gửi cho RPA điền vào OH
    ket_qua       TEXT,                         -- cho | dang | tao | cap_nhat | khong_doi | can_dien | loi | dung
    pid           TEXT,
    ma_loi        TEXT,
    nhom_loi      TEXT,
    ly_do         TEXT,                         -- JSON, mã hóa: trạng thái / lý do RPA báo (có thể chứa địa chỉ)
    cap_nhat_luc  TEXT
);
CREATE INDEX IF NOT EXISTS ix_oh_dong_lan ON oh_dong (lan_id, dong);
CREATE INDEX IF NOT EXISTS ix_oh_dong_ma ON oh_dong (ma);
CREATE TABLE IF NOT EXISTS oh_thay_doi (        -- nhật ký thay đổi của RPA trên OH: giá trị trước / sau của từng hồ sơ
    stt           INTEGER PRIMARY KEY AUTOINCREMENT,
    lan_id        TEXT,
    nguon         TEXT,
    ma            TEXT,
    dong          INTEGER,
    pid           TEXT,
    hanh_dong     TEXT,                         -- tạo | cập nhật | giữ ...
    thoi_gian     TEXT,
    du_lieu       TEXT NOT NULL                 -- JSON, mã hóa: before, after, expected, manual
);
CREATE INDEX IF NOT EXISTS ix_oh_thay_doi_lan ON oh_thay_doi (lan_id);
CREATE INDEX IF NOT EXISTS ix_oh_thay_doi_ma ON oh_thay_doi (ma);
"""


def csdl_file():
    """File SQLite: --db trỏ thẳng file .db, hoặc ksk.db cạnh file khai báo JSON cũ (mặc định data/ksk.db)."""
    return DB_FILE if DB_FILE.suffix.lower() in (".db", ".sqlite", ".sqlite3") else DB_FILE.with_name("ksk.db")


class _KetNoi:
    def __enter__(self):
        f = csdl_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(f), timeout=15)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA busy_timeout = 15000")
        if f not in _CSDL_SAN_SANG:
            with CSDL_LOCK:
                if f not in _CSDL_SAN_SANG:
                    _khoi_tao_csdl(self.con, f)
                    _CSDL_SAN_SANG.add(f)
        return self.con

    def __exit__(self, loai, *_):
        try:
            if loai is None:
                self.con.commit()
            else:
                self.con.rollback()
        finally:
            self.con.close()
        return False


def csdl():
    """with csdl() as con: ...  — một giao dịch: hết khối thì lưu, có lỗi thì bỏ hết."""
    if os.environ.get("DATABASE_URL"):
        raise sqlite3.DatabaseError("Đường ghi SQLite không được phép khi DATABASE_URL đang bật.")
    return _KetNoi()


def _j(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def tt_doc(con, khoa, mac_dinh=None):
    h = con.execute("SELECT gia_tri FROM thong_tin WHERE khoa = ?", (khoa,)).fetchone()
    return json.loads(h[0]) if h else mac_dinh


def tt_ghi(con, khoa, gia_tri):
    con.execute("INSERT INTO thong_tin (khoa, gia_tri) VALUES (?, ?) ON CONFLICT(khoa) DO UPDATE SET gia_tri = excluded.gia_tri",
                (khoa, _j(gia_tri)))


# ---- bản khai <-> dòng bảng khai_bao (giữ nguyên cấu trúc bản ghi mà phần còn lại của server dùng)
_KB_LE_THUONG = ("loai_khach", "doi_tuong", "goi_kham", "trang_thai")          # khách lẻ (bản khách đoàn: các cột này để trống)
_KB_LE_JSON = ("noi_lam_viec_hoc_tap", "nguoi_giam_ho", "xu_ly")
_KB_THUONG = ("ma", "thoi_gian_gui", "dot_kham", "ma_kham", "so_lan_gui") + _KB_LE_THUONG
_KB_JSON = ("giay_to", "bo_sung", "tien_su_gia_dinh", "tien_su_ban_than", "sua_lan_cuoi") + _KB_LE_JSON
_KB_CN_THUONG, _KB_CN_JSON = ("ho_ten", "gioi_tinh", "tuoi"), ("ngay_sinh", "so_dien_thoai")
_KB_COT = ("ma", "thu_tu", "thoi_gian_gui", "dot_kham", "cong_ty_ma", "cong_ty_ten", "dong_y", "ho_ten", "gioi_tinh", "tuoi",
           "ngay_sinh", "so_dien_thoai", "giay_to", "bo_sung", "tien_su_gia_dinh", "tien_su_ban_than", "ma_kham", "so_lan_gui",
           "sua_lan_cuoi", "khac") + _KB_LE_THUONG + _KB_LE_JSON
# Cột thêm sau (CSDL tạo trước khi có khách lẻ được bổ sung lúc mở): bảng -> [(cột, kiểu)]
_COT_THEM = {"khai_bao": [(c, "TEXT") for c in _KB_LE_THUONG + _KB_LE_JSON],   # nơi làm việc, người giám hộ: JSON mã hóa; xu_ly: JSON
             "oh_lan": [("loai_khach", "TEXT")], "oh_thay_doi": [("loai_khach", "TEXT")]}


def _kb_sang_dong(r):
    cn = r.get("ca_nhan") if isinstance(r.get("ca_nhan"), dict) else {}
    ct = r.get("cong_ty") if isinstance(r.get("cong_ty"), dict) else None
    d = {k: r.get(k) for k in _KB_THUONG}
    d.update({k: (_j(r[k]) if k in r else None) for k in _KB_JSON})
    d.update({k: cn.get(k) for k in _KB_CN_THUONG})
    d.update({k: (_j(cn[k]) if k in cn else None) for k in _KB_CN_JSON})
    d["cong_ty_ma"], d["cong_ty_ten"] = (ct.get("ma"), ct.get("ten")) if ct else (None, None)
    d["dong_y"] = None if "dong_y_su_dung_thong_tin" not in r else int(bool(r["dong_y_su_dung_thong_tin"]))
    biet = set(_KB_THUONG) | set(_KB_JSON) | {"cong_ty", "ca_nhan", "dong_y_su_dung_thong_tin"}
    khac = {k: v for k, v in r.items() if k not in biet}
    if "ca_nhan" not in r:
        khac["_khong_ca_nhan"] = True
    if any(k not in _KB_CN_THUONG + _KB_CN_JSON for k in cn):
        khac["_ca_nhan"] = {k: v for k, v in cn.items() if k not in _KB_CN_THUONG + _KB_CN_JSON}
    if ct and any(k not in ("ma", "ten") for k in ct):
        khac["_cong_ty"] = {k: v for k, v in ct.items() if k not in ("ma", "ten")}
    d["khac"] = _j(khac) if khac else None
    return d


def _dong_sang_kb(h):
    khac = json.loads(h["khac"]) if h["khac"] else {}
    r = {"ma": h["ma"]}
    for k in ("thoi_gian_gui", "dot_kham"):
        if h[k] is not None:
            r[k] = h[k]
    if h["cong_ty_ma"] is not None or h["cong_ty_ten"] is not None:
        r["cong_ty"] = {"ma": h["cong_ty_ma"], "ten": h["cong_ty_ten"], **khac.pop("_cong_ty", {})}
    if h["dong_y"] is not None:
        r["dong_y_su_dung_thong_tin"] = bool(h["dong_y"])
    cn = {}
    for k in ("ho_ten", "gioi_tinh", "ngay_sinh", "tuoi", "so_dien_thoai"):
        if h[k] is not None:
            cn[k] = json.loads(h[k]) if k in _KB_CN_JSON else h[k]
    cn.update(khac.pop("_ca_nhan", {}))
    if not khac.pop("_khong_ca_nhan", False):
        r["ca_nhan"] = cn
    for k in ("giay_to", "bo_sung", "tien_su_gia_dinh", "tien_su_ban_than"):
        if h[k] is not None:
            r[k] = json.loads(h[k])
    for k in ("ma_kham", "so_lan_gui") + _KB_LE_THUONG:
        if h[k] is not None:
            r[k] = h[k]
    for k in ("sua_lan_cuoi",) + _KB_LE_JSON:
        if h[k] is not None:
            r[k] = json.loads(h[k])
    r.update(khac)
    return r


def _kb_ghi_dong(con, r, thu_tu=None):
    d = _kb_sang_dong(r)
    if thu_tu is None:                                     # giữ vị trí cũ; bản mới thì nằm cuối
        thu_tu = con.execute("SELECT COALESCE((SELECT thu_tu FROM khai_bao WHERE ma = ?), "
                             "(SELECT COALESCE(MAX(thu_tu), -1) + 1 FROM khai_bao))", (d["ma"],)).fetchone()[0]
    d["thu_tu"] = thu_tu
    con.execute(f"INSERT INTO khai_bao ({', '.join(_KB_COT)}) VALUES ({', '.join('?' * len(_KB_COT))}) "
                f"ON CONFLICT(ma) DO UPDATE SET {', '.join(f'{c} = excluded.{c}' for c in _KB_COT if c != 'ma')}",
                [d[c] for c in _KB_COT])


def _doc_kb_tho():
    """Bảng khai_bao như lưu trên đĩa (trường nhạy cảm còn mã hóa)."""
    with csdl() as con:
        dong = con.execute("SELECT * FROM khai_bao ORDER BY thu_tu, rowid").fetchall()
        so = tt_doc(con, "so_tiep_theo", 1)
    return {"phien_ban": 1, "so_tiep_theo": so, "khai_bao": [_dong_sang_kb(h) for h in dong]}


def doc_db():
    return mo_dun_ma_hoa().giai_ma_db(_doc_kb_tho(), khoa_du_lieu())


def ghi_db(db):
    """Ghi lại TOÀN BỘ bảng khai_bao theo db (mã hóa trường nhạy cảm; xóa bản không còn trong db) trong một giao dịch."""
    luu = mo_dun_ma_hoa().ma_hoa_db(db, khoa_du_lieu())
    with csdl() as con:
        con.execute("CREATE TEMP TABLE IF NOT EXISTS _giu (ma TEXT PRIMARY KEY)")
        con.execute("DELETE FROM _giu")
        con.executemany("INSERT OR IGNORE INTO _giu (ma) VALUES (?)", [(r.get("ma"),) for r in luu["khai_bao"]])
        con.execute("DELETE FROM khai_bao WHERE ma NOT IN (SELECT ma FROM _giu)")
        for i, r in enumerate(luu["khai_bao"]):
            _kb_ghi_dong(con, r, i)
        tt_ghi(con, "so_tiep_theo", int(db.get("so_tiep_theo", 1)))


def ghi_ban_ghi(rec, so_tiep_theo=None, khoa_dem="so_tiep_theo"):
    """Thêm hoặc cập nhật MỘT bản khai (theo rec["ma"]); so_tiep_theo: số đếm mã mới (khi thêm bản mới) — mã KS dùng
    "so_tiep_theo", mã khách lẻ KL dùng "so_tiep_theo_le"."""
    r = mo_dun_ma_hoa().ma_hoa_db({"khai_bao": [rec]}, khoa_du_lieu())["khai_bao"][0]
    with csdl() as con:
        _kb_ghi_dong(con, r)
        if so_tiep_theo is not None:
            tt_ghi(con, khoa_dem, int(so_tiep_theo))


def doc_ban_ghi(ma):
    """Một bản khai (đã giải mã) theo mã, hoặc None — không đọc cả bảng."""
    with csdl() as con:
        h = con.execute("SELECT * FROM khai_bao WHERE ma = ?", (ma,)).fetchone()
    if not h:
        return None
    return mo_dun_ma_hoa().giai_ma_db({"khai_bao": [_dong_sang_kb(h)]}, khoa_du_lieu())["khai_bao"][0]


# ---- danh sách khám
_DS_THUONG = ("id", "cong_ty", "dot", "ho_ten", "gioi_tinh", "ma", "chuoi", "ma_dk", "them_luc", "them_boi")
_DS_JSON = ("ngay_sinh", "sdt", "zalo")


def _ds_ghi_tat_ca(con, nguoi):
    con.execute("DELETE FROM danh_sach_kham")
    cot = _DS_THUONG + _DS_JSON + ("khac",)
    hang = []
    for p in nguoi:
        khac = {k: v for k, v in p.items() if k not in cot}
        hang.append([p.get(k) for k in _DS_THUONG] + [(_j(p[k]) if k in p else None) for k in _DS_JSON] + [_j(khac) if khac else None])
    con.executemany(f"INSERT INTO danh_sach_kham ({', '.join(cot)}) VALUES ({', '.join('?' * len(cot))})", hang)


def _dong_sang_nguoi(h):
    p = {k: h[k] for k in _DS_THUONG if h[k] is not None}
    p.update({k: json.loads(h[k]) for k in _DS_JSON if h[k] is not None})
    if h["khac"]:
        p.update(json.loads(h["khac"]))
    return p


def _doc_ds_tho():
    with csdl() as con:
        nguoi = [_dong_sang_nguoi(h) for h in con.execute("SELECT * FROM danh_sach_kham ORDER BY stt")]
        khoa = tt_doc(con, "khoa_ma_kham")
        if not khoa:                                       # khóa bí mật tạo mã khám: tạo một lần, lưu lại ngay
            khoa = secrets.token_hex(32)
            tt_ghi(con, "khoa_ma_kham", khoa)
    return {"nguoi": nguoi, "khoa": khoa}


# ---- hộp thư Zalo giả lập (tin có số điện thoại, họ tên: mã hóa cả tin)
def _zalo_dong(tin):
    return (tin.get("id"), che_sdt(tin.get("sdt")), tin.get("luc"), _j(mo_dun_ma_hoa().ma_hoa(tin, "zalo_tin", khoa_du_lieu())))


# ---- nhật ký
def ghi_nhat_ky(loai, dong, con=None):
    """Thêm một dòng nhật ký loại `loai` (xuat | oh | sua | dang_nhap | kiosk | xac_nhan)."""
    gia_tri = (loai, dong.get("thoi_gian") or dong.get("luc"), dong.get("ma"), dong.get("tai_khoan") or dong.get("ten"), _j(dong))
    sql = "INSERT INTO nhat_ky (loai, thoi_gian, ma, tai_khoan, du_lieu) VALUES (?, ?, ?, ?, ?)"
    if con is not None:
        con.execute(sql, gia_tri)
    else:
        with csdl() as c:
            c.execute(sql, gia_tri)


def doc_nhat_ky(loai, ma=None):
    """Các dòng nhật ký loại `loai` (của một mã nếu có), cũ trước mới sau."""
    with csdl() as con:
        if ma is None:
            dong = con.execute("SELECT du_lieu FROM nhat_ky WHERE loai = ? ORDER BY stt", (loai,)).fetchall()
        else:
            dong = con.execute("SELECT du_lieu FROM nhat_ky WHERE loai = ? AND ma = ? ORDER BY stt", (loai, ma)).fetchall()
    return [json.loads(h[0]) for h in dong]


# ---- lượt đưa vào OH: giá trị đã điền, kết quả từng người (ds lỗi), nhật ký thay đổi trước / sau của RPA
def _mh(v, ngu_canh):
    return _j(mo_dun_ma_hoa().ma_hoa(v, ngu_canh, khoa_du_lieu()))


def _gm(s, ngu_canh):
    if s is None:
        return None
    v = json.loads(s)
    mh = mo_dun_ma_hoa()
    return mh.giai_ma(v, ngu_canh, khoa_du_lieu()) if mh.da_ma_hoa(v) else v


def _gio():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _ten_tu_cot(v):
    """Họ tên từ các cột gửi cho RPA (Họ = Last, Đệm = Middle, Tên = Given)."""
    return " ".join(x for x in (v.get("Patient Last Name"), v.get("Patient Middle Name"), v.get("Patient Given Name")) if x)


def oh_ghi_lan_moi(luot, ten_lan, gui_di):
    """Lưu lượt vừa bắt đầu: mỗi người một dòng oh_dong (giá trị sẽ điền vào OH, mã hóa); người không gửi được cũng ghi."""
    gia_tri = {g["ma"]: g for g in gui_di}
    with csdl() as con:
        con.execute("INSERT INTO oh_lan (lan_id, ten_lan, ngay_dang_ky, tai_khoan, bat_dau, trang_thai, thong_bao, so_nguoi, loai_khach) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (luot["id"], ten_lan, luot["ngay"], luot["tai_khoan"], luot["bat_dau"],
                                                            luot["trang_thai"], "", len(luot["dong"]), luot.get("loai_khach")))
        for d in luot["dong"]:
            g = gia_tri.get(d["ma"])
            ly_do = d.get("chi_tiet") or ""
            ma, nhom = ma_loi(ly_do) if d["loai"] == "loi" else (None, None)
            con.execute("INSERT INTO oh_dong (lan_id, nguon, ma, dong, ho_ten, cong_ty, du_lieu_gui, ket_qua, ma_loi, nhom_loi, ly_do, cap_nhat_luc) "
                        "VALUES (?, 'web', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (luot["id"], d["ma"], g["line"] if g else None, d.get("ho_ten"), d.get("cong_ty"),
                         _mh(g["values"], "oh_dong/du_lieu_gui") if g else None, d["loai"], ma, nhom,
                         _mh(ly_do, "oh_dong/ly_do") if ly_do else None, luot["bat_dau"]))


def oh_cap_nhat_dong(lan_id, ma, loai, chu):
    m = re.search(r"PID (\w+)", chu or "")
    ma_l, nhom = ma_loi(re.sub(r"^(Lỗi|Cần điền tay) · ", "", chu)) if loai in ("loi", "can_dien") else (None, None)
    with csdl() as con:
        con.execute("UPDATE oh_dong SET ket_qua = ?, pid = COALESCE(?, pid), ma_loi = ?, nhom_loi = ?, ly_do = ?, cap_nhat_luc = ? "
                    "WHERE lan_id = ? AND ma = ?", (loai, m.group(1) if m else None, ma_l, nhom,
                                                    _mh(chu, "oh_dong/ly_do") if chu else None, _gio(), lan_id, ma))


def oh_ghi_thay_doi(lan_id, ma, entry, nguon="web", con=None, loai_khach=None):
    gia_tri = (lan_id, nguon, ma, entry.get("line"), entry.get("pid"), entry.get("action"), entry.get("at") or _gio(),
               _mh(entry, "oh_thay_doi/du_lieu"), loai_khach)
    sql = ("INSERT INTO oh_thay_doi (lan_id, nguon, ma, dong, pid, hanh_dong, thoi_gian, du_lieu, loai_khach) "
           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")
    if con is not None:
        con.execute(sql, gia_tri)
    else:
        with csdl() as c:
            c.execute(sql, gia_tri)


def oh_ket_thuc_lan(lan_id, trang_thai, thong_bao="", dung_cac_dong=False):
    with csdl() as con:
        con.execute("UPDATE oh_lan SET trang_thai = ?, thong_bao = ?, ket_thuc = ? WHERE lan_id = ?",
                    (trang_thai, thong_bao, None if trang_thai == "dang_chay" else _gio(), lan_id))
        if dung_cac_dong:                          # người chưa xử lý xong khi lượt kết thúc
            con.execute("UPDATE oh_dong SET ket_qua = 'dung', ly_do = ?, cap_nhat_luc = ? WHERE lan_id = ? AND ket_qua IN ('cho', 'dang')",
                        (_mh("Chưa xử lý xong", "oh_dong/ly_do"), _gio(), lan_id))


def doc_oh_lan(lan_id=None):
    with csdl() as con:
        if lan_id:
            return [dict(h) for h in con.execute("SELECT * FROM oh_lan WHERE lan_id = ?", (lan_id,))]
        return [dict(h) for h in con.execute("SELECT * FROM oh_lan ORDER BY bat_dau")]


def doc_oh_dong(lan_id=None, ma=None):
    """Các dòng oh_dong (đã giải mã du_lieu_gui, ly_do) của một lượt và/hoặc một mã khai báo."""
    dk, ts = [], []
    if lan_id is not None:
        dk.append("lan_id = ?")
        ts.append(lan_id)
    if ma is not None:
        dk.append("ma = ?")
        ts.append(ma)
    with csdl() as con:
        dong = [dict(h) for h in con.execute("SELECT * FROM oh_dong" + (" WHERE " + " AND ".join(dk) if dk else "") + " ORDER BY stt", ts)]
    for d in dong:
        d["du_lieu_gui"] = _gm(d["du_lieu_gui"], "oh_dong/du_lieu_gui")
        d["ly_do"] = _gm(d["ly_do"], "oh_dong/ly_do")
    return dong


def doc_oh_thay_doi(lan_id=None, ma=None, ngay=None):
    """Nhật ký thay đổi (giải mã) theo lượt / mã khai báo / ngày (YYYY-MM-DD theo giờ ghi)."""
    dk, ts = [], []
    for cot, gt in (("lan_id", lan_id), ("ma", ma)):
        if gt is not None:
            dk.append(f"{cot} = ?")
            ts.append(gt)
    if ngay:
        dk.append("substr(thoi_gian, 1, 10) = ?")
        ts.append(ngay)
    with csdl() as con:
        dong = [dict(h) for h in con.execute("SELECT * FROM oh_thay_doi" + (" WHERE " + " AND ".join(dk) if dk else "") + " ORDER BY stt", ts)]
    for d in dong:
        d["du_lieu"] = _gm(d["du_lieu"], "oh_thay_doi/du_lieu")
    return dong


def nhap_file_rpa_cu():
    """Nhập các file RPA đã ghi ra web bung/<ngày>/ trước đây (nhat_ky_thay_doi.jsonl, ds lỗi*.xlsx) vào CSDL rồi cất cả
    các file đó (kèm bao_cao_thay_doi.xlsx) vào <thư mục CSDL>/da_chuyen_sang_csdl/web bung/<ngày>/. Gọi lúc khởi động server.
    Chỉ làm khi web bung đúng là của CSDL này (mặc định, hoặc cùng thư mục cha như khi kiểm thử)."""
    goc = csdl_file().resolve().parent
    if not WEB_BUNG.is_dir() or not (WEB_BUNG.resolve() == (BASE / "web bung").resolve() and goc == DATA.resolve()
                                     or WEB_BUNG.resolve().parent == goc):
        return
    pid_ma = {}
    for j in doc_nhat_ky("oh"):
        if j.get("pid"):
            pid_ma.setdefault(j["pid"], set()).add(j.get("ma"))
    cat_goc = goc / "da_chuyen_sang_csdl" / WEB_BUNG.name
    so_file = so_td = so_loi = 0
    for thu_muc in sorted(x for x in WEB_BUNG.iterdir() if x.is_dir()):
        for f in sorted(x for x in thu_muc.iterdir() if x.is_file()):
            loai = ("td" if f.name == "nhat_ky_thay_doi.jsonl" else "bc" if f.name == "bao_cao_thay_doi.xlsx"
                    else "loi" if f.name.startswith("ds lỗi") and f.suffix.lower() == ".xlsx" else None)
            if not loai:
                continue
            dich = cat_goc / thu_muc.name / f.name
            dich.parent.mkdir(parents=True, exist_ok=True)
            if dich.exists():
                dich = dich.with_name(f"{f.stem}_{datetime.now():%Y%m%d%H%M%S}{f.suffix}")
            try:
                os.replace(f, dich)                 # cất trước: lỗi khi nhập cũng không nhập trùng lần sau
            except OSError as e:
                sys.stderr.write(f"Chưa nhập được {f} (file đang mở?): {e}\n")
                continue
            so_file += 1
            nguon = f"{thu_muc.name}/{f.name}"
            try:
                with csdl() as con:
                    if loai == "td":
                        for e in _doc_jsonl_cu(dich):
                            ds_ma = pid_ma.get(e.get("pid")) or set()
                            oh_ghi_thay_doi(None, next(iter(ds_ma)) if len(ds_ma) == 1 else None, e, nguon + " · " + str(e.get("file", "")), con)
                            so_td += 1
                    elif loai == "loi":
                        from openpyxl import load_workbook
                        wb = load_workbook(dich, read_only=True)
                        hang = [[("" if c is None else str(c)) for c in r] for r in wb.active.iter_rows(values_only=True)]
                        wb.close()
                        if not hang:
                            continue
                        tieu_de = hang[0]
                        for r in hang[1:]:
                            if not any(r):
                                continue
                            v = dict(zip(tieu_de[2:], r[2:]))
                            ly_do = r[1] if len(r) > 1 else ""
                            ma, nhom = ma_loi(ly_do)
                            con.execute("INSERT INTO oh_dong (lan_id, nguon, ma, dong, ho_ten, cong_ty, du_lieu_gui, ket_qua, ma_loi, nhom_loi, ly_do, "
                                        "cap_nhat_luc) VALUES (NULL, ?, ?, ?, ?, ?, ?, 'loi', ?, ?, ?, ?)",
                                        (nguon, v.get("Mã khai báo (app)") or None, int(r[0]) if str(r[0]).isdigit() else None, _ten_tu_cot(v),
                                         v.get("Policy Name"), _mh(v, "oh_dong/du_lieu_gui"), ma, nhom, _mh(ly_do, "oh_dong/ly_do"),
                                         datetime.fromtimestamp(dich.stat().st_mtime).astimezone().isoformat(timespec="seconds")))
                            so_loi += 1
            except Exception as e:                  # noqa: BLE001 — file đã cất, không mất; báo để xử lý tay
                sys.stderr.write(f"Đã cất {nguon} nhưng chưa nhập được vào CSDL: {e}\n")
    if so_file:
        print(f"Đã nhập file RPA cũ vào CSDL: {so_td} dòng nhật ký thay đổi, {so_loi} dòng ds lỗi; {so_file} file cất vào {cat_goc}.")


# ---- nhập dữ liệu từ file JSON / JSONL cũ (chỉ một lần, khi file SQLite vừa được tạo)
def _doc_json_cu(f, mac_dinh):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return mac_dinh


def _doc_jsonl_cu(f):
    try:
        with open(f, encoding="utf-8") as fh:
            out = []
            for dong in fh:
                try:
                    j = json.loads(dong)
                except ValueError:
                    continue
                if isinstance(j, dict):
                    out.append(j)
            return out
    except FileNotFoundError:
        return []


def file_du_lieu_cu():
    """[(loại, đường dẫn)] các file JSON / JSONL trước khi có cơ sở dữ liệu. Chỉ lấy file nằm CÙNG THƯ MỤC với file CSDL
    (không bao giờ nhập / chuyển file của thư mục dữ liệu khác, ví dụ khi kiểm thử với CSDL tạm)."""
    cung = csdl_file().resolve().parent
    ds = [("khai_bao", DB_FILE.with_name("khai_bao.json") if DB_FILE.suffix.lower() != ".json" else DB_FILE),
          ("danh_sach", ds_file()), ("xac_nhan", xn_file()), ("bao_sai", BAO_SAI_FILE), ("zalo", zalo_file()),
          ("nk:xuat", NHAT_KY_XUAT), ("nk:oh", NHAT_KY_OH), ("nk:sua", NHAT_KY_SUA), ("nk:dang_nhap", NHAT_KY_DANG_NHAP),
          ("nk:kiosk", NHAT_KY_KIOSK), ("nk:xac_nhan", DB_FILE.with_name("nhat_ky_xac_nhan.jsonl"))]
    return [(loai, Path(f)) for loai, f in ds if Path(f).resolve().parent == cung]


def _them_cot(con):
    """Bổ sung cột mới cho CSDL tạo từ phiên bản trước (không đổi dữ liệu cũ; cột mới để trống = khách đoàn)."""
    for bang, ds in _COT_THEM.items():
        co = {h[1] for h in con.execute(f"PRAGMA table_info({bang})")}
        for cot, kieu in ds:
            if cot not in co:
                con.execute(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}")
    con.execute("CREATE INDEX IF NOT EXISTS ix_khai_bao_loai ON khai_bao (loai_khach, trang_thai)")
    con.commit()


def _khoi_tao_csdl(con, f):
    con.execute("PRAGMA journal_mode = WAL")
    con.executescript(CSDL_SCHEMA)
    _them_cot(con)
    if tt_doc(con, "phien_ban_csdl"):
        return
    da_nhap = []
    for loai, cu in file_du_lieu_cu():
        if not Path(cu).exists():
            continue
        if loai == "khai_bao":
            db = _doc_json_cu(cu, {})
            for i, r in enumerate(db.get("khai_bao", []) if isinstance(db, dict) else []):
                if isinstance(r, dict) and r.get("ma"):
                    _kb_ghi_dong(con, r, i)
            if isinstance(db, dict) and db.get("so_tiep_theo"):
                tt_ghi(con, "so_tiep_theo", int(db["so_tiep_theo"]))
        elif loai == "danh_sach":
            d = _doc_json_cu(cu, {})
            if isinstance(d, dict):
                _ds_ghi_tat_ca(con, [p for p in d.get("nguoi", []) if isinstance(p, dict)])
                if d.get("khoa"):
                    tt_ghi(con, "khoa_ma_kham", d["khoa"])
        elif loai == "xac_nhan":
            for ma, e in (_doc_json_cu(cu, {}) or {}).items():
                if isinstance(e, dict) and e.get("trang_thai"):
                    con.execute("INSERT OR REPLACE INTO xac_nhan (ma, trang_thai, goi, cong_ty, tai_khoan, thoi_gian) VALUES (?, ?, ?, ?, ?, ?)",
                                (ma, e["trang_thai"], e.get("goi"), e.get("cong_ty"), e.get("tai_khoan"), e.get("thoi_gian")))
        elif loai == "bao_sai":
            for ma, luc in (_doc_json_cu(cu, {}) or {}).items():
                con.execute("INSERT OR REPLACE INTO bao_sai (ma, luc) VALUES (?, ?)", (ma, str(luc)))
        elif loai == "zalo":
            for t in _doc_json_cu(cu, []) or []:
                if isinstance(t, dict):
                    con.execute("INSERT INTO zalo_tin (id, sdt, luc, du_lieu) VALUES (?, ?, ?, ?)", _zalo_dong(t))
        else:
            for dong in _doc_jsonl_cu(cu):
                ghi_nhat_ky(loai[3:], dong, con)
        da_nhap.append(Path(cu))
    tt_ghi(con, "phien_ban_csdl", 1)
    con.commit()
    if da_nhap:                                            # đã lưu vào CSDL: cất file cũ sang thư mục riêng (không xóa)
        cat = f.parent / "da_chuyen_sang_csdl"
        cat.mkdir(exist_ok=True)
        for cu in da_nhap:
            dich = cat / cu.name
            if dich.exists():
                dich = cat / f"{cu.stem}_{datetime.now():%Y%m%d%H%M%S}{cu.suffix}"
            try:
                os.replace(cu, dich)
            except OSError as e:
                sys.stderr.write(f"Không chuyển được file cũ {cu} (đã nhập vào CSDL): {e}\n")
        print(f"Đã nhập dữ liệu từ {len(da_nhap)} file cũ vào cơ sở dữ liệu {f.name}; file cũ chuyển vào {cat}.")


# ---------------------------------------------------------------- kiểm tra dữ liệu

def _s(v, toi_da=200):
    return v.strip()[:toi_da] if isinstance(v, str) else ""


def _ngay(v):
    """'YYYY-MM-DD' -> date hoặc None."""
    try:
        d = datetime.strptime(v, "%Y-%m-%d").date() if isinstance(v, str) else None
    except ValueError:
        return None
    return d if d and d.year >= 1900 else None


def _dia_chi(v, dc, loi, khoa):
    v = v if isinstance(v, dict) else {}
    tinh, xa = _s(v.get("tinh")), _s(v.get("phuong_xa"))
    if tinh not in dc:
        loi[khoa + ".tinh"] = "Chọn tỉnh / thành phố"
    elif xa not in dc[tinh]:
        loi[khoa + ".phuong_xa"] = "Chọn phường / xã"
    return {"tinh": tinh, "phuong_xa": xa, "so_nha_duong": _s(v.get("so_nha_duong"))}


CCCD_KHONG_KHOP = "Số CCCD không khớp với ngày sinh/giới tính, vui lòng kiểm tra lại"


def kiem_tra_cccd(cccd, ngay_sinh, gioi_tinh):
    """Kiểm tra chéo số CCCD (mã định danh 12 số) với ngày sinh và giới tính. Trả câu báo lỗi hoặc None.
    Chữ số thứ 4 = thế kỷ sinh + giới tính (1900–1999: Nam 0, Nữ 1; 2000–2099: Nam 2, Nữ 3; 2100–2199: Nam 4, Nữ 5);
    chữ số 5–6 = 2 số cuối năm sinh. Không kiểm tra được 6 số cuối, ngày/tháng sinh hay CCCD có đúng của người này không."""
    cccd = str(cccd or "")
    if not re.fullmatch(r"\d{12}", cccd):
        return "Số CCCD gồm 12 chữ số"
    if isinstance(ngay_sinh, str):
        ngay_sinh = _ngay(ngay_sinh)
    if not isinstance(ngay_sinh, date) or gioi_tinh not in ("Nam", "Nữ"):
        return CCCD_KHONG_KHOP
    the_ky = ngay_sinh.year // 100 - 19                   # 1900–1999 → 0, 2000–2099 → 1, 2100–2199 → 2
    if not 0 <= the_ky <= 2:
        return CCCD_KHONG_KHOP
    if int(cccd[3]) != 2 * the_ky + (1 if gioi_tinh == "Nữ" else 0) or cccd[4:6] != f"{ngay_sinh.year % 100:02d}":
        return CCCD_KHONG_KHOP
    return None


def doi_tuong_cua(cfg, ma):
    """Mục "Đối tượng khám" trong cau_hinh.json theo mã, hoặc None."""
    return next((d for d in cfg.get("doi_tuong_kham", []) if d.get("ma") == ma), None)


def goi_le_cua(cfg, ma):
    """Gói khám tổng quát cho khách lẻ (cau_hinh.json "goi_kham_le") theo mã, hoặc None."""
    return next((g for g in cfg.get("goi_kham_le", []) if g.get("ma") == ma), None)


def _kiem_tra_le(p, cfg, loi, tuoi, ngay_sinh, gioi_tinh, cccd, nghe_go):
    """Phần riêng của khách lẻ (dùng chung cho khách tự khai và lễ tân sửa). Trả (các trường khách lẻ, nghề nghiệp)."""
    dt = doi_tuong_cua(cfg, _s(p.get("doi_tuong")))
    if not dt:
        loi["doi_tuong"] = "Chọn đối tượng khám"
        nghe = nghe_go
    elif dt.get("nhap_nghe"):                                       # Người lao động: tự nhập nghề nghiệp (bắt buộc)
        nghe = nghe_go
        if not nghe:
            loi["nghe_nghiep"] = "Nhập nghề nghiệp"
    else:                                                           # Học sinh, sinh viên: "Học sinh/Sinh viên"; đối tượng khác: để trống
        nghe = dt.get("nghe_nghiep", "")
    goi = goi_le_cua(cfg, _s(p.get("goi_kham")))
    if not goi:
        loi["goi_kham"] = "Chọn gói khám"
    if "cccd" not in loi and "ngay_sinh" not in loi and "gioi_tinh" not in loi:
        sai = kiem_tra_cccd(cccd, ngay_sinh, gioi_tinh)
        if sai:
            loi["cccd"] = sai
    gh = None
    if tuoi is not None and tuoi < 18:                              # chưa đủ 18 tuổi (tính tại ngày khai): bắt buộc người giám hộ
        g = p.get("nguoi_giam_ho") if isinstance(p.get("nguoi_giam_ho"), dict) else {}
        gh = {"ho_ten": re.sub(r"\s+", " ", _s(g.get("ho_ten"), 100)).upper(), "quan_he": _s(g.get("quan_he"), 50),
              "so_dien_thoai": re.sub(r"[ .\-()]", "", _s(g.get("so_dien_thoai"), 20))}
        if len(gh["ho_ten"]) < 2:
            loi["giam_ho.ho_ten"] = "Nhập họ tên người giám hộ"
        if not gh["quan_he"]:
            loi["giam_ho.quan_he"] = "Nhập quan hệ với người khám"
        if not re.fullmatch(r"0\d{9,10}", gh["so_dien_thoai"]):
            loi["giam_ho.so_dien_thoai"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng số 0"
    le = {"loai_khach": "le", "doi_tuong": dt["ma"] if dt else "", "noi_lam_viec_hoc_tap": _s(p.get("noi_lam_viec_hoc_tap"), 200),
          "goi_kham": goi["ma"] if goi else ""}
    if gh:
        le["nguoi_giam_ho"] = gh
    return le, nghe


def kiem_tra(p, cfg, che_do="doan"):
    """Trả về (bản ghi đã chuẩn hóa, {trường: lỗi}). che_do="le": khách lẻ (không có công ty; thêm đối tượng khám,
    nơi làm việc / học tập, người giám hộ khi dưới 18 tuổi, gói khám, kiểm tra chéo CCCD). Khách đoàn giữ nguyên quy tắc cũ."""
    loi = {}
    p = p if isinstance(p, dict) else {}
    dc = doc_dia_chi()
    hom_nay = date.today()
    le = che_do == "le"

    if p.get("dong_y") is not True:
        loi["dong_y"] = "Cần đồng ý sử dụng thông tin"
    if le and p.get("da_kiem_tra_cccd") is not True:
        loi["da_kiem_tra_cccd"] = "Cần xác nhận đã kiểm tra họ tên và số CCCD"

    cty = None if le else next((c for c in cfg["cong_ty"] if c["ma"] == _s(p.get("cong_ty_ma"))), None)
    if not cty and not le:
        loi["cong_ty"] = "Chọn công ty"

    cn = p.get("ca_nhan") if isinstance(p.get("ca_nhan"), dict) else {}
    ho_ten = re.sub(r"\s+", " ", _s(cn.get("ho_ten"), 100)).upper()
    if len(ho_ten) < 2:
        loi["ho_ten"] = "Nhập họ và tên"
    gioi_tinh = _s(cn.get("gioi_tinh"))
    if gioi_tinh not in ("Nam", "Nữ"):
        loi["gioi_tinh"] = "Chọn giới tính"
    ngay_sinh = _ngay(cn.get("ngay_sinh"))
    if not ngay_sinh or ngay_sinh > hom_nay:
        loi["ngay_sinh"] = "Ngày sinh chưa đúng"
    sdt = re.sub(r"[ .\-()]", "", _s(cn.get("so_dien_thoai"), 20))
    if not re.fullmatch(r"0\d{9,10}", sdt):
        loi["so_dien_thoai"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng số 0"
    tuoi = None
    if ngay_sinh and ngay_sinh <= hom_nay:
        tuoi = hom_nay.year - ngay_sinh.year - ((hom_nay.month, hom_nay.day) < (ngay_sinh.month, ngay_sinh.day))

    gt = p.get("giay_to") if isinstance(p.get("giay_to"), dict) else {}
    cccd = _s(gt.get("cccd"), 12)
    if not re.fullmatch(r"\d{12}", cccd):
        loi["cccd"] = "Số CCCD gồm 12 chữ số"
    ngay_cap = _ngay(gt.get("ngay_cap"))
    if not ngay_cap or ngay_cap > hom_nay or (ngay_sinh and ngay_cap < ngay_sinh):
        loi["ngay_cap"] = "Ngày cấp chưa đúng"
    noi_cap = _s(gt.get("noi_cap"))
    if noi_cap not in cfg["noi_cap_cccd"]:
        loi["noi_cap"] = "Chọn nơi cấp CCCD"
    thuong_tru = _dia_chi(gt.get("thuong_tru"), dc, loi, "thuong_tru")

    bs = p.get("bo_sung") if isinstance(p.get("bo_sung"), dict) else {}
    dan_toc = _s(bs.get("dan_toc"))
    if dan_toc not in cfg["dan_toc"]:
        loi["dan_toc"] = "Chọn dân tộc"
    nghe_nghiep = _s(bs.get("nghe_nghiep"), 100)
    if not nghe_nghiep and not le:
        loi["nghe_nghiep"] = "Nhập nghề nghiệp"
    giong = bs.get("noi_o_giong_thuong_tru")
    if not isinstance(giong, bool):
        loi["noi_o_giong_thuong_tru"] = "Chọn Có hoặc Không"
        giong = None
    noi_o = thuong_tru if giong else (
        _dia_chi(bs.get("noi_o_hien_tai"), dc, loi, "noi_o_hien_tai") if giong is False else None)

    gd = p.get("gia_dinh") if isinstance(p.get("gia_dinh"), dict) else {}
    gd_khong = gd.get("khong") is True
    gd_benh = [b for b in (gd.get("benh") if isinstance(gd.get("benh"), list) else []) if isinstance(b, str)]
    gd_khac = _s(gd.get("benh_khac"), 300)
    if any(b not in cfg["benh_gia_dinh"] for b in gd_benh):
        loi["gia_dinh"] = "Bệnh được chọn không có trong danh sách"
    gd_benh = [b for b in cfg["benh_gia_dinh"] if b in gd_benh]  # bỏ trùng, giữ thứ tự danh sách
    if gd_khong and (gd_benh or gd_khac):
        loi["gia_dinh"] = "Không thể vừa chọn “không có ai mắc bệnh” vừa chọn bệnh"
    elif not gd_khong and not gd_benh and not gd_khac and "gia_dinh" not in loi:
        loi["gia_dinh"] = "Tích vào bệnh có người mắc, hoặc chọn “không có ai mắc bệnh nào”"

    ds = cfg["tien_su_ban_than"]
    tl = p.get("ban_than") if isinstance(p.get("ban_than"), dict) else {}
    benh_khac = _s(tl.get("benh_khac"), 300)
    tra_loi = []
    for stt, cau in enumerate(ds["cau_hoi"], 1):
        v = tl.get("tra_loi", {}).get(str(stt)) if isinstance(tl.get("tra_loi"), dict) else None
        if v not in ("co", "khong"):
            loi["ban_than." + str(stt)] = "Chưa trả lời câu này"
        tra_loi.append({"stt": stt, "cau_hoi": cau, "tra_loi": v})
    if tra_loi[ds["cau_benh_khac"] - 1]["tra_loi"] == "co" and not benh_khac:
        loi["benh_khac"] = "Ghi rõ tên bệnh"
    phan_le = None
    if le:
        phan_le, nghe_nghiep = _kiem_tra_le(p, cfg, loi, tuoi, ngay_sinh, gioi_tinh, cccd, nghe_nghiep)

    if loi:
        return None, loi
    ban_ghi = {
        "thoi_gian_gui": datetime.now().astimezone().isoformat(timespec="seconds"),
        "dot_kham": cfg["dot_kham"],
        "cong_ty": {"ma": cty["ma"], "ten": cty["ten"]} if cty else None,
        "dong_y_su_dung_thong_tin": True,
        "ca_nhan": {"ho_ten": ho_ten, "gioi_tinh": gioi_tinh,
                    "ngay_sinh": ngay_sinh.isoformat(), "tuoi": tuoi, "so_dien_thoai": sdt},
        "giay_to": {"cccd": cccd, "ngay_cap": ngay_cap.isoformat(), "noi_cap": noi_cap,
                    "thuong_tru": thuong_tru},
        "bo_sung": {"dan_toc": dan_toc, "nghe_nghiep": nghe_nghiep,
                    "noi_o_giong_thuong_tru": giong, "noi_o_hien_tai": noi_o},
        "tien_su_gia_dinh": {"co": not gd_khong, "benh": gd_benh, "benh_khac": gd_khac},
        "tien_su_ban_than": {"tra_loi": tra_loi,
                             "benh_khac": benh_khac if tra_loi[ds["cau_benh_khac"] - 1]["tra_loi"] == "co" else ""},
    }
    if le:                                                          # khách lẻ: không có công ty / đợt khám của công ty
        del ban_ghi["cong_ty"], ban_ghi["dot_kham"]
        if phan_le.get("nguoi_giam_ho"):
            phan_le["nguoi_giam_ho"]["xac_nhan_dong_y"] = True     # người giám hộ là người xác nhận đồng ý sử dụng thông tin
        ban_ghi.update(phan_le)
    return ban_ghi, {}


def luu_khai_bao(payload):
    """Kiểm tra rồi lưu vào cơ sở dữ liệu (bảng khai_bao). Trả về (mã, {}) hoặc (None, lỗi).
    Có mã khám (bắt buộc khi BAT_BUOC_MA): công ty theo danh sách; mã đã khai thì bản mới THAY bản cũ (giữ mã KS-xxxx)."""
    cfg = doc_cau_hinh()
    payload = payload if isinstance(payload, dict) else {}
    nguoi = None
    if payload.get("ma_kham") or BAT_BUOC_MA:
        nguoi, loi_ma = tim_nguoi(payload.get("ma_kham"))
        if not nguoi:
            return None, {"ma_kham": loi_ma or "Cần mã khám do công ty gửi"}
        payload = {**payload, "cong_ty_ma": nguoi["cong_ty"]}
    ban_ghi, loi = kiem_tra(payload, cfg)
    if loi:
        return None, loi
    with DS_LOCK:                                                   # khóa danh sách trước, rồi khóa file khai báo
        d = doc_ds() if nguoi else None
        if nguoi:                                                   # đọc lại trong khóa: hai lần gửi cùng lúc không tạo 2 bản
            nguoi = next(p for p in d["nguoi"] if p["id"] == nguoi["id"])
        with DB_LOCK:
            db = doc_db()
            cu = next((i for i, r in enumerate(db["khai_bao"]) if nguoi and nguoi.get("ma_dk") and r.get("ma") == nguoi["ma_dk"]), None)
            if cu is not None:                                      # khai lại: thay bản cũ, giữ mã đăng ký
                ma = nguoi["ma_dk"]
                now = datetime.now().astimezone().isoformat(timespec="seconds")
                db["khai_bao"][cu] = {"ma": ma, **ban_ghi, "ma_kham": nguoi["ma"],
                                      "so_lan_gui": int(db["khai_bao"][cu].get("so_lan_gui", 1)) + 1,
                                      "sua_lan_cuoi": {"thoi_gian": now, "tai_khoan": "(nhân viên khai lại)", "truong": []}}
            else:
                so = max(int(db.get("so_tiep_theo", 1)), sum(r.get("loai_khach") != "le" for r in db["khai_bao"]) + 1)
                ma = f"{cfg.get('tien_to_ma', 'KS')}-{so:04d}"
                db["khai_bao"].append({"ma": ma, **ban_ghi, **({"ma_kham": nguoi["ma"]} if nguoi else {})})
                db["so_tiep_theo"] = so + 1
            ghi_ban_ghi(db["khai_bao"][cu if cu is not None else -1], db["so_tiep_theo"] if cu is None else None)
        if nguoi and nguoi.get("ma_dk") != ma:
            nguoi["ma_dk"] = ma
            ghi_ds(d)
    return ma, {}


def luu_khai_bao_le(payload):
    """Khách lẻ tự khai tại quầy (đã quét mã QR động). Mã đăng ký riêng KL-0001, KL-0002…; trạng thái "cho_duyet"
    (chờ lễ tân duyệt). Trả (mã, {}) hoặc (None, {trường: lỗi})."""
    cfg = doc_cau_hinh()
    ban_ghi, loi = kiem_tra(payload, cfg, "le")
    if loi:
        return None, loi
    tien_to = str(cfg.get("tien_to_ma_le", "KL")).upper()
    with DB_LOCK:
        with csdl() as con:
            so = max(int(tt_doc(con, "so_tiep_theo_le", 1)),
                     1 + (con.execute("SELECT COUNT(*) FROM khai_bao WHERE loai_khach = 'le'").fetchone()[0]))
        ma = f"{tien_to}-{so:04d}"
        rec = {"ma": ma, **ban_ghi, "trang_thai": "cho_duyet", "xu_ly": {}}
        ghi_ban_ghi(rec, so + 1, "so_tiep_theo_le")
    ghi_nhat_ky("le", {"thoi_gian": rec["thoi_gian_gui"], "ma": ma, "viec": "khai_bao",
                       "duoi_18": bool(rec.get("nguoi_giam_ho"))})          # không ghi tên, CCCD, số điện thoại
    return ma, {}


# ---------------------------------------------------------------- danh sách khám do công ty nhập + mã khám riêng từng người
# Công ty nhập danh sách (họ tên, ngày sinh, giới tính, số điện thoại). Mỗi người có MÃ KHÁM (hiện trên trang công ty,
# chỉ gồm chữ và số, không dấu gạch, ví dụ MK7KQ4MX) tạo từ họ tên + ngày sinh + số điện thoại (HMAC với khóa bí mật: cùng người thì cùng mã, không đoán
# được từ thông tin cá nhân) và một CHUỖI ĐƯỜNG DẪN ngẫu nhiên riêng (12 ký tự, không suy ra được mã). Mã chỉ dùng cho
# đợt khám hiện tại (cau_hinh.json "dot_kham"); đổi đợt thì mã hết hiệu lực. Mỗi mã khai được nhiều lần: lần sau thay
# bản khai trước (giữ nguyên mã đăng ký KS-xxxx).
# Bảng danh_sach_kham trong CSDL; trong bộ nhớ: {"khoa": ..., "nguoi": [{id, cong_ty, dot, ho_ten, ngay_sinh, gioi_tinh,
#   sdt, ma, chuoi, ma_dk, them_luc, them_boi, zalo}]} (khoa: thong_tin.khoa_ma_kham)

DS_LOCK = threading.Lock()
BAT_BUOC_MA = True                          # khách phải có mã khám mới khai báo được (--khai-bao-tu-do: tắt, để kiểm thử)
KY_TU_MA = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # bỏ 0 O 1 I L cho dễ đọc, dễ gõ
KY_TU_CHUOI = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789-_~"   # ký tự an toàn trong đường dẫn
MA_TRA = {}                                 # giới hạn số lần tra mã khám theo máy (chống dò mã)
MA_GIOI_HAN = (20, 60)
CONG_HTTP = 8000


def ds_file():
    """File JSON cũ (trước khi có CSDL), chỉ để nhập dữ liệu một lần."""
    return DB_FILE.with_name("danh_sach_kham.json")


def doc_ds():
    d = _doc_ds_tho()
    for p in d["nguoi"]:                        # mã khám cũ dạng MK-XXXXXX -> MKXXXXXX (mã chỉ gồm chữ và số)
        if isinstance(p, dict) and "-" in str(p.get("ma", "")):
            p["ma"] = str(p["ma"]).replace("-", "")
    return mo_dun_ma_hoa().giai_ma_ds(d, khoa_du_lieu())


def ghi_ds(d):
    luu = mo_dun_ma_hoa().ma_hoa_ds(d, khoa_du_lieu())
    with csdl() as con:
        _ds_ghi_tat_ca(con, luu["nguoi"])
        tt_ghi(con, "khoa_ma_kham", d["khoa"])


def bo_dau(s):
    s = unicodedata.normalize("NFD", str(s)).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def chuan_ten(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().upper()


def chuan_sdt(s):
    so = re.sub(r"\D", "", str(s or ""))
    if so.startswith("84") and len(so) == 11:
        so = "0" + so[2:]
    if len(so) == 9 and not so.startswith("0"):                 # Excel làm mất số 0 đầu
        so = "0" + so
    return so


def tao_ma_kham(khoa, cty, dot, ten, ns, sdt, them=0):
    """Mã khám từ tổ hợp họ tên + ngày sinh + số điện thoại (HMAC: cùng người → cùng mã; không đảo ngược được)."""
    goc = f"{cty}|{dot}|{bo_dau(chuan_ten(ten))}|{ns}|{sdt}|{them}"
    so = int.from_bytes(hmac.new(bytes.fromhex(khoa), goc.encode(), hashlib.sha256).digest()[:8], "big")
    out = ""
    for _ in range(6):
        so, du = divmod(so, len(KY_TU_MA))
        out += KY_TU_MA[du]
    return "MK" + out                        # chỉ chữ và số, không dấu gạch


def chuan_ma_kham(v):
    """'mk7kq4mx', 'MK-7KQ4MX', '7KQ4MX' -> 'MK7KQ4MX' (bỏ mọi ký tự không phải chữ/số); không đúng dạng thì None."""
    s = re.sub(r"[^0-9A-Za-z]", "", str(v or "")).upper()
    if s.startswith("MK"):
        s = s[2:]
    return "MK" + s if re.fullmatch(f"[{KY_TU_MA}]{{6}}", s) else None


def ma_kham_cho_phep(ip):
    now, (n, giay) = time.time(), MA_GIOI_HAN
    with DS_LOCK:
        ds = [t for t in MA_TRA.get(ip, []) if now - t < giay]
        if len(ds) >= n:
            MA_TRA[ip] = ds
            return False
        ds.append(now)
        MA_TRA[ip] = ds
        return True


def tim_nguoi(gia_tri, d=None):
    """Tìm người trong danh sách theo chuỗi đường dẫn hoặc mã khám. Trả (người, lỗi)."""
    d = d or doc_ds()
    v = str(gia_tri or "").strip()
    if not v or len(v) > 40 or not v.isascii():
        return None, "Mã khám không đúng"
    ma = chuan_ma_kham(v)
    p = next((x for x in d["nguoi"] if (ma and x["ma"] == ma) or hmac.compare_digest(x.get("chuoi", ""), v)), None)
    if not p:
        return None, "Mã khám không đúng"
    if p.get("dot") != doc_cau_hinh()["dot_kham"]:
        return None, "Mã khám đã hết hiệu lực (đợt khám đã kết thúc)"
    return p, None


def duong_dan_kham(chuoi):
    """Đường dẫn khai báo riêng của một người (gốc công khai trong cấu hình, cổng điện thoại, hoặc máy này)."""
    goc = (doc_cau_hinh().get("dia_chi_cong_khai") or "").rstrip("/")
    if not goc and GHEP.get("url"):
        u = urlparse(GHEP["url"])
        goc = f"{u.scheme}://{u.netloc}"
    return f"{goc or f'http://127.0.0.1:{CONG_HTTP}'}/?m={chuoi}"


def them_danh_sach(cty, tai_khoan, ds):
    """Thêm người vào danh sách khám của công ty (đợt hiện tại). Trả ([id người vừa thêm], [trùng], {dòng: {trường: lỗi}})."""
    if not isinstance(ds, list) or not ds or len(ds) > 2000:
        return [], [], {"0": {"chung": "Danh sách trống hoặc quá 2.000 dòng"}}
    dot = doc_cau_hinh()["dot_kham"]
    loi, sach = {}, []
    hom_nay = date.today()
    for i, r in enumerate(ds, 1):
        r = r if isinstance(r, dict) else {}
        e = {}
        ten = chuan_ten(_s(r.get("ho_ten"), 100))
        if len(ten) < 2:
            e["ho_ten"] = "Nhập họ và tên"
        ns = _ngay(r.get("ngay_sinh"))
        if not ns or ns > hom_nay:
            e["ngay_sinh"] = "Ngày sinh chưa đúng"
        gt = _s(r.get("gioi_tinh"), 5)
        if gt not in ("Nam", "Nữ"):
            e["gioi_tinh"] = "Chọn Nam hoặc Nữ"
        sdt = chuan_sdt(r.get("sdt"))
        if not re.fullmatch(r"0\d{9}", sdt):
            e["sdt"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng 0"
        if e:
            loi[str(i)] = e
        else:
            sach.append((i, ten, ns.isoformat(), gt, sdt))
    if loi:
        return [], [], loi
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    trung, them = [], []
    with DS_LOCK:
        d = doc_ds()
        co = {(x["cong_ty"], x["dot"], x["ma"]): x for x in d["nguoi"]}
        da_dung = {x["ma"] for x in d["nguoi"]} | {x.get("chuoi") for x in d["nguoi"]}
        for i, ten, ns, gt, sdt in sach:
            ma = tao_ma_kham(d["khoa"], cty, dot, ten, ns, sdt)
            if (cty, dot, ma) in co:
                trung.append({"dong": i, "ma": ma, "ho_ten": ten})
                continue
            n = 0
            while ma in da_dung:                                       # trùng mã với người khác (rất hiếm): đổi mã
                n += 1
                ma = tao_ma_kham(d["khoa"], cty, dot, ten, ns, sdt, n)
            chuoi = "".join(secrets.choice(KY_TU_CHUOI) for _ in range(12))
            while chuoi in da_dung:
                chuoi = "".join(secrets.choice(KY_TU_CHUOI) for _ in range(12))
            p = {"id": secrets.token_hex(6), "cong_ty": cty, "dot": dot, "ho_ten": ten, "ngay_sinh": ns, "gioi_tinh": gt, "sdt": sdt,
                 "ma": ma, "chuoi": chuoi, "ma_dk": None, "them_luc": now, "them_boi": tai_khoan, "zalo": None}
            d["nguoi"].append(p)
            co[(cty, dot, ma)] = p
            da_dung |= {ma, chuoi}
            them.append(p["id"])
        if them:
            ghi_ds(d)
    return them, trung, {}


def danh_sach_cong_ty(cty):
    """Danh sách khám của công ty (đợt hiện tại) cho trang công ty: có mã khám, chuỗi đường dẫn (để xuất / gửi Zalo)."""
    dot = doc_cau_hinh()["dot_kham"]
    return [{"id": p["id"], "ma": p["ma"], "ho_ten": p["ho_ten"], "ngay_sinh": p["ngay_sinh"], "gioi_tinh": p["gioi_tinh"],
             "sdt": p["sdt"], "ma_dk": p.get("ma_dk"), "duong_dan": duong_dan_kham(p["chuoi"]), "zalo": p.get("zalo"),
             "them_luc": p.get("them_luc")}
            for p in doc_ds()["nguoi"] if p["cong_ty"] == cty and p["dot"] == dot]


# ---- gửi Zalo: GIẢ LẬP (chưa có Zalo OA / ZNS). Tin "gửi" được lưu vào hộp thư giả lập, xem ở trang /zalo trên máy này.
# Khi có OA thật: thay gui_zalo() bằng lời gọi ZNS (mẫu tin đã duyệt), giữ nguyên cách ghi trạng thái.
ZALO_LOCK = threading.Lock()


def zalo_file():
    """File JSON cũ (trước khi có CSDL), chỉ để nhập dữ liệu một lần."""
    return DB_FILE.with_name("zalo_hop_thu.json")


def doc_hop_thu():
    mh, k = mo_dun_ma_hoa(), khoa_du_lieu()
    with csdl() as con:
        dong = [json.loads(h[0]) for h in con.execute("SELECT du_lieu FROM zalo_tin ORDER BY stt")]
    return [mh.giai_ma(v, "zalo_tin", k) if mh.da_ma_hoa(v) else v for v in dong]


def gui_zalo(p, ten_cty, dot):
    """Gửi tin mời khai báo cho một người. Trả {"trang_thai": "da_gui"|"loi", "luc", "loi"?}."""
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    che_do = (doc_cau_hinh().get("zalo") or {}).get("che_do", "gia_lap")
    if che_do != "gia_lap":
        return {"trang_thai": "loi", "luc": now, "loi": "Chưa cấu hình Zalo OA / ZNS"}
    if p["sdt"].startswith("0900"):                                    # giả lập: số chưa dùng Zalo
        return {"trang_thai": "loi", "luc": now, "loi": "Số điện thoại chưa đăng ký Zalo (giả lập)"}
    tin = {"id": secrets.token_hex(6), "sdt": p["sdt"], "luc": now, "tu": "Bệnh viện Vinmec (OA mô phỏng)",
           "tieu_de": "Mời khai báo khám sức khỏe",
           "noi_dung": f"Kính gửi Ông/Bà {p['ho_ten']}, {ten_cty} mời Ông/Bà khai báo thông tin trước buổi {dot.lower()}. "
                       f"Mã khám của Ông/Bà: {p['ma']}. Bấm “Khai báo ngay” để mở mẫu khai báo (thông tin cơ bản đã được điền sẵn).",
           "ma": p["ma"], "duong_dan": duong_dan_kham(p["chuoi"])}
    if postgres_store():
        postgres_store().save_message(p, tin)
    else:
        with ZALO_LOCK, csdl() as con:
            con.execute("INSERT INTO zalo_tin (id, sdt, luc, du_lieu) VALUES (?, ?, ?, ?)", _zalo_dong(tin))
            con.execute("DELETE FROM zalo_tin WHERE stt <= (SELECT stt FROM zalo_tin ORDER BY stt DESC LIMIT 1 OFFSET 5000)")
    return {"trang_thai": "da_gui", "luc": now}


def gui_zalo_cong_ty(cty, ids):
    cfg = doc_cau_hinh()
    ten_cty = next((c["ten"] for c in cfg["cong_ty"] if c["ma"] == cty), cty)
    kq = []
    with DS_LOCK:
        d = doc_ds()
        for p in d["nguoi"]:
            if p["cong_ty"] == cty and p["dot"] == cfg["dot_kham"] and p["id"] in ids:
                p["zalo"] = gui_zalo(p, ten_cty, cfg["dot_kham"])
                kq.append({"id": p["id"], **p["zalo"]})
        if kq:
            ghi_ds(d)
    return kq


# ---------------------------------------------------------------- bệnh viện sửa thông tin cơ bản của một bản khai
# Chỉ phần hành chính (công ty, họ tên, giới tính, ngày sinh, số điện thoại, CCCD, địa chỉ, dân tộc, nghề nghiệp);
# không sửa tiền sử bệnh. Cùng quy tắc kiểm tra như khi khách khai báo. Ghi nhật ký: ai, lúc nào, sửa trường nào.

NHAT_KY_SUA = DATA / "nhat_ky_sua.jsonl"
TEN_TRUONG = {"cong_ty": "Công ty", "ho_ten": "Họ và tên", "gioi_tinh": "Giới tính", "ngay_sinh": "Ngày sinh", "so_dien_thoai": "Số điện thoại",
              "cccd": "Số CCCD", "ngay_cap": "Ngày cấp", "noi_cap": "Nơi cấp", "thuong_tru": "Địa chỉ thường trú", "dan_toc": "Dân tộc",
              "nghe_nghiep": "Nghề nghiệp", "noi_o_hien_tai": "Nơi ở hiện tại",
              "doi_tuong": "Đối tượng khám", "noi_lam_viec_hoc_tap": "Nơi làm việc / học tập", "nguoi_giam_ho": "Người giám hộ",
              "goi_kham": "Gói khám"}                     # 4 trường cuối: chỉ khách lẻ
LE_SUA_DUOC = ("cho_duyet", "loi")                       # khách lẻ: chỉ sửa khi đang chờ duyệt hoặc RPA báo lỗi
TEN_TRANG_THAI_LE = {"cho_duyet": "Chờ duyệt", "da_duyet": "Đã duyệt", "tu_choi": "Từ chối", "da_vao_oh": "Đã vào OH", "loi": "Lỗi"}


def ho_so_co_ban(rec):
    cn, gt, bs = rec.get("ca_nhan") or {}, rec.get("giay_to") or {}, rec.get("bo_sung") or {}
    dc = lambda d: {"tinh": (d or {}).get("tinh", ""), "phuong_xa": (d or {}).get("phuong_xa", ""), "so_nha_duong": (d or {}).get("so_nha_duong", "")}
    giong = bs.get("noi_o_giong_thuong_tru")
    return {"ma": rec.get("ma", ""), "cong_ty_ma": (rec.get("cong_ty") or {}).get("ma", ""),
            "ho_ten": cn.get("ho_ten", ""), "gioi_tinh": cn.get("gioi_tinh", ""), "ngay_sinh": cn.get("ngay_sinh", ""),
            "so_dien_thoai": cn.get("so_dien_thoai", ""), "cccd": str(gt.get("cccd", "")), "ngay_cap": gt.get("ngay_cap", ""),
            "noi_cap": gt.get("noi_cap", ""), "thuong_tru": dc(gt.get("thuong_tru")), "dan_toc": bs.get("dan_toc", ""),
            "nghe_nghiep": bs.get("nghe_nghiep", ""), "noi_o_giong_thuong_tru": giong is not False,
            "noi_o_hien_tai": dc(bs.get("noi_o_hien_tai") if giong is False else gt.get("thuong_tru")),
            "thoi_gian_gui": rec.get("thoi_gian_gui", ""), "sua_lan_cuoi": rec.get("sua_lan_cuoi"),
            **({"loai_khach": "le", "doi_tuong": rec.get("doi_tuong", ""), "noi_lam_viec_hoc_tap": rec.get("noi_lam_viec_hoc_tap") or "",
                "nguoi_giam_ho": {k: (rec.get("nguoi_giam_ho") or {}).get(k, "") for k in ("ho_ten", "quan_he", "so_dien_thoai")},
                "co_giam_ho": bool(rec.get("nguoi_giam_ho")), "goi_kham": rec.get("goi_kham", ""), "trang_thai": rec.get("trang_thai", "")}
               if rec.get("loai_khach") == "le" else {})}


def kiem_tra_sua(p, cfg, che_do="doan", ngay_khai=None):
    """Kiểm tra phần hành chính (như kiem_tra). Trả ({phần đã chuẩn hóa}, {trường: lỗi}).
    che_do="le": khách lẻ (không có công ty; cùng quy tắc khách lẻ như khi tự khai, tuổi tính tại ngày khai `ngay_khai`)."""
    loi, dc, hom_nay = {}, doc_dia_chi(), date.today()
    le = che_do == "le"
    p = p if isinstance(p, dict) else {}
    cty = None if le else next((c for c in cfg["cong_ty"] if c["ma"] == _s(p.get("cong_ty_ma"))), None)
    if not cty and not le:
        loi["cong_ty"] = "Chọn công ty"
    ho_ten = re.sub(r"\s+", " ", _s(p.get("ho_ten"), 100)).upper()
    if len(ho_ten) < 2:
        loi["ho_ten"] = "Nhập họ và tên"
    gioi_tinh = _s(p.get("gioi_tinh"))
    if gioi_tinh not in ("Nam", "Nữ"):
        loi["gioi_tinh"] = "Chọn giới tính"
    ngay_sinh = _ngay(p.get("ngay_sinh"))
    if not ngay_sinh or ngay_sinh > hom_nay:
        loi["ngay_sinh"] = "Ngày sinh chưa đúng"
    sdt = re.sub(r"[ .\-()]", "", _s(p.get("so_dien_thoai"), 20))
    if not re.fullmatch(r"0\d{9,10}", sdt):
        loi["so_dien_thoai"] = "Số điện thoại gồm 10 chữ số, bắt đầu bằng số 0"
    cccd = _s(p.get("cccd"), 12)
    if not re.fullmatch(r"\d{12}", cccd):
        loi["cccd"] = "Số CCCD gồm 12 chữ số"
    ngay_cap = _ngay(p.get("ngay_cap"))
    if not ngay_cap or ngay_cap > hom_nay or (ngay_sinh and ngay_cap < ngay_sinh):
        loi["ngay_cap"] = "Ngày cấp chưa đúng"
    noi_cap = _s(p.get("noi_cap"))
    if noi_cap not in cfg["noi_cap_cccd"]:
        loi["noi_cap"] = "Chọn nơi cấp CCCD"
    thuong_tru = _dia_chi(p.get("thuong_tru"), dc, loi, "thuong_tru")
    dan_toc = _s(p.get("dan_toc"))
    if dan_toc not in cfg["dan_toc"]:
        loi["dan_toc"] = "Chọn dân tộc"
    nghe_nghiep = _s(p.get("nghe_nghiep"), 100)
    if not nghe_nghiep and not le:
        loi["nghe_nghiep"] = "Nhập nghề nghiệp"
    giong = p.get("noi_o_giong_thuong_tru") is not False
    noi_o = thuong_tru if giong else _dia_chi(p.get("noi_o_hien_tai"), dc, loi, "noi_o_hien_tai")
    phan_le = None
    if le:
        moc = ngay_khai or hom_nay
        tuoi_khai = (moc.year - ngay_sinh.year - ((moc.month, moc.day) < (ngay_sinh.month, ngay_sinh.day))) if ngay_sinh else None
        phan_le, nghe_nghiep = _kiem_tra_le(p, cfg, loi, tuoi_khai, ngay_sinh, gioi_tinh, cccd, nghe_nghiep)
    if loi:
        return None, loi
    tuoi = hom_nay.year - ngay_sinh.year - ((hom_nay.month, hom_nay.day) < (ngay_sinh.month, ngay_sinh.day))
    if le:
        tuoi = tuoi_khai
    out = {"ca_nhan": {"ho_ten": ho_ten, "gioi_tinh": gioi_tinh, "ngay_sinh": ngay_sinh.isoformat(), "tuoi": tuoi, "so_dien_thoai": sdt},
           "giay_to": {"cccd": cccd, "ngay_cap": ngay_cap.isoformat(), "noi_cap": noi_cap, "thuong_tru": thuong_tru},
           "bo_sung": {"dan_toc": dan_toc, "nghe_nghiep": nghe_nghiep, "noi_o_giong_thuong_tru": giong, "noi_o_hien_tai": noi_o}}
    if le:
        out["le"] = phan_le
    else:
        out = {"cong_ty": {"ma": cty["ma"], "ten": cty["ten"]}, **out}
    return out, {}


def sua_ho_so(ma, p, tai_khoan):
    """Sửa phần hành chính của bản khai `ma`. Trả (danh sách trường đã đổi, {lỗi}) hoặc (None, None) nếu không có mã.
    Khách lẻ: chỉ sửa khi đang chờ duyệt / RPA báo lỗi (lỗi trả {"trang_thai": lý do}); sửa xong bản đang lỗi quay về
    "chờ duyệt" (lễ tân duyệt lại) và bỏ kết quả tra PID cũ."""
    cfg = doc_cau_hinh()
    truoc = doc_ban_ghi(ma)
    le = bool(truoc) and truoc.get("loai_khach") == "le"
    if le and truoc.get("trang_thai") not in LE_SUA_DUOC:
        return None, {"trang_thai": f"{ma} đang ở trạng thái “{TEN_TRANG_THAI_LE.get(truoc.get('trang_thai'), truoc.get('trang_thai'))}”: "
                                    "chỉ sửa được khi chờ duyệt hoặc RPA báo lỗi."}
    ngay_khai = _ngay(str((truoc or {}).get("thoi_gian_gui", ""))[:10]) if le else None
    moi, loi = kiem_tra_sua(p, cfg, "le" if le else "doan", ngay_khai)
    if loi:
        return None, loi
    with DB_LOCK:
        rec = doc_ban_ghi(ma)
        if rec is None:
            return None, None
        if le and (rec.get("loai_khach") != "le" or rec.get("trang_thai") not in LE_SUA_DUOC):
            return None, {"trang_thai": f"{ma} vừa đổi trạng thái; tải lại rồi thử lại."}
        cu = ho_so_co_ban(rec)
        if le:
            phan = moi.pop("le")
            rec.pop("nguoi_giam_ho", None)
            rec.update(phan)
        else:
            rec["cong_ty"] = moi["cong_ty"]
        rec.setdefault("ca_nhan", {}).update(moi["ca_nhan"])
        rec.setdefault("giay_to", {}).update(moi["giay_to"])
        rec.setdefault("bo_sung", {}).update(moi["bo_sung"])
        sau = ho_so_co_ban(rec)
        khoa = lambda k: "cong_ty_ma" if k == "cong_ty" else k
        doi = [k for k in TEN_TRUONG if cu.get(khoa(k)) != sau.get(khoa(k))]
        if "noi_o_hien_tai" not in doi and cu["noi_o_giong_thuong_tru"] != sau["noi_o_giong_thuong_tru"]:
            doi.append("noi_o_hien_tai")
        if not doi:
            return [], {}
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        rec["sua_lan_cuoi"] = {"thoi_gian": now, "tai_khoan": tai_khoan}
        if le:
            if rec.get("nguoi_giam_ho"):
                rec["nguoi_giam_ho"]["xac_nhan_dong_y"] = True
            xl = rec.setdefault("xu_ly", {})
            xl.pop("tra_pid", None)                              # dữ liệu đã đổi: tra PID lại trước khi duyệt
            if rec.get("trang_thai") == "loi":
                rec["trang_thai"] = "cho_duyet"
        ghi_ban_ghi(rec)
    ghi_nhat_ky("sua", {"thoi_gian": now, "tai_khoan": tai_khoan, "ma": ma, "truong": doi})   # chỉ ghi TÊN trường đã sửa, không ghi giá trị
    return doi, {}


# ---------------------------------------------------------------- cổng quản lý (cho người quản lý của công ty khách hàng)
# Chỉ xem: họ tên, giới tính, ngày sinh, 4 số cuối CCCD, thời gian gửi. Không bao giờ trả về thông tin sức khỏe,
# số điện thoại hay đủ số CCCD. Mỗi tài khoản gắn với MỘT công ty và chỉ thấy người của công ty đó.

TAI_KHOAN_FILE = DATA / "tai_khoan.json"
PHIEN_GIAY = int(os.environ.get("KSK_PHIEN_GIAY", "900"))  # tự đăng xuất sau ngần này giây không thao tác
PHIEN_TOI_DA_GIAY = 12 * 3600                  # phiên dài nhất 12 giờ dù vẫn thao tác, sau đó phải đăng nhập lại
PBKDF2_LAN = 200_000
MAT_KHAU_TOI_THIEU = 10
SAI_TOI_DA, KHOA_GIAY = 5, 60                  # sai 5 lần liên tiếp thì khóa 60 giây; mỗi lần bị khóa lại, thời gian khóa gấp đôi
KHOA_TOI_DA_GIAY = 15 * 60                     # khóa lâu nhất 15 phút
SAI_TOI_DA_TAI_KHOAN = 20                      # một tài khoản bị thử sai 20 lần (từ mọi máy) cũng bị khóa
COOKIE_PHIEN = "ksk_ql"
PHIEN = {}     # token -> {tk, vai_tro, cty, bam, het, bat_dau, doi_mk}   (chỉ trong bộ nhớ: khởi động lại server là đăng xuất hết)
THU_SAI = {}   # (ip | "*", tên | "*") -> [số lần sai, khóa đến, số lần đã bị khóa, lần sai cuối]
QL_LOCK = threading.Lock()
SAU_PROXY = False                              # True (--sau-proxy): chạy sau reverse proxy HTTPS trên cùng máy
NHAT_KY_DANG_NHAP = DATA / "nhat_ky_dang_nhap.jsonl"


def bam_mat_khau(mat_khau, muoi_hex, lan=PBKDF2_LAN):
    return hashlib.pbkdf2_hmac("sha256", mat_khau.encode("utf-8"), bytes.fromhex(muoi_hex), lan).hex()


def doc_tai_khoan():
    try:
        with open(TAI_KHOAN_FILE, encoding="utf-8") as f:
            return json.load(f).get("tai_khoan", [])
    except FileNotFoundError:
        return []


def ghi_tai_khoan(ds):
    TAI_KHOAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = TAI_KHOAN_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"phien_ban": 1, "tai_khoan": ds}, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, TAI_KHOAN_FILE)


def bo_qua_mat_khau():
    """"cho_mat_khau_rong": true trong data/cau_hinh.json (giai đoạn thử nghiệm): không áp quy định mật khẩu,
    cho phép mật khẩu rỗng và không bắt đổi mật khẩu. Đặt false để bật lại."""
    return doc_cau_hinh().get("cho_mat_khau_rong") is True


def kiem_tra_mat_khau(ten, mat_khau):
    """Trả câu báo lỗi nếu mật khẩu quá yếu, hoặc None nếu dùng được."""
    if len(mat_khau) > 200:
        return "Mật khẩu tối đa 200 ký tự."
    if bo_qua_mat_khau():
        return None
    if len(mat_khau) < MAT_KHAU_TOI_THIEU:
        return f"Mật khẩu tối thiểu {MAT_KHAU_TOI_THIEU} ký tự."
    if len(mat_khau) > 200:
        return "Mật khẩu tối đa 200 ký tự."
    if ten.strip().lower() in mat_khau.lower():
        return "Mật khẩu không được chứa tên đăng nhập."
    if len(set(mat_khau)) < 4:
        return "Mật khẩu quá đơn giản: cần ít nhất 4 ký tự khác nhau."
    return None


def dat_tai_khoan(ten, cong_ty_ma, mat_khau, vai_tro="cong_ty"):
    """Tạo tài khoản mới hoặc đổi mật khẩu/công ty của tài khoản đã có. Ném ValueError nếu không hợp lệ.
    vai_tro: "cong_ty" (gắn một công ty) hoặc "benh_vien" (thấy mọi công ty, xuất file cho RPA)."""
    ten = ten.strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]{3,40}", ten):
        raise ValueError("Tên đăng nhập gồm 3–40 ký tự: chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.")
    loi_mk = kiem_tra_mat_khau(ten, mat_khau)
    if loi_mk:
        raise ValueError(loi_mk)
    if vai_tro == "benh_vien":
        cong_ty_ma = None
    elif not any(c["ma"] == cong_ty_ma for c in doc_cau_hinh()["cong_ty"]):
        raise ValueError(f"Mã công ty không có trong data/cau_hinh.json: {cong_ty_ma}")
    muoi = secrets.token_hex(16)
    moi = {"ten_dang_nhap": ten, "vai_tro": vai_tro, "cong_ty_ma": cong_ty_ma, "muoi": muoi, "lan": PBKDF2_LAN,
           "bam": bam_mat_khau(mat_khau, muoi)}
    with QL_LOCK:
        ds = [t for t in doc_tai_khoan() if t["ten_dang_nhap"].lower() != ten.lower()]
        ds.append(moi)
        ghi_tai_khoan(ds)
    return moi


def xac_thuc(ten, mat_khau):
    """Trả về tài khoản nếu đúng. Luôn băm một lần dù tên không tồn tại để thời gian không lộ tên nào có thật."""
    tk = next((t for t in doc_tai_khoan() if t["ten_dang_nhap"].lower() == ten.strip().lower()), None)
    h = bam_mat_khau(mat_khau, tk["muoi"] if tk else "00" * 16, tk["lan"] if tk else PBKDF2_LAN)
    dung = hmac.compare_digest(h, tk["bam"] if tk else "0" * 64)
    return tk if (tk and dung) else None


def phai_doi_mat_khau(tk, mat_khau):
    """Mật khẩu vừa dùng đăng nhập không đạt quy định hiện tại (ví dụ mật khẩu rỗng của tài khoản cũ) → bắt đổi."""
    return kiem_tra_mat_khau(tk["ten_dang_nhap"], mat_khau) is not None


def tao_phien(tk, doi_mk=False):
    token = secrets.token_urlsafe(32)
    with QL_LOCK:
        now = time.monotonic()
        for k in [k for k, v in PHIEN.items() if v["het"] < now or v["bat_dau"] + PHIEN_TOI_DA_GIAY < now]:
            del PHIEN[k]
        PHIEN[token] = {"tk": tk["ten_dang_nhap"], "vai_tro": tk.get("vai_tro", "cong_ty"), "cty": tk.get("cong_ty_ma"),
                        "bam": tk["bam"], "het": now + PHIEN_GIAY, "bat_dau": now, "doi_mk": bool(doi_mk)}
    return token


def lay_phien(token, gia_han=True):
    """Phiên còn hạn (và gia hạn thêm nếu gia_han) hoặc None.
    Phiên mất hiệu lực khi tài khoản bị xóa, đổi mật khẩu, đổi vai trò / công ty, hoặc quá thời hạn tối đa."""
    if not token:
        return None
    with QL_LOCK:
        p = PHIEN.get(token)
    if not p:
        return None
    tk = next((t for t in doc_tai_khoan() if t["ten_dang_nhap"].lower() == p["tk"].lower()), None)
    con_dung = (tk is not None and hmac.compare_digest(tk["bam"], p["bam"])
                and tk.get("vai_tro", "cong_ty") == p["vai_tro"] and tk.get("cong_ty_ma") == p["cty"])
    with QL_LOCK:
        p = PHIEN.get(token)
        if not p:
            return None
        now = time.monotonic()
        if not con_dung or p["het"] < now or p["bat_dau"] + PHIEN_TOI_DA_GIAY < now:
            del PHIEN[token]
            return None
        if gia_han:
            p["het"] = min(now + PHIEN_GIAY, p["bat_dau"] + PHIEN_TOI_DA_GIAY)
        return dict(p)


def huy_phien(token):
    with QL_LOCK:
        PHIEN.pop(token, None)


def huy_moi_phien(ten):
    """Đăng xuất mọi nơi đang dùng tài khoản này (sau khi đổi mật khẩu)."""
    with QL_LOCK:
        for k in [k for k, v in PHIEN.items() if v["tk"].lower() == ten.lower()]:
            del PHIEN[k]


def _khoa_thu_sai(ip, ten):
    """Các khóa đếm sai: (máy, tài khoản), (máy, mọi tài khoản), (mọi máy, tài khoản) cùng hạn mức."""
    ten = ten.strip().lower()
    return (((ip, ten), SAI_TOI_DA), ((ip, "*"), SAI_TOI_DA * 4), (("*", ten), SAI_TOI_DA_TAI_KHOAN))


def con_bi_khoa(ip, ten):
    now = time.monotonic()
    with QL_LOCK:
        return max((max(0, THU_SAI[k][1] - now) for k, _ in _khoa_thu_sai(ip, ten) if k in THU_SAI), default=0)


def ghi_dang_nhap_sai(ip, ten):
    now = time.monotonic()
    with QL_LOCK:
        if len(THU_SAI) > 10_000:                              # dọn mục cũ để bộ nhớ không tăng mãi
            for k in [k for k, v in THU_SAI.items() if v[3] + 86_400 < now and v[1] < now]:
                del THU_SAI[k]
        for k, han_muc in _khoa_thu_sai(ip, ten):
            n, khoa, so_lan_khoa, sai_cuoi = THU_SAI.get(k, [0, 0, 0, now])
            if so_lan_khoa and now - sai_cuoi > 86_400:              # một ngày không sai nữa thì quên các lần khóa trước
                so_lan_khoa = 0
            n = 0 if khoa and khoa < now else n
            n += 1
            if n >= han_muc:
                so_lan_khoa += 1
                khoa, n = now + min(KHOA_GIAY * 2 ** (so_lan_khoa - 1), KHOA_TOI_DA_GIAY), 0
            THU_SAI[k] = [n, khoa if khoa > now else 0, so_lan_khoa, now]


def xoa_dang_nhap_sai(ip, ten):
    ten = ten.strip().lower()
    with QL_LOCK:
        THU_SAI.pop((ip, ten), None)
        THU_SAI.pop(("*", ten), None)


def ghi_nhat_ky_dang_nhap(ip, ten, ket_qua):
    """ket_qua: dung | sai | bi_khoa | can_doi_mat_khau | doi_mat_khau | doi_mat_khau_sai | dang_xuat. Không bao giờ ghi mật khẩu."""
    dong = {"luc": datetime.now().astimezone().isoformat(timespec="seconds"), "ip": ip, "ten": ten[:80], "ket_qua": ket_qua}
    try:
        ghi_nhat_ky("dang_nhap", dong)
    except (OSError, sqlite3.Error) as e:
        sys.stderr.write(f"Không ghi được nhật ký đăng nhập: {e}\n")


def ban_ghi_cong_ty(cty_ma):
    """Danh sách tối thiểu cho công ty: không có CCCD đầy đủ, SĐT, địa chỉ, tiền sử."""
    out = []
    xn, vao_oh = doc_xac_nhan(), lan_vao_oh()
    for r in doc_db().get("khai_bao", []):
        if (r.get("cong_ty") or {}).get("ma") != cty_ma:
            continue
        cn, gt = r.get("ca_nhan") or {}, r.get("giay_to") or {}
        e = xn_cua(r, xn) or {}
        out.append({"id": r.get("ma", ""), "ho_ten": cn.get("ho_ten", ""), "gioi_tinh": cn.get("gioi_tinh", ""),
                    "ngay_sinh": cn.get("ngay_sinh", ""), "cccd4": str(gt.get("cccd", ""))[-4:],
                    "thoi_gian_gui": r.get("thoi_gian_gui", ""), "dot_kham": r.get("dot_kham", ""),
                    "xac_nhan": trang_thai_xn(r, xn), "goi": goi_cua(r, xn), "xac_nhan_luc": e.get("thoi_gian"),
                    "khoa": bool(da_vao_oh_cua(r, vao_oh))})                 # đã vào OH: công ty không tự đổi được
    return out


def _xml(s):
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(s))
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tao_xlsx(tieu_de, dong, ten_sheet="Danh sách", do_rong=None):
    """Tạo file .xlsx tối giản bằng thư viện chuẩn (zipfile). Mọi ô là chuỗi hoặc số; không có công thức."""
    def cot(i):
        return chr(65 + i)

    hang = []
    for r, row in enumerate([tieu_de] + dong, 1):
        o = []
        for c, v in enumerate(row):
            kieu = ' s="1"' if r == 1 else ""
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                o.append(f'<c r="{cot(c)}{r}"{kieu}><v>{v}</v></c>')
            else:
                o.append(f'<c r="{cot(c)}{r}"{kieu} t="inlineStr"><is><t xml:space="preserve">{_xml(v)}</t></is></c>')
        hang.append(f'<row r="{r}">{"".join(o)}</row>')
    do_rong = do_rong or [6, 34, 12, 14, 22, 20]
    cols = "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(do_rong[:len(tieu_de)]))
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook {ns} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{_xml(ten_sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "xl/styles.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet {ns}><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet {ns}><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(hang)}</sheetData></worksheet>',
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for ten, nd in files.items():
            z.writestr(ten, nd)
    return buf.getvalue()


def _ngay_vn(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if len(iso) >= 10 else iso


def _gio_vn(iso):
    return f"{_ngay_vn(iso)} {iso[11:16]}" if len(iso) >= 16 else iso


# ---------------------------------------------------------------- bệnh viện: xuất danh sách cho RPA
# File này chứa ĐỦ CCCD và số điện thoại (RPA cần để nhập OH) nên chỉ tài khoản bệnh viện mới tạo được.
# Không đưa tiền sử bệnh vào file.

WEB_BUNG = Path(os.environ.get("KSK_OUTPUT_DIR", str(BASE / "web bung"))).resolve()
NHAT_KY_XUAT = DATA / "nhat_ky_xuat.jsonl"     # ai xuất, lúc nào, mã nào (không chứa thông tin cá nhân)
BV_TU_XA = False                               # True: cho tài khoản bệnh viện đăng nhập từ máy khác
CHO_XAC_NHAN = {}                              # lan_id -> bản ghi nhật ký chờ trình duyệt báo đã lưu xong
XUAT_LOCK = threading.Lock()


def mo_dun_xuat():
    """tools/xuat_cho_rpa.py: định dạng cột đúng như RPA đọc (dùng chung, tránh lệch giữa hai nơi)."""
    if "xuat" not in _mod:
        spec = importlib.util.spec_from_file_location("ksk_xuat", BASE / "tools" / "xuat_cho_rpa.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _mod["xuat"] = m
    return _mod["xuat"]


def luat_rpa():
    """(ohdemo_record, ReviewRequired) của RPA để báo trước dòng RPA sẽ từ chối; None nếu thiếu openpyxl."""
    if "rpa" not in _mod:
        try:
            sys.path.insert(0, str(BASE / "RPA"))
            from shared.excel import ohdemo_record
            from shared.identity import ReviewRequired
            _mod["rpa"] = (ohdemo_record, ReviewRequired)
        except Exception:
            _mod["rpa"] = None
    return _mod["rpa"]


def van_de_rpa(rec):
    """Lý do RPA sẽ không nhập trọn dòng này (None = sẵn sàng)."""
    x = mo_dun_xuat()
    try:
        row = dict(zip(x.HEADER, x.dong(rec, "Việt Nam")))
    except (KeyError, ValueError, AttributeError, TypeError):
        return "Bản khai thiếu dữ liệu bắt buộc"
    luat = luat_rpa()
    if luat:
        ohdemo_record, ReviewRequired = luat
        try:
            r = ohdemo_record({"values": row})
        except ReviewRequired as e:
            return str(e)
        parts = r["address_parts"]
        return None if parts and parts[1] else "Địa chỉ: RPA không tách được Phường/Xã"
    if not row["Business Phone Number"]:
        return "Thiếu số điện thoại"
    return None


def lan_xuat_gan_nhat():
    """{mã khai báo: thời điểm xuất gần nhất} từ nhật ký xuất."""
    out = {}
    for j in doc_nhat_ky("xuat"):
        for ma in j.get("ids", []):
            out[ma] = j.get("thoi_gian", "")
    return out


def ghi_nhat_ky_xuat(muc):
    with XUAT_LOCK:
        ghi_nhat_ky("xuat", muc)


def che_sdt(sdt):
    s = str(sdt or "")
    return f"{s[:3]}****{s[-3:]}" if len(s) >= 7 else ""


def ngay_hop_le(v):
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            datetime.strptime(v, "%Y-%m-%d")
            return v
        except ValueError:
            pass
    return None


# ---------------------------------------------------------------- công ty xác nhận danh sách và lên gói khám
# Người khai báo xong ở trạng thái "chờ công ty xác nhận". Quản lý công ty xác nhận từng người kèm gói khám (một gói chung,
# có thể nâng gói cho vài người) hoặc loại khỏi danh sách. Bệnh viện chỉ thấy gói khám, đưa vào OH, in phiếu, xuất Excel
# và kiosk chỉ in cho người ĐÃ XÁC NHẬN; người bị loại không hiện ở bệnh viện.
# Bảng xac_nhan trong CSDL; trong bộ nhớ: {mã: {"trang_thai": "xac_nhan"|"loai", "goi", "cong_ty", "tai_khoan", "thoi_gian"}}

XN_LOCK = threading.Lock()
XN_TRANG_THAI = ("xac_nhan", "loai", "cho")


def xn_file():
    """File JSON cũ (trước khi có CSDL), chỉ để nhập dữ liệu một lần."""
    return DB_FILE.with_name("xac_nhan.json")


def doc_xac_nhan():
    with csdl() as con:
        return {h["ma"]: {k: h[k] for k in ("trang_thai", "goi", "cong_ty", "tai_khoan", "thoi_gian")}
                for h in con.execute("SELECT * FROM xac_nhan")}


def xn_cua(rec, xn=None):
    """Xác nhận còn hiệu lực của bản khai (bỏ qua nếu bản khai đã chuyển sang công ty khác sau khi xác nhận)."""
    e = (doc_xac_nhan() if xn is None else xn).get(rec.get("ma", ""))
    return e if e and e.get("cong_ty") == (rec.get("cong_ty") or {}).get("ma") else None


def trang_thai_xn(rec, xn=None):
    e = xn_cua(rec, xn)
    return e["trang_thai"] if e and e.get("trang_thai") in ("xac_nhan", "loai") else "cho"


def goi_cua(rec, xn=None):
    """Gói khám công ty đã xác nhận cho người này, hoặc None (chưa xác nhận / đã loại)."""
    e = xn_cua(rec, xn)
    return e["goi"] if e and e.get("trang_thai") == "xac_nhan" and e.get("goi") in GOI_KHAM else None


def da_vao_oh_cua(rec, vao_oh):
    t = vao_oh.get(rec.get("ma"))
    return t if t and t > ((rec.get("sua_lan_cuoi") or {}).get("thoi_gian") or "") else None


def luu_xac_nhan(cty_ma, tai_khoan, muc):
    """muc: [{"ma", "trang_thai": "xac_nhan"|"loai"|"cho", "goi"}] của công ty `cty_ma`.
    Người đã đưa vào OH không đổi được trạng thái/gói (phải liên hệ bệnh viện). Trả (số người thay đổi, lỗi)."""
    if not isinstance(muc, list) or not muc or len(muc) > 20000:
        return 0, "Danh sách xác nhận không hợp lệ"
    theo_ma = {r.get("ma"): r for r in doc_db().get("khai_bao", []) if (r.get("cong_ty") or {}).get("ma") == cty_ma}
    vao_oh = lan_vao_oh()
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    with XN_LOCK:
        xn = doc_xac_nhan()
        doi, khoa = [], []
        for m in muc:
            if not isinstance(m, dict):
                return 0, "Danh sách xác nhận không hợp lệ"
            ma, tt, goi = m.get("ma"), m.get("trang_thai"), m.get("goi")
            rec = theo_ma.get(ma)
            if not rec:
                return 0, f"Mã {ma} không thuộc công ty này"
            if tt not in XN_TRANG_THAI or (tt == "xac_nhan" and goi not in GOI_KHAM):
                return 0, f"Trạng thái hoặc gói khám của {ma} không hợp lệ"
            cu = (trang_thai_xn(rec, xn), goi_cua(rec, xn))
            moi = (tt, goi if tt == "xac_nhan" else None)
            if cu == moi:
                continue
            if da_vao_oh_cua(rec, vao_oh):
                khoa.append(ma)
                continue
            doi.append((ma, moi))
        if khoa:
            return 0, ("Không đổi được người đã được bệnh viện đưa vào OH: " + ", ".join(khoa[:10])
                       + ("…" if len(khoa) > 10 else "") + ". Vui lòng liên hệ bệnh viện.")
        if doi:
            if postgres_store():
                store = postgres_store()
                with store.atomic():
                    for ma, (tt, goi) in doi:
                        store.save_confirmation(ma, tt, goi, cty_ma, tai_khoan, now)
                        ghi_nhat_ky("xac_nhan", {"thoi_gian": now, "tai_khoan": tai_khoan, "cong_ty": cty_ma,
                                                "ma": ma, "trang_thai": tt, "goi": goi})
                return len(doi), None
            with csdl() as con:                                         # một giao dịch: xác nhận + nhật ký (không ghi tên, CCCD)
                for ma, (tt, goi) in doi:
                    if tt == "cho":
                        con.execute("DELETE FROM xac_nhan WHERE ma = ?", (ma,))
                    else:
                        con.execute("INSERT INTO xac_nhan (ma, trang_thai, goi, cong_ty, tai_khoan, thoi_gian) VALUES (?, ?, ?, ?, ?, ?) "
                                    "ON CONFLICT(ma) DO UPDATE SET trang_thai = excluded.trang_thai, goi = excluded.goi, "
                                    "cong_ty = excluded.cong_ty, tai_khoan = excluded.tai_khoan, thoi_gian = excluded.thoi_gian",
                                    (ma, tt, goi, cty_ma, tai_khoan, now))
                    ghi_nhat_ky("xac_nhan", {"thoi_gian": now, "tai_khoan": tai_khoan, "cong_ty": cty_ma, "ma": ma,
                                             "trang_thai": tt, "goi": goi}, con)
    return len(doi), None


def dong_benh_vien(r, da_xuat, da_vao_oh=None, xn=None):
    """Một dòng cho trang bệnh viện: CCCD và số điện thoại đã che; không có tiền sử bệnh."""
    cn, gt = r.get("ca_nhan") or {}, r.get("giay_to") or {}
    return {"id": r.get("ma", ""), "cong_ty_ma": (r.get("cong_ty") or {}).get("ma", ""),
            "cong_ty_ten": (r.get("cong_ty") or {}).get("ten", ""),
            "ho_ten": cn.get("ho_ten", ""), "gioi_tinh": cn.get("gioi_tinh", ""), "ngay_sinh": cn.get("ngay_sinh", ""),
            "cccd4": str(gt.get("cccd", ""))[-4:], "sdt_che": che_sdt(cn.get("so_dien_thoai")),
            "thoi_gian_gui": r.get("thoi_gian_gui", ""), "van_de": van_de_rpa(r), "da_xuat": da_xuat.get(r.get("ma")),
            "da_vao_oh": (lambda t: t if t and t > ((r.get("sua_lan_cuoi") or {}).get("thoi_gian") or "") else None)(
                da_vao_oh.get(r.get("ma")) if da_vao_oh else None),
            "sua_lan_cuoi": (r.get("sua_lan_cuoi") or {}).get("thoi_gian"),
            "goi": goi_cua(r, xn), "xac_nhan": trang_thai_xn(r, xn),                # gói chỉ có khi công ty đã xác nhận
            "bao_sai": bao_sai().get(r.get("ma"))}


def du_lieu_benh_vien(ngay=None):
    cfg = doc_cau_hinh()
    tat_ca = [r for r in doc_db().get("khai_bao", []) if r.get("loai_khach") != "le"]     # khách lẻ: tab riêng
    theo_ngay = {}
    for r in tat_ca:
        d = str(r.get("thoi_gian_gui", ""))[:10]
        if d:
            theo_ngay[d] = theo_ngay.get(d, 0) + 1
    ngay = ngay_hop_le(ngay) or (max(theo_ngay) if theo_ngay else date.today().isoformat())
    da_xuat = lan_xuat_gan_nhat()
    vao_oh = lan_vao_oh()
    xn = doc_xac_nhan()
    rows = [dong_benh_vien(r, da_xuat, vao_oh, xn) for r in tat_ca
            if str(r.get("thoi_gian_gui", ""))[:10] == ngay and trang_thai_xn(r, xn) != "loai"]       # người bị công ty loại: không hiện
    ds = [{"ma": c["ma"], "ten": c["ten"], "so": sum(x["cong_ty_ma"] == c["ma"] for x in rows)} for c in cfg["cong_ty"]]
    biet = {c["ma"] for c in ds}
    for ma in sorted({x["cong_ty_ma"] for x in rows} - biet):   # công ty đã bị bỏ khỏi cấu hình nhưng vẫn có bản khai
        ds.append({"ma": ma, "ten": ma or "(không rõ)", "so": sum(x["cong_ty_ma"] == ma for x in rows)})
    return {"ngay": ngay, "ngay_co_du_lieu": [{"ngay": d, "so": n} for d, n in sorted(theo_ngay.items(), reverse=True)[:7]],
            "cong_ty": ds, "ban_ghi": rows, "thu_muc_mac_dinh": f"{WEB_BUNG.name}\\{date.today():%d-%m-%Y}"}


def tao_file_rpa(ngay, cong_ty_chon):
    """Mỗi công ty một file. Trả về [(mã công ty, tên file, nội dung bytes, [mã khai báo])]."""
    x = mo_dun_xuat()
    tat_ca = doc_db().get("khai_bao", [])
    xn = doc_xac_nhan()
    now = datetime.now()
    out = []
    for ma in cong_ty_chon:
        recs = [r for r in tat_ca if (r.get("cong_ty") or {}).get("ma") == ma and str(r.get("thoi_gian_gui", ""))[:10] == ngay
                and goi_cua(r, xn)]                                  # chỉ người công ty đã xác nhận
        recs.sort(key=lambda r: str(r.get("thoi_gian_gui", "")))
        dong, ids = [], []
        for r in recs:
            try:
                dong.append(x.dong(r, "Việt Nam"))
                ids.append(r.get("ma", ""))
            except (KeyError, ValueError, AttributeError, TypeError):
                continue   # bản khai hỏng: trang đã báo "thiếu dữ liệu bắt buộc"
        if not dong:
            continue
        an_toan = re.sub(r"[^A-Za-z0-9-]", "", ma) or "CTY"
        ten = f"DS_app_{an_toan}_{ngay[8:10]}{ngay[5:7]}{ngay[0:4]}_{now:%H%M%S}.xlsx"
        data = tao_xlsx(x.HEADER, dong, "Sheet1", do_rong=[12, 8, 16, 18, 16, 14, 8, 50, 20, 12, 18, 16, 16, 16])
        out.append((ma, ten, data, ids))
    return out


def luu_vao_web_bung(files):
    """Ghi các file vào web bung/<hôm nay>/ (ghi file tạm rồi đổi tên). Không ghi đè file đã có."""
    folder = WEB_BUNG / date.today().strftime("%d-%m-%Y")
    folder.mkdir(parents=True, exist_ok=True)
    ket_qua = []
    for ma, ten, data, ids in files:
        path, n = folder / ten, 1
        while path.exists():
            n += 1
            path = folder / f"{Path(ten).stem}_{n}.xlsx"
        tmp = path.with_name("~" + path.name + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        ket_qua.append((ma, path, ids))
    return folder, ket_qua


# ---------------------------------------------------------------- "Tạo danh sách": đưa thẳng vào OH bằng RPA
# Server chỉ chuẩn bị dữ liệu và theo dõi; tools/rpa_web.py (tiến trình riêng) điều khiển OH. Mỗi lúc một lượt.

OH_WORKER = BASE / "tools" / "rpa_web.py"
NHAT_KY_OH = DATA / "nhat_ky_oh.jsonl"      # ai đưa, lúc nào, mã nào, PID, kết quả (không có tên, CCCD, số điện thoại)
OH_CHO_NOI = 40                             # giây chờ tiến trình RPA nối được với OH
LUOT = None                                 # lượt đang chạy hoặc vừa xong (chỉ trong bộ nhớ)
LUOT_LOCK = threading.Lock()
DA_VAO_OH = ("tao", "cap_nhat", "khong_doi", "can_dien")     # đã có hồ sơ trên OH
LOAI_THEO_CHU = (("Đang xử lý", "dang"), ("Đã tạo", "tao"), ("Đã cập nhật", "cap_nhat"), ("Không đổi", "khong_doi"),
                 ("Cần điền tay", "can_dien"), ("Đã dừng", "dung"), ("Lỗi", "loi"))


def lan_vao_oh():
    """{mã khai báo: lần gần nhất RPA đưa được vào OH} theo nhật ký."""
    out = {}
    for j in doc_nhat_ky("oh"):
        if j.get("ket_qua") in DA_VAO_OH:
            out[j.get("ma")] = j.get("thoi_gian", "")
    return out


def chuan_bi_oh(ngay, cong_ty_chon, bo_qua_da_vao):
    """(header, dòng gửi cho RPA, dòng hiển thị). Thứ tự: theo công ty trong cấu hình rồi theo giờ gửi."""
    x = mo_dun_xuat()
    thu_tu = {c["ma"]: i for i, c in enumerate(doc_cau_hinh()["cong_ty"])}
    ma_cty = lambda r: (r.get("cong_ty") or {}).get("ma")
    xn = doc_xac_nhan()
    recs = [r for r in doc_db().get("khai_bao", []) if ma_cty(r) in cong_ty_chon and str(r.get("thoi_gian_gui", ""))[:10] == ngay
            and goi_cua(r, xn)]                                       # chỉ người công ty đã xác nhận
    recs.sort(key=lambda r: (thu_tu.get(ma_cty(r), 999), str(ma_cty(r)), str(r.get("thoi_gian_gui", ""))))
    da_vao = lan_vao_oh() if bo_qua_da_vao else {}
    gui_di, hien = [], []
    for r in recs:
        ma = r.get("ma", "")
        if ma in da_vao and da_vao[ma] > ((r.get("sua_lan_cuoi") or {}).get("thoi_gian") or ""):
            continue                                              # đã vào OH và không sửa gì sau đó
        muc = {"ma": ma, "ho_ten": (r.get("ca_nhan") or {}).get("ho_ten", ""), "cong_ty": (r.get("cong_ty") or {}).get("ten", ""),
               "loai": "cho", "chi_tiet": ""}
        try:
            values = {k: str(v) for k, v in zip(x.HEADER, x.dong(r, "Việt Nam"))}
        except (KeyError, ValueError, AttributeError, TypeError):
            muc.update(loai="loi", chi_tiet="Bản khai thiếu dữ liệu bắt buộc; không đưa vào OH")
        else:
            gui_di.append({"ma": ma, "line": len(gui_di) + 2, "values": values})
        hien.append(muc)
    return x.HEADER, gui_di, hien


def luot_cong_khai():
    """Trạng thái lượt chạy cho trang bệnh viện (không gồm tiến trình)."""
    with LUOT_LOCK:
        if not LUOT:
            return None
        return json.loads(json.dumps({k: v for k, v in LUOT.items() if not k.startswith("_")}, ensure_ascii=False))


def _ghi_ket_qua_oh(luot, muc):
    m = re.search(r"PID (\w+)", muc["chi_tiet"])
    dong = {"thoi_gian": datetime.now().astimezone().isoformat(timespec="seconds"), "tai_khoan": luot["tai_khoan"], "lan_id": luot["id"],
            "ma": muc["ma"], "ket_qua": muc["loai"], "pid": m.group(1) if m else None}
    ghi_nhat_ky("oh", dong)


def _ghi_csdl_an_toan(viec, *a, **k):
    """Ghi vào CSDL từ luồng theo dõi RPA: lỗi ghi không được làm dừng việc theo dõi (báo ra cửa sổ server)."""
    try:
        viec(*a, **k)
    except (OSError, sqlite3.Error, ValueError) as e:
        sys.stderr.write(f"Không ghi được kết quả RPA vào CSDL ({viec.__name__}): {e}\n")


def _theo_doi_rpa(luot, proc, tin_dau):
    """Luồng đọc kết quả từ tiến trình RPA; mọi kết quả, nhật ký thay đổi ghi ngay vào CSDL."""
    for line in proc.stdout:
        try:
            tin = json.loads(line)
            su_kien = tin["su_kien"]
        except (ValueError, KeyError, TypeError):
            continue
        ghi = None
        with LUOT_LOCK:
            if su_kien == "san_sang":
                luot.update(trang_thai="dang_chay", _da_noi=True)
                ghi = (lambda: _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "dang_chay"))
            elif su_kien == "dong":
                muc = next((d for d in luot["dong"] if d["ma"] == tin.get("ma")), None)
                if muc:
                    chu = str(tin.get("trang_thai", ""))
                    muc["loai"] = next((l for dau, l in LOAI_THEO_CHU if chu.startswith(dau)), "loi")
                    muc["chi_tiet"] = chu
                    m = dict(muc)

                    def ghi():
                        _ghi_csdl_an_toan(oh_cap_nhat_dong, luot["id"], m["ma"], m["loai"], m["chi_tiet"])
                        if m["loai"] not in ("dang", "dung"):
                            _ghi_csdl_an_toan(_ghi_ket_qua_oh, luot, m)
            elif su_kien == "thay_doi" and isinstance(tin.get("entry"), dict):
                e = tin["entry"]
                ma = luot.get("_dong_ma", {}).get(e.get("line"))
                ghi = (lambda: _ghi_csdl_an_toan(oh_ghi_thay_doi, luot["id"], ma, e))
            elif su_kien == "xong":
                luot.update(trang_thai="xong", ds_loi=None)
                ghi = (lambda: _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "xong", "", True))
            elif su_kien == "loi":
                luot.update(trang_thai="loi", thong_bao=str(tin.get("loi", "Lỗi không rõ")))
                tb = luot["thong_bao"]
                ghi = (lambda: _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "loi", tb, True))
        if ghi:
            ghi()
        tin_dau.set()
    proc.wait()
    bat_thuong = False
    with LUOT_LOCK:
        if luot["trang_thai"] in ("dang_noi", "dang_chay"):
            luot.update(trang_thai="loi", thong_bao="Tiến trình RPA dừng bất thường. Kiểm tra người đang xử lý trên OH rồi chạy lại.")
            bat_thuong = True
        for d in luot["dong"]:
            if d["loai"] in ("cho", "dang"):
                d.update(loai="dung", chi_tiet="Chưa xử lý xong")
    if bat_thuong and luot.get("_da_noi"):
        _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "loi", luot["thong_bao"], True)
    tin_dau.set()


GIAY_MOI_O = None                           # --rpa-giay-moi-o: ghi đè cấu hình (ví dụ 0 khi kiểm thử)


def giay_moi_o():
    """Tốc độ điền của RPA: mỗi ô (ghi chữ / chọn mục) trên OH kéo dài ít nhất bấy nhiêu giây (cau_hinh.json "rpa_giay_moi_o";
    0 hoặc không có = nhanh nhất). Giới hạn 0–5 giây."""
    try:
        gt = GIAY_MOI_O if GIAY_MOI_O is not None else doc_cau_hinh().get("rpa_giay_moi_o")
        return max(0.0, min(5.0, float(gt or 0)))
    except (TypeError, ValueError):
        return 0.0


def bat_dau_rpa(tai_khoan, ngay, cong_ty_chon, bo_qua_da_vao):
    """Mở tiến trình RPA và chờ nó nối được với OH. Trả (mã HTTP, dữ liệu)."""
    global LUOT
    header, gui_di, hien = chuan_bi_oh(ngay, cong_ty_chon, bo_qua_da_vao)
    if not gui_di:
        return HTTPStatus.BAD_REQUEST, {"loi": "Không có ai để đưa vào OH (chưa được công ty xác nhận, đã vào OH hết, hoặc bản khai thiếu dữ liệu)."}
    now = datetime.now()
    luot = {"id": secrets.token_urlsafe(9), "trang_thai": "dang_noi", "ngay": ngay, "bat_dau": now.astimezone().isoformat(timespec="seconds"),
            "tai_khoan": tai_khoan, "dong": hien, "thong_bao": "", "ds_loi": None, "yeu_cau_dung": False}
    with LUOT_LOCK:
        if LUOT and LUOT["trang_thai"] in ("dang_noi", "dang_chay"):
            return HTTPStatus.CONFLICT, {"loi": "RPA đang chạy một danh sách khác. Chờ xong hoặc bấm Dừng."}
        if LE_DANG:
            return HTTPStatus.CONFLICT, {"loi": f"RPA đang nhập khách lẻ {LE_DANG['ma']} vào OH. Chờ xong (khoảng một phút) rồi bấm lại."}
        truoc, LUOT = LUOT, luot
    viec = {"header": header, "rows": gui_di, "folder": str(WEB_BUNG / date.today().strftime("%d-%m-%Y")),
            "file_name": f"DS_app_OH_{ngay[8:10]}{ngay[5:7]}{ngay[0:4]}_{now:%H%M%S}.xlsx",   # tên lượt chạy, không tạo file này
            "giay_moi_o": giay_moi_o()}
    luot["_dong_ma"] = {g["line"]: g["ma"] for g in gui_di}
    try:                                                     # ghi lượt + giá trị sẽ điền vào OH TRƯỚC khi RPA chạy
        oh_ghi_lan_moi(luot, viec["file_name"], gui_di)
    except (OSError, sqlite3.Error) as e:
        with LUOT_LOCK:
            LUOT = truoc
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"loi": f"Không ghi được lượt chạy vào cơ sở dữ liệu: {e}"}
    tin_dau = threading.Event()
    try:
        proc = subprocess.Popen([sys.executable, "-I", str(OH_WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        proc.stdin.write(json.dumps(viec, ensure_ascii=False) + "\n")
        proc.stdin.flush()
    except OSError as e:
        with LUOT_LOCK:
            LUOT = truoc
        _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "khong_noi_duoc", f"Không mở được tiến trình RPA: {e}", True)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"loi": f"Không mở được tiến trình RPA: {e}"}
    luot["_proc"] = proc
    threading.Thread(target=_theo_doi_rpa, args=(luot, proc, tin_dau), daemon=True).start()
    xong = tin_dau.wait(OH_CHO_NOI)                          # tin đầu tiên: "san_sang" hoặc "loi"
    with LUOT_LOCK:
        da_noi, thong_bao = luot.get("_da_noi", False), luot["thong_bao"]
    if not da_noi:                                           # không bắt đầu được: bỏ lượt này, giữ kết quả lượt trước
        proc.kill()
        with LUOT_LOCK:
            LUOT = truoc
        tb = thong_bao if xong and thong_bao else f"Không nối được với OH sau {OH_CHO_NOI} giây."
        _ghi_csdl_an_toan(oh_ket_thuc_lan, luot["id"], "khong_noi_duoc", tb, True)
        return HTTPStatus.UNPROCESSABLE_ENTITY, {"loi": tb}
    return HTTPStatus.OK, {"luot": luot_cong_khai()}


MA_LOI = [   # (chữ có trong lý do, mã lỗi, nhóm) — theo thứ tự ưu tiên
    ("TRUNG-HO-SO", "TRUNG-HO-SO", "Hồ sơ trùng"), ("OH-GIAO-DIEN", "OH-GIAO-DIEN", "OH"),          # RPA khách lẻ
    ("Cửa sổ OH đã đóng", "OH-DONG", "OH"), ("Mất kết nối", "OH-DONG", "OH"), ("Hết thời gian chờ", "OH-CHO", "OH"),
    ("Không điều khiển được", "OH-LOI", "OH"), ("Lỗi khi điều khiển OH", "OH-LOI", "OH"), ("Kết quả tìm kiếm không phải", "OH-THAO-TAC", "OH"),
    ("cùng tên và năm sinh", "TRUNG-HO-SO", "Hồ sơ trùng"), ("cùng họ tên và năm sinh", "TRUNG-HO-SO", "Hồ sơ trùng"),
    ("Trùng tên và số điện thoại", "TRUNG-HO-SO", "Hồ sơ trùng"), ("không khớp", "LECH-DU-LIEU", "Dữ liệu sau khi lưu lệch"),
    ("Số điện thoại", "SO-DIEN-THOAI", "Số điện thoại"), ("Ngày sinh", "NGAY-SINH", "Ngày sinh"), ("Giới tính", "GIOI-TINH", "Giới tính"),
    ("Thiếu họ", "HO-TEN", "Họ tên"), ("ký tự không hợp lệ", "HO-TEN", "Họ tên"), ("Phường/Xã", "DIA-CHI", "Địa chỉ"),
    ("Địa chỉ", "DIA-CHI", "Địa chỉ"), ("Nationality", "QUOC-TICH", "Quốc tịch"), ("Title", "DANH-XUNG", "Danh xưng"),
    ("Bản khai thiếu dữ liệu", "BAN-KHAI", "Bản khai thiếu dữ liệu"), ("Đã dừng", "DA-DUNG", "Đã dừng giữa chừng"),
]
TEN_LOAI = {"loi": "Lỗi", "can_dien": "Cần điền tay"}


def ma_loi(ly_do):
    for chu, ma, nhom in MA_LOI:
        if chu.casefold() in ly_do.casefold():
            return ma, nhom
    return "KHAC", "Khác"


def excel_loi_oh(lan_id):
    """(tên file, bytes) danh sách Lỗi / Cần điền tay của lượt chạy (đọc từ CSDL), hoặc None.
    Thông tin cá nhân lấy từ giá trị ĐÃ GỬI vào OH ở lượt đó (không phải bản khai hiện tại)."""
    lan = doc_oh_lan(lan_id) if lan_id else []
    if not lan:
        return None
    ngay = lan[0]["ngay_dang_ky"] or ""
    dong = [d for d in doc_oh_dong(lan_id) if d["ket_qua"] in TEN_LOAI]
    if not dong:
        return None
    ra = []
    for i, d in enumerate(dong, 1):
        ly_do = re.sub(r"^(Lỗi|Cần điền tay) · ", "", d["ly_do"] or "")
        m = re.search(r"PID (\w+)", ly_do)
        ma, nhom = ma_loi(ly_do)
        v = d["du_lieu_gui"] or {}
        if v:
            thong_tin = [_ten_tu_cot(v) or d["ho_ten"], v.get("Policy Name") or d["cong_ty"], v.get("Sex", ""), v.get("Date Of Birth", ""),
                         v.get("National ID", ""), v.get("Business Phone Number", ""), v.get("Patient Address", "")]
        else:                                               # không gửi được (bản khai thiếu dữ liệu): lấy bản khai hiện tại
            r = tim_ban_ghi(d["ma"]) or {}
            cn, gt = r.get("ca_nhan") or {}, r.get("giay_to") or {}
            tt = gt.get("thuong_tru") or {}
            thong_tin = [cn.get("ho_ten", d["ho_ten"]), d["cong_ty"], cn.get("gioi_tinh", ""), _ngay_vn(cn.get("ngay_sinh", "")),
                         str(gt.get("cccd", "")), str(cn.get("so_dien_thoai", "")),
                         ", ".join(x for x in (tt.get("so_nha_duong"), tt.get("phuong_xa"), tt.get("tinh")) if x)]
        ra.append([i, d["ma"], ma, nhom, TEN_LOAI[d["ket_qua"]], ly_do, d["pid"] or (m.group(1) if m else "")] + thong_tin)
    tieu_de = ["STT", "Mã đăng ký", "Mã lỗi", "Nhóm lỗi", "Trạng thái", "Lý do", "PID (nếu có)", "Họ và tên", "Công ty",
               "Giới tính", "Ngày sinh", "Số CCCD", "Số điện thoại", "Địa chỉ thường trú"]
    data = tao_xlsx(tieu_de, ra, "ds lỗi OH", do_rong=[6, 12, 16, 22, 14, 60, 13, 26, 16, 10, 12, 16, 14, 50])
    return f"ds_loi_OH_{ngay[8:10]}{ngay[5:7]}{ngay[0:4]}_{datetime.now():%H%M%S}.xlsx", data


def dung_rpa():
    with LUOT_LOCK:
        if not LUOT or LUOT["trang_thai"] not in ("dang_noi", "dang_chay"):
            return False
        LUOT["yeu_cau_dung"] = True
        proc = LUOT.get("_proc")
    try:
        proc.stdin.write("dung\n")
        proc.stdin.flush()
    except (OSError, ValueError, AttributeError):
        pass
    return True


# ---------------------------------------------------------------- khách lẻ khám tổng quát
# Màn hình tại quầy (/quay) hiện mã QR đổi mỗi 60 giây (và đổi ngay khi có người vừa quét). Mỗi mã chứa một token ngẫu
# nhiên 144 bit, hạn 90 giây, dùng 1 lần. Khách quét → /le?t=<token> (CHỈ cổng HTTPS của --dien-thoai, Wi-Fi nội bộ)
# → phiên khai báo 30 phút (cookie), gửi được MỘT bản khai. Bản khai khách lẻ (mã KL-xxxx) "chờ duyệt"; lễ tân duyệt xong
# thì tự vào hàng đợi RPA — mỗi lúc MỘT khách, không chạy cùng lượt "Tạo danh sách" của khách đoàn.
# Token, phiên khai báo, hàng đợi chỉ trong bộ nhớ: khởi động lại server thì khách quét lại mã; khách "đã duyệt" mà chưa
# chạy thì lễ tân bấm "Đưa vào OH" lại.

QUAY_DOI_GIAY = 60                          # mã QR trên màn hình quầy đổi sau ngần này giây
TOKEN_HAN_GIAY = 90                         # token trong mã QR hết hạn sau ngần này giây
PHIEN_LE_GIAY = 30 * 60                     # phiên khai báo của khách lẻ
LE_THU_GIOI_HAN = (10, 300)                 # tối đa 10 lần mở mã sai / 5 phút mỗi IP
LE_CHO_TOI_DA = 240                         # giây tối đa cho một việc RPA của khách lẻ
COOKIE_LE = "ksk_le"
COOKIE_QUAY = "ksk_quay"                    # màn hình phụ tại quầy (mã ghép cố định, lưu trong CSDL)
QUET_LAI = "Vui lòng quét lại mã tại quầy"
QUAY_LOCK = threading.Lock()
QUAY = {"tokens": {}, "hien": None, "seq": 0}
LE_PHIEN = {}                               # mã phiên -> {tao, het, da_gui}
LE_THU = {}                                 # ip -> [thời điểm mở mã sai]


def quay_token(now=None):
    """Token đang hiện trên màn hình quầy; tạo mới khi đã quá 60 giây hoặc vừa có người dùng."""
    now = time.time() if now is None else now
    with QUAY_LOCK:
        tk = QUAY["tokens"]
        for t in [t for t, v in tk.items() if now - v["tao"] >= TOKEN_HAN_GIAY]:
            del tk[t]
        cur = QUAY["hien"]
        if not cur or cur not in tk or tk[cur]["dung"] or now - tk[cur]["tao"] >= QUAY_DOI_GIAY:
            cur = secrets.token_urlsafe(18)
            tk[cur] = {"tao": now, "dung": False}
            QUAY["hien"] = cur
            QUAY["seq"] += 1
        return {"token": cur, "seq": QUAY["seq"], "doi_sau": max(0, int(QUAY_DOI_GIAY - (now - tk[cur]["tao"]))),
                "han_giay": TOKEN_HAN_GIAY}


def dung_token(token, ip, now=None):
    """Khách mở /le?t=token: token đúng, chưa dùng, chưa hết hạn → đánh dấu đã dùng, mở phiên khai báo.
    Trả (mã phiên, None) hoặc (None, câu báo)."""
    now = time.time() if now is None else now
    with QUAY_LOCK:
        sai = [t for t in LE_THU.get(ip, []) if now - t < LE_THU_GIOI_HAN[1]]
        LE_THU[ip] = sai
        if len(sai) >= LE_THU_GIOI_HAN[0]:
            return None, "Quét sai quá nhiều lần. Vui lòng chờ vài phút rồi quét lại mã tại quầy."
        hop = isinstance(token, str) and re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token)
        v = QUAY["tokens"].get(token) if hop else None
        if not v or v["dung"] or now - v["tao"] >= TOKEN_HAN_GIAY:
            sai.append(now)
            return None, QUET_LAI
        v["dung"] = True
        for p in [p for p, x in LE_PHIEN.items() if x["het"] <= now]:
            del LE_PHIEN[p]
        phien = secrets.token_urlsafe(24)
        LE_PHIEN[phien] = {"tao": now, "het": now + PHIEN_LE_GIAY, "da_gui": None}
        return phien, None


def phien_le(phien, now=None):
    """Phiên khai báo khách lẻ còn hạn (bản sao) hoặc None."""
    now = time.time() if now is None else now
    with QUAY_LOCK:
        x = LE_PHIEN.get(phien) if phien else None
        return dict(x) if x and x["het"] > now else None


def phien_le_da_gui(phien, ma):
    with QUAY_LOCK:
        if phien in LE_PHIEN:
            LE_PHIEN[phien]["da_gui"] = ma


def ma_ghep_quay():
    """Mã ghép CỐ ĐỊNH cho màn hình phụ tại quầy (lưu trong CSDL, không đổi khi khởi động lại)."""
    with csdl() as con:
        m = tt_doc(con, "ma_ghep_quay")
        if not m:
            m = secrets.token_urlsafe(12)
            tt_ghi(con, "ma_ghep_quay", m)
    return m


def quay_cong_khai():
    """Nội dung cho màn hình QR tại quầy. (dữ liệu, mã HTTP)."""
    if not GHEP.get("goc"):
        return {"loi": "Chưa bật cổng HTTPS cho điện thoại: chạy server với --dien-thoai để khách quét mã QR khai báo."}, HTTPStatus.SERVICE_UNAVAILABLE
    t = quay_token()
    return {"url": f"{GHEP['goc']}/le?t={t['token']}", "seq": t["seq"], "doi_sau": t["doi_sau"], "han_giay": t["han_giay"]}, HTTPStatus.OK


# ---- hàng đợi RPA của khách lẻ: mỗi lúc một việc ("tra": chỉ tra PID, không ghi; "nhap": đưa vào OH)
LE_LOCK = threading.Lock()
LE_HANG = []                                # [{"loai", "ma", "tai_khoan", "them_luc"}]
LE_DANG = None                              # việc đang chạy
LE_TAM_DUNG = None                          # câu báo khi hàng đợi dừng vì lỗi giao diện OH (OH-GIAO-DIEN): lễ tân bấm "Chạy tiếp"
LE_CO_VIEC = threading.Event()
LE_LUONG = {"t": None}


def le_hang_cong_khai():
    with LE_LOCK:
        return {"dang": dict(LE_DANG) if LE_DANG else None, "cho": [dict(v) for v in LE_HANG], "tam_dung": LE_TAM_DUNG}


def le_them_viec(loai, ma, tai_khoan):
    """Thêm việc vào hàng đợi; trả None hoặc câu lỗi (mã đã đang chờ / đang chạy)."""
    with LE_LOCK:
        if (LE_DANG and LE_DANG["ma"] == ma) or any(v["ma"] == ma for v in LE_HANG):
            return f"{ma} đang chờ hoặc đang chạy RPA."
        LE_HANG.append({"loai": loai, "ma": ma, "tai_khoan": tai_khoan, "them_luc": _gio()})
        if not LE_LUONG["t"] or not LE_LUONG["t"].is_alive():
            LE_LUONG["t"] = threading.Thread(target=_luong_le, daemon=True)
            LE_LUONG["t"].start()
    LE_CO_VIEC.set()
    return None


def le_dang_cho(ma):
    with LE_LOCK:
        return bool((LE_DANG and LE_DANG["ma"] == ma) or any(v["ma"] == ma for v in LE_HANG))


def le_chay_tiep():
    global LE_TAM_DUNG
    with LE_LOCK:
        LE_TAM_DUNG = None
    LE_CO_VIEC.set()


def _luong_le():
    global LE_DANG
    while True:
        LE_CO_VIEC.wait(2)
        with LE_LOCK:
            if LE_TAM_DUNG or not LE_HANG:
                LE_CO_VIEC.clear()
                continue
        viec, ban = None, False
        with LUOT_LOCK:                                         # không điều khiển OH cùng lúc với lượt của khách đoàn
            if LUOT and LUOT["trang_thai"] in ("dang_noi", "dang_chay"):
                ban = True
            else:
                with LE_LOCK:
                    if LE_HANG and not LE_TAM_DUNG:
                        viec = LE_HANG.pop(0)
                        LE_DANG = dict(viec, bat_dau=_gio())
        if ban:
            time.sleep(2)
            continue
        if not viec:
            continue
        try:
            _chay_viec_le(viec)
        except Exception as e:                                  # noqa: BLE001 — luồng hàng đợi không được chết
            sys.stderr.write(f"Lỗi khi chạy RPA cho khách lẻ {viec['ma']}: {e}\n")
        finally:
            with LE_LOCK:
                LE_DANG = None


def ma_loi_le(ly_do):
    """Mã lỗi cho khách lẻ: hồ sơ mơ hồ → TRUNG-HO-SO; không thấy cửa sổ / ô nhập như dự kiến → OH-GIAO-DIEN."""
    if ly_do.startswith("TRUNG-HO-SO"):
        return "TRUNG-HO-SO", "Hồ sơ trùng"
    ma, nhom = ma_loi(ly_do)
    if nhom == "OH" or "OH chưa được khởi động" in ly_do or "cửa sổ OH" in ly_do or "RPA dừng" in ly_do or "tiến trình RPA" in ly_do:
        return "OH-GIAO-DIEN", "OH"
    return ma, nhom


def _le_ghi(ma, sua):
    """Đọc – sửa – ghi MỘT bản khai khách lẻ trong khóa. sua(rec) trả None hoặc câu lỗi. Trả (rec, lỗi)."""
    with DB_LOCK:
        rec = doc_ban_ghi(ma)
        if not rec or rec.get("loai_khach") != "le":
            return None, "Không tìm thấy khách lẻ với mã này"
        loi = sua(rec)
        if loi:
            return None, loi
        ghi_ban_ghi(rec)
    return rec, None


def _chay_viec_le(viec):
    global LE_TAM_DUNG
    ma, loai = viec["ma"], viec["loai"]
    rec = doc_ban_ghi(ma)
    if not rec or rec.get("loai_khach") != "le":
        return
    if loai == "nhap" and rec.get("trang_thai") != "da_duyet":     # khóa theo bản ghi: đã vào OH / chưa duyệt thì không chạy
        return
    x = mo_dun_xuat()
    now = datetime.now()
    try:
        values = {k: str(v) for k, v in zip(x.HEADER, x.dong(rec, "Việt Nam"))}
    except (KeyError, ValueError, AttributeError, TypeError):
        values = None
    lan_id = secrets.token_urlsafe(9)
    viec_rpa = {"che_do": "le", "chi_tra": loai == "tra", "header": x.HEADER, "rows": [{"ma": ma, "line": 2, "values": values}],
                "folder": str(WEB_BUNG / date.today().strftime("%d-%m-%Y")), "file_name": f"KHACH_LE_{ma}_{now:%H%M%S}",
                "giay_moi_o": giay_moi_o()}
    ket = {"san_sang": False, "dong": None, "tra": None, "loi": None if values else "Bản khai thiếu dữ liệu bắt buộc"}
    if loai == "nhap":
        luot = {"id": lan_id, "trang_thai": "dang_noi", "ngay": str(rec.get("thoi_gian_gui", ""))[:10] or date.today().isoformat(),
                "bat_dau": now.astimezone().isoformat(timespec="seconds"), "tai_khoan": viec["tai_khoan"], "loai_khach": "le",
                "dong": [{"ma": ma, "ho_ten": (rec.get("ca_nhan") or {}).get("ho_ten", ""), "cong_ty": "Khách lẻ", "loai": "cho", "chi_tiet": ""}]}
        _ghi_csdl_an_toan(oh_ghi_lan_moi, luot, viec_rpa["file_name"], viec_rpa["rows"] if values else [])
    if values:
        try:
            proc = subprocess.Popen([sys.executable, "-I", str(OH_WORKER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            proc.stdin.write(json.dumps(viec_rpa, ensure_ascii=False) + "\n")
            proc.stdin.flush()
        except OSError as e:
            ket["loi"] = f"Không mở được tiến trình RPA: {e}"
        else:
            cho_noi = threading.Timer(OH_CHO_NOI, lambda: None if ket["san_sang"] else proc.kill())
            toi_da = threading.Timer(LE_CHO_TOI_DA, proc.kill)
            cho_noi.start()
            toi_da.start()
            try:
                for line in proc.stdout:
                    try:
                        tin = json.loads(line)
                        sk = tin["su_kien"]
                    except (ValueError, KeyError, TypeError):
                        continue
                    if sk == "san_sang":
                        ket["san_sang"] = True
                        if loai == "nhap":
                            _ghi_csdl_an_toan(oh_ket_thuc_lan, lan_id, "dang_chay")
                    elif sk == "dong" and tin.get("ma") == ma:
                        chu = str(tin.get("trang_thai", ""))
                        if chu.startswith("Đang xử lý"):
                            if loai == "nhap":
                                _ghi_csdl_an_toan(oh_cap_nhat_dong, lan_id, ma, "dang", chu)
                        else:
                            ket["dong"] = chu
                    elif sk == "thay_doi" and isinstance(tin.get("entry"), dict) and loai == "nhap":
                        _ghi_csdl_an_toan(oh_ghi_thay_doi, lan_id, ma, tin["entry"], loai_khach="le")
                    elif sk == "tra":
                        ket["tra"] = tin
                    elif sk == "loi":
                        ket["loi"] = str(tin.get("loi", "Lỗi không rõ"))
            finally:
                cho_noi.cancel()
                toi_da.cancel()
                try:
                    proc.stdin.close()
                except OSError:
                    pass
                proc.wait()
            if not ket["san_sang"] and not ket["loi"]:
                ket["loi"] = f"Không nối được với OH sau {OH_CHO_NOI} giây (cửa sổ OH chưa mở hoặc không đúng giao diện dự kiến)."
    gio = _gio()
    if loai == "tra":
        t = ket["tra"]
        if t and t.get("ket_qua") in ("chua_co", "khop", "mo_ho"):
            kq = {"ket_qua": t["ket_qua"], "pid": t.get("pid"), "pids": t.get("pids") or [], "chi_tiet": str(t.get("ly_do", ""))[:300], "luc": gio}
        else:
            ly_do = ket["loi"] or str((t or {}).get("ly_do") or ket["dong"] or "RPA không trả kết quả tra cứu")
            ma_l, _ = ma_loi_le(ly_do)
            kq = {"ket_qua": "loi", "ma_loi": ma_l, "chi_tiet": ly_do[:300], "luc": gio}
            if ma_l == "OH-GIAO-DIEN":
                with LE_LOCK:
                    LE_TAM_DUNG = f"{ma_l}: {ly_do[:200]}"
        _le_ghi(ma, lambda r: r.setdefault("xu_ly", {}).update(tra_pid=kq))
        ghi_nhat_ky("le", {"thoi_gian": gio, "tai_khoan": viec["tai_khoan"], "ma": ma, "viec": "tra_pid", "ket_qua": kq["ket_qua"],
                           "pid": kq.get("pid"), "ma_loi": kq.get("ma_loi")})
        return
    chu = ket["dong"] or ""
    loai_kq = next((l for dau, l in LOAI_THEO_CHU if chu.startswith(dau)), None) if chu else None
    if loai_kq in DA_VAO_OH:
        m = re.search(r"PID (\w+)", chu)
        pid = m.group(1) if m else None
        _ghi_csdl_an_toan(oh_cap_nhat_dong, lan_id, ma, loai_kq, chu)
        _ghi_csdl_an_toan(oh_ket_thuc_lan, lan_id, "xong")

        def vao(r):
            r["trang_thai"] = "da_vao_oh"
            xl = r.setdefault("xu_ly", {})
            xl.update(pid=pid, ket_qua_oh=loai_kq, vao_oh_luc=gio, lan_id=lan_id)
            xl.pop("ma_loi", None)
        _le_ghi(ma, vao)
        ghi_nhat_ky("oh", {"thoi_gian": gio, "tai_khoan": viec["tai_khoan"], "lan_id": lan_id, "ma": ma, "ket_qua": loai_kq, "pid": pid,
                           "loai_khach": "le"})
        return
    ly_do = re.sub(r"^Lỗi · ", "", chu) if chu else (ket["loi"] or "Tiến trình RPA dừng bất thường; kiểm tra OH trước khi chạy lại.")
    ma_l, nhom = ma_loi_le(ly_do)
    _ghi_csdl_an_toan(oh_cap_nhat_dong, lan_id, ma, "loi", "Lỗi · " + ly_do)
    try:
        if postgres_store():
            postgres_store().oh_error_code(lan_id, ma, ma_l, nhom)
        else:
            with csdl() as con:                                    # mã lỗi theo quy tắc khách lẻ
                con.execute("UPDATE oh_dong SET ma_loi = ?, nhom_loi = ? WHERE lan_id = ? AND ma = ?", (ma_l, nhom, lan_id, ma))
    except sqlite3.Error:
        pass
    _ghi_csdl_an_toan(oh_ket_thuc_lan, lan_id, "loi", ma_l, True)

    def hong(r):
        r["trang_thai"] = "loi"
        r.setdefault("xu_ly", {}).update(ma_loi=ma_l, loi_luc=gio, lan_id=lan_id)
    _le_ghi(ma, hong)
    ghi_nhat_ky("oh", {"thoi_gian": gio, "tai_khoan": viec["tai_khoan"], "lan_id": lan_id, "ma": ma, "ket_qua": "loi", "pid": None,
                       "ma_loi": ma_l, "loai_khach": "le"})
    if ma_l == "OH-GIAO-DIEN":                                  # không thử tiếp: dừng hàng đợi đến khi lễ tân kiểm tra OH
        with LE_LOCK:
            LE_TAM_DUNG = f"{ma_l}: {ly_do[:200]}"


# ---- lễ tân: hàng chờ duyệt khách lẻ (tài khoản bệnh viện)
def _dc(a):
    a = a or {}
    return ", ".join(x for x in (a.get("so_nha_duong"), a.get("phuong_xa"), a.get("tinh")) if x)


def dong_le(r, cfg, hang):
    """Một khách lẻ cho trang lễ tân: CCCD, số điện thoại (cả của người giám hộ) đã che; không có tiền sử bệnh."""
    cn, gt, bs = r.get("ca_nhan") or {}, r.get("giay_to") or {}, r.get("bo_sung") or {}
    dt, goi, gh, xl = doi_tuong_cua(cfg, r.get("doi_tuong")) or {}, goi_le_cua(cfg, r.get("goi_kham")) or {}, r.get("nguoi_giam_ho"), r.get("xu_ly") or {}
    ma = r.get("ma", "")
    ly_do = None
    if r.get("trang_thai") == "loi" or xl.get("ket_qua_oh") == "can_dien":       # lý do RPA báo (có thể có địa chỉ): lưu mã hóa trong oh_dong
        dong = [d for d in doc_oh_dong(ma=ma) if not xl.get("lan_id") or d["lan_id"] == xl["lan_id"]]
        ly_do = re.sub(r"^(Lỗi|Cần điền tay) · ", "", (dong[-1]["ly_do"] or "")) if dong else None
    rpa = "dang_chay" if hang["dang"] and hang["dang"]["ma"] == ma else ("trong_hang" if any(v["ma"] == ma for v in hang["cho"]) else None)
    rpa_viec = (hang["dang"] if rpa == "dang_chay" else next((v for v in hang["cho"] if v["ma"] == ma), {}) if rpa else {}).get("loai")
    return {"ma": ma, "thoi_gian_gui": r.get("thoi_gian_gui", ""), "ho_ten": cn.get("ho_ten", ""), "gioi_tinh": cn.get("gioi_tinh", ""),
            "ngay_sinh": cn.get("ngay_sinh", ""), "tuoi": cn.get("tuoi"), "sdt_che": che_sdt(cn.get("so_dien_thoai")),
            "cccd_che": "•" * 8 + str(gt.get("cccd", ""))[-4:], "ngay_cap": gt.get("ngay_cap", ""), "noi_cap": gt.get("noi_cap", ""),
            "thuong_tru": _dc(gt.get("thuong_tru")), "noi_o": _dc(bs.get("noi_o_hien_tai") or gt.get("thuong_tru")),
            "dan_toc": bs.get("dan_toc", ""), "nghe_nghiep": bs.get("nghe_nghiep", ""), "doi_tuong": dt.get("ten", r.get("doi_tuong", "")),
            "noi_lam_viec_hoc_tap": r.get("noi_lam_viec_hoc_tap") or "", "goi_kham": r.get("goi_kham", ""), "goi_ten": goi.get("ten", ""),
            "nguoi_giam_ho": {"ho_ten": gh.get("ho_ten", ""), "quan_he": gh.get("quan_he", ""), "sdt_che": che_sdt(gh.get("so_dien_thoai"))} if gh else None,
            "trang_thai": r.get("trang_thai", ""), "xu_ly": {k: xl.get(k) for k in ("tra_pid", "pid", "ket_qua_oh", "ma_loi", "duyet", "tu_choi", "xu_ly_tay", "vao_oh_luc")},
            "ly_do": ly_do, "rpa": rpa, "rpa_viec": rpa_viec, "sua_lan_cuoi": (r.get("sua_lan_cuoi") or {}).get("thoi_gian"),
            "da_in": lan_in_kiosk(ma)}


def ds_khach_le(q=""):
    """Khách lẻ cho tab lễ tân: đang chờ duyệt / đã duyệt / lỗi (mọi ngày) + mọi khách của hôm nay. q: mã KL hoặc họ tên."""
    cfg = doc_cau_hinh()
    if postgres_store():
        recs = [r for r in doc_db()["khai_bao"] if r.get("loai_khach") == "le"]
    else:
        with csdl() as con:
            tho = [_dong_sang_kb(h) for h in con.execute("SELECT * FROM khai_bao WHERE loai_khach = 'le' ORDER BY thu_tu, rowid")]
        recs = mo_dun_ma_hoa().giai_ma_db({"khai_bao": tho}, khoa_du_lieu())["khai_bao"]
    hom_nay = date.today().isoformat()
    q = str(q or "").strip()[:60]
    ma_q = chuan_ma(q) if q else None
    if ma_q:
        chon = [r for r in recs if r.get("ma") == ma_q]
    elif q:
        chon = [r for r in recs if bo_dau(q).lower() in bo_dau((r.get("ca_nhan") or {}).get("ho_ten", "")).lower()]
    else:
        chon = [r for r in recs if r.get("trang_thai") in ("cho_duyet", "da_duyet", "loi") or str(r.get("thoi_gian_gui", ""))[:10] == hom_nay]
    hang = le_hang_cong_khai()
    return {"khach": [dong_le(r, cfg, hang) for r in reversed(chon)], "hang": hang,
            "goi_kham_le": cfg.get("goi_kham_le", []), "tim": q, "ma_tim": ma_q}


def le_doi_chieu(ma, tai_khoan):
    """Hiện đủ CCCD, số điện thoại để đối chiếu với giấy tờ; mỗi lần hiện đều ghi nhật ký (ai, lúc nào, mã nào)."""
    r = doc_ban_ghi(ma)
    if not r or r.get("loai_khach") != "le":
        return None
    ghi_nhat_ky("doi_chieu", {"thoi_gian": _gio(), "tai_khoan": tai_khoan, "ma": ma})
    gh = r.get("nguoi_giam_ho") or {}
    return {"ma": ma, "cccd": str((r.get("giay_to") or {}).get("cccd", "")), "so_dien_thoai": (r.get("ca_nhan") or {}).get("so_dien_thoai", ""),
            "sdt_giam_ho": gh.get("so_dien_thoai", "") if gh else ""}


def le_duyet(ma, goi_kham, da_thu_tien, tai_khoan):
    goi = goi_le_cua(doc_cau_hinh(), goi_kham)
    if not goi:
        return "Chọn gói khám"
    if le_dang_cho(ma):
        return f"{ma} đang chờ hoặc đang chạy RPA."

    def sua(r):
        if r.get("trang_thai") != "cho_duyet":
            return f"{ma} không ở trạng thái chờ duyệt ({TEN_TRANG_THAI_LE.get(r.get('trang_thai'), r.get('trang_thai'))})."
        r["goi_kham"], r["trang_thai"] = goi["ma"], "da_duyet"
        xl = r.setdefault("xu_ly", {})
        xl["duyet"] = {"tai_khoan": tai_khoan, "luc": _gio(), "goi_kham": goi["ma"], "da_thu_tien": bool(da_thu_tien)}
        xl.pop("tu_choi", None)
    _, loi = _le_ghi(ma, sua)
    if loi:
        return loi
    ghi_nhat_ky("le", {"thoi_gian": _gio(), "tai_khoan": tai_khoan, "ma": ma, "viec": "duyet", "goi_kham": goi["ma"], "da_thu_tien": bool(da_thu_tien)})
    return le_them_viec("nhap", ma, tai_khoan)                  # duyệt xong: tự đưa vào hàng đợi RPA cho đúng khách này


def le_tu_choi(ma, tai_khoan):
    if le_dang_cho(ma):
        return f"{ma} đang chờ hoặc đang chạy RPA."

    def sua(r):
        if r.get("trang_thai") not in ("cho_duyet", "loi"):
            return f"Chỉ từ chối được khách đang chờ duyệt hoặc đang lỗi ({ma}: {TEN_TRANG_THAI_LE.get(r.get('trang_thai'), r.get('trang_thai'))})."
        r["trang_thai"] = "tu_choi"
        r.setdefault("xu_ly", {})["tu_choi"] = {"tai_khoan": tai_khoan, "luc": _gio()}
    _, loi = _le_ghi(ma, sua)
    if not loi:
        ghi_nhat_ky("le", {"thoi_gian": _gio(), "tai_khoan": tai_khoan, "ma": ma, "viec": "tu_choi"})
    return loi


def le_dua_vao_oh(ma, tai_khoan):
    """Chạy lại RPA cho khách đã duyệt (chưa chạy) hoặc đang lỗi (sau khi lễ tân đã kiểm tra / sửa)."""
    if le_dang_cho(ma):
        return f"{ma} đang chờ hoặc đang chạy RPA."

    def sua(r):
        if r.get("trang_thai") == "da_vao_oh":
            return f"{ma} đã vào OH (PID {(r.get('xu_ly') or {}).get('pid') or '?'}); không chạy lại."
        if r.get("trang_thai") not in ("da_duyet", "loi"):
            return f"{ma} chưa được duyệt."
        r["trang_thai"] = "da_duyet"
    _, loi = _le_ghi(ma, sua)
    if loi:
        return loi
    ghi_nhat_ky("le", {"thoi_gian": _gio(), "tai_khoan": tai_khoan, "ma": ma, "viec": "dua_vao_oh"})
    return le_them_viec("nhap", ma, tai_khoan)


def le_tra_pid(ma, tai_khoan):
    r = doc_ban_ghi(ma)
    if not r or r.get("loai_khach") != "le":
        return "Không tìm thấy khách lẻ với mã này"
    if r.get("trang_thai") not in ("cho_duyet", "loi"):
        return f"Chỉ tra PID khi khách đang chờ duyệt hoặc đang lỗi ({ma})."
    return le_them_viec("tra", ma, tai_khoan)


def le_xu_ly_tay(ma, pid, tai_khoan):
    """Lễ tân đã xử lý tay trên OH (ví dụ hồ sơ trùng): ghi PID, chuyển "đã vào OH" để in phiếu."""
    pid = str(pid or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{3,20}", pid):
        return "PID chỉ gồm chữ, số, dấu gạch (3–20 ký tự)."
    if le_dang_cho(ma):
        return f"{ma} đang chờ hoặc đang chạy RPA."

    def sua(r):
        if r.get("trang_thai") not in ("loi", "da_duyet"):
            return "Chỉ ghi PID tay cho khách đã duyệt hoặc đang lỗi."
        r["trang_thai"] = "da_vao_oh"
        r.setdefault("xu_ly", {}).update(pid=pid, ket_qua_oh="xu_ly_tay", vao_oh_luc=_gio(),
                                          xu_ly_tay={"tai_khoan": tai_khoan, "luc": _gio()})
        r["xu_ly"].pop("ma_loi", None)
    _, loi = _le_ghi(ma, sua)
    if not loi:
        ghi_nhat_ky("le", {"thoi_gian": _gio(), "tai_khoan": tai_khoan, "ma": ma, "viec": "xu_ly_tay", "pid": pid})
    return loi


def goi_phieu(rec):
    """Mẫu phiếu (coban / tieuchuan) để in: khách đoàn theo xác nhận của công ty; khách lẻ theo gói đã duyệt, chỉ khi đã vào OH."""
    if rec.get("loai_khach") != "le":
        return goi_cua(rec)
    if rec.get("trang_thai") != "da_vao_oh":
        return None
    g = goi_le_cua(doc_cau_hinh(), rec.get("goi_kham"))
    return g.get("mau_phieu") if g and g.get("mau_phieu") in GOI_KHAM else None


def le_duoi_18(rec):
    t = (rec.get("ca_nhan") or {}).get("tuoi")
    return rec.get("loai_khach") == "le" and (bool(rec.get("nguoi_giam_ho")) or (isinstance(t, int) and t < 18))


# TODO(khoa): chưa có mẫu phiếu cho khách dưới 18 tuổi (In_Phieu/Mau chỉ có Nam/Nữ × Cơ bản/Tiêu chuẩn cho người lớn).
# Khi khoa cung cấp mẫu: thêm vào FORMS của In_Phieu/fill.py và bỏ chặn trong kiosk_chua_san_sang / _in_phieu.
DUOI_18_IN_TAY = "Khách dưới 18 tuổi: chưa có mẫu phiếu riêng, lễ tân in tay (không dùng mẫu người lớn)."


# ---------------------------------------------------------------- mã khai báo: tìm, quét mã vạch, in phiếu khám

GOI_KHAM = {"coban": "Gói cơ bản", "tieuchuan": "Gói tiêu chuẩn"}
KHONG_MO_FILE = False                     # True (khi kiểm thử): tạo phiếu / file lỗi nhưng không mở Word, Excel


def mo_excel_phong_to(tep):
    """Mở file trong Excel trên máy này, cửa sổ phóng to toàn màn hình và đưa lên trước. True nếu mở được."""
    try:
        import pythoncom
        import win32com.client
        import win32con
        import win32gui
    except ImportError:
        return False
    pythoncom.CoInitialize()
    try:
        xl = win32com.client.Dispatch("Excel.Application")
        xl.Visible = True
        wb = xl.Workbooks.Open(str(tep))
        xl.WindowState = -4137                             # xlMaximized: cửa sổ Excel
        wb.Windows(1).WindowState = -4137                  # và cửa sổ của file trong Excel
        h = int(xl.Hwnd)
        win32gui.ShowWindow(h, win32con.SW_MAXIMIZE)
        try:                                               # Windows chỉ cho đổi cửa sổ trước khi vừa có thao tác bàn phím
            import ctypes
            ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
            ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
            win32gui.SetForegroundWindow(h)
        except Exception:
            pass
        return True
    except Exception:
        return False
    finally:
        xl = wb = None
        pythoncom.CoUninitialize()
QUET = {"seq": 0, "ma": None}             # mã quét gần nhất (chỉ trong bộ nhớ)
QUET_LOCK = threading.Lock()


def chuan_ma(v):
    """'ks 4', 'KS-0004', '0004' -> 'KS-0004' (theo tien_to_ma); 'kl 3', 'KL-0003' -> 'KL-0003' (khách lẻ, tien_to_ma_le);
    không đúng dạng thì None."""
    cfg = doc_cau_hinh()
    tien_to = str(cfg.get("tien_to_ma", "KS")).upper()
    tien_to_le = str(cfg.get("tien_to_ma_le", "KL")).upper()
    t = re.sub(r"\s", "", str(v or "")).upper()[:20]
    m = re.fullmatch(r"%s-?(\d{1,8})" % re.escape(tien_to_le), t)
    if m:
        return f"{tien_to_le}-{int(m.group(1)):04d}"
    m = re.fullmatch(r"(?:%s-?)?(\d{1,8})" % re.escape(tien_to), t)
    return f"{tien_to}-{int(m.group(1)):04d}" if m else None


def tim_ban_ghi(ma):
    return doc_ban_ghi(ma) if ma else None


def nhan_quet(v):
    """Ghi nhận một lần quét (từ điện thoại hoặc giả lập). Trả mã đã chuẩn hóa hoặc None."""
    ma = chuan_ma(v)
    if ma:
        with QUET_LOCK:
            QUET["seq"] += 1
            QUET["ma"] = ma
    return ma


def mo_dun_phieu():
    """In_Phieu/fill.py: cùng form, cùng cách điền như khi quét CCCD trong In_Phieu."""
    if "phieu" not in _mod:
        for thu_muc in (BASE / "RPA", BASE / "In_Phieu"):
            if str(thu_muc) not in sys.path:
                sys.path.insert(0, str(thu_muc))
        import fill
        _mod["phieu"] = fill
    return _mod["phieu"]


def pid_oh(ma):
    """PID gần nhất RPA nhận được từ OH cho mã khai báo này (theo nhật ký "Tạo danh sách"); chưa có thì rỗng."""
    pid = ""
    for j in doc_nhat_ky("oh", ma):
        if j.get("pid") and j.get("ket_qua") in DA_VAO_OH:
            pid = str(j["pid"])
    return pid


def mo_dun_dien_phieu():
    if "dien" not in _mod:
        spec = importlib.util.spec_from_file_location("ksk_dien_phieu", BASE / "tools" / "dien_phieu.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _mod["dien"] = m
    return _mod["dien"]


def tao_phieu(rec, goi):
    """Điền form Word cho một bản khai báo. Trả (đường dẫn file, tên form). Ném ValueError nếu thiếu dữ liệu."""
    fill = mo_dun_phieu()
    x = mo_dun_xuat()
    sach = lambda t: re.sub(r"[\x00-\x1f]", " ", str(t or "")).strip()
    try:
        row_values = {k: sach(v) for k, v in zip(x.HEADER, x.dong(rec, "Việt Nam"))}
        cn, gt = rec["ca_nhan"], rec["giay_to"]
    except (KeyError, ValueError, AttributeError, TypeError):
        raise ValueError("Bản khai thiếu dữ liệu bắt buộc nên không in được phiếu")
    so = int(re.sub(r"\D", "", rec.get("ma", "")) or 0)
    row = {"line": so, "values": row_values}
    # Dữ liệu người khai đóng vai trò "thẻ CCCD" trong In_Phieu (họ tên, ngày sinh, giới tính, địa chỉ, số và ngày cấp).
    scan = {"cccd": sach(gt.get("cccd")), "old_id": "", "name": sach(cn.get("ho_ten")), "dob": sach(cn.get("ngay_sinh")),
            "sex": sach(cn.get("gioi_tinh")), "address": row_values["Patient Address"], "issued": sach(gt.get("ngay_cap"))}
    gioi = fill.sex_kind(scan["sex"])
    if not gioi:
        raise ValueError("Không xác định được giới tính nên không chọn được form")
    values = fill.build_values(row, scan)
    # Địa chỉ trên phiếu ("Nơi ở hiện tại") = nơi ở hiện tại đã khai (trùng thường trú nếu người khai chọn "Có"), giữ nguyên
    # tên tỉnh, xã/phường đã chọn. Không đưa qua bộ đổi địa chỉ của In_Phieu: nó so tên không dấu nên vài xã bị đổi nhầm
    # sang tên gần giống, ví dụ "Xã Đồng Tiến" thành "Phường Đông Tiến".
    bs = rec.get("bo_sung") or {}
    o = bs.get("noi_o_hien_tai") or gt.get("thuong_tru") or {}
    tinh, xa, so_nha = sach(o.get("tinh")), sach(o.get("phuong_xa")), sach(o.get("so_nha_duong"))
    if tinh and xa:
        values.update(TINH=tinh, PHUONG_XA=xa, P2_DIA_CHI=", ".join(p for p in (so_nha, xa, tinh) if p))
        values.pop("SO_NHA", None)
        if so_nha:
            values["SO_NHA"] = so_nha
    pid = ((rec.get("xu_ly") or {}).get("pid") if rec.get("loai_khach") == "le" else None) or pid_oh(rec.get("ma"))
    if rec.get("loai_khach") == "le":                        # khách lẻ: đối tượng, lý do khám theo đối tượng, nơi làm việc / học tập
        dt = doi_tuong_cua(doc_cau_hinh(), rec.get("doi_tuong")) or {}
        for tag, v in (("DOI_TUONG", dt.get("ten")), ("LY_DO", dt.get("ly_do_kham")), ("NOI_LAM_VIEC", rec.get("noi_lam_viec_hoc_tap"))):
            if sach(v):
                values[tag] = sach(v)
            else:
                values.pop(tag, None)                        # TODO(khoa): lý do khám cho đối tượng "Khác" chưa có: để trống
    for tag, v in (("DAN_TOC", bs.get("dan_toc")), ("NGHE_NGHIEP", bs.get("nghe_nghiep")), ("PID", pid)):
        if sach(v):
            values[tag] = sach(v)
    if gt.get("noi_cap"):
        values["NOI_CAP"] = sach(gt["noi_cap"])          # app biết nơi cấp thật, không dùng giá trị mặc định của In_Phieu
    mau = fill.templates_dir() / fill.FORMS[(gioi, goi)]
    slug = re.sub(r"[^a-z0-9]+", "_", fill.fold(scan["name"])).strip("_")[:60]   # chỉ chữ/số: không thể thoát thư mục
    ra = WEB_BUNG / date.today().strftime("%d-%m-%Y") / "phieu_in" / f"{so:03d}_{slug or 'phieu'}.docx"
    try:
        fill.fill_docx(mau, ra, values)
    except PermissionError:                                  # phiếu cũ đang mở trong Word
        ra = ra.with_name(f"{ra.stem}_{datetime.now():%H%M%S}{ra.suffix}")
        fill.fill_docx(mau, ra, values)
    try:
        mo_dun_dien_phieu().dien(ra, rec, pid)               # tiền sử bệnh, PID trang 2
    except Exception:
        ra.unlink(missing_ok=True)                           # không để lại phiếu điền dở
        raise
    return ra, mau.name


# ---------------------------------------------------------------- kiosk tự phục vụ
# Khách quét mã vạch → xem 5 thông tin chính → tự in TRANG 1 của phiếu khám (danh mục phòng khám).
# Mã đăng ký là số liên tiếp nên kiosk che bớt CCCD, số điện thoại, số nhà (đổi bằng "kiosk_hien_day_du": true trong
# data/cau_hinh.json) và giới hạn số lần tra cứu.

KIOSK_FILE = DATA / "kiosk.json"             # mã ghép CỐ ĐỊNH cho máy kiosk ở máy khác (không đổi khi khởi động lại)
NHAT_KY_KIOSK = DATA / "nhat_ky_kiosk.jsonl"  # thời điểm, mã khai báo, máy kiosk, việc (in / báo sai)
BAO_SAI_FILE = DATA / "bao_sai.json"         # {mã khai báo: lúc khách báo thông tin chưa đúng}
KIOSK_LOCK = threading.Lock()                # mỗi lúc chỉ một lần xuất PDF bằng Word
KIOSK_TRA = {}                               # ip -> [thời điểm tra cứu gần đây]
KIOSK_GIOI_HAN = (15, 60)                     # tối đa 15 lần tra cứu / 60 giây mỗi máy


def ma_kiosk():
    try:
        m = json.loads(KIOSK_FILE.read_text(encoding="utf-8")).get("ma")
        if m:
            return m
    except (FileNotFoundError, ValueError, AttributeError):
        pass
    m = secrets.token_urlsafe(12)
    KIOSK_FILE.parent.mkdir(parents=True, exist_ok=True)
    KIOSK_FILE.write_text(json.dumps({"ma": m}), encoding="utf-8")
    return m


def kiosk_cho_phep(ip):
    now, (n, giay) = time.time(), KIOSK_GIOI_HAN
    with KIOSK_LOCK:
        ds = [t for t in KIOSK_TRA.get(ip, []) if now - t < giay]
        if len(ds) >= n:
            KIOSK_TRA[ip] = ds
            return False
        ds.append(now)
        KIOSK_TRA[ip] = ds
        return True


def bao_sai():
    with csdl() as con:
        return {h["ma"]: h["luc"] for h in con.execute("SELECT ma, luc FROM bao_sai")}


def dat_bao_sai(ma, co):
    with KIOSK_LOCK, csdl() as con:
        if co:
            con.execute("INSERT INTO bao_sai (ma, luc) VALUES (?, ?) ON CONFLICT(ma) DO UPDATE SET luc = excluded.luc",
                        (ma, datetime.now().astimezone().isoformat(timespec="seconds")))
        else:
            con.execute("DELETE FROM bao_sai WHERE ma = ?", (ma,))


def ghi_kiosk(viec, ma, may):
    ghi_nhat_ky("kiosk", {"thoi_gian": datetime.now().astimezone().isoformat(timespec="seconds"), "viec": viec, "ma": ma, "may": may})


def lan_in_kiosk(ma):
    """Lần in gần nhất ở kiosk của mã này (hoặc rỗng)."""
    gan = ""
    for j in doc_nhat_ky("kiosk", ma):
        if j.get("viec") == "in":
            gan = j.get("thoi_gian", "")
    return gan


KIOSK_CHUA_XN = "Quý khách chưa được công ty xác nhận vào danh sách khám. Vui lòng gặp nhân viên tại quầy."
KIOSK_CHUA_OH = "Thông tin của Quý khách chưa được bệnh viện đưa lên hệ thống. Vui lòng gặp nhân viên tại quầy."


def kiosk_chua_san_sang(rec):
    """Kiosk chỉ hiện thông tin / in phiếu khi công ty đã xác nhận VÀ bệnh viện đã đưa người đó vào OH
    (lần "Tạo danh sách" thành công gần nhất sau lần sửa thông tin cuối). Trả nội dung trả về (409) hoặc None.
    Khách lẻ: chỉ khi đã vào OH (có PID); dưới 18 tuổi thì lễ tân in tay."""
    if rec.get("loai_khach") == "le":
        if rec.get("trang_thai") != "da_vao_oh" or not goi_phieu(rec):
            return {"loi": "Vui lòng đến quầy lễ tân", "tieu_de": "Vui lòng đến quầy lễ tân", "khach_le": True}
        if le_duoi_18(rec):
            return {"loi": "Phiếu khám của khách dưới 18 tuổi do lễ tân in. Vui lòng đến quầy lễ tân.",
                    "tieu_de": "Vui lòng đến quầy lễ tân", "khach_le": True}
        return None
    if not goi_cua(rec):
        return {"loi": KIOSK_CHUA_XN, "chua_xac_nhan": True}
    if not da_vao_oh_cua(rec, lan_vao_oh()):
        return {"loi": KIOSK_CHUA_OH, "chua_vao_oh": True}
    return None


def kiosk_thong_tin(rec, mo_phong=False):
    """Thông tin hiện trên màn hình kiosk (mặc định đã che bớt).
    mo_phong=True (kiosk trong trang /user, chỉ máy chạy server): hiện đủ ngày sinh, SĐT, CCCD, số nhà để kiểm tra."""
    cn, gt = rec.get("ca_nhan") or {}, rec.get("giay_to") or {}
    o = (rec.get("bo_sung") or {}).get("noi_o_hien_tai") or gt.get("thuong_tru") or {}
    day_du = mo_phong or bool(doc_cau_hinh().get("kiosk_hien_day_du"))
    ns = str(cn.get("ngay_sinh", ""))
    cccd, sdt = str(gt.get("cccd", "")), str(cn.get("so_dien_thoai", ""))
    phan = [o.get("so_nha_duong") if day_du else "", o.get("phuong_xa"), o.get("tinh")]
    return {"ma": rec.get("ma", ""), "ho_ten": cn.get("ho_ten", ""), "nam_sinh": ns[:4],
            "ngay_sinh": f"{ns[8:10]}/{ns[5:7]}/{ns[:4]}" if mo_phong and len(ns) >= 10 else "",
            "gioi_tinh": cn.get("gioi_tinh", ""),
            "so_dien_thoai": sdt if day_du else (f"{sdt[:4]} *** {sdt[-3:]}" if len(sdt) >= 8 else sdt),
            "cccd": cccd if day_du else ("•" * max(0, len(cccd) - 4) + cccd[-4:]),
            "dia_chi": ", ".join(p for p in phan if p), "cong_ty": (rec.get("cong_ty") or {}).get("ten", ""),
            "goi": ((goi_le_cua(doc_cau_hinh(), rec.get("goi_kham")) or {}).get("ten", "") if rec.get("loai_khach") == "le"
                    else GOI_KHAM.get(goi_cua(rec), "")),
            "da_in": lan_in_kiosk(rec.get("ma", "")), "day_du": day_du}


def pdf_trang_dau(docx, pdf):
    """Xuất RIÊNG trang 1 của phiếu (danh mục phòng khám) ra PDF bằng Microsoft Word."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        word = win32com.client.DispatchEx("Word.Application")
        try:
            word.Visible = False
            word.DisplayAlerts = 0
            tai_lieu = word.Documents.Open(str(docx), ReadOnly=True, AddToRecentFiles=False)
            try:
                tai_lieu.ExportAsFixedFormat(str(pdf), 17, False, 0, 3, 1, 1)    # PDF, từ trang 1 đến trang 1
            finally:
                tai_lieu.Close(False)
        finally:
            word.Quit()
    finally:
        pythoncom.CoUninitialize()


def kiosk_in(rec):
    """Tạo phiếu (lưu như In phiếu của nhân viên) rồi trả bytes PDF chỉ gồm trang 1."""
    ra, _ = tao_phieu(rec, goi_phieu(rec))
    pdf = ra.with_name(ra.stem + "_trang1.pdf")
    with KIOSK_LOCK:
        pdf_trang_dau(ra.resolve(), pdf.resolve())
    try:
        return pdf.read_bytes()
    finally:
        pdf.unlink(missing_ok=True)


# ---------------------------------------------------------------- mô phỏng quầy tự in (/user)
# Điện thoại (trang /camera.html, mã ghép riêng) gửi liên tục khung hình JPEG; máy chủ giữ khung mới nhất cho
# "màn hình 1" và đọc mã vạch trong khung (zxing). Mã đọc được chuyển cho "màn hình 2" (kiosk) trên trang /user.
# Chỉ giữ trong bộ nhớ, không lưu ảnh.

MP = {"seq": 0, "khung": None, "luc": 0.0, "ma_seq": 0, "ma": None, "ma_luc": 0.0}
MP_COND = threading.Condition()
MP_LAP_GIAY = 6                               # cùng một mã trong 6 giây chỉ tính một lần quét


def mp_nhan_khung(data):
    """Lưu khung hình mới nhất, đọc mã vạch. Trả mã vừa nhận (lần quét mới) hoặc None."""
    ma = None
    try:
        import zxingcpp
        from PIL import Image
        for kq in zxingcpp.read_barcodes(Image.open(io.BytesIO(data)).convert("L")):
            if kq.text.lstrip()[:1].isalpha():
                ma = chuan_ma(kq.text)
                if ma:
                    break
    except Exception:
        ma = None
    now = time.time()
    with MP_COND:
        MP.update(seq=MP["seq"] + 1, khung=data, luc=now)
        moi = bool(ma) and not (ma == MP["ma"] and now - MP["ma_luc"] < MP_LAP_GIAY)
        if ma and (moi or ma == MP["ma"]):
            MP["ma_luc"] = now
        if moi:
            MP.update(ma_seq=MP["ma_seq"] + 1, ma=ma)
        MP_COND.notify_all()
    return ma if moi else None, ma


def mp_gia_lap_ma(v):
    ma = chuan_ma(v)
    if ma:
        with MP_COND:
            MP.update(ma_seq=MP["ma_seq"] + 1, ma=ma, ma_luc=time.time())
            MP_COND.notify_all()
    return ma


# ---------------------------------------------------------------- điện thoại cùng mạng (HTTPS + mã ghép đôi)
# Chạy với --dien-thoai: mở thêm MỘT cổng HTTPS ra mạng, chỉ phục vụ trang khai báo, và chỉ cho thiết bị đã mở
# đường dẫn có mã ghép đôi (trong mã QR). Trang quản lý và dữ liệu không có trên cổng này.
# Chứng chỉ tự ký (cùng cách In_Phieu/phone_scan.py) nên điện thoại phải bấm "Nâng cao → Tiếp tục".

CHUNG_CHI = DATA / "chung_chi"
COOKIE_DT = "ksk_dt"
GHEP = {"ma": None, "url": None, "ma_quet": None, "url_quet": None, "ma_kiosk": None, "url_kiosk": None, "ma_camera": None, "url_camera": None,
        "goc": None, "ma_quay": None, "url_quay": None}   # chỉ khi chạy --dien-thoai; mã mới mỗi lần
COOKIE_KIOSK = "ksk_kiosk"                # máy kiosk tự phục vụ (mã ghép cố định trong data/kiosk.json)
COOKIE_CAM = "ksk_cam"                    # điện thoại làm camera cho trang mô phỏng /user
COOKIE_QUET = "ksk_quet"                  # điện thoại của nhân viên dùng để quét mã vạch (khác mã của khách khai báo)


def tao_chung_chi(thu_muc, ip):
    """Chứng chỉ tự ký cho IP của máy; tạo lại khi IP đổi. Cần thư viện cryptography."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    thu_muc.mkdir(parents=True, exist_ok=True)
    crt, key, dau = thu_muc / "cert.pem", thu_muc / "key.pem", thu_muc / "ip.txt"
    if crt.exists() and key.exists() and dau.exists() and dau.read_text().strip() == ip:
        return crt, key
    rieng = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ten = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Khai bao kham suc khoe")])
    now = datetime.now(timezone.utc)
    san = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.IPAddress(ipaddress.ip_address(ip))]
    cert = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(rieng.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=825)).add_extension(x509.SubjectAlternativeName(san), False)
            .sign(rieng, hashes.SHA256()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(rieng.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                        serialization.NoEncryption()))
    dau.write_text(ip)
    return crt, key


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "KhaiBaoKSK/1.0"
    HTTPS = False                       # cổng HTTPS cho điện thoại (DienThoaiHandler)

    def log_message(self, fmt, *args):
        if (args and str(args[0]).startswith(("GET /api/quan-ly/bv/quet", "GET /api/quan-ly/bv/oh/tien-do", "GET /api/mo-phong/",
                                              "GET /api/quan-ly/bv/le/ds", "GET /api/quay/ma"))
                and str(args[1:2][0] if args[1:2] else "") in ("200", "204")):
            return          # trang bệnh viện hỏi mã quét / tiến độ liên tục: không làm đầy cửa sổ nhật ký
        # Không ghi chuỗi đường dẫn khai báo / mã khám ra màn hình.
        sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), re.sub(r"([?&](?:m|ma)=)[^&\s\"]+", r"\1***", fmt % args)))

    def _gui(self, status, body, ctype, cache="no-store", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if "X-Frame-Options" not in (extra or {}):
            self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if self.HTTPS or SAU_PROXY:         # trình duyệt nhớ: chỉ mở trang này bằng HTTPS (bỏ qua nếu chứng chỉ không tin cậy)
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status=HTTPStatus.OK, extra=None):
        self._gui(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra=extra)

    def _doc_json(self):
        """Đọc thân JSON; nếu sai thì đã trả lỗi 400 và trả về None."""
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_BODY:
            self._json({"loi": "Dữ liệu gửi lên không hợp lệ"}, HTTPStatus.BAD_REQUEST)
            return None
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._json({"loi": "Dữ liệu gửi lên không hợp lệ"}, HTTPStatus.BAD_REQUEST)
            return None

    def _token(self):
        m = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE_PHIEN)
        return m.value if m else None

    def _ip(self):
        """IP của người dùng. Sau reverse proxy trên cùng máy (--sau-proxy): lấy địa chỉ proxy ghi ở cuối X-Forwarded-For."""
        ip = self.client_address[0]
        if SAU_PROXY and ip in ("127.0.0.1", "::1"):
            xff = [x.strip() for x in self.headers.get("X-Forwarded-For", "").split(",") if x.strip()]
            if xff:
                try:
                    return str(ipaddress.ip_address(xff[-1]))
                except ValueError:
                    return "khong-ro"
        return ip

    def _tu_may_nay(self):
        return self._ip() in ("127.0.0.1", "::1")

    def _cookie_phien(self, token, max_age=None):
        an_toan = "; Secure" if SAU_PROXY else ""
        het = f"; Max-Age={max_age}" if max_age is not None else ""
        return f"{COOKIE_PHIEN}={token}; Path=/; HttpOnly; SameSite=Strict{an_toan}{het}"

    def _phien(self, vai_tro=None, gia_han=True, cho_doi_mk=False):
        """Phiên đăng nhập hợp lệ (đúng vai trò), hoặc đã trả 401/403 và trả về None.
        Phiên đang bắt đổi mật khẩu chỉ dùng được cho /toi, /doi-mat-khau (cho_doi_mk=True) và đăng xuất."""
        token = self._token()
        p = lay_phien(token, gia_han)
        if p:
            if p["doi_mk"] and not cho_doi_mk:
                self._json({"loi": "Vui lòng đổi mật khẩu trước khi tiếp tục.", "phai_doi_mat_khau": True}, HTTPStatus.FORBIDDEN)
                return None
            if vai_tro and p["vai_tro"] != vai_tro:
                self._json({"loi": "Tài khoản không có quyền này"}, HTTPStatus.FORBIDDEN)
                return None
            if p["vai_tro"] == "benh_vien" and not (BV_TU_XA or self._tu_may_nay()):
                self._json({"loi": "Tài khoản bệnh viện chỉ dùng được trên máy chạy hệ thống"}, HTTPStatus.FORBIDDEN)
                return None
            return p
        self._json({"loi": "Phiên đăng nhập đã hết hạn" if token else "Chưa đăng nhập", "het_phien": bool(token)},
                   HTTPStatus.UNAUTHORIZED)
        return None

    def _cung_nguon(self):
        """Chống gọi chéo trang (CSRF): nếu có Origin thì phải trùng máy chủ này."""
        o = self.headers.get("Origin")
        return not o or urlparse(o).netloc == self.headers.get("Host", "")

    def _cong_ty(self, ma):
        return next((c for c in doc_cau_hinh()["cong_ty"] if c["ma"] == ma), {"ma": ma, "ten": ma})

    # ---- API quản lý
    def _ql_get(self, path):
        cfg = doc_cau_hinh()
        ho_tro = cfg.get("ho_tro") or {"dien_thoai": "1900 xxxx", "gio_lam_viec": "[Thứ Hai – Thứ Bảy, 7:00 – 16:30]"}
        if path == "/api/quan-ly/thong-tin":                     # công khai: chỉ thông tin hỗ trợ cho màn đăng nhập
            return self._json({"ho_tro": ho_tro, "demo": os.environ.get("KSK_DEMO_MODE") == "1",
                               "zalo_mo_phong": (cfg.get("zalo") or {}).get("che_do") == "gia_lap"})
        if path == "/api/quan-ly/toi":
            p = self._phien(cho_doi_mk=True)
            if not p:
                return
            return self._json({"tai_khoan": p["tk"], "vai_tro": p["vai_tro"], "ho_tro": ho_tro, "het_phien_giay": PHIEN_GIAY,
                               "phai_doi_mat_khau": p["doi_mk"],
                               "cong_ty": self._cong_ty(p["cty"]) if p["cty"] else None})
        if path == "/api/quan-ly/bv/ghep-dien-thoai":
            p = self._phien("benh_vien")
            if not p:
                return
            if not self._tu_may_nay():
                return self._json({"loi": "Chỉ xem mã ghép đôi trên máy chạy hệ thống"}, HTTPStatus.FORBIDDEN)
            return self._json({"url": GHEP["url"], "url_quet": GHEP["url_quet"]})
        if path == "/api/quan-ly/bv/ho-so":
            p = self._phien("benh_vien")
            if not p:
                return
            ma = chuan_ma(parse_qs(urlparse(self.path).query).get("ma", [""])[0])
            rec = tim_ban_ghi(ma) if ma else None
            if not rec:
                return self._json({"loi": "Không tìm thấy bản khai báo với mã này"}, HTTPStatus.NOT_FOUND)
            cfg = doc_cau_hinh()
            return self._json({"ho_so": ho_so_co_ban(rec), "cong_ty": [{"ma": c["ma"], "ten": c["ten"]} for c in cfg["cong_ty"]],
                               "noi_cap": cfg["noi_cap_cccd"], "dan_toc": cfg["dan_toc"], "tinh": list(doc_dia_chi()),
                               "doi_tuong_kham": cfg.get("doi_tuong_kham", []), "goi_kham_le": cfg.get("goi_kham_le", [])})
        if path == "/api/quan-ly/bv/le/ds":                      # tab "Khách lẻ chờ duyệt" (CCCD, số điện thoại đã che)
            p = self._phien("benh_vien", gia_han=False)          # tự cập nhật vài giây một lần: không kéo dài phiên
            if not p:
                return
            return self._json(ds_khach_le(parse_qs(urlparse(self.path).query).get("q", [""])[0]))
        if path == "/api/quan-ly/bv/tim":
            p = self._phien("benh_vien")
            if not p:
                return
            ma = chuan_ma(parse_qs(urlparse(self.path).query).get("ma", [""])[0])
            rec = tim_ban_ghi(ma) if ma else None
            if not rec:
                return self._json({"loi": "Không tìm thấy bản khai báo với mã này"}, HTTPStatus.NOT_FOUND)
            if rec.get("loai_khach") == "le":                    # khách lẻ: xem ở tab "Khách lẻ chờ duyệt"
                return self._json({"id": rec["ma"], "khach_le": True})
            if trang_thai_xn(rec) == "loai":
                return self._json({"loi": f"{rec.get('ma')} đã bị công ty loại khỏi danh sách khám."}, HTTPStatus.NOT_FOUND)
            return self._json({**dong_benh_vien(rec, lan_xuat_gan_nhat()), "ngay": str(rec.get("thoi_gian_gui", ""))[:10]})
        if path == "/api/quan-ly/bv/quet":
            p = self._phien("benh_vien", gia_han=False)          # hỏi định kỳ không được kéo dài phiên
            if not p:
                return
            try:
                sau = int(parse_qs(urlparse(self.path).query).get("sau", ["-1"])[0])
            except ValueError:
                sau = -1
            with QUET_LOCK:
                seq, ma = QUET["seq"], QUET["ma"]
            return self._json({"seq": seq, "ma": ma if 0 <= sau < seq else None})
        if path == "/api/quan-ly/bv/oh/tien-do":
            p = self._phien("benh_vien", gia_han=False)          # hỏi định kỳ không được kéo dài phiên
            if not p:
                return
            if not self._tu_may_nay():
                return self._json({"loi": "Chỉ xem được trên máy chạy hệ thống"}, HTTPStatus.FORBIDDEN)
            return self._json({"luot": luot_cong_khai()})
        if path == "/api/quan-ly/bv/du-lieu":
            p = self._phien("benh_vien")
            if not p:
                return
            ngay = parse_qs(urlparse(self.path).query).get("ngay", [None])[0]
            return self._json({"tai_khoan": p["tk"], "ho_tro": ho_tro, "het_phien_giay": PHIEN_GIAY, **du_lieu_benh_vien(ngay)})
        p = self._phien("cong_ty")
        if not p:
            return
        cty = self._cong_ty(p["cty"])
        if path == "/api/quan-ly/danh-sach":
            rows = ban_ghi_cong_ty(p["cty"])
            dots = sorted({r["dot_kham"] for r in rows if r["dot_kham"]} | {cfg["dot_kham"]}, reverse=True)
            base = (cfg.get("dia_chi_cong_khai") or "").rstrip("/")
            return self._json({"tai_khoan": p["tk"], "cong_ty": cty, "ban_ghi": rows, "dot_kham": dots, "goi_kham": GOI_KHAM,
                               "danh_sach": danh_sach_cong_ty(p["cty"]), "bat_buoc_ma": BAT_BUOC_MA,
                               "dot_hien_tai": cfg["dot_kham"], "ho_tro": ho_tro, "het_phien_giay": PHIEN_GIAY,
                               "duong_dan_khai_bao": f"{base}/?cty={cty['ma']}" if base else None})
        return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)

    def _ql_post(self, path):
        if not self._cung_nguon():
            return self._json({"loi": "Yêu cầu không hợp lệ"}, HTTPStatus.FORBIDDEN)
        if path == "/api/quan-ly/dang-xuat":
            p = lay_phien(self._token(), gia_han=False)
            if p:
                ghi_nhat_ky_dang_nhap(self._ip(), p["tk"], "dang_xuat")
            huy_phien(self._token())
            return self._json({"ok": True}, extra={"Set-Cookie": self._cookie_phien("", max_age=0)})
        body = self._doc_json()
        if body is None:
            return
        body = body if isinstance(body, dict) else {}
        if path == "/api/quan-ly/dang-nhap":
            ten, mk = str(body.get("ten_dang_nhap", ""))[:80], str(body.get("mat_khau", ""))[:200]
            ip = self._ip()
            cho = con_bi_khoa(ip, ten)
            if cho > 0:
                ghi_nhat_ky_dang_nhap(ip, ten, "bi_khoa")
                return self._json({"loi": f"Đăng nhập sai nhiều lần. Vui lòng thử lại sau {int(cho) + 1} giây.", "cho_giay": int(cho) + 1},
                                  HTTPStatus.TOO_MANY_REQUESTS, extra={"Retry-After": str(int(cho) + 1)})
            tk = xac_thuc(ten, mk) if ten else None
            if not tk:
                ghi_dang_nhap_sai(ip, ten)
                ghi_nhat_ky_dang_nhap(ip, ten, "sai")
                return self._json({"loi": "Sai tên đăng nhập hoặc mật khẩu."}, HTTPStatus.UNAUTHORIZED)
            xoa_dang_nhap_sai(ip, ten)
            vai_tro = tk.get("vai_tro", "cong_ty")
            if vai_tro == "benh_vien" and not (BV_TU_XA or self._tu_may_nay()):
                ghi_nhat_ky_dang_nhap(ip, tk["ten_dang_nhap"], "sai_may")
                return self._json({"loi": "Tài khoản bệnh viện chỉ đăng nhập được trên máy chạy hệ thống."}, HTTPStatus.FORBIDDEN)
            doi_mk = phai_doi_mat_khau(tk, mk)                       # mật khẩu rỗng / quá yếu: vào được nhưng phải đổi ngay
            token = tao_phien(tk, doi_mk)
            ghi_nhat_ky_dang_nhap(ip, tk["ten_dang_nhap"], "can_doi_mat_khau" if doi_mk else "dung")
            return self._json({"tai_khoan": tk["ten_dang_nhap"], "vai_tro": vai_tro, "phai_doi_mat_khau": doi_mk,
                               "cong_ty": self._cong_ty(tk["cong_ty_ma"]) if tk.get("cong_ty_ma") else None},
                              extra={"Set-Cookie": self._cookie_phien(token)})
        if path == "/api/quan-ly/doi-mat-khau":
            p = self._phien(cho_doi_mk=True)
            if not p:
                return
            ip, cu, moi = self._ip(), str(body.get("mat_khau_cu", ""))[:200], str(body.get("mat_khau_moi", ""))
            cho = con_bi_khoa(ip, p["tk"])
            if cho > 0:
                return self._json({"loi": f"Nhập sai nhiều lần. Vui lòng thử lại sau {int(cho) + 1} giây.", "cho_giay": int(cho) + 1},
                                  HTTPStatus.TOO_MANY_REQUESTS, extra={"Retry-After": str(int(cho) + 1)})
            tk = xac_thuc(p["tk"], cu)
            if not tk:
                ghi_dang_nhap_sai(ip, p["tk"])
                ghi_nhat_ky_dang_nhap(ip, p["tk"], "doi_mat_khau_sai")
                return self._json({"loi": "Mật khẩu hiện tại không đúng.", "o": "cu"}, HTTPStatus.UNPROCESSABLE_ENTITY)
            loi = kiem_tra_mat_khau(tk["ten_dang_nhap"], moi) or ("Mật khẩu mới phải khác mật khẩu hiện tại." if moi == cu else None)
            if loi:
                return self._json({"loi": loi, "o": "moi"}, HTTPStatus.UNPROCESSABLE_ENTITY)
            try:
                tk = dat_tai_khoan(tk["ten_dang_nhap"], tk.get("cong_ty_ma"), moi, tk.get("vai_tro", "cong_ty"))
            except ValueError as e:
                return self._json({"loi": str(e), "o": "moi"}, HTTPStatus.UNPROCESSABLE_ENTITY)
            huy_moi_phien(tk["ten_dang_nhap"])                      # các máy khác đang đăng nhập bằng mật khẩu cũ bị đăng xuất
            token = tao_phien(tk)
            ghi_nhat_ky_dang_nhap(ip, tk["ten_dang_nhap"], "doi_mat_khau")
            return self._json({"ok": True, "tai_khoan": tk["ten_dang_nhap"], "vai_tro": tk["vai_tro"]},
                              extra={"Set-Cookie": self._cookie_phien(token)})
        if path.startswith("/api/quan-ly/bv/"):
            return self._bv_post(path, body)
        p = self._phien("cong_ty")
        if not p:
            return
        if path == "/api/quan-ly/danh-sach-kham":                # thêm người vào danh sách khám (bảng nhập kiểu Excel)
            them, trung, loi = them_danh_sach(p["cty"], p["tk"], body.get("nguoi"))
            if loi:
                return self._json({"loi": "Có dòng chưa đúng, vui lòng sửa các ô được đánh dấu", "chi_tiet": loi}, HTTPStatus.UNPROCESSABLE_ENTITY)
            # "gui_zalo": true → gửi mã khám qua Zalo cho những người VỪA thêm (người trùng đã có trong danh sách thì không gửi lại)
            zalo = gui_zalo_cong_ty(p["cty"], set(them)) if body.get("gui_zalo") is True and them else None
            return self._json({"them": len(them), "trung": trung, "zalo": zalo})
        if path == "/api/quan-ly/zalo/gui":                       # gửi mã khám qua Zalo (giả lập)
            ids = body.get("ids")
            if not isinstance(ids, list) or not ids or len(ids) > 2000:
                return self._json({"loi": "Chưa chọn người để gửi"}, HTTPStatus.BAD_REQUEST)
            return self._json({"ket_qua": gui_zalo_cong_ty(p["cty"], {i for i in ids if isinstance(i, str)})})
        if path == "/api/quan-ly/xac-nhan":
            so, loi = luu_xac_nhan(p["cty"], p["tk"], body.get("muc"))
            if loi:
                return self._json({"loi": loi}, HTTPStatus.CONFLICT if "OH" in loi else HTTPStatus.BAD_REQUEST)
            return self._json({"so_thay_doi": so})
        if path == "/api/quan-ly/xuat-excel":                    # theo danh sách khám: mã khám, đường dẫn, trạng thái
            ids, ds_ids = body.get("ids") or [], body.get("ds") or []
            if not isinstance(ids, list) or not isinstance(ds_ids, list) or not (ids or ds_ids) or len(ids) + len(ds_ids) > 20000:
                return self._json({"loi": "Danh sách xuất không hợp lệ"}, HTTPStatus.BAD_REQUEST)
            theo_id = {r["id"]: r for r in ban_ghi_cong_ty(p["cty"])}
            theo_ds = {x["id"]: x for x in danh_sach_cong_ty(p["cty"])}       # chỉ người của công ty này, đợt hiện tại
            tt = lambda r: (GOI_KHAM.get(r["goi"]) if r["xac_nhan"] == "xac_nhan" else ("Đã loại" if r["xac_nhan"] == "loai" else "Chờ xác nhận")) if r else ""
            dong = []
            for i in ds_ids:
                x = theo_ds.get(i) if isinstance(i, str) else None
                if x:
                    r = theo_id.get(x["ma_dk"]) if x["ma_dk"] else None
                    dong.append([x["ma"], (r or x)["ho_ten"], (r or x)["gioi_tinh"], _ngay_vn((r or x)["ngay_sinh"]), x["sdt"],
                                 ("Đã đăng ký " + _gio_vn(r["thoi_gian_gui"])) if r else "Chưa đăng ký", tt(r), x["duong_dan"]])
            for i in ids:
                r = theo_id.get(i) if isinstance(i, str) else None
                if r:
                    dong.append(["", r["ho_ten"], r["gioi_tinh"], _ngay_vn(r["ngay_sinh"]), "", "Đã đăng ký " + _gio_vn(r["thoi_gian_gui"]), tt(r), ""])
            if not dong:
                return self._json({"loi": "Không có dòng nào để xuất"}, HTTPStatus.BAD_REQUEST)
            data = tao_xlsx(["STT", "Mã khám", "Họ và tên", "Giới tính", "Ngày sinh", "Số điện thoại", "Đăng ký", "Gói khám", "Đường dẫn khai báo"],
                            [[n, *d] for n, d in enumerate(dong, 1)])
            return self._gui(HTTPStatus.OK, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             extra={"Content-Disposition": 'attachment; filename="DanhSachDaDangKy.xlsx"'})
        return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)

    def _bv_post(self, path, body):
        p = self._phien("benh_vien")
        if not p:
            return
        if path == "/api/quan-ly/bv/xac-nhan":                  # trình duyệt báo đã lưu xong vào thư mục tự chọn
            with XUAT_LOCK:
                muc = CHO_XAC_NHAN.pop(str(body.get("lan_id", "")), None)
            if not muc or muc["tai_khoan"] != p["tk"]:
                return self._json({"loi": "Không có lần xuất này"}, HTTPStatus.NOT_FOUND)
            ghi_nhat_ky_xuat(muc)
            return self._json({"ok": True})
        if path == "/api/quan-ly/bv/quet":                      # giả lập điện thoại quét (từ trang bệnh viện)
            ma = nhan_quet(body.get("ma"))
            if not ma:
                return self._json({"loi": "Mã quét không đúng dạng"}, HTTPStatus.BAD_REQUEST)
            return self._json({"ma": ma})
        if path == "/api/quan-ly/bv/in-phieu":
            return self._in_phieu(body)
        if path == "/api/quan-ly/bv/sua":
            ma = chuan_ma(body.get("ma"))
            doi, loi = sua_ho_so(ma, body.get("ho_so"), p["tk"]) if ma else (None, None)
            if loi and "trang_thai" in loi:
                return self._json({"loi": loi["trang_thai"]}, HTTPStatus.CONFLICT)
            if loi:
                return self._json({"loi": "Thông tin chưa đúng, vui lòng kiểm tra các ô được đánh dấu", "chi_tiet": loi}, HTTPStatus.UNPROCESSABLE_ENTITY)
            if doi is None:
                return self._json({"loi": "Không tìm thấy bản khai báo với mã này"}, HTTPStatus.NOT_FOUND)
            return self._json({"ma": ma, "truong": [TEN_TRUONG[k] for k in doi]})
        if path.startswith("/api/quan-ly/bv/le/"):
            return self._le_post(path, body, p)
        if path in ("/api/quan-ly/bv/oh/chay", "/api/quan-ly/bv/oh/dung", "/api/quan-ly/bv/oh/tai-loi"):
            if not self._tu_may_nay():                           # RPA điều khiển máy này: không nhận lệnh từ máy khác
                return self._json({"loi": "Chỉ đưa vào OH được trên máy chạy hệ thống (máy đang mở OH)."}, HTTPStatus.FORBIDDEN)
            if path.endswith("/dung"):
                return self._json({"ok": dung_rpa(), "luot": luot_cong_khai()})
            if path.endswith("/tai-loi"):                        # có CCCD, số điện thoại: chỉ trên máy chạy hệ thống
                kq = excel_loi_oh(str(body.get("lan_id", "")))
                if not kq:
                    return self._json({"loi": "Không tìm thấy danh sách lỗi của lượt chạy này trong cơ sở dữ liệu."}, HTTPStatus.NOT_FOUND)
                if not KHONG_MO_FILE:                            # lưu vào web bung rồi mở trong Excel, phóng to toàn màn hình
                    ra = WEB_BUNG / date.today().strftime("%d-%m-%Y") / "ds_loi_oh" / kq[0]
                    try:
                        ra.parent.mkdir(parents=True, exist_ok=True)
                        ra.write_bytes(kq[1])
                    except OSError:
                        ra = None
                    if ra and mo_excel_phong_to(ra):
                        return self._json({"mo": True, "ten": kq[0], "duong_dan": str(ra)})
                return self._gui(HTTPStatus.OK, kq[1], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                 extra={"Content-Disposition": f'attachment; filename="{kq[0]}"'})
            ngay, chon = ngay_hop_le(body.get("ngay")), body.get("cong_ty")
            if not ngay or not isinstance(chon, list) or not chon or len(chon) > 200:
                return self._json({"loi": "Hãy chọn ngày và ít nhất một công ty"}, HTTPStatus.BAD_REQUEST)
            ma_st, kq = bat_dau_rpa(p["tk"], ngay, {c for c in chon if isinstance(c, str)}, body.get("bo_qua_da_vao") is not False)
            return self._json(kq, ma_st)
        if path != "/api/quan-ly/bv/xuat":
            return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
        ngay = ngay_hop_le(body.get("ngay"))
        chon = body.get("cong_ty")
        noi_luu = body.get("noi_luu")
        if not ngay or noi_luu not in ("web_bung", "tra_ve") or not isinstance(chon, list) or not chon or len(chon) > 200:
            return self._json({"loi": "Hãy chọn ngày, ít nhất một công ty và nơi lưu"}, HTTPStatus.BAD_REQUEST)
        co_du_lieu = {(r.get("cong_ty") or {}).get("ma") for r in doc_db().get("khai_bao", [])}
        chon = list(dict.fromkeys(c for c in chon if isinstance(c, str) and c in co_du_lieu))
        files = tao_file_rpa(ngay, chon)
        if not files:
            return self._json({"loi": "Không có bản khai báo nào của công ty đã chọn trong ngày này"}, HTTPStatus.BAD_REQUEST)
        muc = {"thoi_gian": datetime.now().astimezone().isoformat(timespec="seconds"), "tai_khoan": p["tk"], "ngay": ngay,
               "cong_ty": [f[0] for f in files], "ids": [i for f in files for i in f[3]], "noi_luu": noi_luu}
        if noi_luu == "web_bung":
            folder, kq = luu_vao_web_bung(files)
            muc["tep"] = [path_.name for _, path_, _ in kq]
            ghi_nhat_ky_xuat(muc)
            return self._json({"thu_muc": str(folder),
                               "tep": [{"cong_ty_ma": ma, "ten": path_.name, "so_dong": len(ids)} for ma, path_, ids in kq]})
        lan_id = secrets.token_urlsafe(12)
        muc["tep"] = [f[1] for f in files]
        with XUAT_LOCK:
            CHO_XAC_NHAN[lan_id] = muc
            while len(CHO_XAC_NHAN) > 50:
                CHO_XAC_NHAN.pop(next(iter(CHO_XAC_NHAN)))
        return self._json({"lan_id": lan_id, "tep": [{"cong_ty_ma": ma, "ten": ten, "so_dong": len(ids),
                                                      "noi_dung": base64.b64encode(data).decode("ascii")}
                                                     for ma, ten, data, ids in files]})

    def _le_post(self, path, body, p):
        """Nút của tab khách lẻ. Đối chiếu: hiện đủ CCCD / SĐT (ghi nhật ký). Duyệt, Đưa vào OH, Tra PID chạy RPA trên máy
        chạy hệ thống nên chỉ nhận lệnh từ chính máy đó."""
        viec = path.rsplit("/", 1)[-1]
        ma = chuan_ma(body.get("ma"))
        if viec == "chay-tiep":
            if not self._tu_may_nay():
                return self._json({"loi": "Chỉ chạy tiếp RPA được trên máy chạy hệ thống."}, HTTPStatus.FORBIDDEN)
            le_chay_tiep()
            return self._json({"ok": True, "hang": le_hang_cong_khai()})
        if not ma:
            return self._json({"loi": "Thiếu mã khách lẻ"}, HTTPStatus.BAD_REQUEST)
        if viec == "doi-chieu":
            kq = le_doi_chieu(ma, p["tk"])
            return self._json(kq) if kq else self._json({"loi": "Không tìm thấy khách lẻ với mã này"}, HTTPStatus.NOT_FOUND)
        if viec == "tu-choi":
            loi = le_tu_choi(ma, p["tk"])
        elif viec in ("duyet", "dua-vao-oh", "tra-pid", "xu-ly-tay"):
            if viec != "xu-ly-tay" and not self._tu_may_nay():
                return self._json({"loi": "Chỉ chạy RPA được trên máy chạy hệ thống (máy đang mở OH)."}, HTTPStatus.FORBIDDEN)
            loi = (le_duyet(ma, body.get("goi_kham"), body.get("da_thu_tien") is True, p["tk"]) if viec == "duyet"
                   else le_dua_vao_oh(ma, p["tk"]) if viec == "dua-vao-oh"
                   else le_tra_pid(ma, p["tk"]) if viec == "tra-pid"
                   else le_xu_ly_tay(ma, body.get("pid"), p["tk"]))
        else:
            return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
        if loi:
            return self._json({"loi": loi}, HTTPStatus.NOT_FOUND if loi.startswith("Không tìm thấy") else HTTPStatus.CONFLICT)
        return self._json({"ok": True, "ma": ma, "hang": le_hang_cong_khai()})

    def _in_phieu(self, body):
        ma = chuan_ma(body.get("ma"))
        rec = tim_ban_ghi(ma) if ma else None
        if not rec:
            return self._json({"loi": "Không tìm thấy bản khai báo với mã này"}, HTTPStatus.NOT_FOUND)
        if rec.get("loai_khach") == "le":
            if le_duoi_18(rec):                                    # TODO(khoa): chưa có mẫu phiếu cho khách dưới 18 tuổi
                return self._json({"loi": f"{ma}: {DUOI_18_IN_TAY}"}, HTTPStatus.CONFLICT)
            if not goi_phieu(rec):
                return self._json({"loi": f"{ma} chưa vào OH (chưa có PID) nên chưa in được phiếu."}, HTTPStatus.CONFLICT)
        goi = goi_phieu(rec)                                       # khách đoàn: gói do công ty xác nhận
        if not goi:
            return self._json({"loi": f"{ma} chưa được công ty xác nhận nên chưa có gói khám để in phiếu."}, HTTPStatus.CONFLICT)
        try:
            ra, mau = tao_phieu(rec, goi)
        except ValueError as e:
            return self._json({"loi": str(e)}, HTTPStatus.UNPROCESSABLE_ENTITY)
        except ImportError as e:
            return self._json({"loi": f"Máy chủ thiếu thư viện để tạo phiếu ({e.name}). Cần python-docx và openpyxl."},
                              HTTPStatus.INTERNAL_SERVER_ERROR)
        except Exception as e:  # lỗi của In_Phieu (thiếu thư mục Mau...) hoặc ghi file
            return self._json({"loi": f"Không tạo được phiếu: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        kq = {"ma": ma, "pid": pid_oh(ma), "ten": ra.name, "mau": mau, "duong_dan": str(ra), "mo": False}
        if bao_sai().get(ma):
            dat_bao_sai(ma, False)                                # nhân viên đã xử lý và in cho khách
        if self._tu_may_nay():                                    # mở trong Word trên chính máy này, như In_Phieu
            if not KHONG_MO_FILE:
                try:
                    os.startfile(str(ra))
                    kq["mo"] = True
                except (OSError, AttributeError):
                    pass
        else:                                                    # người dùng ở máy khác: gửi file về
            kq["noi_dung"] = base64.b64encode(ra.read_bytes()).decode("ascii")
            del kq["duong_dan"]
        return self._json(kq)

    def _kiosk_duoc(self):
        """Cổng máy tính (HTTP): chỉ máy chạy server dùng kiosk được."""
        return self._tu_may_nay()

    def _ten_may(self):
        return self._ip()

    def _kiosk(self, method, path):
        if not self._kiosk_duoc():
            return self._json({"loi": "Máy này chưa được phép dùng kiosk"}, HTTPStatus.FORBIDDEN)
        if method == "GET":
            if path != "/api/kiosk/tra-cuu":
                return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
            if not kiosk_cho_phep(self._ten_may()):
                return self._json({"loi": "Tra cứu quá nhiều lần. Vui lòng chờ một chút hoặc gặp nhân viên tại quầy."}, HTTPStatus.TOO_MANY_REQUESTS)
            ma = chuan_ma(parse_qs(urlparse(self.path).query).get("ma", [""])[0])
            rec = tim_ban_ghi(ma) if ma else None
            if not rec:
                return self._json({"loi": "Không tìm thấy mã đăng ký này"}, HTTPStatus.NOT_FOUND)
            chua = kiosk_chua_san_sang(rec)
            if chua:
                return self._json(chua, HTTPStatus.CONFLICT)
            mo_phong = parse_qs(urlparse(self.path).query).get("mo_phong", [""])[0] == "1"
            return self._json(kiosk_thong_tin(rec, mo_phong))
        if not self._cung_nguon():
            return self._json({"loi": "Yêu cầu không hợp lệ"}, HTTPStatus.FORBIDDEN)
        body = self._doc_json()
        if body is None:
            return
        ma = chuan_ma(body.get("ma") if isinstance(body, dict) else None)
        rec = tim_ban_ghi(ma) if ma else None
        if not rec:
            return self._json({"loi": "Không tìm thấy mã đăng ký này"}, HTTPStatus.NOT_FOUND)
        if path == "/api/kiosk/bao-sai":
            dat_bao_sai(ma, True)
            ghi_kiosk("bao_sai", ma, self._ten_may())
            return self._json({"ok": True, "ma": ma})
        if path != "/api/kiosk/in":
            return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
        chua = kiosk_chua_san_sang(rec)
        if chua:
            return self._json(chua, HTTPStatus.CONFLICT)
        try:
            pdf = kiosk_in(rec)
        except ValueError as e:
            return self._json({"loi": str(e)}, HTTPStatus.UNPROCESSABLE_ENTITY)
        except Exception as e:  # thiếu Word, In_Phieu...
            return self._json({"loi": f"Không tạo được phiếu in: {str(e)[:150]}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        ghi_kiosk("in", ma, self._ten_may())
        if bao_sai().get(ma):
            dat_bao_sai(ma, False)
        return self._gui(HTTPStatus.OK, pdf, "application/pdf", extra={"Content-Disposition": f'inline; filename="{ma}_phieu_kham.pdf"'})

    def _mo_phong(self, method, path):
        if not self._tu_may_nay():
            return self._json({"loi": "Trang mô phỏng chỉ dùng trên máy chạy hệ thống"}, HTTPStatus.FORBIDDEN)
        q = parse_qs(urlparse(self.path).query)
        if method == "GET" and path == "/api/mo-phong/khung":         # chờ khung mới (tối đa 2 giây)
            try:
                sau = int(q.get("sau", ["0"])[0])
            except ValueError:
                sau = 0
            with MP_COND:
                MP_COND.wait_for(lambda: MP["seq"] > sau, timeout=2)
                seq, khung = MP["seq"], MP["khung"]
            if not khung or seq <= sau:
                return self._gui(HTTPStatus.NO_CONTENT, b"", "text/plain")
            return self._gui(HTTPStatus.OK, khung, "image/jpeg", extra={"X-Seq": str(seq)})
        if method == "GET" and path == "/api/mo-phong/trang-thai":
            try:
                sau = int(q.get("sau", ["-1"])[0])
            except ValueError:
                sau = -1
            with MP_COND:
                d = {"ma_seq": MP["ma_seq"], "ma": MP["ma"] if 0 <= sau < MP["ma_seq"] else None,
                     "co_camera": time.time() - MP["luc"] < 3}
            return self._json({**d, "url_camera": GHEP.get("url_camera")})
        if method == "POST" and path == "/api/mo-phong/gia-lap":      # không có điện thoại: gõ mã thay cho quét
            if not self._cung_nguon():
                return self._json({"loi": "Yêu cầu không hợp lệ"}, HTTPStatus.FORBIDDEN)
            body = self._doc_json()
            if body is None:
                return
            ma = mp_gia_lap_ma(body.get("ma") if isinstance(body, dict) else None)
            return self._json({"ma": ma}) if ma else self._json({"loi": "Mã không đúng dạng"}, HTTPStatus.BAD_REQUEST)
        return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)

    def _zalo_get(self, path):
        if not self._tu_may_nay():
            return self._json({"loi": "Hộp thư Zalo giả lập chỉ mở trên máy chạy hệ thống"}, HTTPStatus.FORBIDDEN)
        sdt = chuan_sdt(parse_qs(urlparse(self.path).query).get("sdt", [""])[0])
        hop = doc_hop_thu()
        if sdt:
            return self._json({"sdt": sdt, "tin": [t for t in hop if t["sdt"] == sdt]})
        so = {}
        for t in hop:
            so.setdefault(t["sdt"], {"sdt": t["sdt"], "so_tin": 0, "moi_nhat": ""})
            so[t["sdt"]]["so_tin"] += 1
            so[t["sdt"]]["moi_nhat"] = max(so[t["sdt"]]["moi_nhat"], t["luc"])
        return self._json({"may": sorted(so.values(), key=lambda x: x["moi_nhat"], reverse=True)})

    def do_GET(self):
        u = urlparse(self.path)
        path = unquote(u.path)
        try:
            if path == "/api/zalo/hop-thu":
                return self._zalo_get(path)
            if path in ("/zalo", "/zalo/", "/zalo.html") and not self._tu_may_nay():
                return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
            if path.startswith("/api/mo-phong/"):
                return self._mo_phong("GET", path)
            if path == "/api/quay/ma" or path in ("/quay", "/quay/", "/quay.html", "/quay.js"):
                if not self._tu_may_nay():                       # màn hình QR tại quầy: chỉ máy chạy server (hoặc màn hình phụ đã ghép)
                    return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
                if path == "/api/quay/ma":
                    return self._json(*quay_cong_khai())
            if path.startswith("/api/kiosk/"):
                return self._kiosk("GET", path)
            if path.startswith("/api/quan-ly/"):
                return self._ql_get(path)
            if path == "/api/ma-kham":                            # tra mã khám / chuỗi đường dẫn → thông tin điền sẵn
                if not ma_kham_cho_phep(self._ip()):
                    return self._json({"loi": "Nhập sai quá nhiều lần. Vui lòng thử lại sau 1 phút."}, HTTPStatus.TOO_MANY_REQUESTS)
                q = parse_qs(u.query)
                nguoi, loi = tim_nguoi(q.get("m", [""])[0] or q.get("ma", [""])[0])
                if not nguoi:
                    return self._json({"loi": loi}, HTTPStatus.GONE if "hết hiệu lực" in loi else HTTPStatus.NOT_FOUND)
                cty = self._cong_ty(nguoi["cong_ty"])
                # đã đăng ký thành công: trả mã đăng ký (mã vạch) để người đó xem lại khi quên; bản khai phải còn trên máy chủ
                dk = tim_ban_ghi(nguoi["ma_dk"]) if nguoi.get("ma_dk") else None
                ca_nhan = (dk or {}).get("ca_nhan") or {}
                return self._json({"ma": nguoi["ma"], "ho_ten": ca_nhan.get("ho_ten") or nguoi["ho_ten"],
                                   "ngay_sinh": ca_nhan.get("ngay_sinh") or nguoi["ngay_sinh"], "gioi_tinh": ca_nhan.get("gioi_tinh") or nguoi["gioi_tinh"],
                                   "sdt": ca_nhan.get("so_dien_thoai") or nguoi["sdt"], "cong_ty": {"ma": cty["ma"], "ten": cty["ten"]}, "da_khai": bool(dk),
                                   "ma_dk": dk["ma"] if dk else None, "gui_luc": dk.get("thoi_gian_gui") if dk else None})
            if path == "/api/ma-kham/da-gui":                     # bấm "Điều chỉnh thông tin": trả bản khai đã gửi (bản mới nhất,
                if not ma_kham_cho_phep(self._ip()):              # gồm cả phần bệnh viện đã sửa) để điền lại toàn bộ form
                    return self._json({"loi": "Nhập sai quá nhiều lần. Vui lòng thử lại sau 1 phút."}, HTTPStatus.TOO_MANY_REQUESTS)
                q = parse_qs(u.query)
                nguoi, loi = tim_nguoi(q.get("m", [""])[0] or q.get("ma", [""])[0])
                if not nguoi:
                    return self._json({"loi": loi}, HTTPStatus.GONE if "hết hiệu lực" in loi else HTTPStatus.NOT_FOUND)
                dk = tim_ban_ghi(nguoi["ma_dk"]) if nguoi.get("ma_dk") else None
                if not dk:
                    return self._json({"loi": "Chưa có bản khai đã gửi"}, HTTPStatus.NOT_FOUND)
                return self._json({k: dk.get(k) for k in ("ca_nhan", "giay_to", "bo_sung", "tien_su_gia_dinh", "tien_su_ban_than")})
            if path == "/api/cau-hinh":
                cfg = doc_cau_hinh()
                return self._json({
                    "dot_kham": cfg["dot_kham"], "bat_buoc_ma": BAT_BUOC_MA,
                    "ma_demo": "DEMO0001" if os.environ.get("KSK_DEMO_MODE") == "1" else None,
                    "cong_ty": cfg["cong_ty"], "noi_cap_cccd": cfg["noi_cap_cccd"],
                    "dan_toc": cfg["dan_toc"], "benh_gia_dinh": cfg["benh_gia_dinh"],
                    "tien_su_ban_than": cfg["tien_su_ban_than"],
                    "doi_tuong_kham": [{k: d.get(k) for k in ("ma", "ten", "nhap_nghe", "nghe_nghiep")} for d in cfg.get("doi_tuong_kham", [])],
                    "goi_kham_le": [{k: g.get(k) for k in ("ma", "ten", "mo_ta", "gia")} for g in cfg.get("goi_kham_le", [])],
                })
            if path == "/api/dia-chi/tinh":
                return self._json(list(doc_dia_chi()))
            if path == "/api/dia-chi/xa":
                tinh = parse_qs(u.query).get("tinh", [""])[0]
                dc = doc_dia_chi()
                if tinh not in dc:
                    return self._json({"loi": "Không có tỉnh này"}, HTTPStatus.NOT_FOUND)
                return self._json(dc[tinh])
        except (OSError, ValueError, KeyError) as e:
            return self._json({"loi": f"Lỗi đọc dữ liệu máy chủ: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        if path.startswith("/api/"):
            return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
        self._static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/mo-phong/"):
                return self._mo_phong("POST", path)
            if path.startswith("/api/kiosk/"):
                return self._kiosk("POST", path)
            if path.startswith("/api/quan-ly/"):
                return self._ql_post(path)
        except (OSError, ValueError, KeyError) as e:
            return self._json({"loi": f"Lỗi máy chủ: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        if path != "/api/khai-bao":
            return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)
        payload = self._doc_json()
        if payload is None:
            return
        try:
            ma, loi = luu_khai_bao(payload)
        except (OSError, ValueError, KeyError) as e:
            return self._json({"loi": f"Không lưu được: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
        if loi:
            return self._json({"loi": "Thông tin chưa đầy đủ hoặc chưa đúng", "chi_tiet": loi},
                              HTTPStatus.UNPROCESSABLE_ENTITY)
        return self._json({"ma": ma}, HTTPStatus.CREATED)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        elif path in ("/quan-ly", "/quan-ly/"):
            path = "/quan-ly.html"
        elif path in ("/kiosk", "/kiosk/"):
            path = "/kiosk.html"
        elif path in ("/user", "/user/"):
            path = "/user.html"
        elif path in ("/zalo", "/zalo/"):
            path = "/zalo.html"
        elif path in ("/quay", "/quay/"):
            path = "/quay.html"
        f = (WEB / path.lstrip("/")).resolve()
        # chặn thoát khỏi thư mục web/ (../)
        if WEB not in f.parents or not f.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = f.read_bytes()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8" if "charset" not in ctype else ""
        # kiosk được nhúng vào trang mô phỏng /user (cùng nguồn); các trang khác không cho nhúng
        self._gui(HTTPStatus.OK, data, ctype, cache="no-cache", extra={"X-Frame-Options": "SAMEORIGIN"} if f.name == "kiosk.html" else None)


class DienThoaiHandler(Handler):
    """Cổng cho điện thoại, chỉ sau khi ghép đôi. Hai loại mã:
    - mã khai báo (khách): chỉ trang khai báo và gửi bản khai;
    - mã quét (nhân viên): chỉ trang quét mã vạch và gửi mã quét được."""
    timeout = 30
    HTTPS = True
    TEP_CHO_PHEP = {"/", "/index.html", "/app.js", "/barcode.js", "/styles.css", "/fonts.css", "/logo-vinmec.svg", "/logo-vinmec.png"}
    TEP_QUET = {"/quet.html", "/quet.js", "/styles.css", "/fonts.css", "/logo-vinmec.svg", "/logo-vinmec.png"}
    TEP_CAM = {"/camera.html", "/camera.js", "/fonts.css", "/logo-vinmec.svg", "/logo-vinmec.png"}
    TEP_KIOSK = {"/kiosk.html", "/kiosk.js", "/kiosk.css", "/fonts.css", "/logo-vinmec.svg", "/logo-vinmec.png"}
    TEP_QUAY = {"/quay.html", "/quay.js", "/qr.js", "/fonts.css", "/logo-vinmec.svg", "/logo-vinmec.png"}
    API_GET = {"/api/cau-hinh", "/api/dia-chi/tinh", "/api/dia-chi/xa", "/api/ma-kham", "/api/ma-kham/da-gui"}
    API_GET_LE = {"/api/cau-hinh", "/api/dia-chi/tinh", "/api/dia-chi/xa"}      # khách lẻ: không tra mã khám của khách đoàn

    def log_message(self, fmt, *args):
        dong = re.sub(r"([?&](?:[ksqcmtp]|ma)=)[^&\s\"]+", r"\1***", fmt % args)   # không ghi mã ghép đôi, mã khám, token QR ra màn hình
        sys.stderr.write("%s  [điện thoại %s]  %s\n" % (self.log_date_time_string(), self.client_address[0], dong))

    def _co(self, cookie, ma):
        m = SimpleCookie(self.headers.get("Cookie", "")).get(cookie)
        return bool(m and GHEP[ma]) and hmac.compare_digest(m.value.encode(), GHEP[ma].encode())

    def _tu_choi(self, la_api):
        loi = "Mã ghép đôi không đúng hoặc đã hết hiệu lực. Hãy quét lại mã QR trên máy tính."
        if la_api:
            return self._json({"loi": loi}, HTTPStatus.FORBIDDEN)
        trang = ('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                 '<title>Chưa ghép đôi</title><body style="font:20px/1.5 system-ui;padding:24px;color:#12302D">'
                 f'<h1 style="font-size:24px">Chưa ghép đôi</h1><p>{loi}</p></body></html>')
        return self._gui(HTTPStatus.FORBIDDEN, trang.encode("utf-8"), "text/html; charset=utf-8")

    def _ghep(self, cookie, ma, nhap, dich, giu=""):
        if not GHEP[ma] or not hmac.compare_digest(nhap.encode(), GHEP[ma].encode()):
            return self._tu_choi(False)
        return self._gui(HTTPStatus.SEE_OTHER, b"", "text/plain", extra={
            "Location": dich, "Set-Cookie": f"{cookie}={GHEP[ma]}; Path=/; HttpOnly; Secure; SameSite=Lax{giu}"})

    def _kiosk_duoc(self):
        return self._co(COOKIE_KIOSK, "ma_kiosk")

    def _ten_may(self):
        return "kiosk " + self.client_address[0]

    def _phien_le(self):
        m = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE_LE)
        return (m.value, phien_le(m.value)) if m else (None, None)

    def _trang_le(self, loi, ma=HTTPStatus.FORBIDDEN):
        giai_thich = loi if loi != QUET_LAI else "Mã QR đã hết hạn hoặc đã được dùng. Mã trên màn hình tại quầy đổi mỗi phút."
        trang = ('<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                 '<title>Quét lại mã</title><body style="font:20px/1.5 system-ui;padding:24px;color:#12302D">'
                 f'<h1 style="font-size:24px">{QUET_LAI}</h1><p>{giai_thich}</p></body></html>')
        return self._gui(ma, trang.encode("utf-8"), "text/html; charset=utf-8")

    def do_GET(self):
        u = urlparse(self.path)
        path, q = unquote(u.path), parse_qs(u.query)
        if path == "/le":                                       # khách lẻ quét mã QR tại quầy: token dùng một lần → phiên khai báo 30 phút
            phien, loi = dung_token(q.get("t", [""])[0], self.client_address[0])
            if not phien:
                return self._trang_le(loi, HTTPStatus.FORBIDDEN if loi == QUET_LAI else HTTPStatus.TOO_MANY_REQUESTS)
            return self._gui(HTTPStatus.SEE_OTHER, b"", "text/plain", extra={
                "Location": "/?le=1", "Set-Cookie": f"{COOKIE_LE}={phien}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age={PHIEN_LE_GIAY}"})
        if path == "/quay" and q.get("p", [""])[0]:              # màn hình phụ tại quầy: nhớ 1 năm (mã cố định)
            return self._ghep(COOKIE_QUAY, "ma_quay", q.get("p", [""])[0], "/quay.html", "; Max-Age=31536000")
        _, le = self._phien_le()
        if self._co(COOKIE_QUAY, "ma_quay"):
            if path == "/api/quay/ma":
                return self._json(*quay_cong_khai())
            if path in self.TEP_QUAY or re.fullmatch(r"/fonts/[A-Za-z0-9-]+\.woff2", path):
                return self._static(path)
        if le:
            if path == "/api/le/phien":
                return self._json({"con_lai_giay": int(le["het"] - time.time()), "da_gui": le["da_gui"]})
            if path in self.API_GET_LE:
                return super().do_GET()
            if path in self.TEP_CHO_PHEP or re.fullmatch(r"/fonts/[A-Za-z0-9-]+\.woff2", path):
                return self._static(path)
        if path == "/api/le/phien":
            return self._json({"loi": "Phiên khai báo đã hết hạn. " + QUET_LAI + "."}, HTTPStatus.FORBIDDEN)
        k, sq = q.get("k", [""])[0], q.get("s", [""])[0]
        m = q.get("m", [""])[0]
        if path == "/" and m and not k and not self._co(COOKIE_DT, "ma"):    # đường dẫn mời (Zalo): mã khám hợp lệ → cho khai báo
            if tim_nguoi(m)[0] and re.fullmatch(r"[A-Za-z0-9_~-]{8,20}", m):
                return self._ghep(COOKIE_DT, "ma", GHEP["ma"], "/?m=" + m)
            return self._tu_choi(False)
        if path == "/" and k:                                  # lần đầu mở từ mã QR: đổi mã trên URL thành cookie
            cty = q.get("cty", [""])[0]
            return self._ghep(COOKIE_DT, "ma", k, "/?cty=" + cty if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", cty) else "/")
        if path == "/quet" and sq:
            return self._ghep(COOKIE_QUET, "ma_quet", sq, "/quet.html")
        if path == "/camera" and q.get("c", [""])[0]:
            return self._ghep(COOKIE_CAM, "ma_camera", q.get("c", [""])[0], "/camera.html")
        if path == "/kiosk" and q.get("q", [""])[0]:                     # máy kiosk: nhớ 1 năm (mã cố định)
            return self._ghep(COOKIE_KIOSK, "ma_kiosk", q.get("q", [""])[0], "/kiosk.html", "; Max-Age=31536000")
        khach, quet, kiosk = self._co(COOKIE_DT, "ma"), self._co(COOKIE_QUET, "ma_quet"), self._co(COOKIE_KIOSK, "ma_kiosk")
        cam = self._co(COOKIE_CAM, "ma_camera")
        if not khach and not quet and not kiosk and not cam:
            return self._tu_choi(path.startswith("/api/"))
        if cam and path in self.TEP_CAM:
            return self._static(path)
        if khach and path in self.API_GET:
            return super().do_GET()
        if kiosk and path.startswith("/api/kiosk/"):
            return super().do_GET()
        if ((khach and path in self.TEP_CHO_PHEP) or (quet and path in self.TEP_QUET) or (kiosk and path in self.TEP_KIOSK)
                or re.fullmatch(r"/fonts/[A-Za-z0-9-]+\.woff2", path)):
            return self._static(path)
        return self._json({"loi": "Không tìm thấy"}, HTTPStatus.NOT_FOUND)

    def _doc_bo(self):
        """Đọc bỏ thân yêu cầu trước khi từ chối: đóng kết nối khi còn dữ liệu chưa đọc làm điện thoại không nhận được câu trả lời."""
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if 0 < n <= MAX_ANH:
            self.rfile.read(n)

    def _tu_choi_post(self, loi, ma_loi):
        self._doc_bo()
        return self._json({"loi": loi}, ma_loi)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/le/khai-bao":                          # khách lẻ gửi bản khai (một lần mỗi phiên)
            ma_phien, le = self._phien_le()
            if not le:
                return self._tu_choi_post("Phiên khai báo đã hết hạn (30 phút). " + QUET_LAI + "; thông tin đã nhập vẫn còn trên điện thoại.",
                                          HTTPStatus.FORBIDDEN)
            if le["da_gui"]:
                return self._tu_choi_post(f"Phiên này đã gửi bản khai {le['da_gui']}. Muốn khai cho người khác, vui lòng quét lại mã tại quầy.",
                                          HTTPStatus.CONFLICT)
            if not self._cung_nguon():
                return self._tu_choi_post("Yêu cầu không hợp lệ", HTTPStatus.FORBIDDEN)
            payload = self._doc_json()
            if payload is None:
                return
            try:
                ma, loi = luu_khai_bao_le(payload)
            except (OSError, ValueError, KeyError, sqlite3.Error) as e:
                return self._json({"loi": f"Không lưu được: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
            if loi:
                return self._json({"loi": "Thông tin chưa đầy đủ hoặc chưa đúng", "chi_tiet": loi}, HTTPStatus.UNPROCESSABLE_ENTITY)
            phien_le_da_gui(ma_phien, ma)
            return self._json({"ma": ma}, HTTPStatus.CREATED)
        khach, quet, kiosk = self._co(COOKIE_DT, "ma"), self._co(COOKIE_QUET, "ma_quet"), self._co(COOKIE_KIOSK, "ma_kiosk")
        cam = self._co(COOKIE_CAM, "ma_camera")
        if not khach and not quet and not kiosk and not cam:
            self._doc_bo()
            return self._tu_choi(True)
        if cam and path == "/api/mo-phong/khung":
            if not self._cung_nguon():
                return self._tu_choi_post("Yêu cầu không hợp lệ", HTTPStatus.FORBIDDEN)
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = 0
            if not 0 < n <= 1024 * 1024:
                return self._tu_choi_post("Khung hình không hợp lệ", HTTPStatus.BAD_REQUEST)
            moi, thay = mp_nhan_khung(self.rfile.read(n))
            return self._json({"ma_moi": moi, "thay": thay})
        if kiosk and path in ("/api/kiosk/in", "/api/kiosk/bao-sai"):
            return super().do_POST()
        if path not in ("/api/khai-bao", "/api/quet", "/api/quet-anh") or not (khach if path == "/api/khai-bao" else quet):
            return self._tu_choi_post("Không tìm thấy", HTTPStatus.NOT_FOUND)
        if not self._cung_nguon():
            return self._tu_choi_post("Yêu cầu không hợp lệ", HTTPStatus.FORBIDDEN)
        if path == "/api/khai-bao":
            return super().do_POST()
        if path == "/api/quet":
            body = self._doc_json()
            if body is None:
                return
            ma = nhan_quet(body.get("ma") if isinstance(body, dict) else None)
            return self._json({"ma": ma}) if ma else self._json({"loi": "Mã quét không phải mã khai báo"}, HTTPStatus.BAD_REQUEST)
        return self._quet_anh()

    def _quet_anh(self):
        """Trình duyệt không tự đọc được mã vạch (ví dụ iPhone): gửi ảnh, máy chủ đọc bằng zxingcpp."""
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        if not 0 < n <= MAX_ANH:
            return self._json({"loi": "Ảnh không hợp lệ"}, HTTPStatus.BAD_REQUEST)
        data = self.rfile.read(n)
        try:
            import zxingcpp
            from PIL import Image
            doc = zxingcpp.read_barcodes(Image.open(io.BytesIO(data)).convert("L"))
        except ImportError:
            return self._json({"loi": "Máy chủ không đọc được ảnh mã vạch; hãy nhập mã bằng tay"}, HTTPStatus.NOT_IMPLEMENTED)
        except Exception:
            return self._json({"ma": None})
        for kq in doc:
            if not kq.text.lstrip()[:1].isalpha():       # mã vạch hàng hóa chỉ toàn số: không phải mã đăng ký
                continue
            ma = nhan_quet(kq.text)
            if ma:
                return self._json({"ma": ma})
        return self._json({"ma": None})


class MayChuHttps(ThreadingHTTPServer):
    """Bắt tay TLS trong luồng riêng của từng kết nối, để một điện thoại chậm không chặn các máy khác."""
    daemon_threads = True

    def __init__(self, dia_chi, handler, ssl_context):
        self.ssl_context = ssl_context
        super().__init__(dia_chi, handler)

    def finish_request(self, request, client_address):
        request.settimeout(30)
        try:
            tls = self.ssl_context.wrap_socket(request, server_side=True)
        except (OSError, ValueError):
            return          # điện thoại chưa chấp nhận chứng chỉ, hoặc kết nối không phải HTTPS
        try:
            self.RequestHandlerClass(tls, client_address, self)
        finally:
            tls.close()

    def handle_error(self, request, client_address):
        sys.stderr.write(f"[điện thoại {client_address[0]}] kết nối bị ngắt ({sys.exc_info()[0].__name__})\n")


def doc_chung_chi(crt):
    """Chứng chỉ PEM do IT cấp -> ([tên DNS trong chứng chỉ], hạn dùng)."""
    from cryptography import x509
    c = x509.load_pem_x509_certificate(Path(crt).read_bytes())
    try:
        ten = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        ten = []
    het = getattr(c, "not_valid_after_utc", None) or c.not_valid_after.replace(tzinfo=timezone.utc)
    return [t for t in ten if t != "localhost"], het


def _ten_khop(ten, mau):
    """Tên miền có nằm trong chứng chỉ không (hỗ trợ dạng *.ten-mien, chỉ một cấp)."""
    ten, mau = ten.lower().rstrip("."), mau.lower().rstrip(".")
    if mau.startswith("*."):
        dau, _, duoi = ten.partition(".")
        return bool(dau) and duoi == mau[2:]
    return ten == mau


def mo_cong_dien_thoai(host, port, chung_chi=None, khoa_cc=None, ten_mien=None):
    """Mở cổng HTTPS. Không có chung_chi: tự ký theo IP máy (điện thoại phải bấm bỏ qua cảnh báo).
    Có chung_chi + khoa_cc (PEM do IT cấp): đường dẫn dùng ten_mien, hoặc tên đầu tiên trong chứng chỉ."""
    ip = ip_lan()
    try:
        if chung_chi:
            for f, ten in ((chung_chi, "--chung-chi"), (khoa_cc, "--khoa-chung-chi")):
                if not f or not Path(f).is_file():
                    sys.exit(f"Thiếu file {ten}: {f or '(chưa nhập)'}. Cần cả chứng chỉ và khóa riêng dạng PEM.")
            crt, key = Path(chung_chi).resolve(), Path(khoa_cc).resolve()
            try:
                cac_ten, het = doc_chung_chi(crt)
            except ValueError:
                sys.exit(f"Không đọc được chứng chỉ PEM: {crt}")
            if het <= datetime.now(timezone.utc):
                sys.exit(f"Chứng chỉ đã hết hạn ngày {het:%d/%m/%Y}: {crt}")
            dia_chi = ten_mien or next((t for t in cac_ten if not t.startswith("*.")), None)
            if not dia_chi:
                sys.exit("Chứng chỉ không có tên miền cụ thể (chỉ có dạng *.…): thêm --ten-mien <tên miền trỏ về máy này>.")
            if cac_ten and not any(_ten_khop(dia_chi, m) for m in cac_ten):
                print(f"CẢNH BÁO: '{dia_chi}' không có trong chứng chỉ ({', '.join(cac_ten)}); điện thoại sẽ báo lỗi chứng chỉ.")
            GHEP["tu_ky"], GHEP["het_han"] = False, het
        else:
            if not ip:
                sys.exit("Máy chưa nối mạng nên không mở được cổng cho điện thoại.")
            crt, key = tao_chung_chi(CHUNG_CHI, ip)
            dia_chi = ip
            GHEP["tu_ky"] = True
    except ImportError:
        sys.exit("Cần thư viện cryptography cho chế độ điện thoại:  pip install cryptography")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    try:                                   # khóa riêng có mật khẩu: đặt biến môi trường KSK_MAT_KHAU_KHOA_CC
        ctx.load_cert_chain(str(crt), str(key), password=lambda: os.environ.get("KSK_MAT_KHAU_KHOA_CC", "").encode())
    except (ssl.SSLError, OSError) as e:
        sys.exit(f"Không nạp được chứng chỉ / khóa riêng (không khớp nhau, sai mật khẩu khóa hoặc sai định dạng): {e}")
    goc = f"https://{dia_chi}" + ("" if port == 443 else f":{port}")
    GHEP["ma"] = secrets.token_urlsafe(8)
    srv = MayChuHttps((host, port), DienThoaiHandler, ctx)
    GHEP["url"] = f"{goc}/?k={GHEP['ma']}"
    GHEP["ma_quet"] = secrets.token_urlsafe(8)
    GHEP["url_quet"] = f"{goc}/quet?s={GHEP['ma_quet']}"
    GHEP["ma_camera"] = secrets.token_urlsafe(8)
    GHEP["url_camera"] = f"{goc}/camera?c={GHEP['ma_camera']}"
    GHEP["ma_kiosk"] = ma_kiosk()
    GHEP["url_kiosk"] = f"{goc}/kiosk?q={GHEP['ma_kiosk']}"
    GHEP["goc"] = goc                                       # mã QR khách lẻ: {goc}/le?t=<token>
    GHEP["ma_quay"] = ma_ghep_quay()
    GHEP["url_quay"] = f"{goc}/quay?p={GHEP['ma_quay']}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def chuan_bi_ma_hoa():
    """Lúc khởi động: kiểm tra khóa mã hóa giải được dữ liệu, mã hóa ngay dữ liệu cũ còn dạng thường.
    Thoát nếu thiếu hoặc sai khóa (không chạy tiếp để tránh ghi dữ liệu bằng khóa khác)."""
    mh = mo_dun_ma_hoa()
    moi = not mh.co_khoa(DB_FILE.parent)
    try:
        khoa_du_lieu()
        with DS_LOCK, DB_LOCK:
            for tho, doc, ghi, dem, ten in ((_doc_kb_tho, doc_db, ghi_db, mh.so_truong_chua_ma_hoa_db, "khai_bao"),
                                            (_doc_ds_tho, doc_ds, ghi_ds, mh.so_truong_chua_ma_hoa_ds, "danh_sach_kham")):
                n = dem(tho())
                d = doc()                                  # giải mã toàn bộ: sai khóa thì dừng ở đây
                if n:
                    ghi(d)
                    print(f"Đã mã hóa {n} trường nhạy cảm còn dạng thường trong bảng {ten}.")
    except mh.LoiKhoa as e:
        sys.exit(f"LỖI KHÓA MÃ HÓA DỮ LIỆU: {e}")
    except sqlite3.Error as e:
        sys.exit(f"LỖI CƠ SỞ DỮ LIỆU ({csdl_file()}): {e}")
    if os.environ.get(mh.BIEN_MOI_TRUONG):
        print(f"Khóa mã hóa dữ liệu: lấy từ biến môi trường {mh.BIEN_MOI_TRUONG}.")
    else:
        print(f"Khóa mã hóa dữ liệu: {mh.file_khoa(DB_FILE.parent)}" + (" (VỪA TẠO MỚI)" if moi else ""))
        if moi:
            print("    SAO LƯU KHÓA NGAY (mất khóa là mất dữ liệu):  python tools/ma_hoa_du_lieu.py xuat-khoa")


def ip_lan():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    # Console Windows hay dùng bảng mã cũ (cp1252) nên in tiếng Việt sẽ lỗi nếu không ép UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1", help="mặc định 127.0.0.1; dùng 0.0.0.0 để thiết bị khác truy cập")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--open", action="store_true", help="tự mở trình duyệt")
    ap.add_argument("--db", help="file cơ sở dữ liệu SQLite (mặc định data/ksk.db). Đưa file .json cũ thì dùng ksk.db cùng thư mục "
                                 "và tự nhập dữ liệu từ các file JSON cũ ở đó")
    ap.add_argument("--tai-khoan", help="đường dẫn file JSON tài khoản quản lý (mặc định data/tai_khoan.json)")
    ap.add_argument("--dien-thoai", action="store_true", help="cho điện thoại cùng mạng khai báo qua HTTPS + mã ghép đôi")
    ap.add_argument("--cong-https", type=int, default=8443, help="cổng HTTPS cho điện thoại (mặc định 8443)")
    ap.add_argument("--host-dien-thoai", default="0.0.0.0", help=argparse.SUPPRESS)   # dùng khi kiểm thử: 127.0.0.1
    ap.add_argument("--rpa-worker", help=argparse.SUPPRESS)          # dùng khi kiểm thử: thay tools/rpa_web.py
    ap.add_argument("--rpa-giay-moi-o", type=float, help='số giây cho mỗi ô RPA điền vào OH (ghi đè "rpa_giay_moi_o" trong data/cau_hinh.json; 0 = nhanh nhất)')
    ap.add_argument("--khong-mo-word", action="store_true", help=argparse.SUPPRESS)   # dùng khi kiểm thử
    ap.add_argument("--khai-bao-tu-do", action="store_true", help=argparse.SUPPRESS)  # kiểm thử cũ: khai báo không cần mã khám
    ap.add_argument("--web-bung", help="thư mục lưu file xuất cho RPA (mặc định: web bung/ cạnh server.py)")
    ap.add_argument("--cho-benh-vien-tu-xa", action="store_true", help="cho tài khoản bệnh viện đăng nhập từ máy khác (nên có HTTPS)")
    ap.add_argument("--cho-phep-http-lan", action="store_true",
                    help="cho --host khác 127.0.0.1 (HTTP KHÔNG mã hóa ra mạng); chỉ để thử với dữ liệu giả lập")
    ap.add_argument("--chung-chi", help="chứng chỉ HTTPS dạng PEM do IT cấp cho cổng điện thoại (mặc định: tự ký theo IP máy)")
    ap.add_argument("--khoa-chung-chi", help="khóa riêng PEM của --chung-chi (có mật khẩu thì đặt biến KSK_MAT_KHAU_KHOA_CC)")
    ap.add_argument("--ten-mien", help="tên miền in trong đường dẫn / mã QR cho điện thoại (mặc định: tên đầu tiên trong chứng chỉ)")
    ap.add_argument("--sau-proxy", action="store_true",
                    help="chạy sau reverse proxy HTTPS trên cùng máy: lấy IP người dùng từ X-Forwarded-For, cookie đăng nhập chỉ gửi qua HTTPS")
    a = ap.parse_args()
    try:
        loopback = ipaddress.ip_address(a.host).is_loopback
    except ValueError:
        loopback = a.host == "localhost"
    if not loopback and not a.cho_phep_http_lan:
        sys.exit(f"Không mở cổng HTTP (không mã hóa) ra mạng với --host {a.host}: CCCD, tiền sử bệnh, mật khẩu sẽ truyền dạng chữ thường.\n"
                 "  - Điện thoại / kiosk cùng mạng: chạy --dien-thoai (HTTPS cổng 8443, đường dẫn in khi khởi động).\n"
                 "  - Trang quản lý từ máy khác: đặt sau reverse proxy HTTPS trên cùng máy và chạy --sau-proxy.\n"
                 "  - Chỉ khi thử với dữ liệu giả lập: thêm --cho-phep-http-lan.")
    if (a.chung_chi or a.khoa_chung_chi or a.ten_mien) and not a.dien_thoai:
        sys.exit("--chung-chi / --khoa-chung-chi / --ten-mien dùng cho cổng HTTPS: thêm --dien-thoai.")
    if a.db:
        global DB_FILE
        DB_FILE = Path(a.db).resolve()
    if a.tai_khoan:
        global TAI_KHOAN_FILE
        TAI_KHOAN_FILE = Path(a.tai_khoan).resolve()
    if a.web_bung:
        global WEB_BUNG, NHAT_KY_XUAT, NHAT_KY_OH
        WEB_BUNG = Path(a.web_bung).resolve()
        NHAT_KY_XUAT = WEB_BUNG.parent / "nhat_ky_xuat.jsonl"
        NHAT_KY_OH = WEB_BUNG.parent / "nhat_ky_oh.jsonl"
        global NHAT_KY_SUA
        NHAT_KY_SUA = WEB_BUNG.parent / "nhat_ky_sua.jsonl"
        global NHAT_KY_KIOSK, BAO_SAI_FILE, KIOSK_FILE, NHAT_KY_DANG_NHAP
        NHAT_KY_KIOSK, BAO_SAI_FILE, KIOSK_FILE = (WEB_BUNG.parent / n for n in ("nhat_ky_kiosk.jsonl", "bao_sai.json", "kiosk.json"))
        NHAT_KY_DANG_NHAP = WEB_BUNG.parent / "nhat_ky_dang_nhap.jsonl"
    if a.rpa_worker:
        global OH_WORKER
        OH_WORKER = Path(a.rpa_worker).resolve()
    if a.rpa_giay_moi_o is not None:
        global GIAY_MOI_O
        GIAY_MOI_O = a.rpa_giay_moi_o
    global BV_TU_XA, KHONG_MO_FILE, BAT_BUOC_MA, CONG_HTTP, SAU_PROXY
    BV_TU_XA = a.cho_benh_vien_tu_xa
    SAU_PROXY = a.sau_proxy
    KHONG_MO_FILE = a.khong_mo_word
    BAT_BUOC_MA = not a.khai_bao_tu_do
    CONG_HTTP = a.port

    for p in (CFG_FILE, ADDR_CSV, WEB / "index.html"):
        if not p.exists():
            sys.exit(f"Thiếu file: {p}")
    chuan_bi_ma_hoa()
    try:
        nhap_file_rpa_cu()
    except (OSError, sqlite3.Error) as e:
        print(f"CẢNH BÁO: chưa nhập được file RPA cũ trong {WEB_BUNG}: {e}")
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Ứng dụng đang chạy: http://127.0.0.1:{a.port}")
    print(f"Trang quản lý (bệnh viện / công ty khách hàng): http://127.0.0.1:{a.port}/quan-ly  — {len(doc_tai_khoan())} tài khoản")
    rong = [t["ten_dang_nhap"] for t in doc_tai_khoan() if xac_thuc(t["ten_dang_nhap"], "")]
    if bo_qua_mat_khau():
        print('LƯU Ý: đang cho phép mật khẩu rỗng ("cho_mat_khau_rong": true trong data/cau_hinh.json) — chỉ dùng khi thử nghiệm.')
    elif rong:
        print(f"CẢNH BÁO: tài khoản dùng mật khẩu rỗng ({', '.join(rong)}) — sẽ phải đổi mật khẩu ngay khi đăng nhập.")
    if SAU_PROXY:
        print("Chạy sau reverse proxy: proxy phải chuyển tiếp nguyên Host và đặt X-Forwarded-For; cookie đăng nhập chỉ gửi qua HTTPS.")
    print(f"Kiosk tự phục vụ trên máy này: http://127.0.0.1:{a.port}/kiosk")
    print(f"Mô phỏng quầy tự in (camera điện thoại + kiosk): http://127.0.0.1:{a.port}/user")
    print(f"Hộp thư Zalo giả lập (tin mời khai báo đã gửi): http://127.0.0.1:{a.port}/zalo")
    if not loopback:
        print(f"Thiết bị khác cùng mạng mở: http://{ip_lan() if a.host == '0.0.0.0' else a.host}:{a.port}")
        print("CẢNH BÁO (--cho-phep-http-lan): kết nối này KHÔNG mã hóa, kể cả mật khẩu trang quản lý; chỉ dùng với dữ liệu giả lập.")
    if a.dien_thoai:
        mo_cong_dien_thoai(a.host_dien_thoai, a.cong_https, a.chung_chi, a.khoa_chung_chi, a.ten_mien)
        print("\nĐIỆN THOẠI CÙNG MẠNG - khách khai báo mở đường dẫn sau:")
        print(f"    {GHEP['url']}")
        print("Điện thoại của nhân viên dùng để quét mã vạch mở đường dẫn sau:")
        print(f"    {GHEP['url_quet']}")
        print("Máy KIOSK tự phục vụ ở máy khác mở (mã cố định, chỉ cần ghép một lần):")
        print(f"    {GHEP['url_kiosk']}")
        print("Điện thoại làm camera cho trang mô phỏng /user (mã QR cũng hiện trên trang /user):")
        print(f"    {GHEP['url_camera']}")
        print(f"KHÁCH LẺ - màn hình mã QR tại quầy trên máy này: http://127.0.0.1:{a.port}/quay")
        print("    Màn hình phụ tại quầy ở máy khác mở (mã cố định, chỉ cần ghép một lần):")
        print(f"    {GHEP['url_quay']}")
        if GHEP.get("tu_ky"):
            print('    Chứng chỉ TỰ KÝ: trình duyệt cảnh báo, bấm "Nâng cao" → "Tiếp tục". Dùng thật: --chung-chi/--khoa-chung-chi do IT cấp.')
        else:
            print(f"    Chứng chỉ do IT cấp, hết hạn ngày {GHEP['het_han']:%d/%m/%Y}.")
        print('    Nếu Windows hỏi về tường lửa: bấm "Cho phép".\n')
    print("Cơ sở dữ liệu: PostgreSQL (DATABASE_URL)" if postgres_store() else f"Cơ sở dữ liệu (SQLite): {csdl_file()}", flush=True)
    print("Nhấn Ctrl+C để dừng.")
    if a.open:
        webbrowser.open(f"http://127.0.0.1:{a.port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng.")
    finally:
        srv.server_close()


# Import theo thư mục tuyệt đối để các CLI nạp server bằng importlib cũng dùng được.
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from database.postgres import install as _install_postgres
_install_postgres(globals())

if __name__ == "__main__":
    main()

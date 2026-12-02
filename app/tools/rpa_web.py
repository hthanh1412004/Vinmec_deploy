"""Tiến trình RPA do server.py mở khi bấm "Tạo danh sách" trên trang bệnh viện: điền danh sách vào OH rồi thoát.

Dùng đúng bộ máy của RPA_OHDemo (RPA/rpa_tool: tìm trùng, tạo/cập nhật, đọc lại sau khi lưu, nhật ký thay đổi),
không có cửa sổ riêng và KHÔNG ghi file: mọi kết quả gửi về server để lưu vào cơ sở dữ liệu. Chạy tách khỏi server để lỗi điều khiển OH không làm dừng trang web.

Giao tiếp (mỗi dòng một JSON, UTF-8) — dữ liệu chỉ đi qua ống nối, không tạo file danh sách:
  stdin : dòng đầu {"header": [...], "rows": [{"ma", "line", "values"}], "folder": "...", "file_name": "..."};
          sau đó dòng "dung" để dừng sau người đang xử lý. stdin đóng (server tắt) cũng dừng như vậy.
  stdout: {"su_kien": "san_sang"} | {"su_kien": "dong", "ma", "trang_thai"} | {"su_kien": "thay_doi", "entry"}
          | {"su_kien": "xong", "ds_loi": null} | {"su_kien": "loi", "loi"}
          ("thay_doi": vết trước / sau của một hồ sơ trên OH: line, pid, action, before, after, expected, manual, at)
Khách lẻ (dòng đầu có "che_do": "le", đúng 1 người, không thử lại): tra hồ sơ theo quy tắc khách lẻ (ohdemo_engine.classify);
  "chi_tra": true → chỉ tra, không ghi: stdout {"su_kien": "tra", "ket_qua": "chua_co"|"khop"|"mo_ho"|"loi", "pid", "pids", "ly_do"}.
Cần pywinauto, pywin32, openpyxl.
Dòng đầu có thể kèm "giay_moi_o": mỗi ô điền vào OH kéo dài ít nhất bấy nhiêu giây (máy chủ lấy từ cau_hinh.json "rpa_giay_moi_o").
Biến môi trường RPA_OH_PID (chỉ khi kiểm thử): chỉ điều khiển cửa sổ OH của tiến trình đó.
"""
import json
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.coinit_flags = 0                        # COM đa luồng, như luồng nền của RPA_OHDemo
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "RPA"))
OH_CHUA_MO = "Ứng dụng OH chưa được khởi động"                   # trang bệnh viện hiện nguyên câu này (không thêm "Chưa chạy được:")
LOI_TRUOC_KHI_GHI ="Kết quả tìm kiếm không phải của dòng này"     # lỗi của ohdemo_engine ở bước tìm, trước khi ghi


def gui(**tin):
    try:
        print(json.dumps(tin, ensure_ascii=False), flush=True)
    except OSError:
        pass                                # server đã tắt: vẫn xử lý xong người hiện tại rồi dừng


def cham_moi_o(may, giay):
    """Mỗi lần ghi chữ / chọn mục vào một ô của OH kéo dài ít nhất `giay` giây (để người xem theo kịp); 0 = nhanh nhất."""
    if giay <= 0:
        return
    for ten in ("set_text", "select"):
        goc = getattr(may, ten)

        def cham(*a, _goc=goc, **k):
            bat_dau = time.monotonic()
            kq = _goc(*a, **k)
            con = giay - (time.monotonic() - bat_dau)
            if con > 0:
                time.sleep(con)
            return kq
        setattr(may, ten, cham)


def main():
    for luong in (sys.stdin, sys.stdout):
        luong.reconfigure(encoding="utf-8")
    viec = json.loads(sys.stdin.readline())
    try:                                    # nạp thư viện TRƯỚC khi mở luồng đọc stdin (tránh treo trên Windows)
        import win32con
        import win32gui
        import win32process
        from rpa_tool import audit_trail, journal, runner
        from rpa_tool import ohdemo_engine as oh
        from rpa_tool.runner import run_rows
        from shared.identity import ReviewRequired
    except ImportError as e:
        return gui(su_kien="loi", loi=f"Máy chủ thiếu thư viện để chạy RPA ({e.name}). Cần pywinauto, pywin32, openpyxl.")

    # Bản web không ghi file nào: nhật ký thay đổi (trước / sau) gửi về server để lưu vào cơ sở dữ liệu (mã hóa);
    # ds lỗi do server tự lập từ kết quả từng dòng; nhật ký tiến độ do server ghi (bảng oh_dong). Bản RPA_OHDemo.exe chạy riêng không đổi.
    def ghi_thay_doi(_thu_muc, entry):
        entry = dict(entry, at=datetime.now().isoformat(timespec="seconds"))
        gui(su_kien="thay_doi", entry=entry)
        return entry
    audit_trail.record = ghi_thay_doi
    audit_trail.write_change_report = lambda *a, **k: None
    runner.write_errors = lambda *a, **k: None
    journal.record = lambda *a, **k: None

    chi_pid = os.environ.get("RPA_OH_PID")
    cua_so = []

    def xet(h, _):
        if (win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) == oh.WINDOW_TITLE
                and (not chi_pid or win32process.GetWindowThreadProcessId(h)[1] == int(chi_pid))):
            cua_so.append(h)
    win32gui.EnumWindows(xet, None)
    if not cua_so:
        return gui(su_kien="loi", loi=OH_CHUA_MO)
    if len(cua_so) > 1:
        return gui(su_kien="loi", loi=f"Đang mở {len(cua_so)} cửa sổ OH. Chỉ để lại một cửa sổ để không ghi nhầm, rồi bấm lại.")
    cua = cua_so[0]
    oh.find_window = lambda: cua            # cả lượt chạy chỉ làm việc với đúng cửa sổ này
    try:
        if win32gui.IsIconic(cua):          # RPA không điều khiển được cửa sổ thu nhỏ: mở lại, không giành tiêu điểm
            win32gui.ShowWindow(cua, win32con.SW_SHOWNOACTIVATE)
        may = oh.OhDemoRPA()
        cham_moi_o(may, float(viec.get("giay_moi_o") or 0))
        thu_muc = Path(viec["folder"])                 # không tạo thư mục: bản web không ghi file
        header = viec["header"]
        muc = [(r["ma"], r["line"], r["values"],
                {"line": r["line"], "values": r["values"], "cells": [str(r["values"].get(c, "")) for c in header]})
               for r in viec["rows"]]
    except Exception as e:
        return gui(su_kien="loi", loi=f"Không điều khiển được OH: {str(e)[:200]}")

    dung = threading.Event()

    def nghe():
        for dong in sys.stdin:
            if dong.strip() == "dung":
                break
        dung.set()
    threading.Thread(target=nghe, daemon=True).start()

    if viec.get("che_do") == "le":                     # khách lẻ: đúng MỘT người, không thử lại (thà dừng còn hơn ghi sai)
        gui(su_kien="san_sang")
        if viec.get("chi_tra"):                        # chỉ tra hồ sơ trên OH cho lễ tân xem trước khi duyệt: không ghi gì
            try:
                from shared.excel import ohdemo_record
                r = muc[0][3]
                kq = may.tra_ho_so(ohdemo_record(r), str(r["values"].get("National ID") or "").strip() or None)
            except Exception as e:
                return gui(su_kien="tra", ket_qua="loi", ly_do=str(e)[:300])
            return gui(su_kien="tra", **kq)
        may.process = lambda row, stop=None: may.process_le(row, None)
        try:
            run_rows(may, muc[:1], dung, lambda ma, text: gui(su_kien="dong", ma=ma, trang_thai=text), thu_muc, header, (), viec["file_name"])
        except Exception as e:
            return gui(su_kien="loi", loi=f"RPA dừng giữa chừng: {str(e)[:200]}")
        return gui(su_kien="xong", ds_loi=None)

    goc = may.process

    def xu_ly(row, stop=None):             # không đưa cờ dừng vào bộ máy: "Dừng" luôn làm xong người đang xử lý, không để hồ sơ dở
        if not win32gui.IsWindow(cua):
            dung.set()                      # OH đã đóng: không thử tiếp những người còn lại
            raise ReviewRequired("Cửa sổ OH đã đóng. Mở lại OHDemo.exe rồi chạy lại.")
        for lan in (1, 2):
            if win32gui.IsIconic(cua):      # bị thu nhỏ giữa chừng
                win32gui.ShowWindow(cua, win32con.SW_SHOWNOACTIVATE)
                time.sleep(0.5)
            try:
                return goc(row)
            except ReviewRequired as e:     # lỗi ở bước tìm kiếm, chưa ghi gì vào OH: thử lại đúng một lần
                if lan == 2 or dung.is_set() or not str(e).startswith(LOI_TRUOC_KHI_GHI):
                    raise
                time.sleep(0.8)
    may.process = xu_ly

    gui(su_kien="san_sang")
    try:
        run_rows(may, muc, dung, lambda ma, text: gui(su_kien="dong", ma=ma, trang_thai=text), thu_muc, header, (), viec["file_name"])
    except Exception as e:
        return gui(su_kien="loi", loi=f"RPA dừng giữa chừng: {str(e)[:200]}")
    gui(su_kien="xong", ds_loi=None)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)                             # luồng đọc stdin còn chờ: thoát ngay, không đợi COM dọn dẹp

"""Điền phần còn lại của phiếu khám từ bản khai trên app, sau khi In_Phieu/fill.py đã điền các ô có sẵn:
tiền sử gia đình, tiền sử bản thân (trang 4) và PID dạng MÃ VẠCH (Code 128) ở trang 1 và khung PID đầu trang 2.

Các chỗ này là chữ in sẵn (không phải content control) nên sửa thẳng trên file đã tạo; KHÔNG sửa file mẫu của In_Phieu.
Mẫu khác dự kiến (thiếu chỗ, câu hỏi không khớp) thì ném ValueError, không tích bừa.
"""
import copy
import io
import re
import unicodedata

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm

TRONG, TICH = "☐", "☒"


def _chu(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def _chuan(s):
    return " ".join(unicodedata.normalize("NFC", str(s)).split()).casefold()


def _tich(el, thu=0):
    """Đổi ô vuông thứ `thu` (đếm từ 0) trong phần tử thành ô đã tích."""
    dem = 0
    for t in el.iter(qn("w:t")):
        chu = t.text or ""
        for i, c in enumerate(chu):
            if c in (TRONG, TICH):
                if dem == thu:
                    t.text = chu[:i] + TICH + chu[i + 1:]
                    return
                dem += 1
    raise ValueError("Mẫu phiếu thiếu ô đánh dấu")


def _run_sau(run, chu=None, dam=False, tab=False):
    """Thêm một run ngay sau `run`, cùng định dạng (tùy chọn in đậm), chứa chữ hoặc dấu tab."""
    moi = run.makeelement(qn("w:r"), {})
    rpr = run.find(qn("w:rPr"))
    rpr = copy.deepcopy(rpr) if rpr is not None else run.makeelement(qn("w:rPr"), {})
    if dam and rpr.find(qn("w:b")) is None:
        rpr.insert(0, rpr.makeelement(qn("w:b"), {}))
    moi.append(rpr)
    if tab:
        moi.append(moi.makeelement(qn("w:tab"), {}))
    else:
        t = moi.makeelement(qn("w:t"), {"{http://www.w3.org/XML/1998/namespace}space": "preserve"})
        t.text = chu
        moi.append(t)
    run.addnext(moi)
    return moi


def _doan(doc, bat_dau):
    p = next((p for p in doc.element.body.iter(qn("w:p")) if _chu(p).startswith(bat_dau)), None)
    if p is None:
        raise ValueError(f"Mẫu phiếu không có dòng “{bat_dau}”")
    return p


def _gia_dinh(doc, ts):
    co = bool(ts.get("co"))
    _tich(_doan(doc, "a) "), 1 if co else 0)                     # "a) ☐ Không   b) ☐ Có"
    ten = ", ".join(x for x in [*(ts.get("benh") or []), ts.get("benh_khac")] if x)
    if co and ten:
        p = _doan(doc, "Nếu “có”, đề nghị ghi cụ thể tên bệnh")
        run = p.findall(qn("w:r"))[-1]
        tab = run.find(qn("w:tab"))
        if tab is not None:
            run.remove(tab)
        sau = _run_sau(run, ten, dam=True)
        if tab is not None:
            _run_sau(sau, tab=True)                              # giữ đường chấm đến hết dòng


def _ban_than(doc, ts):
    tra_loi = {int(x["stt"]): x for x in ts.get("tra_loi") or []}
    if not tra_loi:
        return
    bang = next((b for b in doc.tables if len(b.columns) == 8 and b.rows[0].cells[0].text.strip() == "STT"), None)
    if bang is None:
        raise ValueError("Mẫu phiếu không có bảng tiền sử bản thân")
    da = set()
    for hang in bang.rows[1:]:
        o = hang.cells
        for i in (0, 4):                                         # hai nửa bảng: STT | tên bệnh | Có | Không
            stt = o[i].text.strip()
            if not stt.isdigit() or int(stt) not in tra_loi:
                continue
            x, mau = tra_loi[int(stt)], _chuan(o[i + 1].text)
            cau = _chuan(x.get("cau_hoi", ""))
            if not (mau == cau or (cau == "bệnh khác" and mau.startswith(cau))):
                raise ValueError(f"Câu {stt} trên mẫu phiếu không khớp câu hỏi trong bản khai")
            _tich((o[i + 2] if x.get("tra_loi") == "co" else o[i + 3])._tc)
            if cau == "bệnh khác" and x.get("tra_loi") == "co" and ts.get("benh_khac"):
                run = o[i + 1]._tc.find(qn("w:p")).findall(qn("w:r"))[0]
                for t in o[i + 1]._tc.iter(qn("w:t")):
                    t.text = ""
                run.find(qn("w:t")).text = "Bệnh khác (ghi rõ): "
                run.find(qn("w:t")).set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                _run_sau(run, ts["benh_khac"], dam=True)
            da.add(int(stt))
    if da != set(tra_loi):
        raise ValueError("Mẫu phiếu thiếu một số câu tiền sử bản thân")


# ---------------------------------------------------------------- mã vạch Code 128 (cùng bảng mã với web/barcode.js)
_P = ['212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312', '132212', '221213', '221312', '231212', '112232', '122132',
      '122231', '113222', '123122', '123221', '223211', '221132', '221231', '213212', '223112', '312131', '311222', '321122', '321221', '312212', '322112',
      '322211', '212123', '212321', '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313', '231113', '231311', '112133', '112331',
      '132131', '113123', '113321', '133121', '313121', '211331', '231131', '213113', '213311', '213131', '311123', '311321', '331121', '312113', '312311',
      '332111', '314111', '221411', '431111', '111224', '111422', '121124', '121421', '141122', '141221', '112214', '112412', '122114', '122411', '142112',
      '142211', '241211', '221114', '413111', '241112', '134111', '111242', '121142', '121241', '114212', '124112', '124211', '411212', '421112', '421211',
      '212141', '214121', '412121', '111143', '111341', '131141', '114113', '114311', '411113', '411311', '113141', '114131', '311141', '411131', '211412',
      '211214', '211232', '2331112']
_LE = 10                                                         # lề trắng mỗi bên (số module), theo chuẩn Code 128


def ma_code128(chu):
    """Các giá trị ký hiệu Code 128 cho `chu`. Đuôi chữ số dài (>= 4) mã theo bộ C (2 số / ký hiệu) cho mã ngắn hơn, vạch to hơn."""
    if not re.fullmatch(r"[\x20-\x7e]{1,40}", chu):
        raise ValueError("Mã vạch chỉ nhận 1–40 ký tự ASCII")
    so = re.search(r"\d*$", chu).group()
    if len(so) < 4:
        so = ""
    elif len(so) % 2:
        so = so[1:]
    dau = chu[:len(chu) - len(so)]
    v = [104 if dau else 105]                                    # bắt đầu bộ B / bộ C
    v += [ord(c) - 32 for c in dau]
    if so:
        if dau:
            v.append(99)                                         # chuyển sang bộ C
        v += [int(so[i:i + 2]) for i in range(0, len(so), 2)]
    v.append((v[0] + sum(x * i for i, x in enumerate(v) if i)) % 103)
    return v + [106]


def anh_ma_vach(chu, module=6, cao=150):
    """Ảnh PNG (bytes) mã vạch Code 128, có lề trắng; trả (bytes, số module ngang)."""
    from PIL import Image, ImageDraw
    rong_vach = "".join(_P[x] for x in ma_code128(chu))
    tong = sum(int(c) for c in rong_vach) + 2 * _LE
    anh = Image.new("1", (tong * module, cao), 1)
    ve, x = ImageDraw.Draw(anh), _LE
    for i, c in enumerate(rong_vach):
        n = int(c)
        if i % 2 == 0:
            ve.rectangle([x * module, 0, (x + n) * module - 1, cao - 1], fill=0)
        x += n
    buf = io.BytesIO()
    anh.save(buf, "PNG", dpi=(600, 600))
    return buf.getvalue(), tong


def _doan_ma_vach(doc, p_mau, pid, rong_cm):
    """Đoạn mới (định dạng đoạn như `p_mau`, căn giữa): ảnh mã vạch của `pid` rộng `rong_cm`, cao 0,9 cm,
    và ngay dưới là PID bằng chữ nhỏ (8 pt) để đọc bằng mắt khi không quét được."""
    png, _ = anh_ma_vach(pid)
    inline = doc.part.new_pic_inline(io.BytesIO(png), Cm(rong_cm), Cm(0.9))
    for pr in inline.iter(qn("pic:cNvPr")):
        pr.set("descr", "Mã vạch PID " + pid)
    p = p_mau.makeelement(qn("w:p"), {})
    ppr = p_mau.find(qn("w:pPr"))
    ppr = copy.deepcopy(ppr) if ppr is not None else p.makeelement(qn("w:pPr"), {})
    for cu in ppr.findall(qn("w:jc")):
        ppr.remove(cu)
    jc = ppr.makeelement(qn("w:jc"), {qn("w:val"): "center"})
    sau = [qn(t) for t in ("w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange")]
    vi_tri = next((i for i, c in enumerate(ppr) if c.tag in sau), len(ppr))      # w:jc phải đứng trước các phần tử này (thứ tự của Word)
    ppr.insert(vi_tri, jc)
    p.append(ppr)
    r = p.makeelement(qn("w:r"), {})
    ve = r.makeelement(qn("w:drawing"), {})
    ve.append(inline)
    r.append(ve)
    r.append(r.makeelement(qn("w:br"), {}))
    p.append(r)
    r2 = p.makeelement(qn("w:r"), {})
    rpr = r2.makeelement(qn("w:rPr"), {})
    for tag in ("w:sz", "w:szCs"):
        rpr.append(rpr.makeelement(qn(tag), {qn("w:val"): "16"}))          # 8 pt
    r2.append(rpr)
    t = r2.makeelement(qn("w:t"), {})
    t.text = pid
    r2.append(t)
    p.append(r2)
    return p


def _rong_o_cm(tc, mac_dinh):
    w = tc.find(qn("w:tcPr"))
    w = w.find(qn("w:tcW")) if w is not None else None
    if w is not None and w.get(qn("w:type")) == "dxa":
        return int(w.get(qn("w:w"))) / 567 - 0.45              # trừ lề trong ô (mặc định ~0,19 cm mỗi bên)
    return mac_dinh


def _pid_trang_1(doc, pid):
    """Trang 1: "PID: ……" → giữ nhãn "PID:", thay chữ bằng mã vạch ở dòng ngay dưới."""
    for sdt in doc.element.body.iter(qn("w:sdt")):
        tag = sdt.find(qn("w:sdtPr")).find(qn("w:tag"))
        if tag is None or tag.get(qn("w:val")) != "PID":
            continue
        p = sdt.getparent()
        if p.tag != qn("w:p"):
            raise ValueError("Mẫu phiếu: ô PID trang 1 không nằm trong một dòng chữ")
        p.remove(sdt)
        tc = p.getparent()
        p.addnext(_doan_ma_vach(doc, p, pid, min(3.4, _rong_o_cm(tc, 3.2)) if tc.tag == qn("w:tc") else 3.2))
        return
    raise ValueError("Mẫu phiếu không có ô PID ở trang 1")


def _pid_trang_2(doc, pid):
    """Trang 2: khung "PID" ở đầu Phiếu sàng lọc → thêm mã vạch ngay dưới chữ "PID"."""
    for bang in doc.tables:
        o = bang.rows[0].cells
        if len(o) == 3 and "PHIẾU SÀNG LỌC" in o[1].text and o[2].text.strip() == "PID":
            p = o[2]._tc.findall(qn("w:p"))[-1]
            p.addnext(_doan_ma_vach(doc, p, pid, min(3.4, _rong_o_cm(o[2]._tc, 3.4))))
            return
    raise ValueError("Mẫu phiếu không có khung PID ở trang 2")


def dien(duong_dan, rec, pid=""):
    """Sửa file .docx tại `duong_dan` theo bản khai `rec`. Có `pid` thì in PID dạng mã vạch ở trang 1 và trang 2."""
    doc = Document(str(duong_dan))
    if rec.get("tien_su_gia_dinh"):
        _gia_dinh(doc, rec["tien_su_gia_dinh"])
    if rec.get("tien_su_ban_than"):
        _ban_than(doc, rec["tien_su_ban_than"])
    if pid:
        _pid_trang_1(doc, pid)
        _pid_trang_2(doc, pid)
    doc.save(str(duong_dan))

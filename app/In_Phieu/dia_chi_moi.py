"""Đổi địa chỉ trên CCCD sang xã/phường + tỉnh/thành MỚI NHẤT (sau sáp nhập 2025) và ghi mỗi lần quét thành một dòng vào file Excel tổng.

Dữ liệu đổi tên: `mapping địa chỉ/du-lieu/tat-ca.csv` (cột xa_cu → xa_moi; qua_don_vi = tên xã trung gian của xã đã đổi tên 2 lần
→ cũng đổi thẳng về xa_moi). Thôn/ấp/số nhà không chuẩn hóa được nên KHÔNG lấy; chỉ giữ xã và tỉnh.
"""
import csv
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

HERE = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
MAPPING_DIR = 'mapping địa chỉ'

# Trạng thái chuyển đổi
OK_CU = 'Đã đổi sang xã mới'                 # tìm thấy xã cũ (hoặc xã trung gian) → xã mới
OK_MOI = 'Đã là địa chỉ mới'                 # xã/tỉnh trên thẻ đã là tên mới nhất
NHIEU = 'Nhiều xã mới - cần chọn'            # xã cũ bị chia cho nhiều xã mới: không đoán
KHONG_THAY = 'Không tìm thấy trong bảng đổi tên'
KHONG_TACH = 'Không tách được địa chỉ'
KHONG_DU_LIEU = 'Không đọc được bảng đổi tên'
OK_STATUSES = (OK_CU, OK_MOI)

_PREFIX = re.compile(r'^(thanh pho|thi tran|thi xa|tinh|huyen|quan|phuong|xa|tp\.?)\s+')
_COUNTRY = {'viet nam', 'vietnam', 'vn'}


def norm(text: str) -> str:
    s = unicodedata.normalize('NFD', str(text or '').replace('đ', 'd').replace('Đ', 'D'))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower()
    s = re.sub(r'[.,\-]+', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return _PREFIX.sub('', s)


def find_csv() -> Path | None:
    """DIA_CHI_CSV, hoặc du-lieu/tat-ca.csv cạnh chương trình, hoặc `mapping địa chỉ/du-lieu/tat-ca.csv` ở các thư mục cha."""
    explicit = os.environ.get('DIA_CHI_CSV')
    if explicit:
        return Path(explicit) if Path(explicit).is_file() else None
    bases = [HERE, *HERE.parents[:4]]
    if getattr(sys, 'frozen', False):
        bases.insert(0, Path(getattr(sys, '_MEIPASS', HERE)))
    for base in bases:
        for rel in (Path('du-lieu') / 'tat-ca.csv', Path(MAPPING_DIR) / 'du-lieu' / 'tat-ca.csv'):
            if (base / rel).is_file():
                return base / rel
    return None


class Mapper:
    def __init__(self, csv_path: Path):
        self.old, self.mid, self.new_names = {}, {}, {}
        with open(csv_path, encoding='utf-8-sig', newline='') as f:
            for r in csv.DictReader(f):
                tc = norm(r['tinh_cu'])
                self.new_names[(norm(r['tinh_moi']), norm(r['xa_moi']))] = (r['xa_moi'].strip(), r['tinh_moi'].strip())
                entry = (norm(r['huyen_cu']), r['xa_moi'].strip(), r['tinh_moi'].strip(), r['xa_cu'].strip())
                self.old.setdefault((tc, norm(r['xa_cu'])), []).append(entry)
                if r.get('qua_don_vi', '').strip():                  # xã đổi tên 2 lần: tên trung gian cũng đổi thẳng về xã mới
                    self.mid.setdefault((tc, norm(r['qua_don_vi'])), []).append(entry[:3] + (r['qua_don_vi'].strip(),))

    def _lookup(self, tinh, xa, huyen=None):
        """Các (xa_moi, tinh_moi, tên cũ khớp) cho (tỉnh cũ, xã cũ[, huyện cũ]); ưu tiên xã cũ, không có mới xét tên trung gian."""
        for index in (self.old, self.mid):
            rows = [e for e in index.get((tinh, xa), []) if huyen is None or e[0] == huyen]
            if rows:
                return rows
        return []

    @staticmethod
    def _distinct(rows):
        seen = {}
        for e in rows:
            seen.setdefault((e[1], e[2]), e[3])
        return seen

    def convert(self, address: str) -> dict:
        """address: 'Thôn, Xã, Huyện, Tỉnh' (cũ) hoặc 'Thôn, Xã, Tỉnh' (mới). Trả dict(xa, tinh, status, note)."""
        parts = [p.strip() for p in re.split(r'[,;]', str(address or '')) if p.strip()]
        while parts and norm(parts[-1]) in _COUNTRY:
            parts.pop()
        out = dict(xa='', tinh='', status=KHONG_TACH, note='')
        if len(parts) < 2:
            return out
        tinh = norm(parts[-1])

        def done(xa, tinh_moi, status, old=''):
            note = f'Từ: {old}, {parts[-1]}' if old and status == OK_CU else ''
            return dict(xa=xa, tinh=tinh_moi, status=status, note=note)

        def pick(rows):
            found = self._distinct(rows)
            if len(found) == 1:
                (xa, tm), old = next(iter(found.items()))
                return done(xa, tm, OK_CU, old)
            return dict(xa='', tinh='', status=NHIEU, note='Có thể là: ' + ' / '.join(f'{x}, {t}' for x, t in found))

        # 1) Định dạng cũ có huyện: ..., Xã, Huyện, Tỉnh
        if len(parts) >= 3:
            rows = self._lookup(tinh, norm(parts[-3]), norm(parts[-2]))
            if rows:
                return pick(rows)
        # 2) Đã là địa chỉ mới: ..., Xã, Tỉnh (tên xã và tỉnh trùng bảng xã mới)
        hit = self.new_names.get((tinh, norm(parts[-2])))
        if hit:
            # Tên xã mới trùng tên xã cũ ở nơi khác thì vẫn coi là mới vì tỉnh đã là tỉnh mới.
            return done(hit[0], hit[1], OK_MOI)
        # 3) Huyện sai/thiếu: thử xã ở vị trí áp chót hoặc trước huyện, bỏ qua huyện, chỉ nhận khi ra đúng một xã mới
        for xa in ([parts[-3]] if len(parts) >= 3 else []) + [parts[-2]]:
            rows = self._lookup(tinh, norm(xa))
            if rows:
                return pick(rows)
        out['status'] = KHONG_THAY
        out['note'] = 'Địa chỉ trên thẻ: ' + ', '.join(parts[-3:])
        return out


_MAPPER = None


def get_mapper():
    global _MAPPER
    if _MAPPER is None:
        path = find_csv()
        _MAPPER = Mapper(path) if path else False
    return _MAPPER or None


def convert(address: str) -> dict:
    m = get_mapper()
    if m is None:
        return dict(xa='', tinh='', status=KHONG_DU_LIEU, note=f'Không thấy {MAPPING_DIR}/du-lieu/tat-ca.csv (hoặc đặt DIA_CHI_CSV).')
    return m.convert(address)


# ---------------- Excel tổng ----------------
HEADERS = ['STT', 'Thời gian quét', 'Số CCCD', 'Họ và tên', 'Ngày sinh', 'Giới tính', 'Ngày cấp',
           'Xã/Phường (mới)', 'Tỉnh/Thành phố (mới)', 'Trạng thái địa chỉ', 'Ghi chú']
SEX_TEXT = {'nam': 'Nam', 'nu': 'Nữ'}


def master_path() -> Path:
    explicit = os.environ.get('TONG_HOP_XLSX')
    if explicit:
        return Path(explicit)
    if not getattr(sys, 'frozen', False):
        sys.path.insert(0, str(HERE.parent / 'RPA'))
    from shared.paths import DS_BUNG                     # cùng thư mục "ds bung" (không đưa lên Git)
    return DS_BUNG / 'tong_hop_quet_cccd.xlsx'


def make_row(person: dict, addr: dict, when: datetime | None = None, extra_note: str = '') -> list:
    note = '; '.join(x for x in (addr.get('note', ''), extra_note) if x)
    return [None, (when or datetime.now()).strftime('%d/%m/%Y %H:%M:%S'), person.get('cccd', ''), person.get('name', ''),
            person.get('dob', ''), SEX_TEXT.get(person.get('sex'), ''), person.get('issued', ''),
            addr.get('xa', ''), addr.get('tinh', ''), addr.get('status', ''), note]


def append_rows(rows: list[list], path: Path | None = None) -> Path:
    """Thêm các dòng vào cuối file Excel tổng (tạo file nếu chưa có). PermissionError nếu file đang mở trong Excel."""
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    path = path or master_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        book = load_workbook(path)
        sheet = book.active
    else:
        book = Workbook()
        sheet = book.active
        sheet.title = 'Tong hop'
        sheet.append(HEADERS)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='176B78')
            cell.alignment = Alignment(vertical='center', wrap_text=True)
        for col, width in zip('ABCDEFGHIJK', (6, 20, 15, 28, 12, 10, 12, 24, 24, 30, 48)):
            sheet.column_dimensions[col].width = width
        sheet.freeze_panes = 'A2'
    for row in rows:
        row = list(row)
        row[0] = sheet.max_row                                   # STT = số dòng dữ liệu hiện có + 1
        sheet.append(row)
        for col in (3, 5, 7):                                    # CCCD, ngày sinh, ngày cấp luôn là văn bản (giữ số 0 đầu)
            sheet.cell(sheet.max_row, col).number_format = '@'
    sheet.auto_filter.ref = f'A1:K{sheet.max_row}'
    book.save(path)
    return path


PENDING: list[list] = []        # dòng chưa ghi được (file đang mở trong Excel) — ghi bù ở lần quét sau


def record(person: dict, addr: dict, extra_note: str = '') -> str:
    """Thêm một dòng cho lần quét vừa xong vào file Excel tổng. Trả thông báo ngắn (không ném lỗi để không chặn việc in phiếu)."""
    PENDING.append(make_row(person, addr, extra_note=extra_note))
    try:
        path = append_rows(PENDING)
    except PermissionError:
        return f'CHƯA ghi được vào {master_path().name}: file đang mở trong Excel. Đóng file; dòng sẽ được ghi ở lần quét sau ({len(PENDING)} dòng chờ).'
    except Exception as exc:
        return f'CHƯA ghi được vào Excel tổng: {exc} ({len(PENDING)} dòng chờ).'
    PENDING.clear()
    return f'Đã ghi vào {path.name}.'

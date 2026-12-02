import os
import sys
from datetime import date
from pathlib import Path

# Khi đóng gói bằng PyInstaller, ROOT là thư mục chứa file .exe; khi chạy từ mã nguồn là thư mục dự án RPA.
FROZEN = getattr(sys, 'frozen', False)
ROOT = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parents[1]
DEMO = ROOT / 'demo'
RUNTIME = Path(os.environ.get('RPA_RUNTIME') or ROOT / 'runtime')


FOLDER_NAMES = ('web bung', 'ds bung')      # tool VBA DS_bung_tool.xlsm xuất vào "web bung"; tên cũ "ds bung" vẫn được nhận


def _find_ds_bung() -> Path:
    """Thư mục chứa các thư mục ngày DD-MM-YYYY của danh sách bung ("web bung" hoặc "ds bung"). Đặt DS_BUNG_DIR để chỉ định rõ;
    nếu không, tìm ở thư mục chứa chương trình và các thư mục cha gần nhất. Nếu một nơi có cả hai thư mục thì
    ưu tiên thư mục đã có thư mục của ngày hôm nay (DS_BUNG_DAY nếu đặt), không thì "web bung"."""
    explicit = os.environ.get('DS_BUNG_DIR')
    if explicit:
        return Path(explicit)
    today = os.environ.get('DS_BUNG_DAY') or date.today().strftime('%d-%m-%Y')
    for base in [ROOT, *ROOT.parents[:4]]:
        found = [base / name for name in FOLDER_NAMES if (base / name).is_dir()]
        if found:
            return next((d for d in found if (d / today).is_dir()), found[0])
    return ROOT / FOLDER_NAMES[0]


DS_BUNG = _find_ds_bung()

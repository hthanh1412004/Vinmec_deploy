"""Dữ liệu giả và đăng nhập nhanh, chỉ dành cho môi trường demo được bật rõ ràng."""

import os
import secrets

ROLES = {
    "bac_si": ("bacsi.demo", "benh_vien", None),
    "cong_ty": ("nhansu.demo", "cong_ty", "VINFAST"),
}
PEOPLE = [
    {"ho_ten": "NGUYỄN VĂN MẪU", "gioi_tinh": "Nam", "ngay_sinh": "1990-05-12", "sdt": "0900000001"},
    {"ho_ten": "TRẦN THỊ MẪU", "gioi_tinh": "Nữ", "ngay_sinh": "1992-08-20", "sdt": "0900000002"},
    {"ho_ten": "LÊ VĂN MẪU", "gioi_tinh": "Nam", "ngay_sinh": "1995-03-15", "sdt": "0900000003"},
]
SETTING = "demo_fixtures_v1"
PATIENT_CODE = "DEMO0001"


def enabled():
    return os.environ.get("KSK_DEMO_MODE") == "1"


def sample_payload(server, person, index):
    cfg, addresses = server.doc_cau_hinh(), server.doc_dia_chi()
    province = next((name for name in addresses if "Hà Nội" in name), next(iter(addresses)))
    gender = "1" if person["gioi_tinh"] == "Nữ" else "0"
    return {
        "dong_y": True, "cong_ty_ma": "VINFAST", "ma_kham": person.get("ma", ""),
        "ca_nhan": {"ho_ten": person["ho_ten"], "gioi_tinh": person["gioi_tinh"],
                    "ngay_sinh": person["ngay_sinh"], "so_dien_thoai": person["sdt"]},
        "giay_to": {"cccd": "001" + gender + person["ngay_sinh"][2:4] + f"{index + 1:06d}",
                    "ngay_cap": "2021-01-01", "noi_cap": cfg["noi_cap_cccd"][0],
                    "thuong_tru": {"tinh": province, "phuong_xa": addresses[province][0], "so_nha_duong": "Địa chỉ mẫu demo"}},
        "bo_sung": {"dan_toc": "Kinh" if "Kinh" in cfg["dan_toc"] else cfg["dan_toc"][0],
                    "nghe_nghiep": "Nhân viên demo", "noi_o_giong_thuong_tru": True},
        "gia_dinh": {"khong": True, "benh": []},
        "ban_than": {"tra_loi": {str(i + 1): "khong" for i in range(len(cfg["tien_su_ban_than"]["cau_hoi"]))}},
    }


def prepare(server):
    if not enabled():
        return
    from render_start import ensure_account
    store = server.postgres_store()
    with store.atomic():
        for username, role, company in ROLES.values():
            ensure_account(server, username, secrets.token_urlsafe(32), role, company)

        def create():
            _, _, errors = server.them_danh_sach("VINFAST", "nhansu.demo", PEOPLE)
            if errors:
                raise ValueError("Không tạo được danh sách giả lập.")
            people = server.doc_ds()["nguoi"]
            ids = []
            for index, sample in enumerate(PEOPLE):
                person = next(p for p in people if p["cong_ty"] == "VINFAST" and p["ho_ten"] == sample["ho_ten"] and p["sdt"] == sample["sdt"])
                ids.append(person["id"])
                if index < 2:
                    code, errors = server.luu_khai_bao(sample_payload(server, person, index))
                    if errors:
                        raise ValueError("Không tạo được bản khai giả lập.")
                    if index == 0:
                        _, error = server.luu_xac_nhan("VINFAST", "nhansu.demo", [{"ma": code, "trang_thai": "xac_nhan", "goi": "coban"}])
                        if error:
                            raise ValueError("Không xác nhận được gói mẫu.")
            return ids

        store.setting(SETTING, create)


def fixture_people(server):
    ids = server.postgres_store().setting(SETTING) or []
    by_id = {person["id"]: person for person in server.doc_ds()["nguoi"]}
    return [by_id[pid] for pid in ids if pid in by_id]


def info(server):
    confirmations = server.doc_xac_nhan()
    people = fixture_people(server)
    return {"enabled": True, "accounts": {role: account[0] for role, account in ROLES.items()},
            "patient_url": "/khai-bao", "patient_code": PATIENT_CODE,
            "samples": [{"name": p["ho_ten"], "code": p.get("ma_dk"),
                         "confirmed": confirmations.get(p.get("ma_dk"), {}).get("trang_thai") == "xac_nhan"} for p in people]}


def start_form(handler, server, body):
    if not handler._cung_nguon():
        return handler._json({"loi": "Yêu cầu không hợp lệ."}, 403)
    code = body.get("ma") if isinstance(body, dict) else None
    if not isinstance(code, str) or code.strip().upper() != PATIENT_CODE:
        return handler._json({"loi": "Mã demo không đúng."}, 400)
    if not server.ma_kham_cho_phep(handler._ip()):
        return handler._json({"loi": "Bạn đã mở nhiều lượt thử. Vui lòng thử lại sau một phút."}, 429)
    # Mỗi lần nhập mã demo tạo lời mời riêng; không đọc lại hồ sơ của người thử trước.
    person = {"ho_ten": "NGƯỜI THỬ DEMO " + secrets.token_hex(6).upper(), "gioi_tinh": "Nam",
              "ngay_sinh": "1990-01-01", "sdt": "0900000000"}
    added, _, errors = server.them_danh_sach("VINFAST", "nhansu.demo", [person])
    if errors or len(added) != 1:
        return handler._json({"loi": "Chưa mở được phiếu demo. Vui lòng thử lại."}, 503)
    invitation = next(p for p in server.doc_ds()["nguoi"] if p["id"] == added[0])
    return handler._json({"ma": invitation["ma"], "chuoi": invitation["chuoi"], "demo": True,
                          "cong_ty": {"ma": "VINFAST", "ten": "Vinfast"}, "da_khai": False,
                          "ho_ten": "", "gioi_tinh": "", "ngay_sinh": "", "sdt": "", "ma_dk": None})


def login(handler, server, body):
    if not handler._cung_nguon():
        return handler._json({"loi": "Yêu cầu không hợp lệ."}, 403)
    role = body.get("vai_tro") if isinstance(body, dict) else None
    if not isinstance(role, str) or role not in ROLES:
        return handler._json({"loi": "Chọn vai trò bác sĩ hoặc công ty demo."}, 400)
    username, expected_role, company = ROLES[role]
    account = next((a for a in server.doc_tai_khoan() if a["ten_dang_nhap"] == username), None)
    if not account or account.get("vai_tro") != expected_role or account.get("cong_ty_ma") != company:
        return handler._json({"loi": "Tài khoản demo chưa sẵn sàng. Vui lòng thử lại sau."}, 503)
    # Chuyển vai trò hủy phiên cũ trên cùng trình duyệt.
    server.huy_phien(handler._token())
    token = server.tao_phien(account)
    server.ghi_nhat_ky_dang_nhap(handler._ip(), username, "demo")
    return handler._json({"ok": True, "tai_khoan": username, "vai_tro": expected_role},
                         extra={"Set-Cookie": handler._cookie_phien(token)})

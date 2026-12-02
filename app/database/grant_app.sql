-- Chạy bằng owner sau migration: psql -X -v ON_ERROR_STOP=1 -v app_role=ksk_app -f database/grant_app.sql
-- Role đã được DBA tạo trước, không phải superuser/owner và không kế thừa role owner.
BEGIN;
GRANT USAGE ON SCHEMA ksk TO :"app_role";
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ksk TO :"app_role";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA ksk TO :"app_role";
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA ksk TO :"app_role";
REVOKE ALL ON ksk.schema_migrations FROM :"app_role";
REVOKE ALL ON ksk.nhap_nguon, ksk.nhap_cu FROM :"app_role";
-- App chỉ thêm và đọc lịch sử, không sửa hoặc xóa.
REVOKE UPDATE ON ksk.ban_khai, ksk.xac_nhan, ksk.duyet_khach_le,
    ksk.oh_thay_doi, ksk.nhat_ky, ksk.kiosk_su_kien FROM :"app_role";
COMMIT;

"""Kiểm tra điều phối migration; không thay thế kiểm thử Psycopg/PostgreSQL thật."""

from contextlib import contextmanager
import importlib.util
from pathlib import Path
import unittest
from uuid import uuid4

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ksk_migrate", BASE / "migrate.py")
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


class Result:
    def __init__(self, rows):
        self.rows = rows

    def fetchone(self):
        return self.rows[0]

    def fetchall(self):
        return self.rows


class Connection:
    """Double chỉ cho metadata/transaction; SQL nghiệp vụ kiểm riêng bằng constraints.sql."""

    def __init__(self):
        self.exists = False
        self.applied = {}
        self.ddl = []

    @contextmanager
    def transaction(self):
        before = self.exists, self.applied.copy(), self.ddl.copy()
        try:
            yield
        except Exception:
            self.exists, self.applied, self.ddl = before
            raise

    def execute(self, sql, params=None):
        if "to_regclass" in sql:
            return Result([("ksk.schema_migrations" if self.exists else None,)])
        if "CREATE TABLE ksk.schema_migrations" in sql:
            self.exists = True
        elif sql.startswith("SELECT ten, sha256"):
            return Result(sorted(self.applied.items()))
        elif sql.startswith("INSERT INTO ksk.schema_migrations"):
            self.applied[params[0]] = params[1]
        elif sql.startswith("-- fixture"):
            self.ddl.append(sql)
        return Result([])


class MigrationTests(unittest.TestCase):
    def setUp(self):
        runtime = BASE / "runtime"
        runtime.mkdir(exist_ok=True)
        self.folder = runtime / f"migration-test-{uuid4().hex}"
        self.folder.mkdir()
        self.addCleanup(self.cleanup)
        self.file = self.folder / "0001_test.sql"
        self.file.write_text("-- fixture\nSELECT 1;\n", encoding="utf-8")
        self.connection = Connection()

    def cleanup(self):
        for path in self.folder.iterdir():
            path.unlink()
        self.folder.rmdir()

    def run_migration(self, **kwargs):
        return migration.migrate(self.connection, folder=self.folder, **kwargs)

    def test_status_does_not_create_schema(self):
        self.assertEqual(self.run_migration(status=True), [(self.file.name, "chua_ap_dung")])
        self.assertFalse(self.connection.exists)
        self.assertFalse(self.connection.applied)

    def test_repeated_migration_does_not_replay_ddl(self):
        self.assertEqual(self.run_migration()[0][1], "vua_ap_dung")
        self.assertEqual(self.run_migration()[0][1], "da_ap_dung")
        self.assertEqual(len(self.connection.ddl), 1)

    def test_changed_migration_is_rejected(self):
        self.run_migration()
        self.file.write_text("-- fixture\nSELECT 2;\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "bị sửa"):
            self.run_migration()
        self.assertEqual(len(self.connection.ddl), 1)

    def test_windows_newlines_do_not_change_checksum(self):
        self.run_migration()
        self.file.write_bytes(b"-- fixture\r\nSELECT 1;\r\n")
        self.assertEqual(self.run_migration()[0][1], "da_ap_dung")

    def test_missing_applied_file_is_rejected(self):
        self.run_migration()
        self.file.rename(self.folder / "0002_other.sql")
        with self.assertRaisesRegex(ValueError, "không có trong mã nguồn"):
            self.run_migration()

    def test_older_migration_is_rejected(self):
        self.file.rename(self.folder / "0002_test.sql")
        self.run_migration()
        self.file.write_text("-- fixture\nSELECT 0;\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "phiên bản đã áp dụng"):
            self.run_migration()

    def test_duplicate_version_is_rejected(self):
        (self.folder / "0001_other.sql").write_text("SELECT 2;", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "trùng"):
            self.run_migration()
        self.assertFalse(self.connection.exists)


if __name__ == "__main__":
    unittest.main()

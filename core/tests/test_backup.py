import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.test import TransactionTestCase, override_settings

from core import backup


class BackupTests(TransactionTestCase):
    # SQLite 的 backup API 要等源数据库没有写事务；TestCase 会把每个测试包在事务里，备份会一直等下去
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        override = override_settings(BACKUP_DIR=self.dir)
        override.enable()
        self.addCleanup(override.disable)

    def test_create_and_prune(self):
        for _ in range(3):
            path = backup.create_backup(keep=2)
            self.assertTrue(path.exists())
        self.assertEqual(len(backup.list_backups()), 2)
        self.assertEqual(backup.list_backups()[0].path, path)  # 最新的在前
        self.assertEqual(list(self.dir.glob("*.tmp")), [])

    def test_get_backup_rejects_other_names(self):
        name = backup.create_backup().name
        self.assertIsNotNone(backup.get_backup(name))
        self.assertIsNone(backup.get_backup("../app.db"))
        self.assertIsNone(backup.get_backup("secret_key.txt"))

    def test_views_require_superuser(self):
        name = backup.create_backup().name
        staff = User.objects.create_user("staff", password="x", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get("/admin/backups/").status_code, 403)
        self.assertEqual(self.client.get(f"/admin/backups/{name}/download/").status_code, 403)

        admin = User.objects.create_superuser("admin", password="x")
        self.client.force_login(admin)
        self.assertEqual(self.client.get("/admin/backups/").status_code, 200)
        response = self.client.get(f"/admin/backups/{name}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content)[:15], b"SQLite format 3")
        self.assertEqual(self.client.get("/admin/backups/app-20000101-000000.db/download/").status_code, 404)

    def test_backup_button(self):
        self.client.force_login(User.objects.create_superuser("admin", password="x"))
        self.client.post("/admin/backups/")
        self.assertEqual(len(backup.list_backups()), 1)

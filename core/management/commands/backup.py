from django.core.management.base import BaseCommand

from core.backup import create_backup


class Command(BaseCommand):
    help = "备份数据库到 data/backups/，只保留最近 30 份（Windows 任务计划每天调用）"

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=None, help="保留的份数（默认 30）")

    def handle(self, *args, keep=None, **options):
        path = create_backup(keep=keep)
        self.stdout.write(self.style.SUCCESS(f"已备份：{path}"))

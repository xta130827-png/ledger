from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "建立 / 升级数据库表；还没有管理员账号时，提示创建一个（部署包每次启动时调用）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--noinput", action="store_false", dest="interactive",
            help="不提问：用环境变量 DJANGO_SUPERUSER_USERNAME / DJANGO_SUPERUSER_PASSWORD 创建管理员",
        )

    def handle(self, *args, interactive=True, **options):
        call_command("migrate", interactive=False, verbosity=0)
        if get_user_model().objects.filter(is_superuser=True).exists():
            return
        self.stdout.write("还没有管理员账号。请设置一个，用来进入“管理”页面（修改资料、批量付款、备份）：")
        self.stdout.flush()
        call_command("createsuperuser", interactive=interactive, email="")

import socket

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.backup import create_backup


def port_in_use(port: int) -> bool:
    """本机这个端口上是否已经有服务（例如重复双击了"启动.bat"）。"""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def primary_address() -> str | None:
    """连着局域网的那块网卡的 IP。

    对一个外部地址"连接"UDP socket 并不会真的发送数据，只是让系统选出出口网卡，
    这样能排除 VMware、VirtualBox 等虚拟网卡的地址。没有网关（完全断网）时会失败。
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            address = s.getsockname()[0]
    except OSError:
        return None
    return None if address.startswith(("127.", "0.")) else address


def lan_addresses() -> list[str]:
    """告诉另一台电脑访问哪个地址：优先只给出局域网网卡的 IP，找不到时列出全部。"""
    primary = primary_address()
    if primary:
        return [primary]
    try:
        addresses = socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        return []
    return [a for a in addresses if not a.startswith("127.")]


class Command(BaseCommand):
    help = "先备份一次数据库，再用 waitress 启动服务（部署时使用）"

    def add_arguments(self, parser):
        parser.add_argument("--host", default="0.0.0.0")
        parser.add_argument("--port", type=int, default=8000)
        parser.add_argument("--no-backup", action="store_true", help="启动前不备份")

    def handle(self, *args, host, port, no_backup, **options):
        from waitress import serve

        from config.wsgi import application

        if port_in_use(port):
            raise CommandError(
                f"端口 {port} 已经被占用：可能已经打开了一个“启动”窗口（请找到它，不要重复启动），"
                f"或者有其他程序在使用这个端口。"
            )
        if settings.DEBUG:
            self.stdout.write(self.style.WARNING("注意：调试模式是开着的。正式使用时请设置环境变量 LEDGER_DEBUG=0。"))
        if not no_backup:
            self.stdout.write(f"启动前备份：{create_backup()}")

        self.stdout.write(self.style.SUCCESS("服务已启动，关闭这个窗口就会停止服务。"))
        self.stdout.write(f"  本机访问：http://localhost:{port}/")
        for address in lan_addresses():
            self.stdout.write(f"  其他电脑访问：http://{address}:{port}/")
        # waitress 会一直运行下去，先把上面的提示刷新到窗口上
        self.stdout.flush()
        serve(application, host=host, port=port, threads=8)

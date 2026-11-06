"""
数据库备份。

用 SQLite 自带的 backup API 复制数据库：它按页复制，并且保证复制出来的是某一时刻的完整快照，
所以服务运行中（有人正在录入）也能安全备份。直接复制 app.db 文件则可能复制到写了一半的数据，
而且 WAL 模式下最新的数据可能还在 app.db-wal 里，没有写回主文件。
"""

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

NAME_PATTERN = re.compile(r"^app-(\d{8}-\d{6})(?:-(\d+))?\.db$")


class BackupError(Exception):
    pass


@dataclass(frozen=True)
class BackupFile:
    path: Path

    @property
    def name(self) -> str:
        return self.path.name

    @property
    def size(self) -> int:
        return self.path.stat().st_size

    @property
    def created_at(self) -> datetime:
        return datetime.fromtimestamp(self.path.stat().st_mtime, tz=timezone.get_current_timezone())


def backup_dir() -> Path:
    return Path(settings.BACKUP_DIR)


def _new_path(directory: Path) -> Path:
    """app-YYYYMMDD-HHMMSS.db；同一秒内备份多次时加上 -2、-3……"""
    stem = f"app-{timezone.localtime():%Y%m%d-%H%M%S}"
    path = directory / f"{stem}.db"
    n = 2
    while path.exists():
        path = directory / f"{stem}-{n}.db"
        n += 1
    return path


def create_backup(keep: int | None = None) -> Path:
    """备份当前数据库，检查完整性，并只保留最近 keep 份。返回备份文件的路径。"""
    keep = settings.BACKUP_KEEP if keep is None else keep
    directory = backup_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = _new_path(directory)
    # 先写到临时文件，检查通过再改名：备份列表里永远不会出现写了一半的文件
    tmp = path.with_suffix(".tmp")

    connection.ensure_connection()
    target = sqlite3.connect(tmp)
    try:
        connection.connection.backup(target)
        result = target.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        target.close()
    if result != "ok":
        tmp.unlink(missing_ok=True)
        raise BackupError(f"备份文件完整性检查失败：{result}")

    tmp.replace(path)
    prune(keep)
    return path


def list_backups() -> list[BackupFile]:
    """所有备份，最新的在前。"""
    directory = backup_dir()
    if not directory.exists():
        return []
    files = [p for p in directory.iterdir() if p.is_file() and NAME_PATTERN.match(p.name)]
    return [BackupFile(p) for p in sorted(files, key=_sort_key, reverse=True)]


def _sort_key(path: Path):
    """按文件名里的时间排序；同一秒内的多份按序号（没有序号的是第 1 份）。
    不能直接按文件名排序："app-…-120000.db" 会排在 "app-…-120000-2.db" 后面（"." > "-"）。"""
    stamp, n = NAME_PATTERN.match(path.name).groups()
    return stamp, int(n or 1)


def prune(keep: int) -> list[Path]:
    """删除超出 keep 份的旧备份，返回删除的文件。"""
    removed = []
    for backup in list_backups()[keep:]:
        backup.path.unlink()
        removed.append(backup.path)
    return removed


def get_backup(name: str) -> BackupFile | None:
    """按文件名找备份。只接受符合命名规则的文件名，防止用 ../ 读取其他文件。"""
    if not NAME_PATTERN.match(name):
        return None
    path = backup_dir() / name
    return BackupFile(path) if path.is_file() else None

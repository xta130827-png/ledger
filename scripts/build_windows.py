"""
在 Mac / Linux 上打 Windows 部署包。

    .venv/bin/python scripts/build_windows.py            # 打包已提交的代码（HEAD）
    .venv/bin/python scripts/build_windows.py --dirty    # 允许有未提交的修改（仍然只打包 HEAD）

输出：
    dist/账务系统/                         部署包目录（结构见 CLAUDE.md "部署"一节）
    dist/账务系统-YYYYMMDD-<提交号>.zip    发给用户的压缩包

步骤：
    1. 下载 Windows 嵌入式 Python（缓存在 .cache/），校验 SHA256
    2. 改写 python314._pth：加入 Lib\\site-packages 和 ..\\app，启用 import site
    3. 用 uv 按 requirements.txt（全部锁定版本）安装 Windows 版依赖到 python/Lib/site-packages
    4. git archive HEAD 导出源码到 app/（不含测试、文档、deploy/、scripts/）
    5. collectstatic 生成 app/staticfiles/
    6. 复制 deploy/ 里的 .bat 和使用说明（GBK + CRLF，原样复制）
    7. 压缩成 zip

需要：git、uv、网络（第一次下载 Python；之后有缓存）。
"""

import argparse
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

PYTHON_VERSION = "3.14.10"
PYTHON_ZIP = f"python-{PYTHON_VERSION}-embed-amd64.zip"
PYTHON_URL = f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{PYTHON_ZIP}"
# 2026-11-06 核对过：解压出的 python.exe / python314.dll 和 10 月 29 日测试版里的逐字节相同
PYTHON_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"

# 嵌入式 Python 的路径配置。必须是 CRLF；"import site" 让 site-packages 生效
PTH_NAME = "python314._pth"
PTH = (
    "python314.zip\r\n"
    ".\r\n"
    "\r\n"
    "# Uncomment to run site.main() automatically\r\n"
    "Lib\\site-packages\r\n"
    "..\\app\r\n"
    "import site\r\n"
)

ROOT = Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "deploy"
CACHE = ROOT / ".cache"
DIST = ROOT / "dist"
BUNDLE_NAME = "账务系统"

# git archive 导出后，从 app/ 里删掉这些（只在开发时用）
DEV_ONLY = [
    "deploy", "scripts", "CLAUDE.md", ".gitignore", ".gitattributes", ".python-version", ".vscode",
    "core/testing.py",
    "core/tests", "records/tests", "reports/tests", "masterdata/tests",
]


def run(*args, **kwargs):
    print("  $", " ".join(str(a) for a in args))
    return subprocess.run(args, check=True, **kwargs)


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_python() -> Path:
    CACHE.mkdir(exist_ok=True)
    path = CACHE / PYTHON_ZIP
    if not path.exists():
        print(f"下载 {PYTHON_URL}")
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(PYTHON_URL) as response, tmp.open("wb") as f:
            shutil.copyfileobj(response, f)
        tmp.replace(path)
    digest = sha256(path)
    if PYTHON_SHA256 and digest != PYTHON_SHA256:
        path.unlink()
        sys.exit(f"错误：{PYTHON_ZIP} 的 SHA256 不符（{digest}），已删除，请重新运行。")
    if not PYTHON_SHA256:
        print(f"  注意：还没有记录 SHA256，本次下载的是 {digest}")
    return path


def check_environment():
    """开发用的 Python 必须和部署包里的是同一个版本，否则 collectstatic 等步骤的结果可能不同。"""
    import platform
    if platform.python_version() != PYTHON_VERSION:
        sys.exit(f"错误：当前 Python 是 {platform.python_version()}，部署包用的是 {PYTHON_VERSION}。"
                 f"请用 .venv/bin/python 运行；要升级 Python 时，.python-version 和本文件的 PYTHON_VERSION 一起改。")
    if (ROOT / ".python-version").read_text().strip() != PYTHON_VERSION:
        sys.exit("错误：.python-version 和 PYTHON_VERSION 不一致。")


def build(allow_dirty: bool) -> Path:
    check_environment()
    if git("status", "--porcelain") and not allow_dirty:
        sys.exit("错误：有未提交的修改。请先提交，或者加 --dirty（只会打包已提交的内容）。")
    commit = git("rev-parse", "--short", "HEAD")

    bundle = DIST / BUNDLE_NAME
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)

    print("1. 嵌入式 Python")
    python_dir = bundle / "python"
    with zipfile.ZipFile(download_python()) as zf:
        zf.extractall(python_dir)
    (python_dir / PTH_NAME).write_bytes(PTH.encode("ascii"))

    print("2. 依赖（Windows 版）")
    run("uv", "pip", "install", "--quiet",
        "--target", python_dir / "Lib" / "site-packages",
        "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.14",
        "--only-binary", ":all:", "--no-deps",  # requirements.txt 里已经锁定了全部依赖
        "-r", ROOT / "requirements.txt")
    # 命令行工具（django-admin 等）用不到，而且 uv 在 Mac 上生成的不是 .exe；.lock 是 uv 的锁文件
    site_packages = python_dir / "Lib" / "site-packages"
    shutil.rmtree(site_packages / "bin", ignore_errors=True)
    (site_packages / ".lock").unlink(missing_ok=True)

    print(f"3. 源码（提交 {commit}）")
    app = bundle / "app"
    archive = subprocess.run(["git", "archive", "--format=tar", "HEAD"], cwd=ROOT,
                             check=True, capture_output=True).stdout
    with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
        tf.extractall(app, filter="data")
    for name in DEV_ONLY:
        target = app / name
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()

    print("4. collectstatic")
    with tempfile.TemporaryDirectory() as data_dir:
        env = {**os.environ, "LEDGER_DEBUG": "0", "LEDGER_DATA_DIR": data_dir,
               "PYTHONDONTWRITEBYTECODE": "1"}
        run(sys.executable, app / "manage.py", "collectstatic", "--noinput", "-v", "0", env=env)

    print("5. 启动脚本和使用说明")
    for path in sorted(DEPLOY.iterdir()):
        if path.suffix in (".bat", ".txt"):
            shutil.copy2(path, bundle / path.name)

    # 保险：不能把开发机的数据或缓存打进去
    leftovers = [p for p in bundle.rglob("*") if p.name in ("data", "__pycache__", ".DS_Store")]
    if leftovers:
        sys.exit(f"错误：部署包里不应该有这些：{leftovers}")

    print("6. 压缩")
    zip_path = DIST / f"{BUNDLE_NAME}-{date.today():%Y%m%d}-{commit}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(bundle.rglob("*")):
            zf.write(path, path.relative_to(DIST))
    print(f"\n完成：{zip_path}  （{zip_path.stat().st_size / 1e6:.1f} MB）")
    return zip_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="打 Windows 部署包")
    parser.add_argument("--dirty", action="store_true", help="允许有未提交的修改（只打包 HEAD）")
    build(parser.parse_args().dirty)

"""
送餐公司账务系统 Django 配置。

环境变量：
- LEDGER_DEBUG：设为 "0" 关闭调试模式（部署时使用），默认开启
- LEDGER_DATA_DIR：数据目录（数据库、备份、密钥），默认是项目下的 data/
"""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# 数据库、备份、密钥都放在 data/ 下，不进 git。
# 部署包里用 LEDGER_DATA_DIR 指到程序目录外面，这样升级时替换程序目录不会碰到数据
DATA_DIR = Path(os.environ.get("LEDGER_DATA_DIR") or BASE_DIR / "data")
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_KEEP = 30  # 只保留最近 30 份备份
DATA_DIR.mkdir(parents=True, exist_ok=True)


def _load_secret_key() -> str:
    """第一次运行时生成密钥并保存到 data/secret_key.txt，之后一直沿用。"""
    key_file = DATA_DIR / "secret_key.txt"
    if not key_file.exists():
        key_file.write_text(secrets.token_urlsafe(50), encoding="utf-8")
    return key_file.read_text(encoding="utf-8").strip()


SECRET_KEY = _load_secret_key()

DEBUG = os.environ.get("LEDGER_DEBUG", "1") != "0"

# 内网使用、不对外开放，允许任意主机名（用 IP 访问）
ALLOWED_HOSTS = ["*"]


INSTALLED_APPS = [
    "core.admin_site.LedgerAdminConfig",  # 代替 django.contrib.admin，加了备份页面
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    # 让 runserver 也用 WhiteNoise 提供静态文件，开发和部署行为一致
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "core",
    "masterdata",
    "records",
    "reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "app.db",
        "OPTIONS": {
            # WAL：读写互不阻塞，服务运行中也能安全备份
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
            # 写事务一开始就加锁，避免并发时出现 "database is locked"
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True


STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# 开发时不跑 collectstatic，目录不存在 WhiteNoise 会报警告
STATIC_ROOT.mkdir(exist_ok=True)
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

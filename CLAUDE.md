# 送餐公司账务系统

给送餐公司内部用的进销存小系统：录入进货、销售、冲销，查看库存、进货统计、应付汇总、销售毛利，并能导出 Excel。
部署在公司局域网里的一台 Windows 电脑上，其他电脑用浏览器访问。

## 恢复说明（2026-11-06）

原来的 Windows 开发机坏了，源码也没有推到远程仓库。现在的源码是从 10 月 29 日打的测试版（`../测试版/app/`）恢复的。
测试代码和打包脚本没有随测试版发布，已经重写（`*/tests/`、`scripts/build_windows.py`）。
重写的打包脚本打出的包和测试版逐文件比对过：Python 和依赖相同，源码只差恢复后修的备份排序 bug。

`../测试版/` 不要修改，留作参照。

## 版本（不要随意改）

- Python **3.14.10**：`.python-version`、`scripts/build_windows.py` 的 `PYTHON_VERSION` 两处必须一致，打包脚本会检查
- 依赖：`requirements.txt` 锁定了全部依赖（含间接依赖）的精确版本，开发环境和部署包共用。装依赖用 `uv pip sync`（会删掉清单外的包），不要用 `pip install -U`
- 这台 Mac 上 `python` 命令指向 Anaconda 3.9，**跑不了这个项目**。一律用 `.venv/bin/python`；VS Code 已在 `.vscode/settings.json` 指定解释器
- SQLite：部署包 3.50.4，Mac 开发环境 3.53.1。只用了两边都有的功能（WAL、backup API），不要用 3.50 之后才有的 SQL 特性

## 技术栈

- Python 3.14，Django 5.2，SQLite（WAL 模式）
- 前端：Django 模板 + Bootstrap + htmx（都在 `static/vendor/` 里，不用 CDN，因为局域网可能不能上外网）
- 部署：waitress（`manage.py serve`）+ whitenoise 提供静态文件
- Excel 导出：openpyxl
- 界面和代码注释都用中文

## 开发命令

```bash
uv venv .venv && uv pip sync --python .venv/bin/python requirements.txt  # 第一次（Python 版本读 .python-version）
.venv/bin/python manage.py setup        # 执行迁移；还没有管理员时提示创建一个
.venv/bin/python manage.py runserver    # 开发服务器
.venv/bin/python manage.py serve        # 部署方式启动：先备份，再用 waitress 监听 0.0.0.0:8000
.venv/bin/python manage.py backup       # 手动备份
.venv/bin/python manage.py check && .venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test         # 测试；测试数据工厂在 core/testing.py
.venv/bin/python scripts/build_windows.py   # 打 Windows 部署包 → dist/账务系统-日期-提交号.zip（只打包已提交的代码）
```

测试注意：用到 SQLite backup API 的测试要用 `TransactionTestCase`，因为 `TestCase` 的外层事务会让备份一直等锁。

环境变量：
- `LEDGER_DEBUG=0`：关闭调试模式（部署时用），默认开启
- `LEDGER_DATA_DIR`：数据目录，默认是 `./data/`，里面有 `app.db`、`backups/` 和 `secret_key.txt`（第一次运行时生成）。这个目录不进 git

## 目录结构

| 目录 | 内容 |
|---|---|
| `config/` | settings、根 urls |
| `core/` | 通用部分：金额/数量字段（`fields.py`）、舍入（`money.py`）、备份（`backup.py` + 管理命令 `setup` / `serve` / `backup`）、自定义 Admin 站点（加了"系统 → 备份"页） |
| `masterdata/` | 基础资料：学校 → 餐厅 → 档口；供应商 → 产品。`choices.py` 生成下拉选项 |
| `records/` | 业务记录：进货 Purchase、销售 Sale、冲销 Writeoff。录入页、htmx 联动接口、Admin（含批量修改付款和开票类型） |
| `reports/` | 四个统计页：库存、进货统计、应付汇总、销售统计。`services/queries.py` 负责取数，`services/costing.py` 计算成本，`services/reports.py` 组装成 `Table`，网页和 Excel（`export.py`）都从 `Table` 输出 |
| `templates/` | 页面模板（`base.html` 是导航栏） |
| `static/` | 源静态文件；`staticfiles/` 是 `collectstatic` 生成的，不进 git |
| `deploy/` | Windows 部署包里的 `.bat` 和使用说明（见下面"部署"一节） |

URL：`/entry/{purchase,sale,writeoff}/` 录入，`/reports/{inventory,purchases,payables,sales}/` 统计（URL 后面加 `export/` 导出 Excel），`/htmx/...` 联动接口，`/admin/` 管理。

## 业务规则

### 基础资料
- 层级：学校 → 餐厅 → 档口。不同学校可能有同名餐厅（比如都叫"一楼"），所以下拉框按上一级分组显示
- 档口有**指定供应商**（多对多）。进货和销售只能选指定供应商的产品，表单的 `clean()` 会再检查一遍。这个限制只对新录入的记录生效
- **同一种货换一家供应商，就算另一个产品**。记录里不存供应商，通过 `product.supplier` 得到
- 外键全部 `PROTECT`：基础资料不能删除，只能停用（`active=False`）。停用后不出现在录入页的下拉框里；Admin 和报表里照常显示，名字后面加"（已停用）"
- 产品一旦被业务记录引用（包括已删除的记录），供应商、品名、规格、单位这几个字段就锁定成只读

### 业务记录
- `amount = qty × unit_price`，四舍五入到分（ROUND_HALF_UP），在 `save()` 里计算，不能手动修改
- 只做**软删除**（`is_deleted`）。默认的 `objects` 管理器会过滤掉已删除的记录，`all_objects` 包含全部。Admin 的批量删除也是软删除
- 进货：付款方式有公户、微信、现金、未付款。**未付款 ⇔ 没有付款日期**，数据库约束和 `clean()` 都会检查。开票类型有普票、专票、未开票
- 销售：数量 > 0
- 冲销：类型有损耗、退货、其他，不关联档口。数量 ≠ 0，**可以是负数**（盘点时实际比系统里多）。类型为"其他"或数量为负数时必须写备注
- 录入页保存后回到本页，并保留日期、餐厅、档口、供应商，方便连续录入。页面下方列出"今天录入的"记录（按录入时间，不按业务日期）

### 金额和数量（重要）
- `MoneyField` 在数据库里存整数"分"（2 位小数），`QuantityField` 存整数"千分之一"（3 位小数），Python 里都是 `Decimal`
- **不接受 float**，会抛 `TypeError`。小数位数超过限制时报错，不会自动舍入
- 金额预览（`/htmx/amount/`）也由服务器计算，保证和保存时的舍入规则一致

### 成本（移动加权平均）
- 见 `reports/services/costing.py` 开头的注释，那里有完整算法。它是纯 Python，不依赖 Django
- **成本不存数据库**：每次查询时把一个产品的全部历史从头算一遍，所以修改、删除、补录历史记录后结果自动正确。即使报表只看某个日期范围，也要从头算
- 排序：按日期；同一天里先进货、后出库；再按 id
- 进货前库存 ≤ 0 时，以本次进价重新开始计算平均价，避免算出负成本
- 成本、毛利在页面上都标"（参考）"，正式数字以会计核算为准

### 报表
- 应付汇总：按供应商统计未付款的进货；同期退货冲销的金额只作参考，**不从应付里扣**。点"去付款"跳到 Admin 里的进货列表，可以批量修改付款状态
- 销售统计可以选择是否包含冲销；按学校、餐厅、档口筛选时不包含冲销（冲销不属于任何档口）
- 导出 Excel 时数值写成数字（不是文本），负数标红，表头写明筛选条件

### 权限
- 录入页和统计页**不需要登录**（只在局域网内用）；`/admin/` 需要登录，备份页需要超级管理员

## 部署（Windows）

测试版的目录结构：
```
测试版/
  启动.bat  修改密码.bat  添加管理员.bat  使用说明.txt   ← 来自 deploy/
  python/   ← Windows 嵌入式 Python 3.14，依赖装在 python/Lib/site-packages
            python314._pth 里加了 ..\app 和 import site
  app/      ← 本仓库的源码 + collectstatic 生成的 staticfiles/
  data/     ← 第一次运行时生成（LEDGER_DATA_DIR 指向这里）
```
- 部署包由 `scripts/build_windows.py` 生成
- `启动.bat` 依次执行 `manage.py setup` 和 `manage.py serve`。`serve` 会先备份一次，最多保留 30 份
- **`deploy/` 里的 `.bat` 和 `.txt` 必须保持 GBK 编码 + CRLF 换行**，否则 Windows 的 cmd 显示中文会乱码。`.gitattributes` 已经设置了不让 git 转换。修改时要用 `iconv -f GBK -t UTF-8` 读，改完再用 `iconv -f UTF-8 -t GBK` 转回去，并保持 CRLF

## 约定

- 代码注释、提示信息、错误信息都用中文，面向不懂技术的用户
- 修改模型后要生成迁移文件；约束要写 `violation_error_message`（中文）
- 修改历史数据时需要能选到已停用的资料，用 `masterdata/choices.py` 里的分组列表函数

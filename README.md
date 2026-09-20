# RiskGuard SME Risk Control Platform

基于 V2 产品需求实现的中小企业风控平台，包含 React 运营工作台、六类业务事件、历史特征、配置式规则、策略版本、可解释决策及人工复核案件。V2.3 已加入多组织数据边界、组织级接入凭据、加密 Webhook 配置、不可变标签历史、死信交付、策略驳回和运行监控。

## 风险运营工作台

**正式工作台：[http://localhost:8000/](http://localhost:8000/)**。`/docs` 保留为开发者接口文档。

本机也可以双击仓库中的 **Open RiskGuard.cmd**：服务未运行时自动启动，再打开浏览器。

右上角语言菜单支持 **中文 / English / Français**，登录页也可切换。语言选择保存在当前浏览器，刷新后保留；日期、数字和金额按所选语言格式化。业务 ID、规则标识和用户填写的调查记录保持原文。翻译资源位于 `frontend/src/messages.json`，可运行 `npm run check:i18n` 检查文案及插值参数是否完整。

React 工作台包含风险概览、事件搜索与筛选、决策证据、特征快照、策略与规则编辑、双人审批、案件协作、欺诈标签、效果指标、历史回测、决策交付队列、接入配置、团队权限及审计日志。概览指标全部来自 PostgreSQL，趋势按 UTC 日汇总，每 30 秒刷新；支持手动刷新。事件表和案件表按服务端分页。

使用独立员工账号登录。首次启动会根据 `.env` 中的 `RISKGUARD_ADMIN_USERNAME` 和 `RISKGUARD_ADMIN_PASSWORD` 创建管理员；已存在管理员时不会重置凭据。浏览器只保存 8 小时的 HttpOnly / SameSite 严格会话 cookie；管理员可立即撤销会话，同源校验防止使用 cookie 的跨站写操作。管理员可管理账号和发布策略，风控经理可编辑策略、分配案件和执行回测，调查员可处理自己负责的案件。`RISKGUARD_API_KEY` 只允许客户与事件接入，不能访问运营数据。

案件支持领取、分配、开始调查、评论、升级及结案，并通过修订号阻止并发覆盖。结案会生成确认标签，外部拒付和客户报告也可单独录入。历史回测使用事件决策时保存的特征快照，对候选策略与原始决策进行逐条比较；回测不会修改历史决策、创建案件或触发业务动作。新策略必须通过回测门槛和不同人员审批后才能发布。

每条新决策与唯一 Outbox 消息在同一事务保存。管理员可在“接入配置”为当前组织签发、到期或撤销 API Key，并配置独立 Webhook；原始 Key 与签名密钥只显示一次，数据库只保存 API Key 哈希和使用主密钥加密后的 Webhook 密钥。独立 worker 按组织发送 HMAC-SHA256 签名的 JSON Webhook，失败时指数退避；达到 `RISKGUARD_WEBHOOK_MAX_ATTEMPTS` 后进入死信并触发告警。下游应使用 `X-RiskGuard-Event` 做幂等处理。

平台数据按组织隔离：员工、客户、事件、规则、策略、决策、案件、名单、汇率、标签、审计和交付消息都带组织归属，客户与事件业务编号可以在不同组织中复用。应用查询显式带组织边界，PostgreSQL 同时建立行级安全策略。新工作空间通过 `python -m app.organisations` 创建；备份、恢复演练及发布步骤见 [运维手册](docs/operations.md)。

已显式导入 126 条通过真实引擎生成的本地示例事件，均带 `payload.demo=true`，页面显示“演示”。可点击“提交测试事件”继续验证；此操作会真实写库并可能建案，不是离线模拟。

前端源代码位于 `frontend/`，构建结果位于 `backend/static/`，由 FastAPI 同源提供，原生和 Docker 部署都可使用。

```powershell
cd frontend
npm ci
npm run build
```

日常开发可运行 `npm run dev`（Vite 代理 `/api` 到本地后端）；VS Code 已添加对应任务。规则与阈值调整通过单一事务创建新规则版本及策略草稿，失败会整体回滚。草稿需手动发布才影响新事件。

本轮验收包含自动化测试、三语言界面检查和 50 个可重复业务案例。最新实测结果见下方“已验证”。

## 在 VS Code 中运行

**当前电脑已完成原生本地部署**：Python 虚拟环境 + 独立 PostgreSQL 17，API 为 http://localhost:8000/docs，数据库只监听 `127.0.0.1:55432`。Docker Desktop 因自身 Secrets Engine 套接字错误未能启动，因此当前服务没有依赖 Docker。

在本机重启/停止：

```powershell
./scripts/stop-native.ps1
./scripts/start-native.ps1
```

对应 VS Code 任务为 `RiskGuard: start native backend` / `RiskGuard: stop native backend`。日常操作打开工作台并使用员工账号登录；外部系统接入事件时才使用 `.env` 中的 `X-API-Key`。本地运行数据、PostgreSQL 程序和日志放在已忽略的 `work/` 中；不会随仓库提交。重启电脑后需再次启动服务。

原生部署的 PostgreSQL 程序来自 [EDB 官方 Windows 二进制发行包](https://www.enterprisedb.com/download-postgresql-binaries)。在新电脑使用原生方式时，需要先准备虚拟环境，并将发行包中的 `pgsql/bin`、`pgsql/lib`、`pgsql/share` 解压到本项目 `work/pgsql`；也可通过 `-PostgresBin` 指定已有安装。当前停止脚本针对默认项目内安装。

### Docker 部署（可选）

用 VS Code 打开本目录，启动 Docker Desktop。终端执行：

```powershell
./scripts/start.ps1
```

脚本首次生成本地 `.env` 密钥，启动 PostgreSQL 17、运行 Alembic 迁移、启动 API，并初始化六套演示策略和 `demo-customer`。重复执行不会清空数据。凭据不会提交到 Git。

- Swagger: http://localhost:8000/docs
- 存活检查: http://localhost:8000/health/live
- 数据库就绪检查: http://localhost:8000/health/ready
- 运营 API 使用员工会话；`X-API-Key` 仅允许提交客户和业务事件。
- VS Code 的“终端 → 运行任务”提供部署、停止、测试、日志任务。

```powershell
docker compose logs -f api
docker compose exec api python -m pytest -q
Get-Content scripts/smoke.py -Raw | docker compose exec -T api python -
docker compose stop
```

服务仅监听 `127.0.0.1:8000`，PostgreSQL 不对主机发布端口。数据保存在命名卷中。演示策略阈值只用于验证流程，需要实际业务评估后才能使用。

## 发起事件

先通过 `POST /api/customers` 注册可信客户档案，演示环境已创建 `demo-customer`。

```json
{
  "event_id": "payment-001",
  "event_type": "PAYMENT_CREATED",
  "customer_id": "demo-customer",
  "timestamp": "替换为当前 UTC 时间，例如 2026-09-19T08:00:00Z",
  "device_id": "new-device-001",
  "ip_address": "192.0.2.10",
  "country": "AU",
  "payload": {"amount": "4500.00", "currency": "AUD"}
}
```

在空历史下，新设备高额支付触发 40 分 → REVIEW → 自动建案。相同事件 ID 和内容重试返回原决策；内容变化返回 409。响应含特征快照、所有规则判断证据、策略版本和案件 ID。登录要求 `payload.success` 为布尔值。

## 核心结构

```text
backend/app/
  main.py       FastAPI 路由、鉴权、事务边界
  schemas.py    输入模型和业务校验
  models.py     六大核心实体及关系表
  service.py    事件编排、幂等处理、原子写入
  features.py   特征目录和历史计算
  engine.py     JSON 规则 DSL、决策优先级
  seed.py       显式演示初始化
backend/migrations/    版本化 PostgreSQL 迁移
backend/tests/         引擎、接口、并发与业务场景测试
database/schema.sql    可查看的完整初始 DDL
docs/architecture.md   ERD、时序、口径、取舍
```

## 配置和操作

1. `POST /api/rules` 创建不可变规则版本，支持 `all` / `any` 组合与特征间比较。
2. `POST /api/strategies` 创建 DRAFT 版本，并绑定确切的规则版本 ID。
3. `POST /api/strategies/{id}/activate` 原子替换同事件类型的 ACTIVE 版本。重新激活旧版本实现回滚。
4. `POST /api/lists/entries` 添加带原因及可选到期时间的客户、设备、IP 黑名单。
5. `GET /api/events/{external_id}` 查看事件及完整判断证据。
6. `GET /api/cases/{id}` 调查案件；`POST /api/cases/{id}/resolve` 保存结果和必填原因，保留原始决策。
7. `POST /api/fx-rates` 添加带生效时间和来源的汇率版本；运营台“汇率管理”提供同样入口。
8. `POST /api/events/{event_id}/label` 录入拒付、客户报告或人工标签；案件结论自动生成标签。
9. `GET /api/labels/metrics` 返回只基于确认标签的捕获率、准确率、误报和确认损失。
10. `POST /api/strategies/{id}/request-approval`、`/approve` 和 `/activate` 执行回测门槛、双人审批及发布。
11. `GET /api/outbox` 查看交付状态；`POST /api/outbox/dispatch` 手动触发签名 Webhook 投递。
12. `GET /api/integrations` 管理当前组织的 API Key 和 Webhook；签发及密钥轮换结果只显示一次。

支付金额规则统一使用基准币种，默认 AUD。事件仍保留原始金额和币种，特征快照同时保存换算金额、汇率版本、来源和换算状态。汇率缺失或超过 96 小时会进入人工复核。历史汇率不会覆盖，回测读取事件决策时保存的快照。完整口径和案例格式见 `docs/evaluation.md`。

规则示例：

```json
{
  "key": "NEW_DEVICE_HIGH_VALUE",
  "version": 2,
  "event_type": "PAYMENT_CREATED",
  "kind": "SCORE",
  "weight": 20,
  "condition": {"all": [
    {"feature": "is_new_device", "op": "==", "value": true},
    {"feature": "transaction_amount_base", "op": ">", "value": 1000}
  ]}
}
```

## 本地 Python 开发

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r backend/requirements.txt
cd backend
../.venv/Scripts/python -m pytest -q
```

不设置 `TEST_DATABASE_URL` 时使用独立临时 SQLite，仅用于快速测试；PostgreSQL 并发测试会跳过。设置该变量可运行完整测试，**必须指向可丢弃的测试库，测试会重建表**。CI 使用 PostgreSQL 并验证迁移。API 默认使用 PostgreSQL；不会在启动时静默建表或初始化策略。

本地调试需在 `.env` 添加可从主机连接的 `DATABASE_URL`，或在容器内调试；默认 Compose 数据库不开放主机端口。

本机原生启动脚本已写入 `DATABASE_URL`，可先停止原生 API，再在 VS Code 按 F5 启动调试（调试时保持 PostgreSQL 运行）。如切换 Docker 部署，先停止原生服务，避免占用相同的 8000 端口。

## 已验证

2026-09-20：独立 PostgreSQL 测试库 **53 项全部通过**（SQLite 快速测试为 51 项通过、2 项 PostgreSQL 专项跳过）；核心案例包 **50/50 场景通过，共 75 次事件检查**；Alembic 已升级至 `0008` 且模型差异检查通过；前端构建通过；**488 条中英法翻译及 417 处 UI 引用**检查通过。

## 当前边界

这是可运行的多组织平台基线。当前实现包含行级组织隔离、可撤销员工会话、三类 RBAC、双人策略审批、组织级接入凭据和可靠消息投递；尚未实现 Redis、白名单及业务侧动作执行回执。Webhook 将决策可靠送达调用方，但不能将返回 REQUIRE_MFA 理解为 MFA 已完成。

风控历史来自已接收业务事件，尚无支付结算状态。汇率采用人工或上游系统写入的版本化记录，当前没有连接商业实时汇率供应商。PostgreSQL 全局事务锁优先保证跨客户共享设备/IP及频次计算的一致性，吞吐受限；没有宣称生产 SLA。后续可引入按组织分区、增量特征、自动汇率采集和完整可观测性。

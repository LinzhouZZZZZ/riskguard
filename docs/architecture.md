# 后端核心链路与数据模型

```mermaid
flowchart LR
  B[业务系统] --> G[Event Gateway: 校验 / 鉴权 / 幂等]
  G --> F[Feature Center: 客户 / 历史 / 设备 / IP / 名单]
  F --> R[Rule Engine: 版本化 JSON 条件]
  R --> D[Decision Engine: 硬决策 / 动作 / 分数]
  D --> C[REVIEW 自动建案]
  D --> A[返回业务动作]
  C --> Q[人工处置及反馈]
  G --> P[(PostgreSQL 原子事务)]
  F --> P
  D --> P
  Q --> P
```

```mermaid
erDiagram
  customers ||--o{ events : emits
  events ||--|| feature_snapshots : captures
  events ||--|| decisions : receives
  strategy_versions ||--o{ decisions : governs
  strategy_versions ||--|{ strategy_rules : pins
  rule_versions ||--o{ strategy_rules : included
  decisions ||--|{ rule_evaluations : explains
  rule_versions ||--o{ rule_evaluations : evaluates
  decisions ||--o| cases : creates
```

六大实体：Event 对应 `events`；Feature 对应 `feature_definitions` 与 `feature_snapshots`；Rule 对应 `rule_versions`；Strategy 对应 `strategy_versions` 与 `strategy_rules`；Decision 对应 `decisions` 与 `rule_evaluations`；Case 对应 `cases`。辅助实体包括可信客户档案、黑名单和审计日志。设备与 IP 当前用稳定标识及事件索引表达，独立设备档案留待后续。

## 一致性与可解释性

- 单组织部署。事件 ID 在实例内全局唯一；相同规范化请求返回历史结果，变更内容拒绝。所有时间规范化为 UTC。
- 接入、历史读取、特征快照、决策、规则证据、案件、审计同事务提交。中途异常回滚，不留半完成事件。
- PostgreSQL advisory transaction lock 串行化接入、策略发布及名单添加，使并发请求观察一致的历史。数据库唯一索引保证每种事件只有一个 ACTIVE 策略。
- 策略和规则内容通过新增版本改变，已存决策引用确定版本。状态切换不影响历史解释。当前不可变性由 API 保证；直接数据库写入须受管理权限控制。
- 审计表没有修改/删除 API；当前不是防数据库管理员篡改的 WORM 审计存储。
- 每条规则保存 matched、实际值、比较值及缺失状态。不是只保存最终分数。

## 特征时间和数据口径

- 使用事件时间闭区间 `[t-window, t]`，仅包含已被系统接收的数据。频次包括本次；历史均值和新设备判断排除本次。
- 迟到事件不读取时间晚于自身的记录，不修改已产生的历史决策。同时间戳的先前已接收事件可见。此口径属于在线处理，不能冒充离线完整历史回放。
- 30 天支付均值按客户和币种隔离，金额使用 Decimal 计算并以字符串存 JSON。支付创建事件不等于成功结算交易。
- 新设备表示近 30 天未出现；共享设备账户数是近 30 天观察集合。不是生命周期级别的绝对新设备判断。
- 未提供设备/国家/IP 或缺少均值时，对应特征为 null，依赖规则不命中并标记 MISSING。当前没有缺失值自动拦截策略，接入方应按业务要求提供字段。
- 黑名单在评估时间检查过期时间；特征快照锁定匹配结果。账户注册时间和国家来自客户档案，不信任事件内自报的账户年龄。

## 决策优先级

先汇总 SCORE 并封顶 100；如命中 DECISION，选择严重性最高的硬决策；否则在评分结果和 ACTION 之间选择最高严重性。顺序为 BLOCK > REVIEW > REQUIRE_MFA > CHALLENGE > LIMIT > ALLOW。同一策略内硬 BLOCK 总能覆盖硬 ALLOW，演示未启用白名单绕过。priority 决定规则求值顺序，不用于使低严重性决策覆盖高严重性决策。

REVIEW 创建唯一案件。案件结论作为反馈保存，不重写初始决策；BLOCK/REVIEW 响应不派发相互冲突的 MFA 动作。其他动作由业务调用方执行。本版缺少可靠投递/outbox，不能保证下游动作已经执行。

## 后续实施顺序

员工身份/RBAC及配置审批 → 案件分配与评论 → 可重现回溯测试 → Redis 特征与吞吐测试 → 动作 outbox。React 运营台已接入同源 API，支持中文、英语、法语。策略 DSL 当前支持 all/any 和固定优先级组合，不包含图形化可编排分支流程。

## 运营台会话与策略编辑

前端构建产物由 FastAPI 提供；API key 登录后换取 8 小时 HMAC 签名的 HttpOnly、SameSite=Strict cookie，HTTPS 部署使用 Secure 标记。Cookie 写请求检查 Origin，API key 接入保持兼容。当前不是多用户身份系统，退出会清除当前浏览器的 cookie，独立复制的未过期 token 尚无服务端撤销机制。

`POST /api/console/strategies/{id}/revise` 在同一事务内验证规则、分配递增版本、创建改动的规则版本及策略草稿，并记录审计。与发布/接入使用同一 PostgreSQL 事务锁，历史版本不变；任一步失败整体回滚。控制台概览采用数据库聚合，事件与案件查询在服务端筛选和分页。

# Polymarket 15 分钟市场套利工具 — 产品需求文档（PRD）

## 1. 文档信息

| 项目 | 说明 |
|------|------|
| 产品名称 | Polymarket 15 分钟市场套利监控与通知工具 |
| 文档版本 | 1.0 |
| 参考文档 | [Polymarket Documentation](https://docs.polymarket.com/llms.txt) |

---

## 2. 产品概述

本工具用于**定时扫描** Polymarket 上的 **15 分钟周期** 加密货币预测市场（如 BTC、ETH、SOL 的 UP/DOWN 市场），在满足「连续若干期同一结果」时**触发钉钉通知**，辅助用户发现潜在的套利或跟单机会。工具仅做监控与告警，不执行交易。

---

## 3. 功能需求

### 3.1 定时扫描策略

- **触发时刻（可配置）**  
  在每小时的固定分钟数执行一次扫描，例如：  
  `0, 15, 30, 45` 分 + **n** 分钟（n 可配置，如 n=2 表示 2、17、32、47 分执行）。
- **时间基准**  
  建议使用 **UTC** 或可配置时区，与 Polymarket 的 `endDate`/`startDate` 等时间字段对齐。
- **扫描内容**  
  针对「当前时间段」**往前推 5 个时段**的 15 分钟市场，获取每个时段已结束市场的**结算结果**（UP 或 DOWN）。

**示例**（仅作理解用）：  
若当前为 14:17（14 时 17 分），则扫描的 5 个时段可能为：  
14:00–14:15、13:45–14:00、13:30–13:45、13:15–13:30、13:00–13:15 对应的市场结果。

### 3.2 连续结果判定与告警

- **回溯期数**  
  使用「当前时段往前推 5 个时段」的结果序列（共 5 个结果）。
- **连续次数（可配置）**  
  若这 5 个结果中，存在**连续 x 次**（x 可配置，如 3 或 4）均为 **UP** 或均为 **DOWN**，则判定为满足条件。
- **告警动作**  
  满足条件时，发送**钉钉机器人通知**，内容需包含：  
  - 标的（如 BTC/ETH/SOL）  
  - 连续结果类型（UP 或 DOWN）  
  - 连续次数  
  - 涉及的时段（或时间范围）  
  - 可选：当前市场链接或 market/event ID

**说明**：  
- 「连续 x 次」可以是「最近 x 个时段连续相同」，也可以是「5 个时段内存在某段连续 x 次」，需在实现时在配置中明确约定并在文档中写清。

### 3.3 监控标的（可配置）

- **默认监控**  
  - BTC 15 分钟 UP/DOWN 市场  
  - ETH 15 分钟 UP/DOWN 市场  
  - SOL 15 分钟 UP/DOWN 市场  
- **可配置项**  
  - 支持通过配置文件（如 YAML/JSON 或环境变量）**增删**监控标的（如仅 BTC+ETH，或增加其他 Polymarket 支持的 15 分钟标的）。  
  - 每个标的对应 Polymarket 上的市场/事件标识（如 slug、eventId、marketId 等），可通过 [Search API](https://docs.polymarket.com/api-reference/search/search-markets-events-and-profiles.md) 或 [List Markets](https://docs.polymarket.com/api-reference/markets/list-markets.md) 按关键词/时间筛选后确定。

---

## 4. 非功能需求

### 4.1 数据来源（Polymarket API）

- **市场与事件**  
  - [Gamma API](https://gamma-api.polymarket.com)：`GET /events`、`GET /markets`、`GET /events/{id}` 等，用于获取 15 分钟市场的元数据、`endDate`、`outcomes`、`outcomePrices` 等。  
  - [Search API](https://docs.polymarket.com/api-reference/search/search-markets-events-and-profiles.md)：`GET /public-search?q=...`，用于按「BTC 15min」「ETH 15min」等关键词发现对应事件/市场。  
- **结算结果**  
  - 通过市场的 `closed`、`outcomePrices`、`umaResolutionStatus` 或 UMA 解析结果等字段，判断每个 15 分钟时段的结果为 **UP** 或 **DOWN**（具体字段以 Polymarket 当前 API 与 [Resolution](https://docs.polymarket.com/developers/resolution/UMA.md) 文档为准）。  
- **时间对齐**  
  - 使用市场的 `endDate` / `startDate`（或等效字段）将市场映射到 15 分钟时段（如整点、15、30、45 分），与扫描的「往前推 5 个时段」逻辑一致。

### 4.2 钉钉通知

- 使用钉钉群机器人 **Webhook** 发送 Markdown 或文本消息。  
- Webhook URL、是否 @ 指定人、重试次数等可在配置中设置。

### 4.3 配置与运行方式

- 所有「可配置」项（定时分钟、n 分钟偏移、连续次数 x、监控标的列表、钉钉 Webhook、时区等）均通过**配置文件**或**环境变量**提供，无需改代码即可调整。  
- 支持以**常驻进程**（如 cron + 脚本，或内部定时器）在指定时刻执行扫描；可选支持单次执行（one-shot）用于调试。

### 4.4 可观测性

- 建议输出**日志**（如扫描时间、标的、各时段结果、是否触发告警）。  
- 可选：简单指标（如扫描次数、告警次数）便于后续扩展监控。

---

## 5. 配置项汇总（建议）

| 配置项 | 说明 | 示例 |
|--------|------|------|
| `schedule.minutes` | 每小时内的扫描分钟（可多选） | `[0, 15, 30, 45]` |
| `schedule.offset_minutes` | 在以上分钟基础上的偏移 n 分钟 | `2` |
| `lookback.periods` | 往前推的时段数量 | `5` |
| `alert.consecutive_count` | 连续相同结果次数 x 才告警 | `3` 或 `4` |
| `assets` | 监控标的列表 | `["btc", "eth", "sol"]` 或扩展 |
| `dingtalk.webhook_url` | 钉钉机器人 Webhook | `https://oapi.dingtalk.com/robot/send?access_token=...` |
| `timezone` | 时区 | `UTC` 或 `Asia/Shanghai` |

---

## 6. 术语与参考

- **15 分钟市场**：Polymarket 上按 15 分钟周期结算的预测市场，通常有两个结果：UP / DOWN。  
- **时段**：一个 15 分钟区间，如 14:00–14:15（以 `endDate` 或业务约定为准）。  
- **Polymarket 文档索引**：<https://docs.polymarket.com/llms.txt>  
- **API 端点速查**：[Endpoints](https://docs.polymarket.com/quickstart/reference/endpoints.md)（Gamma API、CLOB、Data API 等）。

---

## 7. 版本历史

| 版本 | 日期 | 变更说明 |
|------|------|----------|
| 1.0 | 2026-02-07 | 初版：定时扫描、连续结果判定、钉钉告警、可配置标的与参数 |

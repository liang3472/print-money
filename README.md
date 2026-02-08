# Polymarket 15 分钟市场套利监控工具

基于 [Polymarket](https://polymarket.com) API 的 **15 分钟周期市场** 监控与告警工具：在每小时固定时刻扫描 BTC/ETH/SOL 等标的的近期结算结果，当出现**连续若干期相同结果（UP 或 DOWN）**时，通过**钉钉**推送通知，辅助套利或跟单决策。

> 本工具仅做**监控与通知**，不执行任何交易。

---

## 功能概览

- **定时扫描**：在每小时的指定分钟（如 0、15、30、45 + n 分钟）执行一次扫描。
- **回溯 5 个时段**：针对「当前时间段」往前推 5 个 15 分钟时段，获取各时段市场的结算结果（UP / DOWN）。
- **连续结果告警**：若**靠近当前时间**的最近 x 次结果连续相同（全 UP 或全 DOWN），则触发钉钉通知；例如序列 `[UP, UP, UP, DOWN, DOWN]` 最近 2 次是 DOWN，不满足「连续 3 次」。
- **多标的监控**：默认监控 BTC、ETH、SOL 的 15 分钟市场，标的列表可配置。
- **汇总通知**：同一轮扫描内所有触发的告警汇总为**一条**钉钉消息发送，避免多次打扰；每条告警附带 Polymarket 市场链接（如 `https://polymarket.com/event/btc-updown-15m-xxx`），点击即可跳转查看。

---

## 配置说明（建议）

| 配置项 | 说明 | 示例 |
|--------|------|------|
| 扫描分钟 | 每小时内的扫描时刻（可多选） | `0, 15, 30, 45` |
| 偏移分钟 n | 在以上分钟基础上的偏移 | `2` → 实际为 2、17、32、47 分 |
| 回溯时段数 | 往前推的 15 分钟时段数量 | `5` |
| 连续次数 x | 最近 x 次结果连续相同才告警（以靠近当前时间为准） | `3` 或 `4` |
| 监控标的 | 需要扫描的 15 分钟市场 | `["btc", "eth", "sol"]` |
| 钉钉 Webhook | 钉钉群机器人 Webhook URL | 在钉钉群设置中获取 |
| 时区 | 用于时间对齐与展示 | `UTC` 或 `Asia/Shanghai` |
| 预估 | 未结算时用 Polymarket 官方 RTDS 价格预估 UP/DOWN（与官方同源） | 见下方「未结算时提前显示结果」 |

---

## 未结算时提前显示结果（RTDS 预估）

最后一段 15 分钟市场通常需等官方结算后才会有结果，否则展示为 `None`。若不想依赖第三方 K 线（易与 Polymarket 结算源不一致），可使用 **Polymarket 官方 RTDS** 的价格在 15 分钟边界打点，用同一数据源预估 UP/DOWN：

1. **运行价格记录进程**（订阅 RTDS `crypto_prices` Binance 源，每 15 分钟整点写入快照）：
   ```bash
   python -m src.rtds_recorder --path .rtds_snapshots.json --tz UTC
   ```
   建议常驻或与扫描同机运行，保证有足够历史快照。

2. **配置中开启预估**（`config.yaml`）：
   ```yaml
   estimate:
     use_rtds_estimate: true
     rtds_price_store_path: ".rtds_snapshots.json"
   ```

3. **效果**：未结算的时段会显示为 **UP(估)** / **DOWN(估)**；钉钉告警**仅基于已结算结果**（预估不计入连续），避免误报。

---

## 快速开始

### 1. 环境

- Python 3.10+
- 依赖：`pip install -r requirements.txt`（含 `websocket-client`，用于 RTDS 价格记录）

### 2. 配置

- 复制 `config.example.yaml` 为 `config.yaml`，填写钉钉 Webhook 等。
- 钉钉：在钉钉群中添加自定义机器人，获取 Webhook URL；若开启「加签」安全设置，将 secret 填到 `dingtalk.secret`。
- 可选：通过环境变量覆盖，如 `PM15_DINGTALK_WEBHOOK_URL`、`PM15_SCHEDULE_OFFSET_MINUTES`、`PM15_ASSETS=btc,eth,sol`。

### 3. 运行

```bash
# 单次执行（默认）
python run.py

# 指定配置文件
python run.py --config config.yaml

# 常驻并按 0/15/30/45+n 分每小时执行
python run.py --schedule
```

- **定时任务**：也可用系统 cron，在每小时指定分钟执行 `python run.py`（或使用 `--schedule` 由脚本内部调度）。
- **单次执行**：不加 `--schedule` 时执行一次扫描后退出，便于调试。

### 4. 运行测试

```bash
# 全部测试（含 mock）
python -m unittest discover -s tests -p "test_*.py" -v

# 仅真实 API 集成测试（需网络）
python -m unittest tests.test_polymarket_live -v
```

- 单元测试：时段计算、连续判定、结果解析与时段匹配（mock）。
- 真实 API 测试：`tests/test_polymarket_live.py` 调用 Polymarket Search/Events 与 `fetch_results_for_asset`，需网络；无匹配数据时结果可能为 None。

### 5. 项目结构

```
print-money/
├── run.py                 # 入口：python run.py [--schedule] [--config CONFIG]
├── config.example.yaml    # 配置示例（复制为 config.yaml 使用）
├── requirements.txt
├── src/
│   ├── config.py          # 配置加载（YAML + 环境变量）
│   ├── polymarket.py      # Polymarket Gamma/Search API 与结果解析（UP/DOWN）
│   ├── dingtalk.py        # 钉钉 Webhook 通知（支持加签）
│   ├── scanner.py         # 扫描逻辑：时段计算、连续判定、告警
│   ├── rtds_store.py      # RTDS 价格快照存储与预估结果读取
│   └── rtds_recorder.py   # RTDS 价格记录进程（WebSocket + 15 分钟快照）
├── tests/
│   ├── test_scanner.py         # 时段计算、连续判定
│   └── test_polymarket_live.py # 真实 API 集成测试（需网络）
├── docs/
│   └── PRD-15min-arbitrage.md
└── README.md
```

---

## 文档与 API 参考

- **需求文档**：[docs/PRD-15min-arbitrage.md](docs/PRD-15min-arbitrage.md) — 完整功能、非功能需求与配置说明。
- **Polymarket 文档索引**：<https://docs.polymarket.com/llms.txt>
- **常用 API**：
  - [Gamma API](https://gamma-api.polymarket.com)：`GET /events`、`GET /markets`、`GET /events/{id}`
  - [Search](https://docs.polymarket.com/api-reference/search/search-markets-events-and-profiles.md)：`GET /public-search?q=...`
  - [Endpoints 速查](https://docs.polymarket.com/quickstart/reference/endpoints.md)

---

## 免责声明

本工具仅供学习与信息监控使用。使用 Polymarket 及任何交易行为均存在风险，请自行评估并遵守当地法规与 Polymarket 服务条款。

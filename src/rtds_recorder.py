"""
RTDS 价格记录进程：订阅 Polymarket RTDS crypto_prices（Binance），
在每 15 分钟整点（:00/:15/:30/:45）保存当前价格快照，供未结算时预估 UP/DOWN。
与官方 15 分钟市场同源，避免第三方 K 线不一致。
文档: https://docs.polymarket.com/developers/RTDS/RTDS-crypto-prices
"""

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from dateutil import tz

from .rtds_store import _period_key, save_snapshot

RTDS_WS_URL = "wss://ws-live-data.polymarket.com"
# Binance 源：btcusdt, ethusdt, solusdt
RTDS_FILTERS = "btcusdt,ethusdt,solusdt"
SYMBOL_TO_ASSET = {"btcusdt": "btc", "ethusdt": "eth", "solusdt": "sol"}

logger = logging.getLogger(__name__)


def run_recorder(
    snapshots_path: str = ".rtds_snapshots.json",
    timezone_name: str = "UTC",
    ping_interval_sec: float = 5.0,
) -> None:
    """
    连接 RTDS WebSocket，订阅 crypto_prices，每 15 分钟整点写入快照。
    阻塞直到进程退出（Ctrl+C）。
    """
    try:
        import websocket
    except ImportError:
        raise RuntimeError("需要安装 websocket-client: pip install websocket-client")

    last_prices: dict[str, float] = {}
    last_ping = [0.0]  # use list to allow closure to mutate

    def on_message(ws, message):
        try:
            data = json.loads(message)
            payload = data.get("payload") or {}
            symbol = (payload.get("symbol") or "").lower()
            if symbol in SYMBOL_TO_ASSET:
                v = payload.get("value")
                if v is not None:
                    last_prices[symbol] = float(v)
        except Exception as e:
            logger.debug("on_message parse error: %s", e)

    def on_error(ws, error):
        logger.warning("RTDS ws error: %s", error)

    def on_close(ws, close_status_code, close_msg):
        logger.info("RTDS ws closed: %s %s", close_status_code, close_msg)

    def on_open(ws):
        ws.send(json.dumps({
            "action": "subscribe",
            "subscriptions": [{
                "topic": "crypto_prices",
                "type": "update",
                "filters": RTDS_FILTERS,
            }],
        }))
        logger.info("RTDS subscribed to crypto_prices (%s)", RTDS_FILTERS)

    def snapshot_if_boundary():
        try:
            zone = tz.gettz(timezone_name) or tz.UTC
            now = datetime.now(zone)
            minute = now.minute
            second = now.second
            # 在整点、15、30、45 分的 0~2 秒内写一次
            if minute % 15 == 0 and second <= 2:
                if len(last_prices) >= 3:  # 至少 btc, eth, sol
                    prices_by_asset = {}
                    for sym, val in last_prices.items():
                        asset = SYMBOL_TO_ASSET.get(sym)
                        if asset:
                            prices_by_asset[asset] = val
                    if len(prices_by_asset) >= 1:
                        period_iso = _period_key(now)
                        save_snapshot(snapshots_path, period_iso, prices_by_asset)
                        logger.info("RTDS snapshot %s -> %s", period_iso, list(prices_by_asset.keys()))
        except Exception as e:
            logger.warning("snapshot_if_boundary failed: %s", e)

    def run_ws():
        while True:
            try:
                ws = websocket.WebSocketApp(
                    RTDS_WS_URL,
                    on_message=on_message,
                    on_error=on_error,
                    on_close=on_close,
                    on_open=on_open,
                )
                ws.run_forever(ping_interval=ping_interval_sec, ping_timeout=10)
            except Exception as e:
                logger.warning("RTDS run_forever exit: %s", e)
            logger.info("RTDS reconnecting in 5s...")
            time.sleep(5)

    def loop_snapshot():
        while True:
            time.sleep(1)
            snapshot_if_boundary()

    ws_thread = threading.Thread(target=run_ws, daemon=True)
    ws_thread.start()
    # 主线程轮询写快照
    loop_snapshot()


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Polymarket RTDS 价格记录（15 分钟快照）")
    parser.add_argument("--path", default=".rtds_snapshots.json", help="快照文件路径")
    parser.add_argument("--tz", default="UTC", help="时区（用于 15 分钟整点）")
    args = parser.parse_args()
    run_recorder(snapshots_path=args.path, timezone_name=args.tz)

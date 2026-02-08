#!/usr/bin/env python3
"""
Polymarket 15 分钟市场套利监控 — 入口脚本。

用法:
  python run.py [--once] [--config CONFIG.yaml]
  python run.py --schedule [--config CONFIG.yaml]

  --schedule  常驻并按配置的 0/15/30/45+n 分每小时执行；不加则单次执行后退出
  --config    配置文件路径，默认查找 config.yaml / config.example.yaml
"""

import argparse
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 确保可导入 src
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dateutil import tz
from src.config import load_config
from src.scanner import run_once

logger = logging.getLogger(__name__)


def _next_run_at(cfg: dict) -> datetime | None:
    """计算下一次应执行的时间（本地时间）。"""
    schedule = cfg.get("schedule") or {}
    minutes = schedule.get("minutes") or [0, 15, 30, 45]
    offset = schedule.get("offset_minutes") or 0
    tz_name = cfg.get("timezone") or "UTC"
    try:
        zone = tz.gettz(tz_name) or tz.UTC
    except Exception:
        zone = tz.UTC
    now = datetime.now(zone)
    # 实际执行分钟 = (0,15,30,45) + offset，再 mod 60
    run_minutes = sorted({(m + offset) % 60 for m in minutes})
    current_minute = now.minute
    current_hour = now.hour
    for m in run_minutes:
        if m > current_minute:
            return now.replace(hour=current_hour, minute=m, second=0, microsecond=0)
    # 下一小时第一个
    next_hour = now + timedelta(hours=1)
    return next_hour.replace(minute=run_minutes[0], second=0, microsecond=0)


def run_schedule(config_path: str | None) -> None:
    """常驻：在每小时指定分钟执行扫描。"""
    import time
    cfg = load_config(config_path)
    log_level = (cfg.get("log_level") or "info").upper()
    logging.basicConfig(level=getattr(logging, log_level), format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    logger.info("schedule mode: will run at (minutes + offset) each hour")
    while True:
        next_at = _next_run_at(cfg)
        now = datetime.now(next_at.tzinfo) if next_at.tzinfo else datetime.now()
        wait_sec = max(0, (next_at - now).total_seconds())
        logger.info("next run at %s (in %.0f s)", next_at.isoformat(), wait_sec)
        if wait_sec > 0:
            time.sleep(wait_sec)
        run_once(config_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Polymarket 15min market arbitrage monitor")
    parser.add_argument("--schedule", action="store_true", help="Run on schedule (0/15/30/45+n each hour)")
    parser.add_argument("--config", "-c", type=str, default=None, help="Config file path")
    args = parser.parse_args()
    config_path = args.config
    cfg = load_config(config_path)
    log_level = (cfg.get("log_level") or "info").upper()
    logging.basicConfig(level=getattr(logging, log_level), format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    if args.schedule:
        run_schedule(config_path)
    else:
        run_once(config_path)


if __name__ == "__main__":
    main()

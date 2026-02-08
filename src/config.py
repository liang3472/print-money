"""
配置加载：YAML 文件 + 环境变量覆盖。
"""

import os
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

CONFIG_FILES = ["config.yaml", "config.yml", "config.example.yaml"]
ENV_PREFIX = "PM15_"


def _env_key(path: str) -> str:
    """schedule.offset_minutes -> PM15_SCHEDULE_OFFSET_MINUTES"""
    return ENV_PREFIX + path.upper().replace(".", "_")


def _get_nested(cfg: dict, key_path: str) -> Any:
    """cfg['schedule']['offset_minutes']"""
    keys = key_path.split(".")
    v = cfg
    for k in keys:
        v = (v or {}).get(k)
    return v


def _set_nested(cfg: dict, key_path: str, value: Any) -> None:
    keys = key_path.split(".")
    d = cfg
    for k in keys[:-1]:
        if k not in d:
            d[k] = {}
        d = d[k]
    d[keys[-1]] = value


def _env_override(cfg: dict, key_path: str, env_name: str) -> None:
    val = os.environ.get(env_name)
    if val is None:
        return
    key = key_path.split(".")[-1]
    if key == "minutes" or "minutes" in key_path:
        try:
            _set_nested(cfg, key_path, [int(x) for x in val.replace(" ", "").split(",") if x.strip()])
        except ValueError:
            pass
        return
    if key == "assets":
        _set_nested(cfg, key_path, [x.strip().lower() for x in val.split(",") if x.strip()])
        return
    if key in ("periods", "consecutive_count", "offset_minutes", "retry_count"):
        try:
            _set_nested(cfg, key_path, int(val))
        except ValueError:
            pass
        return
    _set_nested(cfg, key_path, val)


def load_config(config_path: str | None = None) -> dict:
    """
    加载配置。优先 config_path；否则在 cwd 下找 config.yaml / config.yml / config.example.yaml。
    环境变量 PM15_* 可覆盖，例如 PM15_DINGTALK_WEBHOOK_URL、PM15_SCHEDULE_OFFSET_MINUTES。
    """
    cfg: dict = {}
    if config_path and Path(config_path).is_file():
        with open(config_path, "r", encoding="utf-8") as f:
            if yaml:
                cfg = yaml.safe_load(f) or {}
            else:
                raise RuntimeError("PyYAML required: pip install PyYAML")
    else:
        cwd = Path.cwd()
        for name in CONFIG_FILES:
            p = cwd / name
            if p.is_file():
                with open(p, "r", encoding="utf-8") as f:
                    if yaml:
                        cfg = yaml.safe_load(f) or {}
                    break
        if not cfg:
            # 默认值
            cfg = {
                "schedule": {"minutes": [0, 15, 30, 45], "offset_minutes": 2},
                "lookback": {"periods": 5},
                "alert": {"consecutive_count": 3},
                "assets": ["btc", "eth", "sol"],
                "dingtalk": {"webhook_url": "", "secret": "", "retry_count": 2},
                "timezone": "UTC",
                "log_level": "info",
            }

    # 环境变量覆盖
    overrides = [
        ("dingtalk.webhook_url", _env_key("dingtalk.webhook_url")),
        ("dingtalk.secret", _env_key("dingtalk.secret")),
        ("schedule.offset_minutes", _env_key("schedule.offset_minutes")),
        ("schedule.minutes", _env_key("schedule.minutes")),
        ("lookback.periods", _env_key("lookback.periods")),
        ("alert.consecutive_count", _env_key("alert.consecutive_count")),
        ("assets", _env_key("assets")),
        ("timezone", _env_key("timezone")),
    ]
    for key_path, env_name in overrides:
        _env_override(cfg, key_path, env_name)

    return cfg

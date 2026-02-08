"""
钉钉群机器人 Webhook 通知。
支持可选加签（secret）安全设置。
"""

import base64
import hashlib
import hmac
import logging
import time
import urllib.parse

import requests

logger = logging.getLogger(__name__)


def _sign(secret: str, timestamp: int) -> str:
    """钉钉加签：timestamp + \\n + secret 做 HMAC-SHA256，再 Base64。"""
    string_to_sign = f"{timestamp}\n{secret}"
    h = hmac.new(secret.encode("utf-8"), string_to_sign.encode("utf-8"), hashlib.sha256)
    return urllib.parse.quote_plus(base64.b64encode(h.digest()).decode("utf-8"))


def send_markdown(
    webhook_url: str,
    title: str,
    text: str,
    *,
    secret: str = "",
    retry_count: int = 2,
) -> bool:
    """
    发送钉钉 Markdown 消息。
    - webhook_url: 机器人 Webhook URL
    - title: 消息标题
    - text: Markdown 正文
    - secret: 若机器人开启加签，填写此处
    - retry_count: 失败重试次数
    返回是否发送成功。
    """
    url = webhook_url
    if secret:
        ts = int(time.time() * 1000)
        sign = _sign(secret, ts)
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}timestamp={ts}&sign={sign}"

    body = {
        "msgtype": "markdown",
        "markdown": {"title": title, "text": text},
    }
    for attempt in range(retry_count + 1):
        try:
            r = requests.post(url, json=body, timeout=10)
            r.raise_for_status()
            j = r.json()
            if j.get("errcode") != 0:
                logger.warning("dingtalk response errcode %s: %s", j.get("errcode"), j.get("errmsg"))
                if attempt < retry_count:
                    time.sleep(1)
                    continue
                return False
            return True
        except Exception as e:
            logger.warning("dingtalk send attempt %s failed: %s", attempt + 1, e)
            if attempt < retry_count:
                time.sleep(1)
    return False

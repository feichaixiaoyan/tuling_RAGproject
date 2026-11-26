"""微信客服 API 客户端：获取并缓存接口调用凭证。"""

import logging
import time
from functools import lru_cache
from threading import Lock

import requests

from mildoc_chat.config import Config

logger = logging.getLogger(__name__)


class WeComAPI:
    def __init__(self):
        self.corp_id = Config.CORP_ID
        self.app_secret = Config.APP_SECRET
        self.base_url = "https://qyapi.weixin.qq.com/cgi-bin"
        self._kf_access_token: str | None = None
        self._kf_token_expires_at = 0.0
        self._token_lock = Lock()
        self.last_error: str | None = None

    def get_kf_access_token(self) -> str | None:
        """凭证有效时复用缓存；过期后使用企业 ID 和 Secret 获取新凭证。"""
        with self._token_lock:
            now = time.monotonic()
            if self._kf_access_token and now < self._kf_token_expires_at:
                return self._kf_access_token

            if not self.corp_id or not self.app_secret:
                self.last_error = "请在 mildoc_chat/.env 中填写 CORP_ID 和 APP_SECRET"
                logger.error(self.last_error)
                return None

            try:
                response = requests.get(
                    f"{self.base_url}/gettoken",
                    params={"corpid": self.corp_id, "corpsecret": self.app_secret},
                    timeout=10,
                )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Unexpected response structure")
                if data.get("errcode") != 0:
                    self.last_error = f"微信接口返回错误码：{data.get('errcode', 'missing')}"
                    logger.error(self.last_error)
                    return None

                token = data.get("access_token")
                expires_in = int(data.get("expires_in", 7200))
                if not isinstance(token, str) or not token.strip() or expires_in <= 0:
                    raise ValueError("Invalid token or expiration")

                # 正常有效期下提前五分钟刷新；较短有效期预留一半时间。
                margin = min(300, expires_in / 2)
                self._kf_access_token = token
                self._kf_token_expires_at = now + expires_in - margin
                self.last_error = None
                logger.info("微信客服接口凭证获取成功，有效期 %s 秒", expires_in)
                return token
            except (requests.RequestException, ValueError, TypeError) as exc:
                # 请求异常的文本可能包含带密钥的 URL，日志只记录异常类型。
                self.last_error = f"获取微信客服接口凭证失败（{type(exc).__name__}）"
                logger.error(self.last_error)
                return None

    def _post_api(self, path: str, payload: dict) -> dict | None:
        """调用微信客服 JSON 接口；凭证失效时刷新一次。"""
        for attempt in range(2):
            token = self.get_kf_access_token()
            if not token:
                return None
            try:
                response = requests.post(
                    self.base_url + path,
                    params={"access_token": token},
                    json=payload,
                    timeout=10,
                )
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Unexpected response structure")
                code = data.get("errcode")
                if code == 0:
                    self.last_error = None
                    return data
                if code in (40001, 40014, 42001) and attempt == 0:
                    with self._token_lock:
                        if self._kf_access_token == token:
                            self._kf_access_token = None
                            self._kf_token_expires_at = 0
                    continue
                self.last_error = f"微信接口 {path} 返回错误码：{code}"
                logger.error(self.last_error)
                return None
            except (requests.RequestException, ValueError, TypeError) as exc:
                self.last_error = f"微信接口 {path} 调用失败（{type(exc).__name__}）"
                logger.error(self.last_error)
                return None
        return None

    def sync_kf_messages(self, token: str, open_kfid: str = "", cursor: str = "", limit: int = 1000) -> dict | None:
        """使用回调事件中的 Token，分页读取客服消息。"""
        if not token or not 1 <= limit <= 1000:
            raise ValueError("请提供事件 Token，limit 范围为 1 至 1000")
        payload = {"token": token, "limit": limit, "voice_format": 0}
        if open_kfid:
            payload["open_kfid"] = open_kfid
        if cursor:
            payload["cursor"] = cursor
        return self._post_api("/kf/sync_msg", payload)

    def send_kf_text_message(self, touser: str, open_kfid: str, content: str, msgid: str | None = None) -> dict | None:
        """将文字回复发送给指定客服会话中的客户。"""
        if not touser or not open_kfid or not content or len(content.encode("utf-8")) > 2048:
            raise ValueError("请提供客户、客服账号及 2048 字节以内的文字内容")
        payload = {"touser": touser, "open_kfid": open_kfid, "msgtype": "text", "text": {"content": content}}
        if msgid is not None:
            if not isinstance(msgid, str) or not msgid or len(msgid.encode("utf-8")) > 32:
                raise ValueError("发送消息 ID 应为 1 至 32 字节")
            payload["msgid"] = msgid
        return self._post_api("/kf/send_msg", payload)

    def get_service_session_state(self, external_userid: str, open_kfid: str) -> dict | None:
        """读取会话状态，供消息处理器判断智能助手是否应当回复。"""
        return self._post_api("/kf/service_state/get", {"external_userid": external_userid, "open_kfid": open_kfid})



@lru_cache(maxsize=1)
def get_wecom_api() -> WeComAPI:
    """在同一进程内复用客户端和凭证缓存。"""
    return WeComAPI()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    api = get_wecom_api()
    token = api.get_kf_access_token()
    print("接口凭证获取成功：", bool(token))
    if not token:
        print(api.last_error)
        raise SystemExit(1)

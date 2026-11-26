"""微信回调验证服务：准备加解密工具，验证并解密 URL 验证请求。"""

from mildoc_chat.config import Config
from mildoc_chat.services.WXBizMsgCrypt import WXBizMsgCrypt


class CallbackVerificationError(ValueError):
    """微信回调的签名或加密内容验证失败。"""


def create_callback_crypto() -> WXBizMsgCrypt:
    """应用启动时读取配置，创建供回调请求复用的工具。"""
    settings = {
        "CORP_ID": Config.CORP_ID,
        "TOKEN": Config.TOKEN,
        "ENCODING_AES_KEY": Config.ENCODING_AES_KEY,
    }
    missing = [name for name, value in settings.items() if not value or not value.strip()]
    if missing:
        raise RuntimeError("微信回调配置缺失：" + ", ".join(missing))
    return WXBizMsgCrypt(Config.TOKEN, Config.ENCODING_AES_KEY, Config.CORP_ID)


def verify_callback_url(
    msg_signature: str,
    timestamp: str,
    nonce: str,
    echostr: str,
    crypto: WXBizMsgCrypt,
) -> str:
    """输入微信的四个查询参数；成功时返回解密后的验证字符串。"""
    try:
        result = crypto.VerifyURL(msg_signature, timestamp, nonce, echostr)
    except Exception as exc:
        raise CallbackVerificationError("微信回调内容验证失败") from exc

    # 源工具成功时返回 (0, 明文)，失败时可能直接返回整数错误码。
    if isinstance(result, tuple) and len(result) == 2 and result[0] == 0:
        if isinstance(result[1], str):
            return result[1]
    raise CallbackVerificationError("微信回调签名或密文验证失败")


def decrypt_callback_event(
    payload: bytes, msg_signature: str, timestamp: str, nonce: str,
    crypto: WXBizMsgCrypt,
) -> tuple[str, str] | None:
    """验证并解密 POST XML，提取客服消息通知中的 Token 和账号。"""
    from defusedxml import ElementTree

    try:
        # 在源工具处理 XML 前完成安全解析。
        envelope = ElementTree.fromstring(payload)
        if not envelope.findtext("Encrypt") or not envelope.findtext("ToUserName"):
            raise ValueError("Missing encrypted envelope fields")
        result = crypto.DecryptMsg(payload, msg_signature, timestamp, nonce)
        if not isinstance(result, tuple) or len(result) != 2 or result[0] != 0:
            raise ValueError("Invalid signature or ciphertext")
        root = ElementTree.fromstring(result[1])
        if root.findtext("ToUserName") != crypto.receiveid:
            raise ValueError("Unexpected enterprise")
        if root.findtext("MsgType") != "event" or root.findtext("Event") != "kf_msg_or_event":
            return None
        token = root.findtext("Token")
        open_kfid = root.findtext("OpenKfId")
        if not token or not open_kfid:
            raise ValueError("Missing event fields")
        return token, open_kfid
    except Exception as exc:
        raise CallbackVerificationError("微信回调事件验证失败") from exc

"""接收微信对回调 URL 的验证请求。"""

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from mildoc_chat.services.wecom_callback_service import (
    CallbackVerificationError,
    verify_callback_url,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["微信客服回调"])


@router.get("/callback/command", response_class=PlainTextResponse)
def verify_wecom_callback(
    request: Request,
    msg_signature: str = Query(min_length=1),
    timestamp: str = Query(min_length=1),
    nonce: str = Query(min_length=1),
    echostr: str = Query(min_length=1),
) -> PlainTextResponse:
    """提取查询参数，验签解密后将验证字符串原样返回。"""
    try:
        echo = verify_callback_url(
            msg_signature=msg_signature,
            timestamp=timestamp,
            nonce=nonce,
            echostr=echostr,
            crypto=request.app.state.callback_crypto,
        )
    except CallbackVerificationError as exc:
        logger.warning("微信回调验证失败")
        raise HTTPException(status_code=403, detail="微信回调验证失败") from exc
    return PlainTextResponse(content=echo)


@router.post("/callback/command", response_class=PlainTextResponse)
async def receive_wecom_callback(
    request: Request,
    msg_signature: str = Query(min_length=1),
    timestamp: str = Query(min_length=1),
    nonce: str = Query(min_length=1),
) -> PlainTextResponse:
    """验签解密后将通知写入本地队列，立即确认接收。"""
    from mildoc_chat.services.wecom_callback_service import decrypt_callback_event

    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > 256 * 1024:
            raise HTTPException(status_code=413, detail="回调内容过大")
    try:
        event = decrypt_callback_event(
            bytes(payload), msg_signature, timestamp, nonce,
            request.app.state.callback_crypto,
        )
    except CallbackVerificationError as exc:
        logger.warning("微信 POST 回调验证失败")
        raise HTTPException(status_code=403, detail="微信回调验证失败") from exc
    if event:
        try:
            request.app.state.message_worker.submit(*event)
        except Exception as exc:
            logger.error("保存微信通知失败，类型：%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="事件保存失败，请重试") from exc
        logger.info("微信客服消息通知已保存，等待后台处理")
    return PlainTextResponse("success")

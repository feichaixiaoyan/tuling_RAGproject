"""将微信客户消息交给 RAG，并通过微信 API 发送回复。"""

from hashlib import sha256
import logging
from threading import Event, Thread
import time

from mildoc_chat.config import Config
from mildoc_chat.services.cursor_manager import CursorManager
from mildoc_chat.services.wecom_api import WeComAPI, get_wecom_api

logger = logging.getLogger(__name__)


class ExternalModelPermissionRequired(RuntimeError):
    """微信问题与知识库片段外发模型前等待明确授权。"""


class KfMessageHandler:
    def __init__(self, api: WeComAPI, cursor_manager: CursorManager, rag_factory=None):
        self.api = api
        self.cursor_manager = cursor_manager
        self._rag_factory = rag_factory
        self._rag = None

    def get_smart_reply(self, content: str) -> str:
        """复用已经写好的 RAG，首次收到问题时初始化模型和向量库。"""
        if not Config.ALLOW_EXTERNAL_MODEL_CALLS:
            raise ExternalModelPermissionRequired("等待授权将微信问题和检索片段发送至配置的模型服务")
        try:
            if self._rag is None:
                if self._rag_factory:
                    self._rag = self._rag_factory()
                else:
                    from mildoc_chat.services.rag_service import RAGService
                    self._rag = RAGService()
            response = self._rag.query_service(content)
            if response.success and response.content:
                logger.info("RAG 回答完成，参考文本块数量：%s", len(response.source_documents))
                return response.content
            logger.error("RAG 返回失败，请检查问答服务日志")
        except Exception as exc:
            logger.error("初始化或调用 RAG 失败：%s", type(exc).__name__)
        return "知识库查询暂时遇到问题，请稍后重新发送问题。"

    @staticmethod
    def _fit_reply(text: str) -> str:
        """微信文本长度按 UTF-8 字节计算，截断时保留完整字符。"""
        encoded = text.encode("utf-8")
        if len(encoded) <= Config.KF_MAX_REPLY_BYTES:
            return text
        suffix = "\n…（回答已截取）".encode()
        return encoded[:Config.KF_MAX_REPLY_BYTES-len(suffix)].decode("utf-8", errors="ignore") + suffix.decode()

    def process_single_kf_message(self, msg: dict, open_kfid: str) -> bool:
        """发送成功后标记完成；发送失败时保留回答供重试复用。"""
        msgid = msg.get("msgid")
        if not isinstance(msgid, str) or not msgid:
            logger.warning("跳过缺少消息 ID 的记录")
            return True
        record = self.cursor_manager.get_message(open_kfid, msgid)
        if record and record["status"] in ("replied", "skipped"):
            return True

        # 3 为微信客户消息，4 为系统事件，5 为接待人员消息。
        if msg.get("origin") != 3:
            self.cursor_manager.save_message(open_kfid, msgid, "skipped")
            return True
        if msg.get("open_kfid") != open_kfid:
            logger.warning("消息客服账号与回调账号不匹配")
            return False
        user = msg.get("external_userid")
        send_time = msg.get("send_time", 0)
        if not user or not isinstance(send_time, (int, float)):
            self.cursor_manager.save_message(open_kfid, msgid, "skipped")
            return True
        if time.time() - send_time > Config.KF_MESSAGE_MAX_AGE_SECONDS:
            self.cursor_manager.save_message(open_kfid, msgid, "skipped")
            return True

        # 独立版按已授权的消息收发能力回复；微信发送接口执行权限和时限校验。
        # 企业微信模式额外读取接待状态，保留源项目的人工会话保护逻辑。
        if Config.WECHAT_ACCESS_MODE == "wecom":
            session = self.api.get_service_session_state(user, open_kfid)
            if session is None:
                return False
            if session.get("service_state") not in (0, 1):
                self.cursor_manager.save_message(open_kfid, msgid, "skipped")
                return True

        if record and record["reply_text"]:
            reply = record["reply_text"]
        else:
            if msg.get("msgtype") == "text":
                content = (msg.get("text") or {}).get("content", "").strip()
                if not content:
                    self.cursor_manager.save_message(open_kfid, msgid, "skipped")
                    return True
                reply = self.get_smart_reply(content)
            else:
                reply = "当前知识库助手支持文字提问，请用文字描述你的问题。"
            reply = self._fit_reply(reply)
            self.cursor_manager.save_message(open_kfid, msgid, "pending", reply)

        # 重试时使用相同的发送消息 ID，便于平台识别同一条发送请求。
        reply_id = sha256((open_kfid + ":" + msgid).encode()).hexdigest()[:32]
        result = self.api.send_kf_text_message(user, open_kfid, reply, msgid=reply_id)
        if result is None:
            logger.error("微信回复发送失败，保留游标和待发送回答")
            return False
        self.cursor_manager.save_message(open_kfid, msgid, "replied")
        logger.info("微信文字回复发送成功")
        return True

    def process_kf_event(self, token: str, open_kfid: str) -> bool:
        """按客服账号的游标分页读取消息，一页完成后推进游标。"""
        cursor = self.cursor_manager.get_cursor(open_kfid)
        for _ in range(100):
            page = self.api.sync_kf_messages(token, open_kfid, cursor, limit=100)
            if page is None:
                return False
            messages = page.get("msg_list", [])
            if not isinstance(messages, list):
                return False
            for message in messages:
                if not isinstance(message, dict) or not self.process_single_kf_message(message, open_kfid):
                    return False
            next_cursor = page.get("next_cursor", "")
            if not isinstance(next_cursor, str):
                return False
            if next_cursor:
                self.cursor_manager.save_cursor(open_kfid, next_cursor)
            if not page.get("has_more"):
                return True
            if not next_cursor or next_cursor == cursor:
                logger.error("微信返回重复游标，暂停本次分页")
                return False
            cursor = next_cursor
        logger.error("本次消息分页达到处理上限，等待重试")
        return False


class KfMessageWorker:
    """单个后台线程顺序处理 SQLite 中的回调事件，快速释放 HTTP 回调。"""
    def __init__(self, handler: KfMessageHandler):
        self.handler = handler
        self._stop = Event()
        self._wake = Event()
        self._thread = Thread(target=self._run, name="wecom-message-worker", daemon=True)

    def start(self):
        self._thread.start()

    def submit(self, token: str, open_kfid: str):
        self.handler.cursor_manager.enqueue_event(token, open_kfid)
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout=5)

    def run_once(self) -> bool:
        job = self.handler.cursor_manager.next_event()
        if job is None:
            return False
        try:
            if not self.handler.process_kf_event(job["callback_token"], job["open_kfid"]):
                raise RuntimeError("微信消息处理失败，请检查前面的接口或模型日志")
            self.handler.cursor_manager.finish_event(job["event_id"], job["generation"])
        except Exception as exc:
            logger.error("后台微信消息处理失败，类型：%s", type(exc).__name__)
            self.handler.cursor_manager.retry_event(job["event_id"], job["generation"])
        return True

    def _run(self):
        while not self._stop.is_set():
            try:
                if self.run_once():
                    continue
            except Exception as exc:
                logger.error("微信事件存储处理失败，类型：%s", type(exc).__name__)
            self._wake.wait(timeout=1)
            self._wake.clear()


def create_message_worker() -> KfMessageWorker:
    if Config.WECHAT_ACCESS_MODE not in ("standalone", "wecom"):
        raise RuntimeError("WECHAT_ACCESS_MODE 应为 standalone 或 wecom")
    logger.info("微信客服接入模式：%s", Config.WECHAT_ACCESS_MODE)
    store = CursorManager(Config.DATABASE_PATH)
    return KfMessageWorker(KfMessageHandler(get_wecom_api(), store))

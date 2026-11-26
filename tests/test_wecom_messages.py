"""微信消息接入测试：模拟微信 API 和 RAG，检查协议、持久化及重试。"""

import base64
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import requests

from mildoc_chat.chat_app import create_app
from mildoc_chat.services.cursor_manager import CursorManager
from mildoc_chat.services.kf_message_handler import KfMessageHandler, KfMessageWorker
from mildoc_chat.services.wecom_api import WeComAPI
from mildoc_chat.services.WXBizMsgCrypt import Prpcrypt, SHA1, WXBizMsgCrypt


class MessageTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("mildoc_chat.services.kf_message_handler.Config.ALLOW_EXTERNAL_MODEL_CALLS", True))
        self.enterContext(patch("mildoc_chat.services.kf_message_handler.Config.WECHAT_ACCESS_MODE", "wecom"))
        self.temp = self.enterContext(TemporaryDirectory())
        self.db_path = str(Path(self.temp) / "wecom.sqlite3")
        self.store = CursorManager(self.db_path)
        self.api = Mock()
        self.api.get_service_session_state.return_value = {"errcode": 0, "service_state": 1}
        self.api.send_kf_text_message.return_value = {"errcode": 0, "msgid": "sent"}
        self.rag = Mock()
        self.rag.query_service.return_value = SimpleNamespace(success=True, content="这是知识库回答。", source_documents=[])
        self.handler = KfMessageHandler(self.api, self.store, rag_factory=lambda: self.rag)
        self.message = {
            "msgid": "customer-msg-1", "open_kfid": "kf-test", "origin": 3,
            "external_userid": "customer-test", "send_time": int(time.time()),
            "msgtype": "text", "text": {"content": "Git 是什么？"},
        }

    def page(self, messages=None, cursor="cursor-next", has_more=0):
        return {"errcode": 0, "msg_list": messages if messages is not None else [self.message], "next_cursor": cursor, "has_more": has_more}

    def test_model_data_waits_for_permission(self):
        from mildoc_chat.services.kf_message_handler import ExternalModelPermissionRequired
        with patch("mildoc_chat.services.kf_message_handler.Config.ALLOW_EXTERNAL_MODEL_CALLS", False):
            with self.assertRaises(ExternalModelPermissionRequired):
                self.handler.get_smart_reply("test question")
        self.rag.query_service.assert_not_called()

    def test_question_is_answered_and_duplicate_is_skipped(self):
        self.api.sync_kf_messages.return_value = self.page()
        self.assertTrue(self.handler.process_kf_event("event-token", "kf-test"))
        self.assertTrue(self.handler.process_kf_event("event-token", "kf-test"))
        self.rag.query_service.assert_called_once_with("Git 是什么？")
        self.api.send_kf_text_message.assert_called_once()
        self.assertEqual(self.store.get_cursor("kf-test"), "cursor-next")
        self.assertEqual(CursorManager(self.db_path).get_message("kf-test", "customer-msg-1")["status"], "replied")

    def test_system_event_without_top_level_account_does_not_block_customer(self):
        event = {
            "msgid": "session-enter-event", "send_time": int(time.time()),
            "origin": 4, "msgtype": "event",
            "event": {"event_type": "enter_session", "open_kfid": "kf-test",
                      "external_userid": "customer-test", "welcome_code": "test-code"},
        }
        self.api.sync_kf_messages.return_value = self.page([event, self.message])
        self.assertTrue(self.handler.process_kf_event("event-token", "kf-test"))
        self.rag.query_service.assert_called_once_with("Git 是什么？")
        self.api.send_kf_text_message.assert_called_once()
        self.assertEqual(self.store.get_message("kf-test", "session-enter-event")["status"], "skipped")
        self.assertEqual(self.store.get_cursor("kf-test"), "cursor-next")

    def test_send_failure_preserves_cursor_and_reuses_answer(self):
        self.api.sync_kf_messages.return_value = self.page()
        self.api.send_kf_text_message.side_effect = [None, {"errcode": 0}]
        with self.assertLogs("mildoc_chat.services.kf_message_handler", level="ERROR"):
            self.assertFalse(self.handler.process_kf_event("event-token", "kf-test"))
        self.assertEqual(self.store.get_cursor("kf-test"), "")
        self.assertTrue(self.handler.process_kf_event("event-token", "kf-test"))
        self.rag.query_service.assert_called_once()
        sent = self.api.send_kf_text_message.call_args_list
        self.assertEqual(sent[0].kwargs["msgid"], sent[1].kwargs["msgid"])
        self.assertEqual(len(sent[0].kwargs["msgid"].encode()), 32)

    def test_standalone_uses_message_api_without_enterprise_session_query(self):
        self.api.get_service_session_state.return_value = None
        self.api.last_error = "48002 api forbidden"
        with patch("mildoc_chat.services.kf_message_handler.Config.WECHAT_ACCESS_MODE", "standalone"):
            self.assertTrue(self.handler.process_single_kf_message(self.message, "kf-test"))
        self.api.get_service_session_state.assert_not_called()
        self.rag.query_service.assert_called_once_with("Git 是什么？")
        self.api.send_kf_text_message.assert_called_once()

    def test_human_session_is_skipped(self):
        self.api.get_service_session_state.return_value = {"service_state": 3}
        self.assertTrue(self.handler.process_single_kf_message(self.message, "kf-test"))
        self.rag.query_service.assert_not_called()
        self.api.send_kf_text_message.assert_not_called()

    def test_operator_event_and_old_messages_are_skipped(self):
        for index, changes in enumerate(({"origin": 5}, {"origin": 4}, {"send_time": 1})):
            message = dict(self.message, msgid=f"skipped-{index}", **changes)
            self.assertTrue(self.handler.process_single_kf_message(message, "kf-test"))
        self.rag.query_service.assert_not_called()
        self.api.send_kf_text_message.assert_not_called()

    def test_utf8_reply_fits_byte_limit(self):
        self.rag.query_service.return_value.content = "中文🙂" * 1000
        self.assertTrue(self.handler.process_single_kf_message(self.message, "kf-test"))
        reply = self.api.send_kf_text_message.call_args.args[2]
        self.assertLessEqual(len(reply.encode()), 2048)
        self.assertTrue(reply.endswith("（回答已截取）"))

    def test_pages_advance_and_stalled_cursor_stops(self):
        self.api.sync_kf_messages.side_effect = [self.page([], "first", 1), self.page([], "second", 0)]
        self.assertTrue(self.handler.process_kf_event("event-token", "kf-test"))
        self.assertEqual(self.api.sync_kf_messages.call_args_list[1].args[2], "first")
        self.api.sync_kf_messages.side_effect = None
        self.api.sync_kf_messages.return_value = self.page([], "second", 1)
        with self.assertLogs("mildoc_chat.services.kf_message_handler", level="ERROR"):
            self.assertFalse(self.handler.process_kf_event("event-token", "kf-test"))

    def test_event_survives_new_store_and_worker_handles_it(self):
        self.store.enqueue_event("event-token", "kf-test")
        new_store = CursorManager(self.db_path)
        handler = Mock(cursor_manager=new_store)
        handler.process_kf_event.return_value = True
        worker = KfMessageWorker(handler)
        self.assertTrue(worker.run_once())
        handler.process_kf_event.assert_called_once_with("event-token", "kf-test")
        self.assertIsNone(new_store.next_event())

    def test_event_arriving_during_processing_is_preserved(self):
        self.store.enqueue_event("event-token", "kf-test")
        old = self.store.next_event()
        self.store.enqueue_event("event-token", "kf-test")
        self.store.finish_event(old["event_id"], old["generation"])
        self.assertIsNotNone(self.store.next_event())

    def test_worker_keeps_failed_event_for_retry(self):
        self.store.enqueue_event("event-token", "kf-test")
        handler = Mock(cursor_manager=self.store)
        handler.process_kf_event.return_value = False
        with self.assertLogs("mildoc_chat.services.kf_message_handler", level="ERROR"):
            self.assertTrue(KfMessageWorker(handler).run_once())
        with patch("mildoc_chat.services.cursor_manager.time.time", return_value=time.time()+20):
            self.assertEqual(self.store.next_event()["attempts"], 1)


class PostCallbackTests(unittest.TestCase):
    def setUp(self):
        key = base64.b64encode(bytes(range(32))).decode().rstrip("=")
        self.crypto = WXBizMsgCrypt("test-token", key, "test-corp")
        self.worker = Mock()
        self.enterContext(patch("mildoc_chat.chat_app.create_callback_crypto", return_value=self.crypto))
        self.client = self.enterContext(TestClient(create_app(message_worker_factory=lambda: self.worker)))

    def encrypted_event(self, *, event="kf_msg_or_event", receive_id="test-corp"):
        text = f"<xml><ToUserName>test-corp</ToUserName><MsgType>event</MsgType><Event>{event}</Event><Token>event-token</Token><OpenKfId>kf-test</OpenKfId></xml>"
        encrypted = Prpcrypt(self.crypto.key).encrypt(text, receive_id).decode()
        params = {"timestamp": str(int(time.time())), "nonce": "test-nonce"}
        params["msg_signature"] = SHA1().getSHA1(self.crypto.token, params["timestamp"], params["nonce"], encrypted)
        body = f"<xml><ToUserName>test-corp</ToUserName><Encrypt>{encrypted}</Encrypt></xml>"
        return params, body

    def test_valid_event_is_queued_and_acknowledged(self):
        params, body = self.encrypted_event()
        response = self.client.post("/callback/command", params=params, content=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"success")
        self.worker.submit.assert_called_once_with("event-token", "kf-test")

    def test_wrong_signature_or_enterprise_is_rejected(self):
        for wrong_id in (False, True):
            params, body = self.encrypted_event(receive_id="wrong" if wrong_id else "test-corp")
            if not wrong_id:
                params["msg_signature"] = "bad"
            self.assertEqual(self.client.post("/callback/command", params=params, content=body).status_code, 403)
        self.worker.submit.assert_not_called()

    def test_other_events_are_acknowledged_without_rag(self):
        params, body = self.encrypted_event(event="other_event")
        self.assertEqual(self.client.post("/callback/command", params=params, content=body).status_code, 200)
        self.worker.submit.assert_not_called()

    def test_queue_storage_failure_returns_retryable_response(self):
        params, body = self.encrypted_event()
        self.worker.submit.side_effect = OSError("disk failure")
        self.assertEqual(self.client.post("/callback/command", params=params, content=body).status_code, 503)

    def test_oversized_payload_is_rejected(self):
        params, _ = self.encrypted_event()
        self.assertEqual(self.client.post("/callback/command", params=params, content=b"x"*(256*1024+1)).status_code, 413)


class WecomPostAPITests(unittest.TestCase):
    def setUp(self):
        with patch("mildoc_chat.services.wecom_api.Config") as config:
            config.CORP_ID, config.APP_SECRET = "test-corp", "test-secret"
            self.api = WeComAPI()

    def response(self, data):
        response = Mock()
        response.json.return_value = data
        return response

    @patch("mildoc_chat.services.wecom_api.requests.post")
    def test_expired_server_token_refreshes_once(self, post):
        post.side_effect = [self.response({"errcode": 42001}), self.response({"errcode": 0, "msg_list": []})]
        with patch.object(self.api, "get_kf_access_token", side_effect=["old", "new"]):
            self.assertEqual(self.api.sync_kf_messages("event-token", "kf-test", "cursor")["errcode"], 0)
        self.assertEqual(post.call_args_list[0].kwargs["params"]["access_token"], "old")
        self.assertEqual(post.call_args_list[1].kwargs["params"]["access_token"], "new")

    @patch("mildoc_chat.services.wecom_api.requests.post")
    def test_oversized_message_id_is_rejected_locally(self, post):
        with self.assertRaisesRegex(ValueError, "32"):
            self.api.send_kf_text_message("customer", "kf-test", "回答", msgid="x"*33)
        post.assert_not_called()

    @patch("mildoc_chat.services.wecom_api.requests.post")
    def test_text_reply_targets_correct_session(self, post):
        post.return_value = self.response({"errcode": 0})
        with patch.object(self.api, "get_kf_access_token", return_value="test-token"):
            self.api.send_kf_text_message("customer", "kf-test", "回答", msgid="stable-id")
        self.assertEqual(post.call_args.kwargs["json"], {"touser": "customer", "open_kfid": "kf-test", "msgtype": "text", "text": {"content": "回答"}, "msgid": "stable-id"})

    @patch("mildoc_chat.services.wecom_api.requests.post")
    def test_post_exception_log_hides_token(self, post):
        post.side_effect = requests.ConnectionError("https://test/?access_token=secret-token")
        with patch.object(self.api, "get_kf_access_token", return_value="secret-token"):
            with self.assertLogs("mildoc_chat.services.wecom_api", level="ERROR") as logs:
                self.assertIsNone(self.api.sync_kf_messages("event-token", "kf-test"))
        self.assertNotIn("secret-token", " ".join(logs.output))


if __name__ == "__main__":
    unittest.main()

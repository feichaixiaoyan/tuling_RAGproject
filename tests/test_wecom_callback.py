"""使用模拟密钥测试微信回调协议；请求在本地 TestClient 内完成。"""

import base64
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from mildoc_chat.chat_app import create_app
from mildoc_chat.services.WXBizMsgCrypt import Prpcrypt, SHA1, WXBizMsgCrypt
from mildoc_chat.services.wecom_callback_service import create_callback_crypto


class WecomCallbackTests(unittest.TestCase):
    def setUp(self):
        self.key = base64.b64encode(bytes(range(32))).decode().rstrip("=")
        self.crypto = WXBizMsgCrypt("local-test-token", self.key, "local-test-corp")
        self.crypto_patch = patch(
            "mildoc_chat.chat_app.create_callback_crypto", return_value=self.crypto
        )
        self.crypto_patch.start()
        self.addCleanup(self.crypto_patch.stop)
        self.client = self.enterContext(TestClient(create_app(message_worker_factory=Mock)))

    def parameters(self, receive_id="local-test-corp", plaintext="local-echo-验证+/%="):
        encrypted = Prpcrypt(self.crypto.key).encrypt(plaintext, receive_id).decode()
        timestamp, nonce = "1700000000", "local-nonce"
        signature = SHA1().getSHA1(self.crypto.token, timestamp, nonce, encrypted)
        return {
            "msg_signature": signature,
            "timestamp": timestamp,
            "nonce": nonce,
            "echostr": encrypted,
        }

    def test_valid_challenge_returns_exact_plaintext(self):
        response = self.client.get("/callback/command", params=self.parameters())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, "local-echo-验证+/%=".encode())
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))

    def test_invalid_signature_is_rejected(self):
        params = self.parameters()
        params["msg_signature"] = "invalid-signature"
        self.assertEqual(self.client.get("/callback/command", params=params).status_code, 403)

    def test_wrong_enterprise_is_rejected(self):
        params = self.parameters(receive_id="different-enterprise")
        self.assertEqual(self.client.get("/callback/command", params=params).status_code, 403)

    def test_signed_malformed_ciphertext_is_rejected(self):
        params = self.parameters()
        params["echostr"] = "aW52YWxpZA=="
        params["msg_signature"] = SHA1().getSHA1(
            self.crypto.token, params["timestamp"], params["nonce"], params["echostr"]
        )
        self.assertEqual(self.client.get("/callback/command", params=params).status_code, 403)

    def test_missing_query_parameters_are_rejected(self):
        self.assertEqual(self.client.get("/callback/command").status_code, 422)

    def test_empty_query_parameter_is_rejected(self):
        params = self.parameters()
        params["nonce"] = ""
        self.assertEqual(self.client.get("/callback/command", params=params).status_code, 422)

    def test_health(self):
        self.assertEqual(self.client.get("/health").json(), {
            "status": "OK", "service": "mildoc_chat"
        })

    def test_missing_configuration_fails_at_initialization(self):
        with patch("mildoc_chat.services.wecom_callback_service.Config") as config:
            config.CORP_ID = config.TOKEN = config.ENCODING_AES_KEY = None
            with self.assertRaisesRegex(RuntimeError, "CORP_ID"):
                create_callback_crypto()


if __name__ == "__main__":
    unittest.main()

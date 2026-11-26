"""使用模拟微信响应验证凭证缓存和错误处理。"""

import unittest
from unittest.mock import Mock, patch

import requests

from mildoc_chat.services.wecom_api import WeComAPI


class WeComAPITests(unittest.TestCase):
    def setUp(self):
        with patch("mildoc_chat.services.wecom_api.Config") as config:
            config.CORP_ID = "test-corp"
            config.APP_SECRET = "test-secret"
            self.api = WeComAPI()

    @staticmethod
    def response(data):
        response = Mock()
        response.json.return_value = data
        return response

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_valid_token_is_cached(self, get):
        get.return_value = self.response({
            "errcode": 0, "access_token": "test-token", "expires_in": 7200
        })
        self.assertEqual(self.api.get_kf_access_token(), "test-token")
        self.assertEqual(self.api.get_kf_access_token(), "test-token")
        get.assert_called_once_with(
            "https://qyapi.weixin.qq.com/cgi-bin/gettoken",
            params={"corpid": "test-corp", "corpsecret": "test-secret"}, timeout=10
        )

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_expired_token_is_refreshed(self, get):
        get.side_effect = [
            self.response({"errcode": 0, "access_token": token, "expires_in": 7200})
            for token in ("first-token", "second-token")
        ]
        self.assertEqual(self.api.get_kf_access_token(), "first-token")
        self.api._kf_token_expires_at = 0
        self.assertEqual(self.api.get_kf_access_token(), "second-token")
        self.assertEqual(get.call_count, 2)

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_missing_secret_skips_request(self, get):
        self.api.app_secret = None
        with self.assertLogs("mildoc_chat.services.wecom_api", level="ERROR"):
            self.assertIsNone(self.api.get_kf_access_token())
        get.assert_not_called()

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_wechat_error_is_not_cached(self, get):
        get.return_value = self.response({"errcode": 40013, "errmsg": "invalid corpid"})
        with self.assertLogs("mildoc_chat.services.wecom_api", level="ERROR"):
            self.assertIsNone(self.api.get_kf_access_token())
            self.assertIsNone(self.api.get_kf_access_token())
        self.assertEqual(get.call_count, 2)
        self.assertIn("40013", self.api.last_error)

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_request_error_log_omits_secret(self, get):
        get.side_effect = requests.ConnectionError("https://test/?corpsecret=test-secret")
        with self.assertLogs("mildoc_chat.services.wecom_api", level="ERROR") as logs:
            self.assertIsNone(self.api.get_kf_access_token())
        self.assertNotIn("test-secret", " ".join(logs.output))

    @patch("mildoc_chat.services.wecom_api.requests.get")
    def test_invalid_payload_is_rejected(self, get):
        payloads = [
            {"errcode": 0},
            {"errcode": 0, "access_token": "test-token", "expires_in": 0},
            ["unexpected-list"],
        ]
        for data in payloads:
            with self.subTest(data=data):
                get.return_value = self.response(data)
                with self.assertLogs("mildoc_chat.services.wecom_api", level="ERROR"):
                    self.assertIsNone(self.api.get_kf_access_token())


if __name__ == "__main__":
    unittest.main()

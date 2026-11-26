"""使用模拟嵌入接口验证批次限制、顺序和失败时的完整性。"""

import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from mildoc_index.embedding import EmbeddingTool


class EmbeddingBatchTests(unittest.TestCase):
    def setUp(self):
        self.tool = EmbeddingTool.__new__(EmbeddingTool)
        self.tool.client = Mock()
        self.tool.model_name = "test-embedding"
        self.tool.dimension = "3"
        self.tool.batch_size = 20
        self.tool.client.embeddings.create.side_effect = self.response

    @staticmethod
    def response(**kwargs):
        return SimpleNamespace(data=[
            SimpleNamespace(index=i, embedding=[float(text.removeprefix("text-")), 0.0, 0.0])
            for i, text in enumerate(kwargs["input"])
        ])

    @staticmethod
    def texts(count):
        return [f"text-{i}" for i in range(count)]

    def test_large_input_batches_and_preserves_order(self):
        texts = self.texts(45)
        vectors = self.tool.get_embeddings(texts)
        self.assertEqual([len(call.kwargs["input"]) for call in self.tool.client.embeddings.create.call_args_list], [20, 20, 5])
        self.assertEqual(vectors, [[float(i), 0.0, 0.0] for i in range(45)])

    def test_exact_batch_limit_uses_one_request(self):
        self.assertEqual(len(self.tool.get_embeddings(self.texts(20))), 20)
        self.tool.client.embeddings.create.assert_called_once()

    def test_first_item_over_limit_uses_two_requests(self):
        self.assertEqual(len(self.tool.get_embeddings(self.texts(21))), 21)
        self.assertEqual([len(call.kwargs["input"]) for call in self.tool.client.embeddings.create.call_args_list], [20, 1])

    def test_smaller_configured_batches(self):
        self.tool.batch_size = 10
        self.assertEqual(len(self.tool.get_embeddings(self.texts(25))), 25)
        self.assertEqual([len(call.kwargs["input"]) for call in self.tool.client.embeddings.create.call_args_list], [10, 10, 5])

    def test_shuffled_response_uses_indices(self):
        def shuffled(**kwargs):
            response = self.response(**kwargs)
            response.data.reverse()
            return response
        self.tool.client.embeddings.create.side_effect = shuffled
        self.assertEqual(self.tool.get_embeddings(self.texts(3)), [[float(i), 0.0, 0.0] for i in range(3)])

    def test_failure_in_later_batch_returns_no_partial_vectors(self):
        def fail_second(**kwargs):
            if kwargs["input"][0] == "text-20":
                raise RuntimeError("simulated provider failure")
            return self.response(**kwargs)
        self.tool.client.embeddings.create.side_effect = fail_second
        with self.assertLogs("mildoc_index.embedding", level="ERROR"):
            self.assertEqual(self.tool.get_embeddings(self.texts(45)), [])
        self.assertEqual(self.tool.client.embeddings.create.call_count, 2)

    def test_dimension_checked_for_every_vector(self):
        def wrong_dimension(**kwargs):
            response = self.response(**kwargs)
            response.data[-1].embedding = [0.0]
            return response
        self.tool.client.embeddings.create.side_effect = wrong_dimension
        with self.assertLogs("mildoc_index.embedding", level="ERROR"):
            self.assertEqual(self.tool.get_embeddings(self.texts(3)), [])

    def test_duplicate_indices_rejected(self):
        def duplicate_index(**kwargs):
            response = self.response(**kwargs)
            response.data[-1].index = 0
            return response
        self.tool.client.embeddings.create.side_effect = duplicate_index
        with self.assertLogs("mildoc_index.embedding", level="ERROR"):
            self.assertEqual(self.tool.get_embeddings(self.texts(3)), [])

    def test_missing_vector_rejected(self):
        def missing(**kwargs):
            response = self.response(**kwargs)
            response.data.pop()
            return response
        self.tool.client.embeddings.create.side_effect = missing
        with self.assertLogs("mildoc_index.embedding", level="ERROR"):
            self.assertEqual(self.tool.get_embeddings(self.texts(3)), [])

    def test_blank_input_skips_request(self):
        for texts in ([], [" "]):
            with self.assertLogs("mildoc_index.embedding", level="ERROR"):
                self.assertEqual(self.tool.get_embeddings(texts), [])
        self.tool.client.embeddings.create.assert_not_called()

    def test_out_of_range_batch_setting_rejected(self):
        with patch.dict(os.environ, {"EMBEDDING_BATCH_SIZE": "21"}), patch("mildoc_index.embedding.OpenAI"):
            with self.assertRaisesRegex(ValueError, "1 至 20"):
                EmbeddingTool()


if __name__ == "__main__":
    unittest.main()

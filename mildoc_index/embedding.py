import os 
from dotenv import load_dotenv
import torch

from mildoc_index.logger.logger import setup_logging
from langchain_huggingface import HuggingFaceEmbeddings
load_dotenv()
logger=setup_logging(__name__)

class EmbeddingTool:
    def __init__(self) -> None:
        #使用API的方式
        """self.client=OpenAI(api_key=os.getenv("OPENAI_API_KEY"), base_url=os.getenv("OPENAI_BASE_URL"))
        self.model_name=os.getenv("EMBEDDING_MODEL")
        self.dimension=os.getenv("MILVUS_VECTOR_DIM")"""
        #使用本地向量模型 
        self.model_name=os.getenv("EMBEDDING_MODEL_NAME")
        self.model_path=os.getenv("EMBEDDING_MODEL")
        self.dimension=os.getenv("MILVUS_VECTOR_DIM")

        # 当前配置模型单次最多接收 20 条文本，可按需调小。
        self.batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))
        if not 1 <= self.batch_size <= 20:
            raise ValueError("EMBEDDING_BATCH_SIZE 应在 1 至 8 之间")


        if not all([self.model_name, self.model_path, self.dimension]):
                raise ValueError(
                    "Embedding 配置不完整，请检查 "
                    "EMBEDDING_MODEL_NAME、EMBEDDING_MODEL 和 MILVUS_VECTOR_DIM"
                )
        logger.info("EmbeddingTool 初始化成功，配置完整。")
        self.model=HuggingFaceEmbeddings(
            model_name=self.model_path,
            model_kwargs={
                "device": os.getenv("EMBEDDING_DEVICE"),
                "local_files_only": True,
                "model_kwargs": {"torch_dtype": torch.float16},
            },
            encode_kwargs={
                "batch_size": self.batch_size,
                "normalize_embeddings": True,
            },
        )
    #文本转向量
    def get_embeddings(self, texts: list[str]) -> list[list[float]]:
        """
        获取文本的向量表示。

        Args:
            texts (list[str]): 文本列表
        返回的响应示例：
                    {
            "data": [
                {
                "index": 0,
                "embedding": [0.12, -0.35, 0.08]
                }
            ],
            "model": "你的向量模型",
            "usage": {
                "prompt_tokens": 8,
                "total_tokens": 8
            }
            }
        Returns:
            list[list[float]]: 每个文本的向量表示。
        """
        #openai的embedding 不接受空文本向量
        if not texts or any(not text.strip() for text in texts):
            logger.error("输入文本列表为空或包含空字符串。")
            return []
        try:
            vectors:list[list[float]] = self.model.embed_documents(texts)
            dimension = int(self.dimension)

            if len(vectors) != len(texts):
                raise ValueError("文本数量与向量数量不一致")

            if any(len(vector) != dimension for vector in vectors):
                raise ValueError("向量维度与配置不一致")

            return vectors
        except Exception as e:
            logger.exception(f"获取向量表示时出错: {e}")
            return []

        
if __name__ == "__main__":
    embedding_tool = EmbeddingTool()

    texts = ["这是第一段测试文字。", "这是第二段测试文字。"]
    vectors = embedding_tool.get_embeddings(texts)

    print("输入文本数量：", len(texts))
    print("返回向量数量：", len(vectors))
    if vectors:
        print("每条向量的维度：", len(vectors[0]))
    
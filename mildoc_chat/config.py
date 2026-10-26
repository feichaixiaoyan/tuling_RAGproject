import os
from dotenv import load_dotenv

#项目当前所在目录
BASE_DIR=os.path.dirname(os.path.abspath(__file__))
#项目根目录
PROJECT_ROOT=os.path.dirname(BASE_DIR)

#加载milvus_index端的环境变量
INDEX_ENV=os.path.join(PROJECT_ROOT,"mildoc_index",".env")

load_dotenv(INDEX_ENV)

#加载mildoc_chat端的环境变量
CHAT_ENV=os.path.join(PROJECT_ROOT,"mildoc_chat",".env")

load_dotenv(CHAT_ENV)

class Config:
    # 回答模型配置
    LLM_MODEL_NAME=os.getenv("LLM_MODEL")
    LLM_API_KEY=os.getenv("OPENAI_API_KEY")
    LLM_BASE_URL=os.getenv("OPENAI_BASE_URL")
    # 嵌入模型配置
    EMBEDDING_MODEL_NAME=os.getenv("EMBEDDING_MODEL")
    EMBEDDING_API_KEY=os.getenv("OPENAI_API_KEY")
    EMBEDDING_BASE_URL=os.getenv("OPENAI_BASE_URL")
    EMBEDDING_VICTOR_DIM=int(os.getenv("MILVUS_VECTOR_DIM",0))
    # 向量数据库配置
    MILVUS_HOST=os.getenv("MILVUS_HOST")
    MILVUS_PORT=int(os.getenv("MILVUS_PORT",0))
    MILVUS_USER=os.getenv("MILVUS_USER")
    MILVUS_PASSWORD=os.getenv("MILVUS_PASSWORD")
    MILVUS_DB=os.getenv("MILVUS_DATABASE")
    MILVUS_COLLECTION=os.getenv("MILVUS_COLLECTION")


if __name__ == "__main__":
    print("回答模型：", Config.LLM_MODEL_NAME)
    print("API Key 是否已配置：", bool(Config.LLM_API_KEY))
    print("接口地址：", Config.LLM_BASE_URL)
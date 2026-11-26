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
    #使用本地的嵌入模型 
    EMBEDDING_MODEL=os.getenv("EMBEDDING_MODEL")
    EMBEDDING_DEVICE=os.getenv("EMBEDDING_DEVICE")
    EMBEDDING_BATCH_SIZE=int(os.getenv("EMBEDDING_BATCH_SIZE", "8"))
    # 重排模型配置
    RERANK_MODEL_NAME=os.getenv("RERANK_MODEL")
    RERANK_API_KEY=os.getenv("OPENAI_API_KEY")
    RERANK_BASE_URL=os.getenv("RERANK_BASE_URL")

    # 向量数据库配置
    MILVUS_HOST=os.getenv("MILVUS_HOST")
    MILVUS_PORT=int(os.getenv("MILVUS_PORT",0))
    MILVUS_USER=os.getenv("MILVUS_USER")
    MILVUS_PASSWORD=os.getenv("MILVUS_PASSWORD")
    MILVUS_DB=os.getenv("MILVUS_DATABASE")
    MILVUS_COLLECTION=os.getenv("MILVUS_COLLECTION")
    # 微信客服相关配置
    CORP_ID=os.getenv("CORP_ID")
    APP_SECRET=os.getenv("APP_SECRET")
    TOKEN=os.getenv("TOKEN") or os.getenv("Token")
    ENCODING_AES_KEY=os.getenv("ENCODING_AES_KEY") or os.getenv("EncodingAESKey")

    # 微信消息游标、去重记录和待处理事件
    DATABASE_PATH = os.getenv("WECHAT_DATABASE_PATH") or os.getenv("DATABASE_PATH") or os.path.join(BASE_DIR, "data", "wecom_state.sqlite3")
    ALLOW_EXTERNAL_MODEL_CALLS = os.getenv("WECHAT_ALLOW_EXTERNAL_MODEL_CALLS", "false").lower() == "true"
    # standalone: 微信客服独立后台；wecom: 企业微信会话管理
    WECHAT_ACCESS_MODE = os.getenv("WECHAT_ACCESS_MODE", "standalone").strip().lower()
    KF_MESSAGE_MAX_AGE_SECONDS = 600
    KF_MAX_REPLY_BYTES = 2048


if __name__ == "__main__":
    print("回答模型：", Config.LLM_MODEL_NAME)
    print("API Key 是否已配置：", bool(Config.LLM_API_KEY))
    print("接口地址：", Config.LLM_BASE_URL)
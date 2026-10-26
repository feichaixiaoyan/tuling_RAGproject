from langchain.chat_models import init_chat_model
from langchain.embeddings import init_embeddings
from langchain_core.embeddings import Embeddings
from mildoc_chat.config import Config
from mildoc_index.logger.logger import setup_logging
from langchain_openai import OpenAIEmbeddings
from langchain_milvus import Milvus
from typing import Any
logger=setup_logging(__name__)

class RAGService:
    # 初始化回答模型
    def __init__(self):
        self.llm=self.initialize_chat_model()
        self.embeddings=self.initialize_embedding_model()
        self.vector_store=self.initialize_milvus()
    def initialize_chat_model(self):
        if not all([Config.LLM_MODEL_NAME,Config.LLM_API_KEY,Config.LLM_BASE_URL]):
            logger.error("回答模型配置不完整")
            raise ValueError("回答模型配置不完整")


        llm=init_chat_model(
            model=f"openai:{Config.LLM_MODEL_NAME}",
            api_key=Config.LLM_API_KEY,
            base_url=Config.LLM_BASE_URL,
            temperature=0.6,
            max_retries=1,
            timeout=60,
        )
        logger.info("回答模型初始化完成")
        return llm
    def initialize_embedding_model(self)->Embeddings:
        if not all([Config.EMBEDDING_MODEL_NAME,Config.EMBEDDING_API_KEY,Config.EMBEDDING_BASE_URL]):
            logger.error("嵌入模型配置不完整")
            raise ValueError("嵌入模型配置不完整")

        embeddings=init_embeddings(
            model=f"openai:{Config.EMBEDDING_MODEL_NAME}",
            api_key=Config.EMBEDDING_API_KEY,
            base_url=Config.EMBEDDING_BASE_URL,
            dimensions=Config.EMBEDDING_VICTOR_DIM,
            check_embedding_ctx_length=False,
            request_timeout=60,
            max_retries=1,
            
        )
        logger.info(f"嵌入模型初始化完成:{Config.EMBEDDING_MODEL_NAME}")
        return embeddings

    def initialize_milvus(self)->Milvus:
        if not all([Config.MILVUS_HOST,Config.MILVUS_PORT,Config.MILVUS_USER,Config.MILVUS_PASSWORD,Config.MILVUS_DB,Config.MILVUS_COLLECTION]):
            logger.error("向量数据库配置不完整")
            raise ValueError("向量数据库配置不完整")
        URL = f"http://{Config.MILVUS_HOST}:{Config.MILVUS_PORT}"
        DB_name=Config.MILVUS_DB

        milvus=Milvus(
            embedding_function=self.embeddings,
            #存放你的向量数据库连接信息
            connection_args={
                "uri":URL,
                "db_name":DB_name,
                "user":Config.MILVUS_USER,
                "password":Config.MILVUS_PASSWORD,
                },
            collection_name=Config.MILVUS_COLLECTION,
            #三个字段
            primary_field="id",#每条记录的唯一编号，保存在 id 字段中
            text_field="content",#找到相关记录后，从 content 字段取出文本内容。
            vector_field="content_vector",#要进行匹配的话 在数据库当中的这个字段进行匹配
            search_params={
                "metric_type":"COSINE",
                "params":{
                    "nprobe":64, #这里和当时建立IVF索引时的nprobe呼应，否则会报错 根据问题向量，选择其中 64 个较相关的分组进行搜索
                }
            }
        )
        logger.info(f"向量数据库初始化完成,数据库名称:{DB_name},集合名称:{Config.MILVUS_COLLECTION}")
        return milvus


    def get_similar_documents(self,query:str,top_k:int=3)->list[dict[str,Any]]:
        """
        输入：
            query用户的问题。
            top_k 最多返回多少个相关文本块，默认 3 个。

        输出：
            包含文本内容、文件信息和相似度的字典列表。

        作用：
            自动将问题向量化，到 Milvus 检索，
            将检索结果整理成后续方便使用的数据格式。
        """
        if not query or not query.strip():  #query="     "这种场景
            raise ValueError("用户问题不能为空")

        if top_k<=0:
            raise ValueError("top_k 必须大于 0")

        try:
            docs=self.vector_store.similarity_search_with_score(
                query=query,
                k=top_k
            )
            results=[]
            for document,score in docs:
                results.append({
                    "content":document.page_content,
                    "metadata":document.metadata,
                    "similarity_score":float(score),
                    "doc_name":document.metadata.get("doc_name","未知文档"),
                    "doc_path_name":document.metadata.get("doc_path_name",""),
                    "doc_type":document.metadata.get("doc_type","unknown")
                })
            logger.info("检索到 %s 个相关文本块",len(results))
            return results
        except Exception:
            logger.exception("检索相关文本块失败")
            raise

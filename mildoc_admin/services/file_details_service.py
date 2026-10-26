from mildoc_index.milvus_api import MilvusAPI
from mildoc_admin.services.minio_service import get_minio_file_info
from functools import lru_cache

#将minio当中的信息 和milvus当中的信息整合到一起 
# 首次使用时连接并加载 Milvus，后续复用同一个 API 对象
@lru_cache(maxsize=1)
def get_milvus_api() -> MilvusAPI:
    """
    输入：无。
    输出：已经连接并加载集合的 MilvusAPI 对象。
    作用：供后台查询复用，避免每次请求都重新连接和加载。
    """
    api = MilvusAPI()
    api.load_collection()
    return api

def recoganize_file_minio_milvus(path:str,milvus_api:MilvusAPI)->dict:
    """
        整合到一个字典当中去
    """
    file_info=get_minio_file_info(file_path=path)
    
    file_info["indexed"]=False
    file_info["chunks"]=[]

    records=milvus_api.get_document_chunks(doc_path_name=path)
    if not records:
        return file_info

    file_info["indexed"]=True
    #每个文本块都保留了相同的原始文本信息 
    demo=records[0]
    file_info["doc_type"]=demo.get("doc_type","")
    file_info["indexed_md5"]=demo.get("doc_md5","")
    file_info["doc_length"]=demo.get("doc_length",0)
    file_info["embedding_model"]=demo.get("embedding_model","")

    for record in records:
        content=record["content"]
        file_info["chunks"].append(
            {
                "content":content,
                "length":len(content)
            }
        )
    return file_info

if __name__ == "__main__":
    api = MilvusAPI()
    api.load_collection()

    detail = recoganize_file_minio_milvus(
        path="Git讲义.pdf",
        milvus_api=api,
    )

    print("文件名：", detail["doc_name"])
    print("是否已入库：", detail["indexed"])
    print("本次查询的文本块数量：", len(detail["chunks"]))
    print("向量模型：", detail.get("embedding_model", "暂无"))



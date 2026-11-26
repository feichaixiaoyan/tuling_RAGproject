from typing import Any
import requests
from mildoc_chat.config import Config


def rerank_documents( query: str,candidates: list[dict[str,Any]],top_k: int = 3) -> list[dict[str,Any]]:
    """
    对候选文档进行重排，返回重排后的文档列表。
    返回的结果就是在原本候选文档的基础上，添加了一个字段rerank_score，用于表示重排后的分数。
    """
    if not candidates:
        return []  

    if not all([Config.RERANK_API_KEY,Config.RERANK_BASE_URL,Config.RERANK_MODEL_NAME]):
        raise ValueError("重排配置不完整")

    response=requests.post(Config.RERANK_BASE_URL,
                           headers={"Authorization":f"Bearer {Config.RERANK_API_KEY}"},
                           json={"model":Config.RERANK_MODEL_NAME,
                                 "input":{
                                    "query":query,
                                    "documents":[chunk["content"] for chunk in candidates]
                                 },
                            "parameters":{
                                "top_n":min(top_k,len(candidates)),
                            }
                                }
                                ,
                            timeout=(5,10))
    # 检查响应状态码
    response.raise_for_status()
    #解析响应体
    results=[]
    for result in response.json()["output"].get("results",[]):
        #取出原切片 然后存放一份 
        #只放index和score字段
        chunk=candidates[result["index"]].copy()
        chunk["rerank_score"]=result["relevance_score"]       
        results.append(chunk)

    return results




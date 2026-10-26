from pydantic import BaseModel

# 规定一条参考来源需要包含哪些信息
class SourceDocument(BaseModel):
    """说明这次回答参考了哪个文件、哪段内容。"""
    doc_name: str
    doc_path_name: str
    doc_type: str
    content_reference: str
    similarity_score: float | None = None

# 记录回答模型本次请求的 token 使用量
class TokenUsage(BaseModel):
    """记录回答模型本次请求的 token 使用量。"""
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int


#前两个是为第三个服务的 
# 规定一次完整问答返回的数据格式
class RAGResponse(BaseModel):
    """一次完整问答返回的数据格式。"""
    source_documents: list[SourceDocument]
    content: str
    token_usage: TokenUsage
    success: bool = True
    error_message: str | None = None

if __name__ == "__main__":
    # 手动构造测试数据，没有真正调用模型
    source = SourceDocument(
        doc_name="Git讲义.pdf",
        doc_path_name="Git讲义.pdf",
        doc_type="pdf",
        content_reference="Git 是一个分布式版本控制系统。",
        similarity_score=0.85
    )

    response = RAGResponse(
        content="Git 是一个分布式版本控制系统。",
        source_documents=[source],
        token_usage=TokenUsage(total_tokens=100, prompt_tokens=50, completion_tokens=50)
    )

    print(response.model_dump_json(indent=2))
from pydantic import BaseModel,Field

# 规定一条参考来源需要包含哪些信息
class SourceDocument(BaseModel):
    """说明这次回答参考了哪个文件、哪段内容。"""
    doc_name: str
    doc_path_name: str
    doc_type: str
    content_reference: str
    similarity_score: float | None = None
    page_number : int | None = None
    heading_path : list[str] = Field(default_factory=list)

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

class RAGRequest(BaseModel):
    """一次完整问答请求的数据格式。"""
    query: str = Field(min_length=1,description="用户的问题")    
    top_k: int = Field(ge=1,description="返回的参考来源数量",default=3)
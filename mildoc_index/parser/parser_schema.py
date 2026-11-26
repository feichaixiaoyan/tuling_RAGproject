from pydantic import BaseModel, Field
from typing import Literal

#每一个文档块的结构
class DocumentBlock(BaseModel):
    block_index:int=Field(ge=0,description="文档块的索引，从0开始")
    block_type:Literal["heading", "text", "table", "formula", "image"]
    content:str=Field(description="正文、表格、公式等内容")
    page_number:int=Field(ge=1,description="文档块所属的页面，从1开始")
    heading_path: list[str] = Field(
        default_factory=list,
        description="所属章节路径，例如：第一章、开户条件",
    )

#一份文件解析的结果 
class ParserDocument(BaseModel):
    parser_name:str=Field(description="解析器的名称")
    full_text:str=Field(description="整份文件提取出的完整文本")
    #每次不传的时候 创建一个空列表 
    blocks:list[DocumentBlock]=Field(default_factory=list,description="文档块列表")



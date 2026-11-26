from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from mildoc_index.parser.parser_schema import ParserDocument


class DocumentSplitter:
    """统一处理纯文本切分和带章节、页码的文档块切分。"""

    def __init__(self, chunk_size: int = 2048, chunk_overlap: int = 128):
        
        if chunk_size <= 0:
            raise ValueError("切片大小必须大于0")
        if chunk_overlap < 0:
            raise ValueError("重叠大小必须大于等于0")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.text_splitter = RecursiveCharacterTextSplitter(separators=["\n\n", "\n", "。", "！", "？", "，", " ", ""], 
                                                                    chunk_size=chunk_size,length_function=len, chunk_overlap=chunk_overlap)

    def split_text(self, text: str) -> list[str]:
        """按照长度切分文字"""
        if not text:
            return []
        documents = self.text_splitter.split_text(text)
        return documents

    def split_parser_document(self, parser_document: ParserDocument) -> list[Document]:
         """按照文档快来切分 也就是文档块的类型
            就三种：标题不切分 表格 直接保留 正文要切分 
         """                     
         chunks: list[Document] = []  
         for block in parser_document.blocks:
             #判断文档块的类型
             if block.block_type =="heading":
                continue  # 跳过标题块

             if not block.content.strip():
                continue  # 跳过空内容块

             if block.block_type=="table":
                #第一版的表格先完整保留不切分
                texts=[block.content]  # 表格内容作为一个整体处理
             else:
                #正文内容切分
                texts=self.text_splitter.split_text(block.content)

             for text in texts:
              chunks.append(
                  Document(page_content=text,
                            metadata={
                                "chunk_index": len(chunks),#表示切片在这片文档当中的编号
                                #所以，`chunk_index` 会在整篇文档中持续递增；遇到下一个文档块时继续编号。
                                "block_index": block.block_index,#表示文档快在整份文档当中的编号
                                "block_type": block.block_type,
                                "page_number": block.page_number,
                                "heading_path": block.heading_path.copy()
                            }))
         return chunks

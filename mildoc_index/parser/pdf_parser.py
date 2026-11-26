from PyPDF2 import PdfReader
from mildoc_index.parser.document_parser import DocumentParser
from io import BytesIO 
from mildoc_index.logger.logger import setup_logging
from mildoc_index.parser.parser_schema import ParserDocument,DocumentBlock

logger=setup_logging(__name__)  # 设置日志等级为 INFO
class PDFParser(DocumentParser):
    supported_content_types = {
        "application/pdf",
    }

    def parse(self, data: bytes) -> str:
        """
        解析 PDF 文件内容并返回文本。

        Args:
            data (bytes): PDF 文件内容的二进制数据。

        Returns:
            str: PDF 文件内容的文本表示。
        """
        return self.parse_document(data=data).full_text

    def supports(self, content_type: str) -> bool:
        """
        判断解析器是否支持处理给定的 PDF 文件类型。

        Args:
            content_type (str): PDF 文件的 MIME 类型。

        Returns:
            bool: 如果支持处理该文件类型，返回 True；否则返回 False。
        """
        return content_type in self.supported_content_types


    def parse_document(self, data: bytes) -> ParserDocument:
        """
        解析 PDF 文件内容并返回解析结果。

        Args:
            data (bytes): PDF 文件内容的二进制数据。

        Returns:
            ParserDocument: 包含解析结果的文档对象。
        """
        try:
            reader = PdfReader(BytesIO(data))
            blocks:list[DocumentBlock]=[]
            for page_number,page in enumerate(reader.pages,start=1):
                page_content=(page.extract_text() or "").strip()
                if not page_content:
                    logger.warning(f"页面 {page_number} 内容为空")
                    continue
                blocks.append(DocumentBlock(
                    block_index=len(blocks),
                    block_type="text",
                    content=page_content,
                    page_number=page_number,
                    heading_path=[]
                ))
            return ParserDocument(
                parser_name="PyPDF2",
                blocks=blocks,
                full_text="\n\n".join([block.content for block in blocks ]),
                )
        except Exception as error:
            logger.error("PDF 解析失败",error)
            raise 



       

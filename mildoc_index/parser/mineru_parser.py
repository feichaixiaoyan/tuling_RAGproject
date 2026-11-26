import os
from mildoc_index.mineru.mineru_api import MineruAPI
from mildoc_index.splitter.document_splitter import DocumentSplitter
from mildoc_index.parser.document_parser import DocumentParser
from mildoc_index.parser.parser_schema import ParserDocument
from mildoc_index.mineru.result_reader import read_parser_result   

class MineruParser(DocumentParser):
    def __init__(self):
        self.mineru_api = MineruAPI()
        self.document_splitter = DocumentSplitter()

    def supports(self, content_type: bytes) -> bool:
        return content_type == "application/pdf"

    def parse(self, data: bytes) -> str:
        return self.parse_document(data=data).full_text
    def parse_document(self, data: bytes,file_name:str="temp.pdf") -> ParserDocument:
        # Implementation for parsing with Mineru API
        api=self.mineru_api
        #1.申请一个上传地址
        upload_info=api.get_upload_url([file_name])
        batch_id=upload_info["batch_id"]

        #2.上传文件到云端mineru解析服务
        api.upload_bath_files(files_url=upload_info["file_urls"],files_data=[data])

        #3.获取解析结果
        results=api.wait_batch_result(batch_id=batch_id)
        if len(results)!=1:
            raise ValueError(f"解析结果数量不为1: {len(results)}")

        # 检查解析结果是否成功
        if results[0]["state"]!="done":
            raise ValueError(f"解析结果状态不是成功: {results[0]['state']}")
        
        #4.下载解析结果
        current_path=os.path.abspath(__file__)
        # 当前文件的所在目录
        parser_dir=os.path.dirname(current_path)
        index_dir=os.path.dirname(parser_dir)
        # 拼接最终保存路径
        save_path = os.path.join(
            index_dir,
            "mineru",
            "results",
            batch_id,
            "result_1.zip",
        )
        
        zip_url=results[0]["full_zip_url"]
        saved_path=api.dowload_result(full_zip_url=zip_url,save_path=save_path)
        return read_parser_result(saved_path)
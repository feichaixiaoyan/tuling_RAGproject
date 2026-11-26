import os
from dotenv import load_dotenv
from mildoc_index.mineru.result_reader import read_parser_result
from mildoc_index.splitter.document_splitter import DocumentSplitter
import requests
import zipfile
import time
load_dotenv()


class MineruAPI:
    #负责和云端mineru进行云端解析通信 
    """
        主题思想 
        1. 上传文件到云端mineru解析服务。获得文件上传链接。
        2. 调用get_upload_url方法，上传文件到云端mineru解析服务。
        3. 调用get_extract_results方法，获取文件解析结果。
    """
    def __init__(self) -> None:
        self.api_key=os.getenv("Mineru_API_KEY")
        self.api_url=os.getenv("Mineru_API_URL","https://mineru.net/api/v4")
        self.model=os.getenv("Mineru_API_MODEL","vlm")

        if not self.api_key:
            raise ValueError("Mineru_API_KEY 未设置")

    def get_upload_url(self, files_name:list[str] ) -> dict:
        """
        上传文件到云端mineru解析服务。
        """
        url = f"{self.api_url}/file-urls/batch"
        headers={
            "Authorization":f"Bearer {self.api_key}",
            "Content-Type":"application/json",
        }
        data={
            "files":[{"name":file,"is_ocr":True
                      } for file in files_name],
            "model_version":self.model,
            # "is_ocr":True,
            "enable_table":True,
            "enable_formula":True,
        }
        response=requests.post(url,headers=headers,json=data,timeout=(10,30))
        #检查HTTP的状态 
        response.raise_for_status()
        #读取返回的json数据
        result=response.json()
        if result.get("code")!=0:
            raise ValueError(f"Mineru API 错误：{result.get('msg','未知错误')}，状态码：{response.status_code}")

        #拿到批量id 和文件地址 
        batch_id:str=result.get("data").get("batch_id")
        file_urls:list[str]=result.get("data").get("file_urls")
        if not batch_id or not file_urls:
            raise ValueError("Mineru API 返回的批量id 或文件地址为空")
        if (
            not batch_id
            or not isinstance(file_urls, list)
            or len(file_urls) != len(files_name)
        ):
            raise ValueError("Mineru API 返回的批次ID或上传链接数量异常")
        
        return {
            "batch_id":batch_id,
            "file_urls":file_urls,
        }

    def upload_bath_files(self, files_data:list[bytes],files_url:list[str] ) -> int:
        """
        上传文件到云端mineru解析服务。
         返回：
        成功上传的文件数量
        """
        if not files_data or not files_url:
            raise ValueError("Mineru API 上传文件数据或上传链接为空")

        if len(files_data)!=len(files_url):
            raise ValueError("Mineru API 上传文件数据和上传链接数量不一致")

        upload_count=0
        #先配对 文件数据和上传链接
        for file_data,file_url in zip(files_data,files_url):
            response=requests.put(file_url,data=file_data,timeout=(10,120))
            #检查HTTP的状态 
            response.raise_for_status()
            upload_count+=1
        return upload_count

    #查看文件的解析状态 
    def get_batch_result(self,batch_id:str)->list[dict]:
         """
        查询一批文件的解析状态。

        输入：申请上传链接时返回的批次ID。
        输出：这一批中每个文件的状态及结果信息。
        """
         if not batch_id:
            raise ValueError("Mineru API 批次ID为空")  
         url= f"{self.api_url}/extract-results/batch/{batch_id}"
         headers={
            "Authorization":f"Bearer {self.api_key}",
        }
         response=requests.get(url,headers=headers,timeout=(10,30))
         #检查HTTP的状态 
         response.raise_for_status()
         #读取返回的json数据
         result=response.json()
         if result.get("code")!=0:
            raise ValueError(f"Mineru API 错误：{result.get('msg','未知错误')}，状态码：{response.status_code}")
         extract_results:list[dict]=result.get("data").get("extract_result",[])

         if not isinstance(extract_results, list):
            raise ValueError("Mineru 返回的文件结果列表异常")
         """
            这个extract_Results有三个字段 
            file_name: 文件名
            state: 解析状态
            full_zip_url: 解析结果下载地址
         """
         return extract_results
    def wait_batch_result(
            self,
            batch_id: str,
            timeout: float = 600,
            interval: float = 3,
        ) -> list[dict]:
            """定期查询，等待整批文件处理结束。"""
            if timeout <= 0 or interval <= 0:
                raise ValueError("等待时间和查询间隔需要大于 0")

            deadline = time.monotonic() + timeout

            while time.monotonic() < deadline:
                results = self.get_batch_result(batch_id)

                # 每个文件都处理结束后，交给调用方检查成功或失败
                if results and all(
                    item.get("state") in ("done", "failed")
                    for item in results
                ):
                    return results

                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(interval, remaining))

            raise TimeoutError(f"等待 MinerU 解析超时，批次：{batch_id}")
    def dowload_result(self, full_zip_url: str, save_path: str) -> str:
        """
        下载解析结果文件。
        输入：解析结果下载地址，保存路径。
        输出：保存的文件路径
        """
        if not full_zip_url:
            raise ValueError("Mineru API 下载链接为空")
        #读取保存路径，确保目录存在
        save_path=os.path.abspath(save_path)
        #创建目录，确保目录存在给后续open使用
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        temp_save_path=save_path+".tmp"
        response = requests.get(full_zip_url, stream=True, timeout=(10, 120))
        #检查HTTP的状态 如果发生错误会抛异常的 
        response.raise_for_status()
        with open(temp_save_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024*1024):
                f.write(chunk)

        if not zipfile.is_zipfile(temp_save_path):
            # 重命名临时文件到最终文件名
            raise ValueError(f"下载的文件不是zip格式，保存z路径：{temp_save_path}")
        os.replace(temp_save_path, save_path)
        return save_path

    
if __name__ == "__main__":

    api = MineruAPI()

    batch_id = input("请输入批次ID：").strip()
    file_results = api.get_batch_result(batch_id)

    output_dir = os.path.join(
        os.path.dirname(__file__),
        "results",
        batch_id,
    )

    for index, file_result in enumerate(file_results, start=1):
        file_name = file_result.get("file_name")
        state = file_result.get("state")

        print("文件：", file_name, "状态：", state)

        if state == "done":
            save_path = os.path.join(
                output_dir,
                f"result_{index}.zip",
            )

            # 沿用你当前的方法名 dowload_result。
            saved_path = api.dowload_result(
                full_zip_url=file_result.get("full_zip_url"),
                save_path=save_path,
            )

            print("下载完成：", saved_path)

            # 查看包内的 Markdown 和 JSON 文件名。
            # 将下载的 ZIP 转换为统一的文档对象
            document = read_parser_result(saved_path)
            splitter = DocumentSplitter()
            chunks = splitter.split_parser_document(document)

            print("切片数量：", len(chunks))

            for chunk in chunks[:3]:
                print("内容：", chunk.page_content)
                print("来源信息：", chunk.metadata)
            print("解析器：", document.parser_name)
            print("文档块数量：", len(document.blocks))

            # 查看前几个文档块
            for block in document.blocks[:3]:
                print(block.model_dump_json(indent=2))            

        elif state == "failed":
            print("失败原因：", file_result.get("err_msg"))
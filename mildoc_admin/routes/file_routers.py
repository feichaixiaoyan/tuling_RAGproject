from fastapi import APIRouter,Body
#fastapi的类型注解
from fastapi import Request,UploadFile,File,Form,Response
from fastapi.responses import JSONResponse,RedirectResponse
import os
from urllib.parse import quote
from mildoc_admin.routes.auth_routes import get_logged_in_username
from mildoc_admin.services.minio_service import (get_minio_files,
                                                 upload_minio_file,
                                                 create_minio_directory,
                                                 delete_minio_directory,
                                                 download_minio_file,
                                                 delete_minio_file
                                                 )
from mildoc_admin.services.file_details_service import recoganize_file_minio_milvus,get_milvus_api
from fastapi.templating import Jinja2Templates
from mildoc_admin.config.settings import BASE_DIR
from mildoc_index.logger.logger import setup_logging
logger=setup_logging(__name__)
router=APIRouter()
templpates=Jinja2Templates(
    directory=os.path.join(BASE_DIR,"templates")
)

#获取minio的文件列表 
#FastAPI → 路由 → MinIO 服务 → 返回 JSON
@router.get("/api/files") #返回的文件数据   
async def get_files(request:Request,path:str=""):
    """
        输入：
        request：当前浏览器请求，用于检查登录状态。
        path：需要查看的 MinIO 目录，默认查看根目录。

        输出：
        登录成功时返回 MinIO 文件列表。
        未登录时返回 401。
        读取失败时返回 500。

        作用： 把 get_minio_files() 包装成浏览器可以访问的接口
    """
    user_name=get_logged_in_username(request=request)
    if user_name is None:
        return JSONResponse(
            status_code=401,
            content={"error":"用户未登录"}
        )

    try:
        files=get_minio_files(path=path)
        return {"files":files}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error":f"获取minio文件列表失败{e}"}
        )

@router.get("/files",name="file_browser")
async def file_browser(requset:Request,path:str=""):
    """
    输入：
        request：当前浏览器请求，用于检查登录状态。
        path：当前正在浏览的 MinIO 目录。

    输出：
        未登录时跳转到登录页面；
        已登录时返回 file_browser.html 页面。

    作用：
        提供管理后台的文件浏览页面入口。
    """
    user_name=get_logged_in_username(request=requset)
    #如果未登录 跳转到登陆界面
    if user_name is None:
        return RedirectResponse(
            url="/login",
            status_code=303
        )
    return templpates.TemplateResponse(
        request=requset,#请求示例
        name="file_browser.html",
        context={
            "current_path":path,
            "username":user_name
        }

    )

# 接收多个上传文件，逐个保存到 MinIO，并汇总上传结果
@router.post("/api/upload")
def api_upload_files(
    request:Request,
    files:list[UploadFile]=File(None),#从请求体中提取上传文件
    path:str=Form(""),#从请求体中提取表单字段
):
    """
    输出：
        成功文件列表、失败文件列表，以及各自的数量。

    作用：
        接收上传请求，调用上传服务，并返回前端需要的结果。
    """
    #判断用户是否登录
    username=get_logged_in_username(request=request)
    if username is None:
        return JSONResponse(
            status_code=401,
            content={"error":"用户未登录"}
        )

    if not files or all( not file.filename for file in files):
        return JSONResponse(
            status_code=400,
            content={"error":"所有文件名为空 或者 文件不存在"}
        )

    upload_files=[]
    failed_files=[]
    for file in files:
        if file.filename is None:
            continue

        try:
            #移动到文件的开头位置
                    file.file.seek(0)
                    #这才是读取的内容
            
                    data=file.file.read()
                    result:dict=upload_minio_file(
                        file_name=file.filename,
                        data=data,
                        path=path,
                        content_type=file.content_type
                    )
                    upload_files.append(result)
        except Exception as e:
             failed_files.append(
                  {"filename":file.filename,
                   "error":str(e)
                   }
             )
             
    message=f"成功上传了{len(upload_files)}个文件"
    if failed_files:
        message += f"{len(failed_files)} 个文件上传失败"

    return {
        "success": len(upload_files) > 0,
        "uploaded_count": len(upload_files),
        "failed_count": len(failed_files),
        "uploaded_files": upload_files,
        "failed_files": failed_files,
        "message": message,
    }
#接受创建目录的请求 
@router.post("/api/create-directory")
def api_create_directory(request:Request,data:dict[str,str]=Body(...)):
    """
    输入：
    request：当前请求，用于检查登录状态。
    data：JSON 数据，包含目录名称 name 和当前路径 path。

    输出：
    成功时返回 success 和 message。
    失败时返回 success 和 error。
    """
    username=get_logged_in_username(request=request)
    if username is None:
        return JSONResponse(
            status_code=401,
            content={
                "success": False,
                "error": "用户未登录",
            },
        )
    try:
          create_minio_directory(name=data.get("name",""),path=data.get("path",""))
          return {
               "success":True,
               "message":"目录创建成功"
          }
    #名称为空、包含非法字符或者目录已经存在
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "error": str(e),
            },
        )
    except Exception as e:
         #minio连接的一些非人为因素错误
         return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "error": f"创建目录失败：{e}",
            },
        )

@router.delete("/api/delete-directory")
def api_delete_directory(request:Request,data:dict[str,str]=Body(...)):
     """
        输入：
        request：当前请求，用于检查登录状态。
        data：JSON 数据，其中 path 是需要删除的目录路径。

        输出：
        成功时返回 success 和 message。
        失败时返回 success 和 error。
     """
     username=get_logged_in_username(request=request)
     if username is None:
          return JSONResponse(
               status_code=401,
               content={"success":False,"error":"用户未登录"}
               
          )
     try:
          delete_minio_directory(path=data.get("path",""))
          return {
               "success":True,
               "message":"目录删除成功"
          }
     except FileNotFoundError as e:
        return JSONResponse(
                       status_code=404,
                       content={"success":False,"error":"目录不存在"}
                       
                  )
     #你的path值不合法
     except ValueError as e:
          return JSONResponse(
                         status_code=400,
                         content={"success":False,"error":f"路径不正确{str(e)}"}
                         
                    )
     except Exception as e:
          return JSONResponse(
                         status_code=500,
                         content={"success":False,"error":f"删除目录失败{str(e)}"}
                         
                    )

     
@router.get("/api/file/{file_path:path}/download")
def api_download_file(request:Request,file_path:str):
     """
     输入：
        request：当前请求，用于检查登录状态。
        file_path：需要下载的文件对象路径。

    输出：
        成功时返回文件二进制内容和下载响应头。
        失败时返回错误 JSON。

    作用：
        接收页面下载请求，让浏览器下载原始文件。
     """
     username=get_logged_in_username(request=request)
     if  username is None:
          return JSONResponse(
                         status_code=401,
                         content={"success":False,"error":"用户未登录"}
                    )

     try:
         file_data=download_minio_file(file_path=file_path)
         
         encoded_filename = quote(file_data["file_name"], safe="")
         return Response(
               content=file_data["data"],
               media_type=file_data["content_type"],
               headers={
                "Content-Disposition": (
                    f"attachment; filename*=UTF-8''{encoded_filename}"
                ),
                "Cache-Control": "no-cache",
            },
          )
     except FileNotFoundError as e:
          return JSONResponse(
               status_code=404,
               content={"error":str(e)}
          )
     except ValueError as e:
          return JSONResponse(
               status_code=400,
               content={"error":str(e)}
          )
     except Exception as e:
          return JSONResponse(
               status_code=500,
               content={"error":str(e)}
          )

@router.delete("/api/file/{file_path:path}/delete")
def api_delete_file(request:Request,file_path:str):
     """
     输入：
        request：当前请求，用于检查登录状态。
        file_path：需要删除的文件对象路径。
    """
     
     username=get_logged_in_username(request=request)
     if  username is None:
          return JSONResponse(
                         status_code=401,
                         content={"success":False,"error":"用户未登录"}
                    )
     #先删除minio当中的文件
     try:
          file_info=delete_minio_file(file_path=file_path)
     except FileNotFoundError as e:
          return JSONResponse(
               status_code=404,
               content={"success":False,"error":str(e)}
          )
     except ValueError as e:
          return JSONResponse(
               status_code=400,
               content={"success":False,"error":str(e)}
          )
     except Exception as e:
          return JSONResponse(
               status_code=500,
               content={"success":False,"error":str(e)}
          )
     message = f'文件“{file_info["file_name"]}”删除成功'
     #删除milvus当中的文件
     try:
          api=get_milvus_api()
          success=api.delete_existing_document(doc_path_name=file_path)
          if not success:
            logger.warning(
                    f"源文件已删除,向量清理失败{file_path}"
               )
            message += "，但向量数据清理失败，请检查日志"
     except Exception as e:
          logger.exception(f"删除文件失败{file_path}")
          message += "，但向量数据清理失败，请检查日志"
     return {
          "success":True,
          "message":message,
          "file_name":file_info["file_name"],
          "file_path":file_info["file_path"],
     }
          
# 查询原文件信息和索引片段，供文件详情页面展示
@router.get("/api/file/{file_path:path}")
def api_file_detail(request: Request, file_path: str):
    """
    输入：
        request：当前请求，用于检查登录状态。
        file_path：文件在 MinIO 中的完整对象路径。

    输出：
        包含文件信息、索引状态和文本块的 JSON 数据。

    作用：
        给文件详情页面提供展示数据。
    """
    username = get_logged_in_username(request=request)
    if username is None:
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "用户未登录"}
        )

    try:
        api = get_milvus_api()
        return recoganize_file_minio_milvus(
            path=file_path,
            milvus_api=api
        )
    except FileNotFoundError as e:
        return JSONResponse(
            status_code=404,
            content={"error": str(e)}
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content={"error": str(e)}
        )
    except Exception as e:
        logger.exception("查询文件详情失败：%s", file_path)
        return JSONResponse(
            status_code=500,
            content={"error": str(e)}
        )        
@router.get("/file/{file_path:path}")
def file_detail(request:Request,file_path:str):
     username=get_logged_in_username(request=request)
     if  username is None:
          return JSONResponse(
                         status_code=401,
                         content={"success":False,"error":"用户未登录"}
                    )
     return templpates.TemplateResponse(
          request=request,
          name="file_detail.html",
          context={
               "username":username,
               "file_path":file_path,
               
         }
     )

     
     

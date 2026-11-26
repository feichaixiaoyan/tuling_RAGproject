import requests

url = "https://httpbin.org/get"

response = requests.get(url, timeout=10)

print("对象类型：", type(response))
print("状态码：", response.status_code)
print("请求地址：", response.url)
print("响应内容：", response.text)
print("响应内容格式：", type(response.text))
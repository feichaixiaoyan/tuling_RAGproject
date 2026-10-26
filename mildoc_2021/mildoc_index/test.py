import os
import hashlib
from dotenv import load_dotenv

env_file = os.path.abspath(".env")
load_dotenv(env_file, override=True)

key = os.getenv("OPENAI_API_KEY", "")

print(".env 是否存在：", os.path.exists(env_file))
print("读取的 .env：", env_file)
print("Key 是否存在：", bool(key))
print("Key 长度：", len(key))
print("Key 指纹：", hashlib.sha256(key.encode()).hexdigest()[:12])
print("Base URL：", os.getenv("OPENAI_BASE_URL"))
print("模型：", os.getenv("ENBEDDING_MODEL"))
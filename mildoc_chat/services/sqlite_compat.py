"""优先使用标准库 SQLite；Windows 应用控制拦截时加载已验证的 PSF 组件。"""

import importlib
import importlib.util
import os
from pathlib import Path
import sys


def load_sqlite3():
    try:
        return importlib.import_module("sqlite3")
    except ImportError as original:
        native = Path(__file__).resolve().parents[1] / "data" / "sqlite_runtime"
        extension = native / "_sqlite3.pyd"
        if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or not extension.exists():
            raise RuntimeError("SQLite 组件加载失败，请检查 Python 环境或准备官方签名的兼容组件") from original

        dll_directory = os.add_dll_directory(str(native))
        try:
            spec = importlib.util.spec_from_file_location("_sqlite3", extension)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module._mildoc_dll_directory = dll_directory
            sys.modules["_sqlite3"] = module
            return importlib.import_module("sqlite3")
        except Exception:
            dll_directory.close()
            raise

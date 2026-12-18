# -*- coding: utf-8 -*-
"""
Cấu hình máy chủ và đường dẫn dự án BMFM
"""
import os
import sys

# Đảm bảo in tiếng Việt trên console Windows không bị lỗi bảng mã cp1252
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

PORT = int(os.environ.get("PORT", 8000))
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Cho phép ghi đè đường dẫn CSDL bằng biến môi trường BMFM_DB_FILE (dùng cho kiểm thử,
# tránh làm hỏng database.db thật).
DB_FILE = os.environ.get("BMFM_DB_FILE") or os.path.join(BASE_DIR, "database.db")
DB_PATH = DB_FILE
STATIC_DIR = os.path.join(BASE_DIR, "public")
PUBLIC_DIR = STATIC_DIR

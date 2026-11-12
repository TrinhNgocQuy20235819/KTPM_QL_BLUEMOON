# -*- coding: utf-8 -*-
"""
Các hàm tiện ích trợ giúp xử lý HTTP Request và Response
"""
import json
import mimetypes
import os
from backend.config import STATIC_DIR

def send_json(handler, data, status_code=200):
    """Trả về phản hồi định dạng JSON UTF-8 cho client"""
    handler.send_response(status_code)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.end_headers()
    handler.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))

def get_post_data(handler):
    """Đọc và giải mã dữ liệu JSON gửi lên từ client"""
    content_length = int(handler.headers.get('Content-Length', 0))
    if content_length > 0:
        body = handler.rfile.read(content_length)
        try:
            return json.loads(body.decode('utf-8'))
        except Exception:
            return {}
    return {}

def get_caller_role(handler, body=None):
    """Xác định vai trò của người gọi API từ Header HTTP hoặc Request Payload"""
    role = handler.headers.get('X-User-Role')
    if not role and body and isinstance(body, dict):
        role = body.get('caller_role') or body.get('user_role') or body.get('role')
    return (role or '').strip().upper()

def serve_static_file(handler, req_path):
    """Phục vụ file tĩnh (HTML, CSS, JS, ảnh) cho frontend"""
    if req_path in ('/', ''):
        req_path = '/index.html'

    clean_path = req_path.lstrip('/')
    file_path = os.path.join(STATIC_DIR, clean_path)

    if not os.path.isfile(file_path):
        handler.send_response(404)
        handler.send_header('Content-Type', 'text/html; charset=utf-8')
        handler.end_headers()
        handler.wfile.write(b"<h1>404 Not Found - Khong tim thay tep giao dien!</h1>")
        return

    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type:
        mime_type = 'application/octet-stream'

    handler.send_response(200)
    handler.send_header('Content-Type', mime_type)
    handler.send_header('Content-Length', str(os.path.getsize(file_path)))
    handler.end_headers()

    with open(file_path, 'rb') as f:
        handler.wfile.write(f.read())

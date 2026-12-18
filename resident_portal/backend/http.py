"""HTTP/JSON và static files, cùng origin với frontend cư dân."""

import hmac
import json
import logging
import mimetypes
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .auth import APIError, AuthService, SESSION_SECONDS
from .payments import confirm_payment, payment_preview
from .proposals import create_proposal, list_proposals
from .receipts import get_receipt, list_receipts
from .resident import list_bills, list_members, list_vehicles, update_contact

COOKIE_NAME = "bmfm_resident_session"
MAX_BODY_BYTES = 16_384
READ_SERVICES = {
    "/api/resident/members": list_members,
    "/api/resident/vehicles": list_vehicles,
    "/api/resident/bills": list_bills,
    "/api/resident/receipts": list_receipts,
    "/api/proposals": list_proposals,
}


class ResidentServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, database_path, frontend_dir):
        self.auth = AuthService(database_path)
        self.frontend_dir = Path(frontend_dir).resolve()
        super().__init__(address, ResidentHandler)


class ResidentHandler(BaseHTTPRequestHandler):
    server_version = "BlueMoonResident"

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https://img.vietqr.io; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        super().end_headers()

    def cookie_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            item = cookie.get(COOKIE_NAME)
            return item.value if item else None
        except CookieError:
            return None

    def session_cookie(self, token, *, clear=False):
        cookie = SimpleCookie()
        cookie[COOKIE_NAME] = token
        cookie[COOKIE_NAME]["httponly"] = True
        cookie[COOKIE_NAME]["samesite"] = "Strict"
        cookie[COOKIE_NAME]["path"] = "/"
        cookie[COOKIE_NAME]["max-age"] = 0 if clear else SESSION_SECONDS
        return cookie.output(header="").strip()

    def send_json(self, data, status=200, cookie=None):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def read_body(self):
        if self.headers.get("Transfer-Encoding"):
            raise APIError(400, "Định dạng request không được hỗ trợ.", "INVALID_BODY")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise APIError(400, "Độ dài dữ liệu không hợp lệ.", "INVALID_BODY") from None
        if not 0 < length <= MAX_BODY_BYTES:
            raise APIError(413 if length > MAX_BODY_BYTES else 400, "Dữ liệu gửi lên không hợp lệ hoặc quá lớn.", "INVALID_BODY")
        if self.headers.get_content_type() != "application/json":
            raise APIError(415, "Vui lòng gửi dữ liệu JSON.", "JSON_REQUIRED")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeError):
            raise APIError(400, "Dữ liệu JSON không hợp lệ.", "INVALID_JSON") from None
        if not isinstance(body, dict):
            raise APIError(400, "Dữ liệu JSON phải là một object.", "INVALID_JSON")
        return body

    def check_origin(self):
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.headers.get('Host', '')}":
            raise APIError(403, "Yêu cầu không đến từ cổng cư dân.", "INVALID_ORIGIN")
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise APIError(403, "Yêu cầu không đến từ cổng cư dân.", "INVALID_ORIGIN")

    def mutation_session(self, token):
        session = self.server.auth.current(token)
        csrf = self.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(csrf.encode("utf-8"), session["csrf_token"].encode("utf-8")):
            raise APIError(403, "Yêu cầu không hợp lệ. Vui lòng tải lại trang.", "INVALID_CSRF")
        return session

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def dispatch(self, method):
        try:
            path = urlsplit(self.path).path
            if path.startswith("/api/"):
                self.api(method, path)
            elif method == "GET":
                self.static(path)
            else:
                raise APIError(404, "Không tìm thấy chức năng này.", "NOT_FOUND")
        except APIError as error:
            self.send_json({"success": False, "message": str(error), "code": error.code, "error_code": error.code}, error.status,
                           self.session_cookie("", clear=True) if error.code in ("UNAUTHENTICATED", "SESSION_EXPIRED") else None)
        except Exception:
            logging.exception("Lỗi khi xử lý request cư dân")
            self.send_json({"success": False, "message": "Không thể xử lý lúc này. Vui lòng thử lại.",
                            "code": "SERVER_ERROR", "error_code": "SERVER_ERROR"}, 500)

    def api(self, method, path):
        token = self.cookie_token()
        if method == "POST":
            self.check_origin()
        if method == "POST" and path == "/api/auth/login":
            token = self.server.auth.login(self.read_body(), self.client_address[0], token)
            self.send_json({"success": True, "data": self.server.auth.current(token)}, cookie=self.session_cookie(token))
        elif method == "GET" and path == "/api/auth/me":
            # Không nhận ma_ho từ query: tài khoản trong phiên quyết định căn hộ.
            self.send_json({"success": True, "data": self.server.auth.current(token)})
        elif method == "POST" and path == "/api/auth/logout":
            self.read_body()
            self.mutation_session(token)
            self.server.auth.logout(token)
            self.send_json({"success": True, "message": "Đã đăng xuất."}, cookie=self.session_cookie("", clear=True))
        elif method == "POST" and path == "/api/resident/apartment":
            body = self.read_body()
            session = self.mutation_session(token)
            apartment = update_contact(self.server.auth.database_path, session["user"]["ma_tk"], body)
            self.send_json({"success": True, "data": apartment})
        elif method == "GET" and path in READ_SERVICES:
            session = self.server.auth.current(token)
            data = READ_SERVICES[path](self.server.auth.database_path, session["user"]["ma_tk"])
            self.send_json({"success": True, "data": data})
        elif method == "POST" and path in ("/api/resident/members", "/api/resident/vehicles", "/api/proposals/review"):
            self.mutation_session(token)
            self.read_body()
            raise APIError(403, "Cư dân chỉ được gửi yêu cầu qua /api/proposals. Việc duyệt và cập nhật dữ liệu thuộc BQL.", "FORBIDDEN")
        elif method == "GET" and path.startswith("/api/resident/receipts/"):
            session = self.server.auth.current(token)
            data = get_receipt(self.server.auth.database_path, session["user"]["ma_tk"], unquote(path.removeprefix("/api/resident/receipts/")))
            self.send_json({"success": True, "data": data})
        elif method == "POST" and path == "/api/proposals":
            session = self.mutation_session(token)
            proposal = create_proposal(self.server.auth.database_path, session["user"]["ma_tk"], self.read_body())
            self.send_json({"success": True, "data": proposal}, 201)
        elif method == "POST" and path == "/api/resident/payment-preview":
            body = self.read_body()
            session = self.mutation_session(token)
            preview = payment_preview(self.server.auth.database_path, session["user"]["ma_tk"], body)
            self.send_json({"success": True, "data": preview})
        elif method == "POST" and path == "/api/resident/pay-online":
            body = self.read_body()
            session = self.mutation_session(token)
            result = confirm_payment(self.server.auth.database_path, session["user"], body)
            self.send_json({"success": True, "data": result}, 200 if result["already_processed"] else 201)
        else:
            raise APIError(404, "Không tìm thấy API này.", "NOT_FOUND")

    def static(self, path):
        clean = unquote(path)
        if "\\" in clean or "\x00" in clean:
            raise APIError(404, "Không tìm thấy trang.", "NOT_FOUND")
        target = (self.server.frontend_dir / ("index.html" if clean == "/" else clean.lstrip("/"))).resolve()
        if (not target.is_relative_to(self.server.frontend_dir) or not target.is_file()
                or any(part.startswith(".") for part in target.relative_to(self.server.frontend_dir).parts)):
            raise APIError(404, "Không tìm thấy trang.", "NOT_FOUND")
        payload = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "image/svg+xml"):
            content_type += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

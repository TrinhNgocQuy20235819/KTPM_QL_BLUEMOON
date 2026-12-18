"""Cư dân gửi khai báo/kiến nghị; BQL xử lý và cập nhật dữ liệu chính thức."""

from datetime import datetime, timedelta, timezone

from .auth import APIError
from .database import connect
from .resident import linked_apartment, validate_member, validate_vehicle

PROPOSAL_TYPES = ("SUA_CHUA", "AN_NINH", "VE_SINH", "THU_PHI", "TIEN_ICH", "KHAC")


def proposal_content(body):
    """Chuẩn hóa khai báo thành nội dung BQL có thể đọc, không ghi sổ cư dân/xe."""
    declaration = body.get("loai_khai_bao")
    if declaration is not None:
        if set(body) != {"loai_khai_bao", "du_lieu"} or not isinstance(body["du_lieu"], dict):
            raise APIError(400, "Thông tin khai báo không hợp lệ.", "INVALID_FIELDS")
        if declaration == "NHAN_KHAU":
            data = validate_member(body["du_lieu"])
            gender = {"NAM": "Nam", "NU": "Nữ", "KHAC": "Khác"}[data["gioi_tinh"]]
            content = (f'Họ tên: {data["ho_ten"]}\nNgày sinh: {data["ngay_sinh"]}\n'
                       f'Giới tính: {gender}\nQuan hệ với chủ hộ: {data["quan_he_chu_ho"]}\n'
                       f'CCCD: {data["so_cccd"] or "Chưa cung cấp"}\n'
                       f'Số điện thoại: {data["so_dien_thoai"] or "Chưa cung cấp"}')
            return f'Khai báo thành viên: {data["ho_ten"]}', "KHAC", content, data["so_cccd"], None
        if declaration == "PHUONG_TIEN":
            data, plate = validate_vehicle(body["du_lieu"])
            vehicle_type = {"XE_MAY": "Xe máy", "O_TO": "Ô tô", "XE_DAP_DIEN": "Xe đạp điện"}[data["loai_xe"]]
            content = (f'Loại xe: {vehicle_type}\nBiển số: {data["bien_so"]}\n'
                       f'Tên / Nhãn hiệu xe: {data["ten_xe"] or "Chưa cung cấp"}')
            return f'Đăng ký gửi xe: {data["bien_so"]}', "KHAC", content, None, plate
        raise APIError(400, "Loại khai báo không hợp lệ.", "INVALID_DECLARATION_TYPE")

    fields = {"tieu_de", "loai_yeu_cau", "noi_dung"}
    if set(body) != fields or any(not isinstance(body[key], str) for key in fields):
        raise APIError(400, "Thông tin yêu cầu không hợp lệ.", "INVALID_FIELDS")
    title, category, content = (body[key].strip() for key in ("tieu_de", "loai_yeu_cau", "noi_dung"))
    if not 1 <= len(title) <= 200:
        raise APIError(400, "Tiêu đề cần có từ 1 đến 200 ký tự.", "INVALID_TITLE")
    if category not in PROPOSAL_TYPES:
        raise APIError(400, "Vui lòng chọn loại yêu cầu hợp lệ.", "INVALID_PROPOSAL_TYPE")
    if not 1 <= len(content) <= 4000:
        raise APIError(400, "Nội dung cần có từ 1 đến 4000 ký tự.", "INVALID_CONTENT")
    return title, category, content, None, None


def list_proposals(database_path, user_id):
    conn = connect(database_path)
    try:
        conn.execute("BEGIN")
        apartment = linked_apartment(conn, user_id)
        return [dict(row) for row in conn.execute("""
            SELECT * FROM YEU_CAU_KIEN_NGHI WHERE ma_ho = ? ORDER BY ma_yc DESC
        """, (apartment["ma_ho"],)).fetchall()]
    finally:
        conn.close()


def create_proposal(database_path, user_id, body):
    title, category, content, cccd, plate = proposal_content(body)
    conn = connect(database_path)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            apartment = linked_apartment(conn, user_id)
            if cccd and conn.execute("SELECT 1 FROM NHAN_KHAU WHERE so_cccd = ?", (cccd,)).fetchone():
                raise APIError(409, "CCCD đã được đăng ký trong hệ thống.", "DUPLICATE_CCCD")
            if plate and conn.execute("SELECT 1 FROM PHUONG_TIEN WHERE bien_so_chuan = ?", (plate,)).fetchone():
                raise APIError(409, "Biển số này đã được đăng ký trong hệ thống.", "DUPLICATE_PLATE")
            duplicate = conn.execute("""
                SELECT ma_yc FROM YEU_CAU_KIEN_NGHI
                WHERE ma_ho = ? AND tieu_de = ? AND loai_yeu_cau = ? AND noi_dung = ?
                  AND trang_thai IN ('CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY') LIMIT 1
            """, (apartment["ma_ho"], title, category, content)).fetchone()
            if duplicate:
                raise APIError(409, f'Yêu cầu #{duplicate["ma_yc"]} có cùng nội dung đang chờ xử lý.', "DUPLICATE_PROPOSAL")
            sender = conn.execute("SELECT ho_ten FROM NGUOI_DUNG WHERE ma_tk = ?", (user_id,)).fetchone()["ho_ten"]
            sent_at = datetime.now(timezone(timedelta(hours=7))).isoformat(timespec="seconds")
            cursor = conn.execute("""
                INSERT INTO YEU_CAU_KIEN_NGHI
                    (ma_ho, tieu_de, loai_yeu_cau, noi_dung, ngay_gui, nguoi_gui, trang_thai)
                VALUES (?, ?, ?, ?, ?, ?, 'CHO_DUYET')
            """, (apartment["ma_ho"], title, category, content, sent_at, sender))
            return dict(conn.execute("SELECT * FROM YEU_CAU_KIEN_NGHI WHERE ma_yc = ?", (cursor.lastrowid,)).fetchone())
    finally:
        conn.close()

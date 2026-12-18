"""Lịch sử và chi tiết biên lai chỉ thuộc căn hộ trong phiên đăng nhập."""

from .auth import APIError
from .database import connect
from .resident import linked_apartment

RECEIPT_QUERY = """
    SELECT p.*, h.so_can_ho, k.ten_khoan_thu, d.ma_dot, d.ten_dot, d.thang_nam
    FROM PHIEU_THU p JOIN CHI_TIET_THU c ON c.ma_ct = p.ma_ct
    JOIN HO_KHAU h ON h.ma_ho = c.ma_ho
    JOIN KHOAN_THU k ON k.ma_kt = c.ma_kt JOIN DOT_THU d ON d.ma_dot = c.ma_dot
    WHERE c.ma_ho = ?
"""


def money_in_words(amount):
    digits = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")

    def group_words(value, full):
        hundred, rest = divmod(value, 100)
        ten, unit = divmod(rest, 10)
        words = [digits[hundred], "trăm"] if hundred or full else []
        if ten > 1:
            words += [digits[ten], "mươi"]
        elif ten == 1:
            words += ["mười"]
        elif unit and words:
            words += ["lẻ"]
        if unit:
            words += ["mốt" if unit == 1 and ten > 1 else "lăm" if unit == 5 and ten else digits[unit]]
        return " ".join(words)

    if amount == 0:
        return "Không đồng"
    groups = []
    while amount:
        amount, part = divmod(amount, 1000)
        groups.append(part)
    scales = ("", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ", "tỷ tỷ")
    words = []
    for index in range(len(groups) - 1, -1, -1):
        if groups[index]:
            words.extend([group_words(groups[index], bool(words) and groups[index] < 100), scales[index]])
    result = " ".join(word for word in words if word) + " đồng"
    return result[0].upper() + result[1:]


def receipt_data(row, *, detail=False):
    data = dict(row)
    data["mo_phong"] = (data["phuong_thuc"] == "MO_PHONG" or data["ma_phieu"].startswith("PT-DEMO-")
                        or (data["ghi_chu"] or "").startswith("MÔ PHỎNG"))
    data["so_tien_chinh_xac"] = str(data["so_tien"])
    if detail:
        data["so_tien_bang_chu"] = money_in_words(data["so_tien"])
    return data


def list_receipts(database_path, user_id):
    conn = connect(database_path)
    try:
        conn.execute("BEGIN")
        apartment = linked_apartment(conn, user_id)
        rows = conn.execute(RECEIPT_QUERY + " ORDER BY datetime(p.ngay_nop) DESC, p.ma_phieu DESC", (apartment["ma_ho"],)).fetchall()
        items = [receipt_data(row) for row in rows]
        periods = {item["ma_dot"]: {"ma_dot": item["ma_dot"], "ten_dot": item["ten_dot"], "thang_nam": item["thang_nam"]}
                   for item in items}
        return {"items": items, "periods": sorted(periods.values(), key=lambda period: period["thang_nam"], reverse=True)}
    finally:
        conn.close()


def get_receipt(database_path, user_id, receipt_id):
    conn = connect(database_path)
    try:
        conn.execute("BEGIN")
        apartment = linked_apartment(conn, user_id)
        row = conn.execute(RECEIPT_QUERY + " AND p.ma_phieu = ?", (apartment["ma_ho"], receipt_id)).fetchone()
        if not row:
            raise APIError(404, "Không tìm thấy phiếu thu của căn hộ.", "RECEIPT_NOT_FOUND")
        return receipt_data(row, detail=True)
    finally:
        conn.close()

/**
 * ====================================================================
 * DỰ ÁN QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
 * File: api.js
 * Mô tả: Lớp giao tiếp HTTP RESTful API giữa Frontend và Backend Python
 *        Tự động đính kèm Bearer Token xác thực phiên và X-User-Role.
 * ====================================================================
 */

const API_BASE = '';

/**
 * Hàm bọc Fetch API chuẩn, tự động đính kèm Header Authorization: Bearer <token>
 * và xử lý lỗi HTTP trả về từ Server.
 */
async function apiRequest(endpoint, options = {}) {
    let currentRole = 'KE_TOAN';
    let token = '';
    try {
        if (typeof state !== 'undefined' && state.currentUser) {
            currentRole = state.currentUser.vai_tro || state.currentUser.role || 'KE_TOAN';
        } else {
            const saved = localStorage.getItem('bmfm_user');
            if (saved) {
                const parsed = JSON.parse(saved);
                currentRole = parsed.vai_tro || parsed.role || 'KE_TOAN';
            }
        }
        token = localStorage.getItem('bmfm_token') || '';
    } catch (e) {}

    const defaultHeaders = {
        'Content-Type': 'application/json',
        'X-User-Role': currentRole
    };
    if (token) {
        defaultHeaders['Authorization'] = `Bearer ${token}`;
    }

    const config = {
        ...options,
        headers: {
            ...defaultHeaders,
            ...(options.headers || {})
        }
    };

    try {
        const response = await fetch(`${API_BASE}${endpoint}`, config);
        const data = await response.json();
        if (!response.ok || data.success === false) {
            const err = new Error(data.message || `Lỗi máy chủ HTTP ${response.status}`);
            err.status = response.status;
            err.error_code = data.error_code;
            throw err;
        }
        return data;
    } catch (error) {
        console.error(`[API Error] ${endpoint}:`, error);
        throw error;
    }
}

/**
 * Đối tượng API gom nhóm toàn bộ 14 Use-Case chuẩn Mục 5.3 Đặc tả SRS
 */
const API = {
    // UC01: Đăng nhập & Đăng ký Chủ hộ (BR-01, BR-02, BR-16)
    auth: {
        login: (username, password) => apiRequest('/api/auth/login', {
            method: 'POST',
            body: JSON.stringify({ username, password })
        }),
        register: (data) => apiRequest('/api/auth/register', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        me: () => apiRequest('/api/auth/me'),
        logout: () => apiRequest('/api/auth/logout', { method: 'POST' })
    },

    // UC02: Quản lý Hộ khẩu / Căn hộ (Chỉ BAN_QUAN_LY thêm/sửa/xóa)
    apartments: {
        getPublic: () => apiRequest('/api/apartments/public'),
        getAll: () => apiRequest('/api/apartments'),
        create: (data) => apiRequest('/api/apartments', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        update: (id, data) => apiRequest(`/api/apartments/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        delete: (id) => apiRequest(`/api/apartments/${id}`, {
            method: 'DELETE'
        })
    },

    // UC03: Quản lý Nhân khẩu / Cư dân (Chỉ BAN_QUAN_LY thêm/sửa/xóa)
    residents: {
        getAll: (maHo = '') => apiRequest(`/api/residents${maHo ? `?ma_ho=${maHo}` : ''}`),
        create: (data) => apiRequest('/api/residents', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        update: (id, data) => apiRequest(`/api/residents/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        delete: (id) => apiRequest(`/api/residents/${id}`, {
            method: 'DELETE'
        })
    },

    // UC04: Quản lý Tạm trú / Tạm vắng (Chỉ BAN_QUAN_LY thêm/sửa/xóa)
    temporary: {
        getAll: () => apiRequest('/api/temporary-residence'),
        create: (data) => apiRequest('/api/temporary-residence', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        update: (id, data) => apiRequest(`/api/temporary-residence/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        delete: (id) => apiRequest(`/api/temporary-residence/${id}`, {
            method: 'DELETE'
        })
    },

    // UC05: Quản lý Phương tiện gửi xe (Chỉ BAN_QUAN_LY thêm/sửa/xóa)
    vehicles: {
        getAll: () => apiRequest('/api/vehicles'),
        create: (data) => apiRequest('/api/vehicles', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        update: (id, data) => apiRequest(`/api/vehicles/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        delete: (id) => apiRequest(`/api/vehicles/${id}`, {
            method: 'DELETE'
        })
    },

    // UC06: Quản lý Danh mục Khoản thu & Đơn giá động (Chỉ BAN_QUAN_LY thêm/sửa/xóa)
    fees: {
        getAll: () => apiRequest('/api/fees'),
        create: (data) => apiRequest('/api/fees', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        update: (id, data) => apiRequest(`/api/fees/${id}`, {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        delete: (id) => apiRequest(`/api/fees/${id}`, {
            method: 'DELETE'
        })
    },

    // UC07: Lập đợt thu phí định kỳ & Tính phí tự động (CR-003)
    periods: {
        getAll: () => apiRequest('/api/periods'),
        create: (data) => apiRequest('/api/periods', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        getDetails: (maDot) => apiRequest(`/api/periods/${maDot}/details`),
        toggleLock: (maDot) => apiRequest(`/api/periods/${maDot}/toggle-lock`, {
            method: 'PUT'
        })
    },

    // UC08: Nhập hóa đơn Điện, Nước thu hộ (BR-09)
    utility: {
        save: (data) => apiRequest('/api/utility-bills', {
            method: 'PUT',
            body: JSON.stringify(data)
        })
    },

    // UC09: Tra cứu công nợ, Thu phí tại quầy & Xuất biên lai in laser
    collection: {
        getDebt: (soCanHo) => apiRequest(`/api/household-debt?so_can_ho=${encodeURIComponent(soCanHo)}`),
        collect: (data) => apiRequest('/api/collect-fee', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        getReceipts: () => apiRequest('/api/receipts')
    },

    // UC10: Thống kê báo cáo & Biểu đồ doanh thu
    statistics: {
        getOverview: () => apiRequest('/api/statistics')
    },

    // UC11: Quản lý tài khoản, Phê duyệt Chủ hộ & Phân quyền (RBAC)
    users: {
        getAll: () => apiRequest('/api/users'),
        create: (data) => apiRequest('/api/users', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        approve: (id) => apiRequest(`/api/users/${id}/approve`, {
            method: 'PUT'
        }),
        reject: (id) => apiRequest(`/api/users/${id}/reject`, {
            method: 'DELETE'
        }),
        toggleStatus: (id) => apiRequest(`/api/users/${id}/toggle`, {
            method: 'PUT'
        })
    },

    // UC12: Sao lưu & Phục hồi CSDL 2 giai đoạn (Two-Phase Atomic Restore)
    system: {
        backup: () => apiRequest('/api/backup'),
        restore: (backupJson) => apiRequest('/api/restore', {
            method: 'POST',
            body: JSON.stringify(backupJson)
        })
    },

    // UC13: Cổng thông tin dành cho Cư dân & Thanh toán Online VietQR
    resident: {
        getPortal: (maHo = '') => apiRequest(`/api/resident/portal${maHo ? `?ma_ho=${maHo}` : ''}`),
        payOnline: (data) => apiRequest('/api/resident/pay-online', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        updateApartment: (data) => apiRequest('/api/resident/apartment', {
            method: 'PUT',
            body: JSON.stringify(data)
        }),
        addMember: (data) => apiRequest('/api/resident/members', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        addVehicle: (data) => apiRequest('/api/resident/vehicles', {
            method: 'POST',
            body: JSON.stringify(data)
        })
    },

    // UC14: Yêu cầu & Đề xuất kiến nghị của Cư dân gửi Ban Quản Lý
    proposals: {
        getAll: (maHo = null) => apiRequest(`/api/proposals${maHo ? `?ma_ho=${maHo}` : ''}`),
        create: (data) => apiRequest('/api/proposals', {
            method: 'POST',
            body: JSON.stringify(data)
        }),
        review: (data) => apiRequest('/api/proposals/review', {
            method: 'POST',
            body: JSON.stringify(data)
        })
    }
};

/** Giao tiếp cùng origin; phiên nằm trong cookie HttpOnly, không lưu localStorage. */
export class APIError extends Error {
  constructor(message, status = 0, code = '') {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request(path, { body, csrfToken, ...options } = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15000);
  try {
    const response = await fetch(path, {
      ...options,
      credentials: 'same-origin',
      signal: controller.signal,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
    const result = await response.json();
    if (!response.ok) throw new APIError(result.message || 'Không thể xử lý yêu cầu.', response.status, result.error_code || result.code);
    return result.data ?? result;
  } catch (error) {
    if (error instanceof APIError) throw error;
    throw new APIError(error.name === 'AbortError'
      ? 'Kết nối đang chậm. Vui lòng thử lại.'
      : 'Không kết nối được máy chủ. Vui lòng kiểm tra kết nối và thử lại.');
  } finally {
    clearTimeout(timeout);
  }
}

export const authAPI = {
  login: (username, password) => request('/api/auth/login', { method: 'POST', body: { username, password } }),
  me: () => request('/api/auth/me'),
  logout: csrfToken => request('/api/auth/logout', { method: 'POST', body: {}, csrfToken }),
};

export const residentAPI = {
  paymentPreview: (body, csrfToken) => request('/api/resident/payment-preview', {
    method: 'POST', body, csrfToken,
  }),
  payOnline: (preview, csrfToken) => request('/api/resident/pay-online', {
    method: 'POST', body: { ma_giao_dich: preview.ma_giao_dich, phan_bo: preview.phan_bo }, csrfToken,
  }),
  getBills: () => request('/api/resident/bills'),
  getReceipts: () => request('/api/resident/receipts'),
  getReceipt: receiptId => request(`/api/resident/receipts/${encodeURIComponent(receiptId)}`),
  getVehicles: () => request('/api/resident/vehicles'),
  requestVehicle: (data, csrfToken) => request('/api/proposals', {
    method: 'POST', body: { loai_khai_bao: 'PHUONG_TIEN', du_lieu: data }, csrfToken,
  }),
  getMembers: () => request('/api/resident/members'),
  requestMember: (data, csrfToken) => request('/api/proposals', {
    method: 'POST', body: { loai_khai_bao: 'NHAN_KHAU', du_lieu: data }, csrfToken,
  }),
  getProposals: () => request('/api/proposals'),
  createProposal: (data, csrfToken) => request('/api/proposals', {
    method: 'POST', body: data, csrfToken,
  }),
  updateContact: (phone, csrfToken) => request('/api/resident/apartment', {
    method: 'POST', body: { so_dien_thoai: phone }, csrfToken,
  }),
};

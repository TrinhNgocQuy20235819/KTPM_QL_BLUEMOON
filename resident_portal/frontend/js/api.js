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
    if (!response.ok) throw new APIError(result.message || 'Không thể xử lý yêu cầu.', response.status, result.code);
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
  getBills: () => request('/api/resident/bills'),
  getVehicles: () => request('/api/resident/vehicles'),
  addVehicle: (data, csrfToken) => request('/api/resident/vehicles', {
    method: 'POST', body: data, csrfToken,
  }),
  getMembers: () => request('/api/resident/members'),
  addMember: (data, csrfToken) => request('/api/resident/members', {
    method: 'POST', body: data, csrfToken,
  }),
  updateContact: (phone, csrfToken) => request('/api/resident/apartment', {
    method: 'POST', body: { so_dien_thoai: phone }, csrfToken,
  }),
};

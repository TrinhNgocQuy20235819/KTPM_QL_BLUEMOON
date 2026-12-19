/**
 * ====================================================================
 * DỰ ÁN QUẢN LÝ THU PHÍ CHUNG CƯ BLUE MOON (BMFM)
 * File: app.js
 * Mô tả: Toàn bộ Logic điều khiển giao diện Frontend Single Page Application
 *        Xử lý 12 Use-Case, Chuyển tab, Quản lý Modal, Gọi REST API,
 *        Vẽ biểu đồ Chart.js và Định dạng biên lai in laser (UC09)
 * ====================================================================
 */

// ====================================================================
// TRẠNG THÁI ỨNG DỤNG TOÀN CỤC (APP STATE & SESSION)
// ====================================================================
let initialUser = null;
try {
    const stored = localStorage.getItem('bmfm_user');
    if (stored) initialUser = JSON.parse(stored);
} catch (e) {
    console.error("Lỗi đọc session user:", e);
}

const state = {
    currentUser: initialUser || {
        ma_tk: 4,
        ten_dang_nhap: 'ketoan_minh',
        ho_ten: 'Kế toán Nguyễn Hồng Minh',
        vai_tro: 'KE_TOAN',
        role: 'KE_TOAN',
        fullname: 'Kế toán Nguyễn Hồng Minh'
    },
    apartments: [],
    residents: [],
    temporary: [],
    vehicles: [],
    fees: [],
    periods: [],
    utilities: [],
    users: [],
    receipts: [],
    receiptsPage: 1,
    currentPeriodDetails: [],
    currentDebtHousehold: null,
    currentDebtList: [],
    chartInstance: null
};

// Đồng bộ các thuộc tính tên gọi
function syncUserProperties(u) {
    if (!u) return u;
    if (u.vai_tro && !u.role) u.role = u.vai_tro;
    if (u.role && !u.vai_tro) u.vai_tro = u.role;
    if (u.ho_ten && !u.fullname) u.fullname = u.ho_ten;
    if (u.fullname && !u.ho_ten) u.ho_ten = u.fullname;
    return u;
}
syncUserProperties(state.currentUser);

// ====================================================================
// MA TRẬN PHÂN QUYỀN HỆ THỐNG (ROLE-BASED ACCESS CONTROL - RBAC)
// ====================================================================
const ROLE_PERMISSIONS = {
    ADMIN: {
        name: 'Quản lý viên (Admin)',
        badgeClass: 'role-admin',
        badgeText: '👑 VAI TRÒ: QUẢN LÝ VIÊN HỆ THỐNG (ADMIN)',
        description: '<strong>Phạm vi Quản lý viên (Admin):</strong> Chỉ thực hiện các chức năng thuộc phân hệ <strong>Tương tác cư dân</strong> (Duyệt trạng thái đề xuất & kiến nghị) và <strong>Quản lý hệ thống</strong> (Quản lý tài khoản cán bộ, Phê duyệt kích hoạt tài khoản Chủ hộ, Khóa/Mở khóa tài khoản, Sao lưu & Phục hồi CSDL).',
        allowedTabs: ['tab-proposals', 'tab-users', 'tab-system'],
        defaultTab: 'tab-users'
    },
    BAN_QUAN_LY: {
        name: 'Ban Quản Lý (BQL)',
        badgeClass: 'role-bql',
        badgeText: '🏢 VAI TRÒ: BAN QUẢN LÝ (BQL)',
        description: '<strong>Phạm vi Ban Quản Lý:</strong> Toàn quyền Thêm/Sửa/Xóa Căn hộ & Hộ khẩu, Nhân khẩu cư dân, Tạm trú / Tạm vắng, Phương tiện gửi xe, Cấu hình danh mục khoản thu & đơn giá, Phê duyệt tài khoản Chủ hộ mới đăng ký, Duyệt & Trả lời chính thức kiến nghị của cư dân và Xem báo cáo tài chính.',
        allowedTabs: ['tab-dashboard', 'tab-apartments', 'tab-residents', 'tab-temporary', 'tab-vehicles', 'tab-fees', 'tab-periods', 'tab-proposals', 'tab-users', 'tab-reports'],
        defaultTab: 'tab-dashboard'
    },
    KE_TOAN: {
        name: 'Kế toán / Thu ngân',
        badgeClass: '',
        badgeText: '💼 VAI TRÒ: KẾ TOÁN / THU NGÂN',
        description: '<strong>Phạm vi Kế toán / Thu ngân:</strong> Quản lý các nội dung tài chính: Lập đợt thu tự động theo diện tích sàn, số xe & số ngày thực tế, Nhập tiền điện nước thu hộ, Thu tiền phí & In biên lai laser chuẩn, Xem công nợ và Báo cáo tài chính. <em>(Thu ngân có quyền xem các bảng Căn hộ, Phương tiện, Đơn giá do Ban Quản Lý quản lý; không có quyền thêm/sửa/xóa căn hộ hay cư dân).</em>',
        allowedTabs: ['tab-dashboard', 'tab-apartments', 'tab-vehicles', 'tab-fees', 'tab-periods', 'tab-utilities', 'tab-collection', 'tab-reports'],
        defaultTab: 'tab-dashboard'
    },
    CU_DAN: {
        name: 'Cư dân / Chủ hộ',
        badgeClass: 'role-cudan',
        badgeText: '🏡 VAI TRÒ: CƯ DÂN / CHỦ HỘ',
        description: '<strong>Phạm vi Cư dân / Chủ hộ:</strong> Xem thông tin căn hộ, Cập nhật thông tin liên hệ căn hộ, Đăng ký thành viên gia đình, Đăng ký phương tiện (ô tô, xe máy), Gửi đề xuất/kiến nghị tới Ban Quản Lý, Tra cứu hóa đơn các khoản phí, Nộp tiền online qua VietQR 24/7 và Xuất hóa đơn điện tử online chuẩn VAT.',
        allowedTabs: ['tab-resident-portal', 'tab-fees'],
        defaultTab: 'tab-resident-portal'
    }
};

const TEST_ACCOUNTS = {
    'ADMIN': { username: 'admin', pass: 'admin123' },
    'BAN_QUAN_LY': { username: 'bql_truongban', pass: 'bql123' },
    'KE_TOAN': { username: 'ketoan_minh', pass: 'ketoan123' },
    'cudan_a1205': { username: 'cudan_a1205', pass: '123456' },
    'cudan_b1104': { username: 'cudan_b1104', pass: '123456' },
    'cudan_b0402': { username: 'cudan_b0402', pass: '123456' },
    'cudan_a1801': { username: 'cudan_a1801', pass: '123456' }
};

// ====================================================================
// HÀM TIỆN ÍCH TRỢ GIÚP (HELPER FUNCTIONS)
// ====================================================================

/**
 * Định dạng số thành tiền tệ Việt Nam Đồng (VNĐ)
 */
function formatVND(amount) {
    if (isNaN(amount) || amount === null) return '0 đ';
    return new Intl.NumberFormat('vi-VN').format(Math.round(amount)) + ' đ';
}

/**
 * Chuyển đổi số tiền thành chữ tiếng Việt chuẩn (phục vụ in biên lai UC09)
 */
function numberToVietnameseWords(num) {
    if (!num || num === 0) return 'Không đồng chẵn.';
    const units = ['', 'nghìn', 'triệu', 'tỷ', 'nghìn tỷ', 'triệu tỷ'];
    const digits = ['không', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín'];

    function readGroup(n) {
        let h = Math.floor(n / 100);
        let t = Math.floor((n % 100) / 10);
        let u = n % 10;
        let str = '';

        if (h > 0) str += digits[h] + ' trăm ';
        else if (n >= 100) str += 'không trăm ';

        if (t > 1) {
            str += digits[t] + ' mươi ';
            if (u === 1) str += 'mốt ';
            else if (u === 5) str += 'lăm ';
            else if (u > 0) str += digits[u] + ' ';
        } else if (t === 1) {
            str += 'mười ';
            if (u === 5) str += 'lăm ';
            else if (u > 0) str += digits[u] + ' ';
        } else if (u > 0) {
            if (h > 0 || n >= 100) str += 'lẻ ' + digits[u] + ' ';
            else str += digits[u] + ' ';
        }
        return str.trim();
    }

    let n = Math.abs(Math.round(num));
    let groups = [];
    while (n > 0) {
        groups.push(n % 1000);
        n = Math.floor(n / 1000);
    }

    let words = [];
    for (let i = groups.length - 1; i >= 0; i--) {
        let g = groups[i];
        if (g > 0) {
            words.push(readGroup(g) + ' ' + units[i]);
        }
    }

    let result = words.join(' ').trim();
    result = result.charAt(0).toUpperCase() + result.slice(1) + ' đồng chẵn.';
    return result;
}

/**
 * Hiển thị thông báo nổi Toast Notification
 */
function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const icon = type === 'success' ? '✅' : (type === 'error' ? '❌' : 'ℹ️');
    toast.innerHTML = `<span>${icon}</span> <span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

/**
 * Mở hộp thoại Modal
 */
function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
        modal.classList.add('show');
    }
}

/**
 * Đóng hộp thoại Modal
 */
function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) {
        modal.classList.remove('show');
    }
}

/**
 * Đóng / Mở Sidebar trên thiết bị di động (Mobile Hamburger Menu)
 */
function toggleMobileSidebar(forceOpen) {
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebar-overlay');
    if (!sidebar) return;
    const willOpen = typeof forceOpen === 'boolean' ? forceOpen : !sidebar.classList.contains('open');
    sidebar.classList.toggle('open', willOpen);
    if (overlay) overlay.classList.toggle('show', willOpen);
}

/**
 * Sao chép chuỗi văn bản vào Clipboard kèm thông báo Toast
 */
async function copyTextToClipboard(text, label = 'Thông tin') {
    const value = String(text || '').trim();
    if (!value) return;
    try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(value);
        } else {
            const ta = document.createElement('textarea');
            ta.value = value;
            ta.style.position = 'fixed';
            ta.style.opacity = '0';
            document.body.appendChild(ta);
            ta.select();
            document.execCommand('copy');
            ta.remove();
        }
        showToast(`Đã sao chép ${label}: ${value}`, 'success');
    } catch (e) {
        showToast(`Không thể sao chép tự động, vui lòng copy thủ công: ${value}`, 'info');
    }
}

/**
 * Hộp thoại xác nhận dùng chung (Custom Confirm Modal thay cho window.confirm)
 */
let _bmfmConfirmResolver = null;
function bmfmConfirm(message, title = 'Xác Nhận Thao Tác', okText = 'Xác nhận') {
    const modal = document.getElementById('modal-confirm');
    if (!modal) return Promise.resolve(window.confirm(message));

    const titleEl = document.getElementById('confirm-modal-title');
    const msgEl = document.getElementById('confirm-modal-message');
    const okBtn = document.getElementById('confirm-modal-ok');
    const cancelBtn = document.getElementById('confirm-modal-cancel');
    const closeBtn = document.getElementById('confirm-modal-close');

    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (okBtn) okBtn.textContent = okText;

    return new Promise((resolve) => {
        if (_bmfmConfirmResolver) {
            _bmfmConfirmResolver(false);
        }
        const finish = (val) => {
            _bmfmConfirmResolver = null;
            closeModal('modal-confirm');
            resolve(val);
        };
        _bmfmConfirmResolver = finish;

        if (okBtn) okBtn.onclick = () => finish(true);
        if (cancelBtn) cancelBtn.onclick = () => finish(false);
        if (closeBtn) closeBtn.onclick = () => finish(false);

        openModal('modal-confirm');
    });
}

/**
 * Đồng bộ dropdown Role Switcher trên Topbar với tài khoản đang đăng nhập
 */
function syncRoleSwitcher(user) {
    const switcher = document.getElementById('role-switcher');
    if (!switcher || !user) return;
    const role = user.vai_tro || user.role;
    const username = (user.ten_dang_nhap || user.username || '').toLowerCase();
    let targetVal = role;
    if (role === 'CU_DAN' && Array.from(switcher.options).some(o => o.value === username)) {
        targetVal = username;
    }
    if (Array.from(switcher.options).some(o => o.value === targetVal)) {
        switcher.value = targetVal;
    }
}

/**
 * Khởi tạo phím ESC và click nền tối (backdrop) để đóng hộp thoại Modal
 */
function initGlobalModalHandlers() {
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape') return;
        const openModals = document.querySelectorAll('.modal-backdrop.show');
        if (openModals.length === 0) return;
        const topModal = openModals[openModals.length - 1];
        if (topModal.id === 'modal-confirm' && _bmfmConfirmResolver) {
            _bmfmConfirmResolver(false);
        } else {
            topModal.classList.remove('show');
        }
    });

    document.querySelectorAll('.modal-backdrop').forEach(backdrop => {
        backdrop.addEventListener('click', (e) => {
            if (e.target !== backdrop) return;
            if (backdrop.id === 'modal-confirm' && _bmfmConfirmResolver) {
                _bmfmConfirmResolver(false);
            } else {
                backdrop.classList.remove('show');
            }
        });
    });
}

// ====================================================================
// XỬ LÝ PHÂN QUYỀN VAI TRÒ & ĐIỀU HƯỚNG TAB
// ====================================================================

/**
 * Áp dụng phân quyền RBAC lên toàn bộ giao diện
 */
function applyRolePermissions(role) {
    syncUserProperties(state.currentUser);
    const userRole = role || state.currentUser.role || 'KE_TOAN';
    state.currentUser.role = userRole;
    state.currentUser.vai_tro = userRole;

    const perm = ROLE_PERMISSIONS[userRole] || ROLE_PERMISSIONS['KE_TOAN'];

    // 1. Ẩn/Hiện Menu Sidebar & các nút hành động phân quyền trên toàn trang
    document.querySelectorAll('[data-roles]').forEach(el => {
        const rolesAttr = el.getAttribute('data-roles') || '';
        const rolesList = rolesAttr.split(',').map(s => s.trim());
        if (rolesList.includes(userRole)) {
            el.style.display = '';
        } else {
            el.style.display = 'none';
        }
    });

    // 2. Cập nhật Thẻ hiển thị thông tin người dùng ở góc dưới Sidebar
    const avatarEl = document.getElementById('user-avatar');
    const nameEl = document.getElementById('user-name');
    const badgeEl = document.getElementById('user-role-badge');

    if (avatarEl) {
        if (userRole === 'ADMIN') avatarEl.textContent = 'AD';
        else if (userRole === 'BAN_QUAN_LY') avatarEl.textContent = 'BQL';
        else if (userRole === 'KE_TOAN') avatarEl.textContent = 'KT';
        else avatarEl.textContent = 'CD';
    }

    if (nameEl) {
        nameEl.textContent = state.currentUser.fullname || state.currentUser.ho_ten || 'Người dùng';
    }

    if (badgeEl) {
        badgeEl.textContent = perm.name;
    }

    // 3. Cập nhật Role Permission Banner
    const banner = document.getElementById('role-permission-banner');
    const bannerBadge = document.getElementById('banner-role-badge');
    const bannerDesc = document.getElementById('banner-role-desc');

    if (banner) {
        banner.classList.remove('role-admin', 'role-bql', 'role-cudan');
        if (perm.badgeClass) banner.classList.add(perm.badgeClass);
    }
    if (bannerBadge) {
        bannerBadge.textContent = perm.badgeText;
    }
    if (bannerDesc) {
        bannerDesc.innerHTML = perm.description;
    }

    // 4. Đồng bộ nút Topbar Auth
    const btnAuth = document.getElementById('btn-topbar-auth');
    if (btnAuth) {
        btnAuth.textContent = `👤 ${state.currentUser.ten_dang_nhap || state.currentUser.username}`;
    }

    // 5. Kiểm tra nếu Tab đang hiển thị không hợp lệ với quyền -> Chuyển sang Tab mặc định
    const currentActivePane = document.querySelector('.tab-pane.active');
    const currentTabId = currentActivePane ? currentActivePane.id : '';

    if (!perm.allowedTabs.includes(currentTabId)) {
        switchTab(perm.defaultTab);
    } else {
        // Tải lại dữ liệu cho tab hiện tại
        loadTabData(currentTabId);
    }
}

/**
 * Chuyển tab có kiểm tra phân quyền chặt chẽ
 */
function switchTab(targetTab) {
    const role = state.currentUser.role || 'KE_TOAN';
    const perm = ROLE_PERMISSIONS[role] || ROLE_PERMISSIONS['KE_TOAN'];
    const navItems = document.querySelectorAll('.sidebar-menu .nav-item');
    const tabPanes = document.querySelectorAll('.tab-pane');
    const pageHeading = document.getElementById('page-heading');

    // Nếu tab không nằm trong danh sách quyền -> Báo lỗi Access Denied
    if (!perm.allowedTabs.includes(targetTab)) {
        tabPanes.forEach(pane => pane.classList.remove('active'));
        const deniedPane = document.getElementById('tab-access-denied');
        if (deniedPane) deniedPane.classList.add('active');
        if (pageHeading) pageHeading.textContent = 'Truy Cập Bị Từ Chối (403)';

        const msgEl = document.getElementById('access-denied-message');
        if (msgEl) {
            msgEl.innerHTML = `Tài khoản của bạn hiện đang đăng nhập với vai trò <strong>${perm.name}</strong>. Phân hệ chức năng này không nằm trong phạm vi quyền hạn được cấp phép. Bạn chỉ có quyền truy cập: <em>${perm.allowedTabs.join(', ')}</em>.`;
        }
        navItems.forEach(i => i.classList.remove('active'));
        return;
    }

    // Cập nhật trạng thái active trên sidebar
    navItems.forEach(i => {
        if (i.getAttribute('data-tab') === targetTab) {
            i.classList.add('active');
            const titleSpan = i.querySelector('span:last-child');
            if (titleSpan && pageHeading) {
                pageHeading.textContent = titleSpan.textContent;
            }
        } else {
            i.classList.remove('active');
        }
    });

    // Chuyển tab hiển thị
    tabPanes.forEach(pane => {
        pane.classList.remove('active');
        if (pane.id === targetTab) {
            pane.classList.add('active');
        }
    });

    // Gọi tải dữ liệu tương ứng
    loadTabData(targetTab);
}

/**
 * Khởi tạo điều hướng thanh Sidebar và Topbar
 */
function initNavigation() {
    const navItems = document.querySelectorAll('.sidebar-menu .nav-item');
    navItems.forEach(item => {
        item.addEventListener('click', () => {
            const targetTab = item.getAttribute('data-tab');
            switchTab(targetTab);
            toggleMobileSidebar(false);
        });
    });

    initGlobalModalHandlers();

    // Nút quay lại từ màn hình Access Denied
    document.getElementById('btn-back-to-allowed')?.addEventListener('click', () => {
        const role = state.currentUser.role || 'KE_TOAN';
        const perm = ROLE_PERMISSIONS[role] || ROLE_PERMISSIONS['KE_TOAN'];
        switchTab(perm.defaultTab);
    });

    // Xử lý chuyển đổi vai trò (Role Switcher trên Topbar để test nhanh)
    const roleSwitcher = document.getElementById('role-switcher');
    roleSwitcher?.addEventListener('change', async (e) => {
        const val = e.target.value;
        const targetAcc = TEST_ACCOUNTS[val];
        if (targetAcc) {
            await quickLogin(targetAcc.username, targetAcc.pass);
        } else {
            state.currentUser.role = val;
            state.currentUser.vai_tro = val;
            applyRolePermissions(val);
            showToast(`Đã chuyển sang vai trò: ${ROLE_PERMISSIONS[val]?.name || val}`, 'info');
        }
    });

    // Theme toggle (Dark / Light)
    const themeBtn = document.getElementById('theme-toggle');
    themeBtn?.addEventListener('click', () => {
        const html = document.documentElement;
        const currentTheme = html.getAttribute('data-theme');
        const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
        html.setAttribute('data-theme', newTheme);
        showToast(`Đã chuyển sang giao diện ${newTheme === 'dark' ? 'Tối (Dark)' : 'Sáng (Light)'}`, 'info');
    });
}

function loadTabData(tabId) {
    switch (tabId) {
        case 'tab-resident-portal':
            loadResidentPortal(state.currentUser.ma_ho || 6);
            break;
        case 'tab-dashboard':
            loadDashboard();
            break;
        case 'tab-apartments':
            loadApartments();
            break;
        case 'tab-residents':
            loadResidents();
            break;
        case 'tab-temporary':
            loadTemporaryResidence();
            break;
        case 'tab-vehicles':
            loadVehicles();
            break;
        case 'tab-fees':
            loadFees();
            break;
        case 'tab-periods':
            loadPeriods();
            break;
        case 'tab-utilities':
            loadUtilities();
            break;
        case 'tab-collection':
            loadCollectionHistory();
            if (state.apartments.length === 0) {
                loadApartments().catch(() => {});
            }
            break;
        case 'tab-reports':
            loadReports();
            break;
        case 'tab-proposals':
            loadAdminProposals();
            break;
        case 'tab-users':
            loadUsers();
            break;
        case 'tab-system':
            loadSystemSummary();
            break;
    }
}

// ====================================================================
// XỬ LÝ ĐĂNG NHẬP, ĐĂNG KÝ VÀ PHIÊN LÀM VIỆC (AUTH CONTROLLER)
// ====================================================================

function openAuthModal(tab = 'login') {
    openModal('modal-auth');
    switchAuthTab(tab);
    loadApartmentsForRegister();
}

function switchAuthTab(tab) {
    const btnLogin = document.getElementById('btn-tab-login');
    const btnReg = document.getElementById('btn-tab-register');
    const contentLogin = document.getElementById('auth-content-login');
    const contentReg = document.getElementById('auth-content-register');

    if (tab === 'login') {
        btnLogin?.classList.add('active');
        btnReg?.classList.remove('active');
        contentLogin?.classList.add('active');
        contentReg?.classList.remove('active');
    } else {
        btnReg?.classList.add('active');
        btnLogin?.classList.remove('active');
        contentReg?.classList.add('active');
        contentLogin?.classList.remove('active');
        loadApartmentsForRegister();
    }
}

function togglePasswordVisibility(inputId) {
    const input = document.getElementById(inputId);
    if (input) {
        input.type = input.type === 'password' ? 'text' : 'password';
    }
}

/**
 * Xử lý đăng nhập bằng tài khoản & mật khẩu
 */
async function handleLoginSubmit() {
    const username = document.getElementById('login-username')?.value.trim();
    const password = document.getElementById('login-password')?.value.trim();

    if (!username || !password) {
        showToast('Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu!', 'error');
        return;
    }

    try {
        const res = await API.auth.login(username, password);
        if (res.success) {
            state.currentUser = syncUserProperties(res.user);
            localStorage.setItem('bmfm_user', JSON.stringify(res.user));
            if (res.token) {
                localStorage.setItem('bmfm_token', res.token);
            }
            syncRoleSwitcher(res.user);
            closeModal('modal-auth');
            applyRolePermissions(res.user.vai_tro || res.user.role);
            showToast(`Đăng nhập thành công! Chào mừng ${res.user.ho_ten}`, 'success');
        } else {
            showToast(res.message || 'Đăng nhập thất bại!', 'error');
        }
    } catch (err) {
        showToast(err.message || 'Lỗi kết nối máy chủ!', 'error');
    }
}

/**
 * Đăng nhập nhanh 1-Click phục vụ kiểm thử
 */
async function quickLogin(username, password) {
    const uInput = document.getElementById('login-username');
    const pInput = document.getElementById('login-password');
    if (uInput) uInput.value = username;
    if (pInput) pInput.value = password;
    await handleLoginSubmit();
}

/**
 * Xử lý đăng ký tài khoản cư dân mới
 */
async function handleRegisterSubmit() {
    const username = document.getElementById('reg-username')?.value.trim();
    const fullname = document.getElementById('reg-fullname')?.value.trim();
    const password = document.getElementById('reg-password')?.value.trim();
    const confirmPassword = document.getElementById('reg-password-confirm')?.value.trim();
    const soCanHo = document.getElementById('reg-apartment')?.value;
    const phone = document.getElementById('reg-phone')?.value.trim();
    const cccd = document.getElementById('reg-cccd')?.value.trim();

    if (!username || !fullname || !password || !soCanHo || !phone) {
        showToast('Vui lòng điền đầy đủ các thông tin bắt buộc (*)!', 'error');
        return;
    }

    if (password.length < 6) {
        showToast('Mật khẩu bảo mật phải có ít nhất 6 ký tự!', 'error');
        return;
    }

    if (password !== confirmPassword) {
        showToast('Mật khẩu nhập lại không trùng khớp!', 'error');
        return;
    }

    try {
        const res = await API.auth.register({
            username,
            password,
            fullname,
            phone,
            so_can_ho: soCanHo,
            so_cccd: cccd,
            role: 'CU_DAN'
        });

        if (res.success) {
            showToast(res.message || `Đăng ký thành công cho căn ${soCanHo}! Tài khoản đang ở trạng thái CHỜ DUYỆT (CHO_DUYET).`, 'success');
            document.getElementById('form-register')?.reset();
            switchAuthTab('login');
            const loginUserEl = document.getElementById('login-username');
            if (loginUserEl) loginUserEl.value = username;
        } else {
            showToast(res.message || 'Đăng ký không thành công!', 'error');
        }
    } catch (err) {
        showToast(err.message || 'Lỗi kết nối khi đăng ký!', 'error');
    }
}

/**
 * Đăng xuất tài khoản
 */
async function handleLogout() {
    try {
        if (localStorage.getItem('bmfm_token')) {
            await API.auth.logout();
        }
    } catch (e) {}
    localStorage.removeItem('bmfm_user');
    localStorage.removeItem('bmfm_token');
    showToast('Đã đăng xuất khỏi hệ thống.', 'info');
    openAuthModal('login');
}

/**
 * Tải danh sách căn hộ vào dropdown đăng ký
 */
async function loadApartmentsForRegister() {
    const select = document.getElementById('reg-apartment');
    if (!select) return;
    try {
        const res = await API.apartments.getPublic();
        if (res.success && res.data) {
            select.innerHTML = '<option value="">-- Vui lòng chọn căn hộ cư trú --</option>' +
                res.data.map(a => `<option value="${a.so_can_ho}">Căn ${a.so_can_ho} (Tầng ${a.so_tang} • ${a.dien_tich} m² • ${a.trang_thai === 'DANG_O' ? 'Đang ở' : 'Trống/Thuê'})</option>`).join('');
        }
    } catch (e) {
        console.error("Lỗi nạp căn hộ cho đăng ký:", e);
    }
}

// ====================================================================
// 1. DASHBOARD TỔNG QUAN (UC10)
// ====================================================================
async function loadDashboard() {
    try {
        const res = await API.statistics.getOverview();
        if (!res.success) return;
        const data = res.data;

        // Thống kê thẻ số liệu
        document.getElementById('stat-apartments').textContent = data.overview.total_apartments;
        document.getElementById('stat-occupied-sub').textContent = `Đang ở: ${data.overview.occupied_apartments} căn`;

        document.getElementById('stat-residents').textContent = data.overview.total_residents;
        document.getElementById('stat-vehicles-sub').textContent = `Phương tiện: ${data.overview.total_vehicles} xe`;

        document.getElementById('stat-collected').textContent = formatVND(data.overview.tong_da_thu);
        document.getElementById('stat-collected-rate').textContent = `Tỷ lệ: ${data.overview.ty_le_thu}%`;

        document.getElementById('stat-debt').textContent = formatVND(data.overview.tong_con_no);

        // Nạp danh sách top nợ nhiều nhất
        const tbodyDebtors = document.getElementById('top-debtors-tbody');
        tbodyDebtors.innerHTML = '';
        const isAccountant = state.currentUser.role === 'KE_TOAN';
        if (data.top_debtors && data.top_debtors.length > 0) {
            data.top_debtors.forEach(d => {
                const tr = document.createElement('tr');
                const actionCell = isAccountant
                    ? `<button class="btn btn-sm btn-primary" onclick="quickCollectDebt('${d.so_can_ho}')">💰 Thu tiền</button>`
                    : `<button class="btn btn-sm btn-secondary" onclick="switchTab('tab-periods')" title="Ban Quản Lý theo dõi công nợ theo kỳ thu">👁️ Xem kỳ thu</button>`;
                tr.innerHTML = `
                    <td><strong>${d.so_can_ho}</strong></td>
                    <td>${d.ten_chu_ho || '<span style="color:var(--text-muted)">Chưa có</span>'}</td>
                    <td style="color: var(--danger); font-weight: 700;">${formatVND(d.tong_no)}</td>
                    <td>${actionCell}</td>
                `;
                tbodyDebtors.appendChild(tr);
            });
        } else {
            tbodyDebtors.innerHTML = `<tr><td colspan="4" style="text-align:center; color:var(--text-muted);">Không có căn hộ nợ đọng!</td></tr>`;
        }

        // Vẽ biểu đồ Chart.js
        renderChart(data.by_fee);

    } catch (e) {
        showToast(`Lỗi nạp Dashboard: ${e.message}`, 'error');
    }
}

function renderChart(byFeeData) {
    const ctx = document.getElementById('chart-fees');
    if (!ctx) return;

    if (state.chartInstance) {
        state.chartInstance.destroy();
    }

    const labels = byFeeData.map(f => f.ten_khoan_thu);
    const phaiThu = byFeeData.map(f => f.phai_thu);
    const daThu = byFeeData.map(f => f.da_thu);

    state.chartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Phải thu',
                    data: phaiThu,
                    backgroundColor: 'rgba(37, 99, 235, 0.6)',
                    borderColor: '#2563eb',
                    borderWidth: 1,
                    borderRadius: 4
                },
                {
                    label: 'Đã thu',
                    data: daThu,
                    backgroundColor: 'rgba(16, 185, 129, 0.7)',
                    borderColor: '#10b981',
                    borderWidth: 1,
                    borderRadius: 4
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'top' },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `${ctx.dataset.label}: ${formatVND(ctx.raw)}`
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: {
                        callback: (v) => formatVND(v)
                    }
                }
            }
        }
    });
}

function quickCollectDebt(soCanHo) {
    // Chuyển sang tab thu tiền và điền số căn hộ
    const navCollect = document.querySelector('[data-tab="tab-collection"]');
    if (navCollect) navCollect.click();
    document.getElementById('collect-search-apt').value = soCanHo;
    document.getElementById('btn-find-debt').click();
}

// ====================================================================
// 2. QUẢN LÝ CĂN HỘ / HỘ KHẨU (UC02)
// ====================================================================
async function loadApartments() {
    try {
        const res = await API.apartments.getAll();
        state.apartments = res.data || [];
        applyApartmentFilters();
        populateApartmentDropdowns(state.apartments);
    } catch (e) {
        showToast(`Lỗi nạp căn hộ: ${e.message}`, 'error');
    }
}

function applyApartmentFilters() {
    const term = (document.getElementById('search-apartment')?.value || '').trim().toLowerCase();
    const tower = document.getElementById('filter-apt-tower')?.value || 'ALL';
    const status = document.getElementById('filter-apt-status')?.value || 'ALL';

    const filtered = state.apartments.filter(a => {
        const matchTerm = !term ||
            a.so_can_ho.toLowerCase().includes(term) ||
            (a.ten_chu_ho && a.ten_chu_ho.toLowerCase().includes(term));
        const matchTower = tower === 'ALL' || a.so_can_ho.toUpperCase().startsWith(tower);
        const matchStatus = status === 'ALL' || a.trang_thai === status;
        return matchTerm && matchTower && matchStatus;
    });
    renderApartmentsTable(filtered);
}

function renderApartmentsTable(apartments) {
    const tbody = document.getElementById('apartments-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!apartments || apartments.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; color:var(--text-muted); padding:20px;">Không tìm thấy căn hộ nào phù hợp bộ lọc.</td></tr>`;
        return;
    }
    apartments.forEach(apt => {
        const tr = document.createElement('tr');
        const badgeClass = apt.trang_thai === 'DANG_O' ? 'badge-success' : (apt.trang_thai === 'CHO_THUE' ? 'badge-warning' : 'badge-neutral');
        const statusText = apt.trang_thai === 'DANG_O' ? 'Đang ở' : (apt.trang_thai === 'CHO_THUE' ? 'Cho thuê' : 'Còn trống');

        const aptJson = JSON.stringify(apt).replace(/"/g, '&quot;');
        const actionBtn = (state.currentUser.role !== 'BAN_QUAN_LY')
            ? `<span class="badge badge-neutral" title="Chỉ Ban Quản Lý có thẩm quyền Thêm/Sửa/Xóa căn hộ">👁️ Chỉ xem</span>`
            : `<div style="display:flex; gap:6px; flex-wrap:wrap;">
                   <button class="btn btn-sm btn-secondary" onclick="openEditApartmentModal(${aptJson})">✏️ Sửa</button>
                   <button class="btn btn-sm btn-danger" onclick="deleteApartment(${apt.ma_ho}, '${apt.so_can_ho}')">Xóa</button>
               </div>`;

        tr.innerHTML = `
            <td><strong>${apt.so_can_ho}</strong></td>
            <td>${apt.dien_tich} m²</td>
            <td>Tầng ${apt.so_tang}</td>
            <td>${apt.ten_chu_ho || '<span style="color:var(--text-muted)">Chưa gán</span>'}</td>
            <td><span class="badge badge-primary">${apt.so_nhan_khau} người</span></td>
            <td>🛵 ${apt.so_xe_may || 0} xe máy | 🚗 ${apt.so_o_to || 0} ô tô | 🚲 ${apt.so_xe_dap_dien || 0} xe đạp điện</td>
            <td>${apt.ngay_chuyen_den || '2026-01-01'}</td>
            <td><span class="badge ${badgeClass}">${statusText}</span></td>
            <td>${actionBtn}</td>
        `;
        tbody.appendChild(tr);
    });
}

function openCreateApartmentModal() {
    const form = document.getElementById('form-apartment');
    form?.reset();
    const idEl = document.getElementById('apt-ma-ho');
    if (idEl) idEl.value = '';
    const titleEl = document.getElementById('modal-apartment-title');
    if (titleEl) titleEl.textContent = 'Thêm Căn Hộ Mới';
    openModal('modal-apartment');
}

function openEditApartmentModal(apt) {
    const form = document.getElementById('form-apartment');
    if (!form) return;
    document.getElementById('apt-ma-ho').value = apt.ma_ho;
    form.querySelector('[name="so_can_ho"]').value = apt.so_can_ho || '';
    form.querySelector('[name="dien_tich"]').value = apt.dien_tich || '';
    form.querySelector('[name="so_tang"]').value = apt.so_tang || 1;
    form.querySelector('[name="trang_thai"]').value = apt.trang_thai || 'DANG_O';
    form.querySelector('[name="ngay_chuyen_den"]').value = apt.ngay_chuyen_den || '2026-01-01';
    const titleEl = document.getElementById('modal-apartment-title');
    if (titleEl) titleEl.textContent = `Cập Nhật Căn Hộ ${apt.so_can_ho}`;
    openModal('modal-apartment');
}

function populateApartmentDropdowns(apartments) {
    const residentSelect = document.getElementById('resident-select-apt');
    const vehicleSelect = document.getElementById('vehicle-select-apt');
    const utilAptSelect = document.getElementById('util-modal-apt');
    const collectDatalist = document.getElementById('collect-apt-datalist');

    const options = apartments.map(a => `<option value="${a.ma_ho}">Căn hộ ${a.so_can_ho} (${a.dien_tich}m² - Chủ: ${a.ten_chu_ho || 'Chưa gán'})</option>`).join('');

    if (residentSelect) residentSelect.innerHTML = options;
    if (vehicleSelect) vehicleSelect.innerHTML = options;
    if (utilAptSelect) utilAptSelect.innerHTML = options;
    if (collectDatalist) {
        collectDatalist.innerHTML = apartments.map(a => `<option value="${a.so_can_ho}">${a.so_can_ho} - ${a.ten_chu_ho || 'Chưa gán'}</option>`).join('');
    }
}

async function deleteApartment(id, code) {
    const confirmed = await bmfmConfirm(
        `Bạn có chắc muốn xóa căn hộ ${code}? Toàn bộ nhân khẩu và xe cộ của căn hộ sẽ bị xóa!`,
        'Xác Nhận Xóa Căn Hộ',
        'Xóa căn hộ'
    );
    if (!confirmed) return;
    try {
        await API.apartments.delete(id);
        showToast(`Đã xóa căn hộ ${code}`, 'success');
        loadApartments();
    } catch (e) {
        showToast(`Lỗi: ${e.message}`, 'error');
    }
}

// ====================================================================
// 3. QUẢN LÝ NHÂN KHẨU (UC03)
// ====================================================================
async function loadResidents() {
    try {
        const res = await API.residents.getAll();
        state.residents = res.data || [];
        applyResidentFilter();
        populateResidentDropdowns(state.residents);
    } catch (e) {
        showToast(`Lỗi nạp cư dân: ${e.message}`, 'error');
    }
}

function applyResidentFilter() {
    const term = (document.getElementById('search-resident')?.value || '').trim().toLowerCase();
    const filtered = state.residents.filter(r =>
        !term ||
        r.ho_ten.toLowerCase().includes(term) ||
        (r.so_cccd && r.so_cccd.toLowerCase().includes(term)) ||
        (r.so_can_ho && r.so_can_ho.toLowerCase().includes(term))
    );
    renderResidentsTable(filtered);
}

function renderResidentsTable(residents) {
    const tbody = document.getElementById('residents-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!residents || residents.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:20px;">Không tìm thấy cư dân nào phù hợp.</td></tr>`;
        return;
    }
    residents.forEach(r => {
        const tr = document.createElement('tr');
        const rJson = JSON.stringify(r).replace(/"/g, '&quot;');
        const actionBtn = (state.currentUser.role !== 'BAN_QUAN_LY')
            ? `<span class="badge badge-neutral" title="Chỉ Ban Quản Lý có thẩm quyền Thêm/Sửa/Xóa nhân khẩu">👁️ Chỉ xem</span>`
            : `<div style="display:flex; gap:6px; flex-wrap:wrap;">
                   <button class="btn btn-sm btn-secondary" onclick="openEditResidentModal(${rJson})">✏️ Sửa</button>
                   <button class="btn btn-sm btn-danger" onclick="deleteResident(${r.ma_nk}, '${r.ho_ten.replace(/'/g, "\\'")}')">Xóa</button>
               </div>`;

        tr.innerHTML = `
            <td><strong>${r.ho_ten}</strong></td>
            <td><span class="badge badge-primary">Căn ${r.so_can_ho}</span></td>
            <td><code>${r.so_cccd || '---'}</code></td>
            <td>${r.ngay_sinh}</td>
            <td>${r.gioi_tinh === 'NAM' ? 'Nam' : (r.gioi_tinh === 'NU' ? 'Nữ' : 'Khác')}</td>
            <td><span class="badge ${r.quan_he_chu_ho === 'Chủ hộ' ? 'badge-success' : 'badge-neutral'}">${r.quan_he_chu_ho}</span></td>
            <td>${r.so_dien_thoai || '---'}</td>
            <td>${actionBtn}</td>
        `;
        tbody.appendChild(tr);
    });
}

function openCreateResidentModal() {
    const form = document.getElementById('form-resident');
    form?.reset();
    const idEl = document.getElementById('res-ma-nk');
    if (idEl) idEl.value = '';
    const titleEl = document.getElementById('modal-resident-title');
    if (titleEl) titleEl.textContent = 'Khai Báo Cư Dân / Nhân Khẩu Mới';
    openModal('modal-resident');
}

function openEditResidentModal(r) {
    const form = document.getElementById('form-resident');
    if (!form) return;
    document.getElementById('res-ma-nk').value = r.ma_nk;
    form.querySelector('[name="ma_ho"]').value = r.ma_ho;
    form.querySelector('[name="ho_ten"]').value = r.ho_ten || '';
    form.querySelector('[name="ngay_sinh"]').value = r.ngay_sinh || '';
    form.querySelector('[name="gioi_tinh"]').value = r.gioi_tinh || 'NAM';
    form.querySelector('[name="so_cccd"]').value = r.so_cccd || '';
    form.querySelector('[name="quan_he_chu_ho"]').value = r.quan_he_chu_ho || 'Con';
    form.querySelector('[name="so_dien_thoai"]').value = r.so_dien_thoai || '';
    const titleEl = document.getElementById('modal-resident-title');
    if (titleEl) titleEl.textContent = `Cập Nhật Nhân Khẩu: ${r.ho_ten}`;
    openModal('modal-resident');
}

function populateResidentDropdowns(residents) {
    const tempResidentSelect = document.getElementById('temp-select-resident');
    if (tempResidentSelect) {
        tempResidentSelect.innerHTML = residents.map(r => `<option value="${r.ma_nk}">${r.ho_ten} (Căn ${r.so_can_ho} - CCCD: ${r.so_cccd || 'Chưa có'})</option>`).join('');
    }
}

async function deleteResident(id, name) {
    const confirmed = await bmfmConfirm(`Xác nhận xóa cư dân: ${name}?`, 'Xác Nhận Xóa Cư Dân', 'Xóa cư dân');
    if (!confirmed) return;
    try {
        await API.residents.delete(id);
        showToast(`Đã xóa cư dân ${name}`, 'success');
        loadResidents();
        loadApartments();
    } catch (e) {
        showToast(`Lỗi: ${e.message}`, 'error');
    }
}

// ====================================================================
// 4. QUẢN LÝ TẠM TRÚ / TẠM VẮNG (UC04)
// ====================================================================
async function loadTemporaryResidence() {
    try {
        const res = await API.temporary.getAll();
        state.temporary = res.data || [];
        applyTemporaryFilter();
    } catch (e) {
        showToast(`Lỗi nạp tạm trú/tạm vắng: ${e.message}`, 'error');
    }
}

function applyTemporaryFilter() {
    const term = (document.getElementById('search-temporary')?.value || '').trim().toLowerCase();
    const filtered = state.temporary.filter(item =>
        !term ||
        (item.ho_ten && item.ho_ten.toLowerCase().includes(term)) ||
        (item.so_cccd && item.so_cccd.toLowerCase().includes(term)) ||
        (item.so_can_ho && item.so_can_ho.toLowerCase().includes(term)) ||
        (item.ly_do && item.ly_do.toLowerCase().includes(term))
    );
    renderTemporaryTable(filtered);
}

function renderTemporaryTable(list) {
    const tbody = document.getElementById('temporary-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!list || list.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Chưa có bản ghi tạm trú / tạm vắng nào phù hợp.</td></tr>`;
        return;
    }
    list.forEach(item => {
        const tr = document.createElement('tr');
        const isTT = item.loai === 'TAM_TRU';
        const itemJson = JSON.stringify(item).replace(/"/g, '&quot;');
        const actionBtn = (state.currentUser.role !== 'BAN_QUAN_LY')
            ? `<span class="badge badge-neutral" title="Chỉ Ban Quản Lý có thẩm quyền Thêm/Sửa/Xóa tạm trú tạm vắng">👁️ Chỉ xem</span>`
            : `<div style="display:flex; gap:6px; flex-wrap:wrap;">
                   <button class="btn btn-sm btn-secondary" onclick="openEditTemporaryModal(${itemJson})">✏️ Sửa</button>
                   <button class="btn btn-sm btn-danger" onclick="deleteTemporary(${item.ma_ttv})">Xóa</button>
               </div>`;
        tr.innerHTML = `
            <td><strong>${item.ho_ten}</strong> (CCCD: ${item.so_cccd || '---'})</td>
            <td><span class="badge badge-primary">Căn ${item.so_can_ho}</span></td>
            <td><span class="badge ${isTT ? 'badge-success' : 'badge-warning'}">${isTT ? 'Tạm Trú' : 'Tạm Vắng'}</span></td>
            <td>${item.tu_ngay} ➔ ${item.den_ngay}</td>
            <td>${item.ly_do || '---'}</td>
            <td>${item.ngay_tao ? item.ngay_tao.split(' ')[0] : '---'}</td>
            <td>${actionBtn}</td>
        `;
        tbody.appendChild(tr);
    });
}

function openCreateTemporaryModal() {
    const form = document.getElementById('form-temporary-add');
    form?.reset();
    const idEl = document.getElementById('tmp-ma-ttv');
    if (idEl) idEl.value = '';
    const titleEl = document.getElementById('modal-temp-title');
    if (titleEl) titleEl.textContent = 'Đăng Ký Tạm Trú / Tạm Vắng';
    openModal('modal-temporary-add');
}

function openEditTemporaryModal(item) {
    const form = document.getElementById('form-temporary-add');
    if (!form) return;
    document.getElementById('tmp-ma-ttv').value = item.ma_ttv;
    form.querySelector('[name="ma_nk"]').value = item.ma_nk;
    form.querySelector('[name="loai"]').value = item.loai || 'TAM_TRU';
    form.querySelector('[name="tu_ngay"]').value = item.tu_ngay || '';
    form.querySelector('[name="den_ngay"]').value = item.den_ngay || '';
    form.querySelector('[name="ly_do"]').value = item.ly_do || '';
    const titleEl = document.getElementById('modal-temp-title');
    if (titleEl) titleEl.textContent = `Cập Nhật Hồ Sơ Tạm Trú / Tạm Vắng #${item.ma_ttv}`;
    openModal('modal-temporary-add');
}

async function deleteTemporary(id) {
    const confirmed = await bmfmConfirm('Xác nhận xóa bản ghi cư trú này?', 'Xác Nhận Xóa Hồ Sơ', 'Xóa hồ sơ');
    if (!confirmed) return;
    try {
        await API.temporary.delete(id);
        showToast('Đã xóa bản ghi cư trú', 'success');
        loadTemporaryResidence();
    } catch (e) {
        showToast(`Lỗi: ${e.message}`, 'error');
    }
}

// ====================================================================
// 5. QUẢN LÝ PHƯƠNG TIỆN GỬI XE (UC05)
// ====================================================================
async function loadVehicles() {
    try {
        const res = await API.vehicles.getAll();
        state.vehicles = res.data || [];
        applyVehicleFilter();
    } catch (e) {
        showToast(`Lỗi nạp phương tiện: ${e.message}`, 'error');
    }
}

function applyVehicleFilter() {
    const term = (document.getElementById('search-vehicle')?.value || '').trim().toLowerCase();
    const filtered = state.vehicles.filter(v =>
        !term ||
        (v.bien_so && v.bien_so.toLowerCase().includes(term)) ||
        (v.so_can_ho && v.so_can_ho.toLowerCase().includes(term)) ||
        (v.ten_xe && v.ten_xe.toLowerCase().includes(term)) ||
        (v.ten_chu_ho && v.ten_chu_ho.toLowerCase().includes(term))
    );
    renderVehiclesTable(filtered);
}

function renderVehiclesTable(list) {
    const tbody = document.getElementById('vehicles-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    if (!list || list.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Không tìm thấy phương tiện nào phù hợp.</td></tr>`;
        return;
    }
    list.forEach(v => {
        const tr = document.createElement('tr');
        const isCar = v.loai_xe === 'O_TO';
        const price = isCar ? '1.200.000 đ/tháng' : (v.loai_xe === 'XE_MAY' ? '70.000 đ/tháng' : '40.000 đ/tháng');
        const typeText = isCar ? '🚗 Ô tô' : (v.loai_xe === 'XE_MAY' ? '🛵 Xe máy' : '🚲 Xe đạp điện');
        const vJson = JSON.stringify(v).replace(/"/g, '&quot;');

        const actionBtn = (state.currentUser.role !== 'BAN_QUAN_LY')
            ? `<span class="badge badge-neutral" title="Chỉ Ban Quản Lý có thẩm quyền Thêm/Sửa/Xóa phương tiện">👁️ Chỉ xem</span>`
            : `<div style="display:flex; gap:6px; flex-wrap:wrap;">
                   <button class="btn btn-sm btn-secondary" onclick="openEditVehicleModal(${vJson})">✏️ Sửa</button>
                   <button class="btn btn-sm btn-danger" onclick="deleteVehicle(${v.ma_pt}, '${v.bien_so}')">Hủy xe</button>
               </div>`;

        tr.innerHTML = `
            <td><code><strong>${v.bien_so}</strong></code></td>
            <td>${typeText}</td>
            <td>${v.ten_xe || '---'}</td>
            <td><span class="badge badge-primary">Căn ${v.so_can_ho}</span></td>
            <td>${v.ten_chu_ho || '---'}</td>
            <td><strong style="color:var(--primary);">${price}</strong></td>
            <td>${actionBtn}</td>
        `;
        tbody.appendChild(tr);
    });
}

function openCreateVehicleModal() {
    const form = document.getElementById('form-vehicle');
    form?.reset();
    const idEl = document.getElementById('veh-ma-pt');
    if (idEl) idEl.value = '';
    const titleEl = document.getElementById('modal-vehicle-title');
    if (titleEl) titleEl.textContent = 'Đăng Ký Phương Tiện Gửi Xe';
    openModal('modal-vehicle');
}

function openEditVehicleModal(v) {
    const form = document.getElementById('form-vehicle');
    if (!form) return;
    document.getElementById('veh-ma-pt').value = v.ma_pt;
    form.querySelector('[name="ma_ho"]').value = v.ma_ho;
    form.querySelector('[name="loai_xe"]').value = v.loai_xe || 'XE_MAY';
    form.querySelector('[name="bien_so"]').value = v.bien_so || '';
    form.querySelector('[name="ten_xe"]').value = v.ten_xe || '';
    const titleEl = document.getElementById('modal-vehicle-title');
    if (titleEl) titleEl.textContent = `Cập Nhật Phương Tiện ${v.bien_so}`;
    openModal('modal-vehicle');
}

async function deleteVehicle(id, license) {
    const confirmed = await bmfmConfirm(`Hủy đăng ký gửi xe biển số: ${license}?`, 'Xác Nhận Hủy Gửi Xe', 'Hủy gửi xe');
    if (!confirmed) return;
    try {
        await API.vehicles.delete(id);
        showToast(`Đã hủy gửi xe ${license}`, 'success');
        loadVehicles();
        loadApartments();
    } catch (e) {
        showToast(`Lỗi: ${e.message}`, 'error');
    }
}

// ====================================================================
// 6. DANH MỤC KHOẢN THU (UC06)
// ====================================================================
async function loadFees() {
    try {
        const res = await API.fees.getAll();
        state.fees = res.data;
        const tbody = document.getElementById('fees-tbody');
        tbody.innerHTML = '';

        state.fees.forEach(f => {
            const tr = document.createElement('tr');
            const badgeType = f.loai === 'BAT_BUOC' ? 'badge-danger' : (f.loai === 'TU_NGUYEN' ? 'badge-success' : 'badge-warning');
            const typeText = f.loai === 'BAT_BUOC' ? 'Bắt buộc' : (f.loai === 'TU_NGUYEN' ? 'Tự nguyện' : 'Thu hộ');

            let calcText = '';
            if (f.cach_tinh === 'THEO_DIEN_TICH') calcText = 'Theo m² diện tích căn hộ';
            else if (f.cach_tinh === 'THEO_XE_MAY') calcText = 'Theo số xe máy đăng ký';
            else if (f.cach_tinh === 'THEO_O_TO') calcText = 'Theo số ô tô đăng ký';
            else if (f.cach_tinh === 'THEO_XE_DAP_DIEN') calcText = 'Theo số xe đạp điện đăng ký';
            else if (f.cach_tinh === 'THEO_HO') calcText = 'Theo định mức từng hộ';
            else calcText = 'Nhập hóa đơn thực tế';

            const isBql = state.currentUser.role === 'BAN_QUAN_LY';
            const feeActions = isBql
                ? `<div style="display:flex; gap:6px; flex-wrap:wrap;">
                       <button class="btn btn-sm btn-secondary" onclick="openEditFeeModal(${JSON.stringify(f).replace(/"/g, '&quot;')})">✏️ Sửa giá</button>
                       <button class="btn btn-sm btn-danger" onclick="deleteFee(${f.ma_kt}, '${f.ten_khoan_thu.replace(/'/g, "\\'")}')">🗑️ Xóa</button>
                   </div>`
                : `<span class="badge badge-neutral">👁️ Chỉ xem</span>`;

            tr.innerHTML = `
                <td><code>KT-${f.ma_kt}</code></td>
                <td><strong>${f.ten_khoan_thu}</strong></td>
                <td><span class="badge ${badgeType}">${typeText}</span></td>
                <td>${calcText}</td>
                <td><strong>${f.don_gia > 0 ? formatVND(f.don_gia) : 'Theo hóa đơn'}</strong></td>
                <td style="color:var(--text-secondary); font-size:12.5px;">${f.ghi_chu || '---'}</td>
                <td><span class="badge ${f.trang_thai === 'NGUNG_AP_DUNG' ? 'badge-neutral' : 'badge-success'}">${f.trang_thai === 'NGUNG_AP_DUNG' ? 'Ngừng áp dụng' : 'Đang áp dụng'}</span></td>
                <td>${feeActions}</td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        showToast(`Lỗi nạp danh mục khoản thu: ${e.message}`, 'error');
    }
}

async function deleteFee(id, name) {
    const confirmed = await bmfmConfirm(
        `Xác nhận xóa khoản thu "${name}"? Nếu khoản thu đã phát sinh hóa đơn trong đợt thu, hệ thống sẽ tự động từ chối để bảo toàn dữ liệu kế toán.`,
        'Xác Nhận Xóa Khoản Thu',
        'Xóa khoản thu'
    );
    if (!confirmed) return;
    try {
        const res = await API.fees.delete(id);
        showToast(res.message || `Đã xóa khoản thu ${name}`, 'success');
        loadFees();
    } catch (e) {
        showToast(`Lỗi xóa khoản thu: ${e.message}`, 'error');
    }
}

function openCreateFeeModal() {
    document.getElementById('form-fee')?.reset();
    document.getElementById('fee-ma-kt').value = '';
    document.getElementById('modal-fee-title').textContent = 'Thêm Loại Khoản Thu Mới';
    openModal('modal-fee');
}

function openEditFeeModal(fee) {
    document.getElementById('fee-ma-kt').value = fee.ma_kt;
    document.getElementById('fee-ten-kt').value = fee.ten_khoan_thu || '';
    document.getElementById('fee-loai').value = fee.loai || 'BAT_BUOC';
    document.getElementById('fee-cach-tinh').value = fee.cach_tinh || 'THEO_HO';
    document.getElementById('fee-don-gia').value = fee.don_gia || 0;
    document.getElementById('fee-trang-thai').value = fee.trang_thai || 'DANG_AP_DUNG';
    document.getElementById('fee-ghi-chu').value = fee.ghi_chu || '';
    document.getElementById('modal-fee-title').textContent = `Cập Nhật Đơn Giá Khoản Thu KT-${fee.ma_kt}`;
    openModal('modal-fee');
}

// ====================================================================
// 7. LẬP ĐỢT THU PHÍ (UC07 + CR-003)
// ====================================================================
async function loadPeriods() {
    try {
        const res = await API.periods.getAll();
        state.periods = res.data || [];
        const tbody = document.getElementById('periods-tbody');
        if (tbody) tbody.innerHTML = '';

        // Cập nhật dropdown đợt thu ở tab Điện nước (giữ lại lựa chọn hiện tại nếu có)
        const utilSelect = document.getElementById('select-utility-period');
        const utilModalSelect = document.getElementById('util-modal-period');
        const prevSelected = utilSelect ? utilSelect.value : '';
        const optionsHtml = state.periods.map(p => `<option value="${p.ma_dot}">${p.ten_dot} (${p.thang_nam})</option>`).join('');
        if (utilSelect) {
            utilSelect.innerHTML = optionsHtml;
            if (prevSelected && state.periods.some(p => String(p.ma_dot) === String(prevSelected))) {
                utilSelect.value = prevSelected;
            }
        }
        if (utilModalSelect) {
            utilModalSelect.innerHTML = optionsHtml;
        }

        const isAccountant = state.currentUser.role === 'KE_TOAN';
        state.periods.forEach(p => {
            if (!tbody) return;
            const tr = document.createElement('tr');
            const isLocked = p.trang_thai === 'DA_KHOA';
            const statusBadge = isLocked
                ? '<span class="badge badge-neutral">🔒 Đã khóa sổ</span>'
                : '<span class="badge badge-success">Đang mở thu</span>';
            const lockBtn = isAccountant
                ? `<button class="btn btn-sm ${isLocked ? 'btn-success' : 'btn-outline'}" onclick="togglePeriodLock(${p.ma_dot}, '${p.ten_dot.replace(/'/g, "\\'")}', '${p.trang_thai}')">
                       ${isLocked ? '🔓 Mở lại' : '🔒 Khóa sổ'}
                   </button>`
                : '';

            tr.innerHTML = `
                <td><strong>${p.ten_dot}</strong></td>
                <td><code>${p.thang_nam}</code></td>
                <td>${p.ngay_bat_dau} ➔ ${p.han_nop}</td>
                <td><span class="badge badge-primary">${p.tong_so_ho} hộ</span></td>
                <td style="font-weight:700;">${formatVND(p.tong_phai_thu)}</td>
                <td style="color:var(--success); font-weight:700;">${formatVND(p.tong_da_thu)}</td>
                <td>${statusBadge}</td>
                <td>
                    <div style="display:flex; gap:6px; flex-wrap:wrap;">
                        <button class="btn btn-sm btn-secondary" onclick="viewPeriodDetails(${p.ma_dot}, '${p.ten_dot.replace(/'/g, "\\'")}')">👁️ Chi tiết</button>
                        ${lockBtn}
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        showToast(`Lỗi nạp đợt thu: ${e.message}`, 'error');
    }
}

async function togglePeriodLock(maDot, tenDot, currentStatus) {
    const isLocked = currentStatus === 'DA_KHOA';
    const confirmed = await bmfmConfirm(
        isLocked
            ? `Mở lại đợt thu "${tenDot}" (DANG_MO)?`
            : `Khóa sổ đợt thu "${tenDot}" (DA_KHOA)?`,
        isLocked ? 'Mở Lại Đợt Thu' : 'Khóa Sổ Đợt Thu',
        isLocked ? 'Mở lại' : 'Khóa sổ'
    );
    if (!confirmed) return;
    try {
        const res = await API.periods.toggleLock(maDot);
        showToast(res.message, 'success');
        loadPeriods();
    } catch (e) {
        showToast(`Lỗi cập nhật trạng thái đợt thu: ${e.message}`, 'error');
    }
}

async function viewPeriodDetails(maDot, tenDot) {
    try {
        const res = await API.periods.getDetails(maDot);
        state.currentPeriodDetails = res.data || [];
        document.getElementById('period-detail-title').textContent = `Bảng Kê Chi Tiết: ${tenDot}`;

        const searchEl = document.getElementById('search-period-detail');
        const statusEl = document.getElementById('filter-period-detail-status');
        if (searchEl) searchEl.value = '';
        if (statusEl) statusEl.value = 'ALL';

        renderPeriodDetails();
        openModal('modal-period-details');
    } catch (e) {
        showToast(`Lỗi nạp chi tiết đợt: ${e.message}`, 'error');
    }
}

function renderPeriodDetails() {
    const tbody = document.getElementById('period-details-tbody');
    if (!tbody) return;
    const term = (document.getElementById('search-period-detail')?.value || '').trim().toLowerCase();
    const statusFilter = document.getElementById('filter-period-detail-status')?.value || 'ALL';

    const filtered = state.currentPeriodDetails.filter(item => {
        const matchTerm = !term ||
            (item.so_can_ho && item.so_can_ho.toLowerCase().includes(term)) ||
            (item.ten_chu_ho && item.ten_chu_ho.toLowerCase().includes(term)) ||
            (item.ten_khoan_thu && item.ten_khoan_thu.toLowerCase().includes(term));
        const matchStatus = statusFilter === 'ALL' || item.trang_thai === statusFilter;
        return matchTerm && matchStatus;
    });

    tbody.innerHTML = '';
    if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:20px;">Không có dòng bảng kê nào phù hợp bộ lọc.</td></tr>`;
        return;
    }

    filtered.forEach(item => {
        const tr = document.createElement('tr');
        const badgeClass = item.trang_thai === 'DA_NOP_DU' ? 'badge-success' : (item.trang_thai === 'NOP_THIEU' ? 'badge-warning' : 'badge-danger');
        const statusText = item.trang_thai === 'DA_NOP_DU' ? 'Đã nộp đủ' : (item.trang_thai === 'NOP_THIEU' ? 'Nộp thiếu' : 'Chưa nộp');

        tr.innerHTML = `
            <td><strong>${item.so_can_ho}</strong></td>
            <td>${item.ten_chu_ho || '---'}</td>
            <td>${item.ten_khoan_thu}</td>
            <td><strong>${formatVND(item.so_tien_phai_nop)}</strong></td>
            <td style="color:var(--success);">${formatVND(item.so_tien_da_nop)}</td>
            <td style="color:var(--danger); font-weight:700;">${formatVND(item.con_no)}</td>
            <td><span class="badge ${badgeClass}">${statusText}</span></td>
            <td style="font-size:12px; color:var(--text-muted);">${item.ghi_chu || ''}</td>
        `;
        tbody.appendChild(tr);
    });
}

// ====================================================================
// 8. ĐIỆN NƯỚC THU HỘ (UC08)
// ====================================================================
async function loadUtilities() {
    const periodSelect = document.getElementById('select-utility-period');
    if (periodSelect && periodSelect.options.length === 0) {
        await loadPeriods();
    }
    const maDot = periodSelect ? periodSelect.value : (state.periods[0]?.ma_dot || 1);
    if (!maDot) return;

    try {
        const res = await API.periods.getDetails(maDot);
        state.utilities = (res.data || []).filter(d => d.loai === 'THU_HO');
        renderUtilitiesTable();
    } catch (e) {
        showToast(`Lỗi nạp điện nước: ${e.message}`, 'error');
    }
}

function renderUtilitiesTable() {
    const tbody = document.getElementById('utilities-tbody');
    if (!tbody) return;
    const periodSelect = document.getElementById('select-utility-period');
    const maDot = periodSelect ? periodSelect.value : '';
    const periodObj = state.periods.find(p => String(p.ma_dot) === String(maDot));
    const periodLabel = periodObj ? periodObj.ten_dot : 'Đợt thu hiện tại';

    const term = (document.getElementById('search-utility')?.value || '').trim().toLowerCase();
    const filtered = state.utilities.filter(u =>
        !term ||
        (u.so_can_ho && u.so_can_ho.toLowerCase().includes(term)) ||
        (u.ten_chu_ho && u.ten_chu_ho.toLowerCase().includes(term)) ||
        (u.ten_khoan_thu && u.ten_khoan_thu.toLowerCase().includes(term))
    );

    tbody.innerHTML = '';
    if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align:center; color:var(--text-muted); padding:20px;">Chưa có hóa đơn điện nước thu hộ nào phù hợp trong đợt này. Nhấn nút "+ Nhập hóa đơn điện / nước" để thêm!</td></tr>`;
        return;
    }

    filtered.forEach(u => {
        const tr = document.createElement('tr');
        const badgeClass = u.trang_thai === 'DA_NOP_DU' ? 'badge-success' : (u.trang_thai === 'NOP_THIEU' ? 'badge-warning' : 'badge-danger');
        const statusText = u.trang_thai === 'DA_NOP_DU' ? 'Đã thu' : (u.trang_thai === 'NOP_THIEU' ? 'Thu thiếu' : 'Chưa thu');
        const uJson = JSON.stringify(u).replace(/"/g, '&quot;');

        tr.innerHTML = `
            <td><strong>${u.so_can_ho}</strong></td>
            <td>${u.ten_chu_ho || '---'}</td>
            <td><code>${periodLabel}</code></td>
            <td><span class="badge badge-warning">${u.ten_khoan_thu}</span></td>
            <td><strong>${formatVND(u.so_tien_phai_nop)}</strong></td>
            <td>${formatVND(u.so_tien_da_nop)}</td>
            <td><span class="badge ${badgeClass}">${statusText}</span></td>
            <td>
                <button class="btn btn-sm btn-secondary" onclick="openEditUtilityModal(${uJson})">✏️ Sửa</button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function openEditUtilityModal(u) {
    const form = document.getElementById('form-utility');
    if (!form) return;
    const periodSelect = document.getElementById('select-utility-period');
    const maDot = u.ma_dot || (periodSelect ? periodSelect.value : '');
    if (maDot) form.querySelector('[name="ma_dot"]').value = maDot;
    if (u.ma_ho) form.querySelector('[name="ma_ho"]').value = u.ma_ho;
    if (u.ma_kt) form.querySelector('[name="ma_kt"]').value = u.ma_kt;
    form.querySelector('[name="so_tien"]').value = u.so_tien_phai_nop || 0;
    form.querySelector('[name="ghi_chu"]').value = u.ghi_chu || '';
    openModal('modal-utility');
}

// ====================================================================
// 9. THU PHÍ & IN BIÊN LAI (UC09)
// ====================================================================
async function findApartmentDebt() {
    const aptInput = document.getElementById('collect-search-apt').value.trim().toUpperCase();
    if (!aptInput) {
        showToast('Vui lòng nhập số căn hộ (ví dụ: A1205)', 'error');
        return;
    }

    try {
        const res = await API.collection.getDebt(aptInput);
        if (!res.success) {
            showToast(res.message, 'error');
            return;
        }

        const ho = res.household;
        const debts = res.debts || [];
        state.currentDebtHousehold = ho;
        state.currentDebtList = debts;

        // Cập nhật thông tin chủ hộ
        document.getElementById('debt-apt-number').textContent = `Căn hộ: ${ho.so_can_ho} (Diện tích: ${ho.dien_tich} m²)`;
        document.getElementById('debt-owner-info').textContent = `Chủ hộ: ${ho.ten_chu_ho || 'Chưa gán'} - SĐT: ${ho.so_dien_thoai || 'Chưa có'}`;

        const totalDebt = debts.reduce((sum, d) => sum + d.con_no, 0);
        document.getElementById('debt-total-amount').textContent = formatVND(totalDebt);

        const checkAll = document.getElementById('check-all-debts');
        if (checkAll) checkAll.checked = false;

        const tbody = document.getElementById('debt-list-tbody');
        tbody.innerHTML = '';

        if (debts.length === 0) {
            tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--success); font-weight:600; padding:20px;">🎉 Căn hộ này đã hoàn thành toàn bộ nghĩa vụ nộp phí! Không còn khoản nợ nào.</td></tr>`;
        } else {
            debts.forEach((d) => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td style="text-align:center;">
                        <input type="checkbox" class="debt-checkbox" data-ma-ct="${d.ma_ct}" data-amount="${d.con_no}" data-fee="${d.ten_khoan_thu.replace(/"/g, '&quot;')}" onchange="updateSelectedDebtsUI()">
                    </td>
                    <td><code>${d.ten_dot}</code></td>
                    <td><strong>${d.ten_khoan_thu}</strong></td>
                    <td>${formatVND(d.so_tien_phai_nop)}</td>
                    <td>${formatVND(d.so_tien_da_nop)}</td>
                    <td style="color:var(--danger); font-weight:700;">${formatVND(d.con_no)}</td>
                    <td>
                        <button class="btn btn-sm btn-success" onclick="openPayModal(${d.ma_ct}, '${d.ten_khoan_thu.replace(/'/g, "\\'")}', ${d.con_no}, '${(ho.ten_chu_ho || '').replace(/'/g, "\\'")}')">
                            💰 Nộp khoản này
                        </button>
                    </td>
                `;
                tbody.appendChild(tr);
            });
        }

        updateSelectedDebtsUI();
        document.getElementById('debt-result-container').style.display = 'block';

    } catch (e) {
        showToast(`Lỗi tìm công nợ: ${e.message}`, 'error');
    }
}

function updateSelectedDebtsUI() {
    const checkboxes = Array.from(document.querySelectorAll('.debt-checkbox'));
    const checked = checkboxes.filter(cb => cb.checked);
    const total = checked.reduce((s, cb) => s + Number(cb.dataset.amount || 0), 0);

    const btn = document.getElementById('btn-collect-selected');
    const countEl = document.getElementById('selected-debt-count');
    const totalEl = document.getElementById('selected-debt-total');
    const checkAll = document.getElementById('check-all-debts');

    if (countEl) countEl.textContent = checked.length;
    if (totalEl) totalEl.textContent = formatVND(total);
    if (btn) btn.style.display = checked.length > 0 ? '' : 'none';
    if (checkAll && checkboxes.length > 0) {
        checkAll.checked = checked.length === checkboxes.length;
    }
}

async function collectSelectedDebts() {
    const checked = Array.from(document.querySelectorAll('.debt-checkbox:checked'));
    if (checked.length === 0) return;

    const total = checked.reduce((s, cb) => s + Number(cb.dataset.amount || 0), 0);
    const ho = state.currentDebtHousehold;
    const confirmed = await bmfmConfirm(
        `Xác nhận thu gộp ${checked.length} khoản nợ của căn hộ ${ho?.so_can_ho || ''} với tổng số tiền ${formatVND(total)}?`,
        'Xác Nhận Thu Gộp Nhiều Khoản',
        `Thu ${formatVND(total)}`
    );
    if (!confirmed) return;

    let successCount = 0;
    let lastReceipt = null;
    for (const cb of checked) {
        try {
            const res = await API.collection.collect({
                ma_ct: Number(cb.dataset.maCt),
                so_tien: Number(cb.dataset.amount),
                nguoi_nop: ho?.ten_chu_ho || `Chủ hộ ${ho?.so_can_ho || ''}`,
                phuong_thuc: 'TIEN_MAT',
                ma_tk_thu: state.currentUser.ma_tk || state.currentUser.id,
                ghi_chu: `Thu gộp tại quầy (${cb.dataset.fee || ''})`
            });
            successCount++;
            if (res.receipt) lastReceipt = res.receipt;
        } catch (e) {
            showToast(`Lỗi thu khoản "${cb.dataset.fee}": ${e.message}`, 'error');
        }
    }

    if (successCount > 0) {
        showToast(`Đã thu thành công ${successCount}/${checked.length} khoản nợ (Tổng: ${formatVND(total)})!`, 'success');
        await findApartmentDebt();
        loadCollectionHistory();
        loadDashboard();
        if (lastReceipt) previewReceipt(lastReceipt);
    }
}

function openPayModal(maCt, feeName, debtAmount, defaultPayer) {
    document.getElementById('pay-ma-ct').value = maCt;
    document.getElementById('pay-fee-name').value = feeName;
    document.getElementById('pay-fee-debt').value = formatVND(debtAmount);
    document.getElementById('pay-fee-input').value = debtAmount;
    document.getElementById('pay-payer-name').value = defaultPayer || '';
    openModal('modal-collect-pay');
}

const RECEIPTS_PAGE_SIZE = 20;

async function loadCollectionHistory() {
    try {
        const res = await API.collection.getReceipts();
        state.receipts = res.data || [];
        state.receiptsPage = 1;
        renderReceiptsTable();
    } catch (e) {
        showToast(`Lỗi nạp biên lai: ${e.message}`, 'error');
    }
}

function renderReceiptsTable() {
    const tbody = document.getElementById('receipts-tbody');
    const paginationEl = document.getElementById('receipts-pagination');
    if (!tbody) return;

    const term = (document.getElementById('search-receipts')?.value || '').trim().toLowerCase();
    const filtered = state.receipts.filter(r =>
        !term ||
        (r.ma_phieu && r.ma_phieu.toLowerCase().includes(term)) ||
        (r.so_can_ho && r.so_can_ho.toLowerCase().includes(term)) ||
        (r.nguoi_nop && r.nguoi_nop.toLowerCase().includes(term)) ||
        (r.ten_khoan_thu && r.ten_khoan_thu.toLowerCase().includes(term)) ||
        (r.ten_thu_ngan && r.ten_thu_ngan.toLowerCase().includes(term))
    );

    const totalPages = Math.max(1, Math.ceil(filtered.length / RECEIPTS_PAGE_SIZE));
    if (state.receiptsPage > totalPages) state.receiptsPage = totalPages;
    const startIdx = (state.receiptsPage - 1) * RECEIPTS_PAGE_SIZE;
    const pageRows = filtered.slice(startIdx, startIdx + RECEIPTS_PAGE_SIZE);

    tbody.innerHTML = '';
    if (pageRows.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; color:var(--text-muted); padding:20px;">Không có phiếu thu nào phù hợp từ khóa tìm kiếm.</td></tr>`;
    } else {
        pageRows.forEach(r => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><code><strong>${r.ma_phieu}</strong></code></td>
                <td><span class="badge badge-primary">Căn ${r.so_can_ho}</span></td>
                <td>${r.ten_khoan_thu}</td>
                <td style="font-weight:700; color:var(--success);">${formatVND(r.so_tien)}</td>
                <td>${r.nguoi_nop}</td>
                <td>${r.phuong_thuc === 'CHUYEN_KHOAN' ? 'Chuyển khoản' : 'Tiền mặt'}</td>
                <td>${r.ten_thu_ngan || 'Kế toán'}</td>
                <td>${r.ngay_nop}</td>
                <td>
                    <button class="btn btn-sm btn-primary" onclick="previewReceipt(${JSON.stringify(r).replace(/"/g, '&quot;')})">
                        🖨️ In Laser
                    </button>
                </td>
            `;
            tbody.appendChild(tr);
        });
    }

    if (paginationEl) {
        if (filtered.length <= RECEIPTS_PAGE_SIZE) {
            paginationEl.innerHTML = filtered.length > 0
                ? `<span class="pagination-info">Hiển thị ${filtered.length} phiếu thu</span>`
                : '';
        } else {
            paginationEl.innerHTML = `
                <button class="btn btn-sm btn-secondary" ${state.receiptsPage <= 1 ? 'disabled' : ''} onclick="changeReceiptsPage(${state.receiptsPage - 1})">◀ Trước</button>
                <span class="pagination-info">Trang ${state.receiptsPage} / ${totalPages} (Tổng ${filtered.length} phiếu)</span>
                <button class="btn btn-sm btn-secondary" ${state.receiptsPage >= totalPages ? 'disabled' : ''} onclick="changeReceiptsPage(${state.receiptsPage + 1})">Sau ▶</button>
            `;
        }
    }
}

function changeReceiptsPage(page) {
    state.receiptsPage = Math.max(1, page);
    renderReceiptsTable();
}

/**
 * Hiển thị Modal Mẫu Biên Lai In Laser Chuẩn Cư Dân (UC09)
 */
function previewReceipt(receipt) {
    document.getElementById('rec-code').textContent = receipt.ma_phieu;
    document.getElementById('rec-apt').textContent = receipt.so_can_ho;
    document.getElementById('rec-area').textContent = receipt.dien_tich || '80';
    document.getElementById('rec-payer').textContent = receipt.nguoi_nop;
    document.getElementById('rec-date').textContent = receipt.ngay_nop || new Date().toLocaleDateString('vi-VN');
    document.getElementById('rec-period').textContent = receipt.ten_dot || 'Kỳ thu hiện hành';
    document.getElementById('rec-cashier').textContent = receipt.ten_thu_ngan || state.currentUser.fullname;

    document.getElementById('rec-fee-name').textContent = receipt.ten_khoan_thu;
    document.getElementById('rec-fee-due').textContent = formatVND(receipt.so_tien_phai_nop || receipt.so_tien);
    document.getElementById('rec-fee-paid').textContent = formatVND(receipt.so_tien);
    document.getElementById('rec-fee-remain').textContent = formatVND(receipt.con_no || 0);

    document.getElementById('rec-amount-num').textContent = formatVND(receipt.so_tien);
    document.getElementById('rec-amount-words').textContent = numberToVietnameseWords(receipt.so_tien);
    document.getElementById('rec-method').textContent = receipt.phuong_thuc === 'CHUYEN_KHOAN' ? 'Chuyển khoản ngân hàng' : 'Tiền mặt tại văn phòng BQL';

    document.getElementById('rec-sign-payer').textContent = receipt.nguoi_nop;
    document.getElementById('rec-sign-cashier').textContent = receipt.ten_thu_ngan || state.currentUser.fullname;

    openModal('modal-receipt-print');
}

// ====================================================================
// 10. THỐNG KÊ & BÁO CÁO (UC10)
// ====================================================================
async function loadReports() {
    try {
        const res = await API.statistics.getOverview();
        const tbody = document.getElementById('report-fees-tbody');
        tbody.innerHTML = '';

        res.data.by_fee.forEach(f => {
            const tr = document.createElement('tr');
            const conNo = f.phai_thu - f.da_thu;
            const rate = f.phai_thu > 0 ? ((f.da_thu / f.phai_thu) * 100).toFixed(1) : 100;

            tr.innerHTML = `
                <td><strong>${f.ten_khoan_thu}</strong></td>
                <td><span class="badge ${f.loai === 'BAT_BUOC' ? 'badge-danger' : 'badge-success'}">${f.loai}</span></td>
                <td>${formatVND(f.phai_thu)}</td>
                <td style="color:var(--success); font-weight:600;">${formatVND(f.da_thu)}</td>
                <td style="color:var(--danger); font-weight:600;">${formatVND(conNo)}</td>
                <td>
                    <div style="display:flex; align-items:center; gap:8px;">
                        <span style="font-weight:700;">${rate}%</span>
                        <div style="flex:1; height:6px; background-color:var(--bg-subtle); border-radius:3px; overflow:hidden;">
                            <div style="width:${rate}%; height:100%; background-color:var(--success);"></div>
                        </div>
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });
    } catch (e) {
        showToast(`Lỗi nạp báo cáo: ${e.message}`, 'error');
    }
}

// ====================================================================
// 11. TÀI KHOẢN & PHÂN QUYỀN (UC11 - PHÊ DUYỆT CHỦ HỘ CHO_DUYET & KHÓA/MỞ)
// ====================================================================
async function loadUsers() {
    try {
        const res = await API.users.getAll();
        state.users = res.data || [];
        renderUsersTable();
    } catch (e) {
        showToast(`Lỗi nạp người dùng: ${e.message}`, 'error');
    }
}

function renderUsersTable() {
    const tbody = document.getElementById('users-tbody');
    if (!tbody) return;

    const term = (document.getElementById('search-user')?.value || '').trim().toLowerCase();
    const roleFilter = document.getElementById('filter-user-role')?.value || 'ALL';
    const statusFilter = document.getElementById('filter-user-status')?.value || 'ALL';

    const filtered = state.users.filter(u => {
        const matchTerm = !term ||
            (u.ten_dang_nhap && u.ten_dang_nhap.toLowerCase().includes(term)) ||
            (u.ho_ten && u.ho_ten.toLowerCase().includes(term)) ||
            (u.so_can_ho && u.so_can_ho.toLowerCase().includes(term));
        const matchRole = roleFilter === 'ALL' || u.vai_tro === roleFilter;
        const matchStatus = statusFilter === 'ALL' || u.trang_thai === statusFilter;
        return matchTerm && matchRole && matchStatus;
    });

    tbody.innerHTML = '';
    if (filtered.length === 0) {
        tbody.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:20px;">Không tìm thấy tài khoản nào phù hợp bộ lọc.</td></tr>`;
        return;
    }

    const isAdmin = state.currentUser.role === 'ADMIN';

    filtered.forEach(u => {
        const tr = document.createElement('tr');
        const isLocked = u.trang_thai === 'KHOA';
        const isPending = u.trang_thai === 'CHO_DUYET';
        const isRootAdmin = u.ten_dang_nhap.toLowerCase() === 'admin' || (u.ma_tk === 1 && u.vai_tro === 'ADMIN');
        const roleBadge = u.vai_tro === 'ADMIN' ? 'badge-danger' : (u.vai_tro === 'BAN_QUAN_LY' ? 'badge-primary' : (u.vai_tro === 'KE_TOAN' ? 'badge-warning' : 'badge-success'));

        let statusHtml = `<span class="badge badge-success">Hoạt động</span>`;
        if (isPending) statusHtml = `<span class="badge badge-warning">⏳ Chờ duyệt (CHO_DUYET)</span>`;
        else if (isLocked) statusHtml = `<span class="badge badge-danger">Bị khóa</span>`;

        let actionHtml = '';
        if (isPending) {
            actionHtml += `<button class="btn btn-sm btn-success" onclick="approveUser(${u.ma_tk})">✅ Phê duyệt</button> `;
            actionHtml += `<button class="btn btn-sm btn-danger" onclick="rejectUser(${u.ma_tk}, '${u.ten_dang_nhap.replace(/'/g, "\\'")}')">❌ Từ chối</button> `;
        }
        if (isAdmin) {
            if (isRootAdmin) {
                actionHtml += `<span class="badge badge-neutral" title="Tài khoản Quản lý viên gốc được bảo vệ (BR-12)">🔒 Admin gốc</span>`;
            } else if (!isPending) {
                actionHtml += `
                    <button class="btn btn-sm ${isLocked ? 'btn-success' : 'btn-danger'}" onclick="toggleUser(${u.ma_tk})">
                        ${isLocked ? 'Mở khóa' : 'Khóa tài khoản'}
                    </button>
                `;
            }
        } else if (!isPending) {
            actionHtml = `<span class="badge badge-neutral">👁️ Đã kích hoạt</span>`;
        }

        tr.innerHTML = `
            <td><code>TK-${u.ma_tk}</code></td>
            <td><strong>${u.ten_dang_nhap}</strong>${u.so_can_ho ? ` <span class="badge badge-primary">Căn ${u.so_can_ho}</span>` : ''}</td>
            <td>${u.ho_ten}</td>
            <td><span class="badge ${roleBadge}">${u.vai_tro}</span></td>
            <td>${u.so_dien_thoai || '---'}</td>
            <td>${statusHtml}</td>
            <td><div style="display:flex; gap:6px; flex-wrap:wrap;">${actionHtml}</div></td>
        `;
        tbody.appendChild(tr);
    });
}

async function approveUser(id) {
    try {
        const res = await API.users.approve(id);
        showToast(res.message || 'Đã phê duyệt tài khoản Chủ hộ thành công!', 'success');
        loadUsers();
    } catch (e) {
        showToast(`Lỗi phê duyệt: ${e.message}`, 'error');
    }
}

async function rejectUser(id, username) {
    const confirmed = await bmfmConfirm(
        `Từ chối và xóa bỏ yêu cầu đăng ký tài khoản "${username}" đang chờ duyệt?`,
        'Từ Chối Tài Khoản Chờ Duyệt',
        'Từ chối & Xóa'
    );
    if (!confirmed) return;
    try {
        const res = await API.users.reject(id);
        showToast(res.message || `Đã từ chối tài khoản ${username}`, 'success');
        loadUsers();
    } catch (e) {
        showToast(`Lỗi từ chối tài khoản: ${e.message}`, 'error');
    }
}

async function toggleUser(id) {
    try {
        const res = await API.users.toggleStatus(id);
        showToast(res.message || 'Đã cập nhật trạng thái tài khoản', 'success');
        loadUsers();
    } catch (e) {
        showToast(`Lỗi: ${e.message}`, 'error');
    }
}

// ====================================================================
// 12. SAO LƯU & PHỤC HỒI CSDL (UC12)
// ====================================================================
async function loadSystemSummary() {
    const box = document.getElementById('backup-summary-box');
    if (!box || state.currentUser.role !== 'ADMIN') return;
    try {
        const res = await API.system.backup();
        const tables = res.tables || res.data || {};
        const tableNames = Object.keys(tables).filter(k => Array.isArray(tables[k]));
        const totalRows = tableNames.reduce((sum, k) => sum + tables[k].length, 0);
        const pills = tableNames.map(k => `<span class="badge badge-primary" style="margin:3px;">${k}: ${tables[k].length}</span>`).join('');
        box.innerHTML = `
            <div style="font-weight:700; color:var(--text-primary); margin-bottom:8px;">
                📊 Hiện trạng CSDL: ${tableNames.length} bảng thực thể • Tổng ${totalRows} bản ghi
            </div>
            <div style="display:flex; flex-wrap:wrap; gap:2px;">${pills}</div>
        `;
    } catch (e) {
        box.innerHTML = `<span style="color:var(--danger);">Không thể đọc tóm tắt CSDL: ${e.message}</span>`;
    }
}

function previewRestoreFile(file) {
    const previewBox = document.getElementById('restore-preview-box');
    if (!previewBox) return;
    if (!file) {
        previewBox.style.display = 'none';
        return;
    }
    const reader = new FileReader();
    reader.onload = (e) => {
        try {
            const data = JSON.parse(e.target.result);
            const tables = data.tables || data.data || data;
            const tableNames = Object.keys(tables).filter(k => Array.isArray(tables[k]));
            const totalRows = tableNames.reduce((s, k) => s + tables[k].length, 0);
            previewBox.style.display = 'block';
            previewBox.innerHTML = `
                <strong>🔍 Xem trước tệp sao lưu:</strong> <code>${file.name}</code> (${(file.size / 1024).toFixed(1)} KB)<br>
                <span>Gồm <strong>${tableNames.length} bảng</strong> • <strong>${totalRows} bản ghi</strong>${data.exported_at ? ` • Xuất lúc: ${data.exported_at}` : ''}.</span>
            `;
        } catch (err) {
            previewBox.style.display = 'block';
            previewBox.innerHTML = `<span style="color:var(--danger);">❌ Tệp JSON không hợp lệ: ${err.message}</span>`;
        }
    };
    reader.readAsText(file);
}

async function downloadBackup() {
    try {
        const res = await API.system.backup();
        const blob = new Blob([JSON.stringify(res, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `bluemoon_backup_${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        showToast('Đã tải xuống bản sao lưu CSDL thành công!', 'success');
    } catch (e) {
        showToast(`Lỗi sao lưu: ${e.message}`, 'error');
    }
}

async function executeRestore() {
    const fileInput = document.getElementById('file-restore');
    if (!fileInput.files || fileInput.files.length === 0) {
        showToast('Vui lòng chọn tệp tin JSON sao lưu!', 'error');
        return;
    }

    const confirmed = await bmfmConfirm(
        'CẢNH BÁO: Thao tác này sẽ ghi đè toàn bộ dữ liệu hiện tại bằng dữ liệu trong bản sao lưu! Bạn có chắc chắn muốn khôi phục?',
        'Xác Nhận Phục Hồi CSDL',
        'Khôi phục ngay'
    );
    if (!confirmed) return;

    const file = fileInput.files[0];
    const reader = new FileReader();
    reader.onload = async (e) => {
        try {
            const data = JSON.parse(e.target.result);
            const res = await API.system.restore(data);
            showToast(res.message, 'success');
            loadSystemSummary();
            loadUsers();
            loadAdminProposals();
        } catch (err) {
            showToast(`Lỗi phục hồi: ${err.message}`, 'error');
        }
    };
    reader.readAsText(file);
}

// ====================================================================
// 13. CỔNG CƯ DÂN & ĐÓNG TIỀN ONLINE (VAI TRÒ KHÁCH/CHỦ HỘ)
// ====================================================================
let currentResidentPortalData = null;

async function loadResidentPortal(maHo = 1) {
    try {
        const res = await API.resident.getPortal(maHo);
        if (!res.success) {
            showToast(res.message, 'error');
            return;
        }

        const data = res.data;
        currentResidentPortalData = data;
        const apt = data.apartment;

        // Banner thông tin căn hộ
        document.getElementById('res-apt-title').textContent = `Căn hộ: ${apt.so_can_ho}`;
        document.getElementById('res-apt-desc').textContent = `Chủ hộ: ${apt.ten_chu_ho || 'Chưa gán'} • SĐT: ${apt.sdt_chu_ho || 'Chưa có'} • Diện tích: ${apt.dien_tich} m² • Tầng: ${apt.so_tang}`;

        // Thống kê nợ
        const totalDebt = data.bills.reduce((sum, b) => sum + b.con_no, 0);
        const unpaidBills = data.bills.filter(b => b.con_no > 0);

        document.getElementById('res-banner-debt').textContent = formatVND(totalDebt);
        document.getElementById('res-stat-debt').textContent = formatVND(totalDebt);
        document.getElementById('res-stat-count').textContent = `${unpaidBills.length} khoản chưa thanh toán`;

        // Hạn nộp gần nhất
        let nearestDeadline = '25/11/2026';
        if (unpaidBills.length > 0 && unpaidBills[0].han_nop) {
            nearestDeadline = unpaidBills[0].han_nop;
        }
        document.getElementById('res-stat-deadline').textContent = nearestDeadline;

        // Bảng hóa đơn các khoản phí & Hạn nộp (có lọc & chọn nhiều khoản)
        renderResidentBills();

        // Bảng lịch sử phiếu thu & Hóa đơn điện tử online
        const tbodyReceipts = document.getElementById('res-receipts-tbody');
        tbodyReceipts.innerHTML = '';
        if (data.receipts.length === 0) {
            tbodyReceipts.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:16px;">Chưa có giao dịch thanh toán nào được ghi nhận.</td></tr>`;
        } else {
            data.receipts.forEach(r => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><code><strong>${r.ma_phieu}</strong></code></td>
                    <td>${r.ten_khoan_thu}</td>
                    <td>${r.ten_dot}</td>
                    <td style="color:var(--success); font-weight:700;">${formatVND(r.so_tien)}</td>
                    <td>${r.ngay_nop}</td>
                    <td><span class="badge badge-primary">${r.phuong_thuc === 'CHUYEN_KHOAN' ? 'Chuyển khoản VietQR' : 'Tiền mặt'}</span></td>
                    <td>
                        <div style="display:flex; gap:6px; flex-wrap:wrap;">
                            <button class="btn btn-sm btn-primary" onclick="previewReceipt(${JSON.stringify(r).replace(/"/g, '&quot;')})">
                                📄 Biên lai
                            </button>
                            <button class="btn btn-sm btn-info" onclick="previewInvoice(${JSON.stringify(r).replace(/"/g, '&quot;')})">
                                🧾 Hóa Đơn Online
                            </button>
                        </div>
                    </td>
                `;
                tbodyReceipts.appendChild(tr);
            });
        }

        // Bảng thành viên gia đình
        const tbodyMembers = document.getElementById('res-members-tbody');
        tbodyMembers.innerHTML = '';
        data.members.forEach(m => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td><strong>${m.ho_ten}</strong></td>
                <td><span class="badge ${m.quan_he_chu_ho === 'Chủ hộ' ? 'badge-success' : 'badge-neutral'}">${m.quan_he_chu_ho}</span></td>
                <td>${m.ngay_sinh}</td>
                <td><code>${m.so_cccd || '---'}</code></td>
            `;
            tbodyMembers.appendChild(tr);
        });

        // Bảng xe cộ (hiển thị đầy đủ cả 3 loại phương tiện)
        const tbodyVehicles = document.getElementById('res-vehicles-tbody');
        tbodyVehicles.innerHTML = '';
        if (data.vehicles.length === 0) {
            tbodyVehicles.innerHTML = `<tr><td colspan="3" style="text-align:center; color:var(--text-muted);">Căn hộ chưa đăng ký gửi phương tiện nào.</td></tr>`;
        } else {
            data.vehicles.forEach(v => {
                const tr = document.createElement('tr');
                const typeLabel = v.loai_xe === 'O_TO'
                    ? '🚗 Ô tô (1.200.000 đ)'
                    : (v.loai_xe === 'XE_MAY' ? '🛵 Xe máy (70.000 đ)' : '🚲 Xe đạp điện (40.000 đ)');
                tr.innerHTML = `
                    <td><code><strong>${v.bien_so}</strong></code></td>
                    <td>${typeLabel}</td>
                    <td>${v.ten_xe || '---'}</td>
                `;
                tbodyVehicles.appendChild(tr);
            });
        }

        // Bảng kiến nghị & đề xuất của căn hộ gửi tới Ban Quản Lý (đủ 7 cột khớp thead)
        const tbodyProposals = document.getElementById('res-proposals-tbody');
        if (tbodyProposals) {
            tbodyProposals.innerHTML = '';
            const proposals = data.proposals || [];
            if (proposals.length === 0) {
                tbodyProposals.innerHTML = `<tr><td colspan="7" style="text-align:center; color:var(--text-muted); padding:16px;">Căn hộ chưa gửi đề xuất, kiến nghị nào tới Ban Quản Lý.</td></tr>`;
            } else {
                proposals.forEach(p => {
                    const tr = document.createElement('tr');
                    let badgeClass = 'badge-pending';
                    let statusText = 'Chờ BQL duyệt';
                    if (p.trang_thai === 'DA_DUYET') { badgeClass = 'badge-approved'; statusText = 'Đã duyệt'; }
                    else if (p.trang_thai === 'DANG_XU_LY') { badgeClass = 'badge-processing'; statusText = 'Đang xử lý'; }
                    else if (p.trang_thai === 'DA_XU_LY' || p.trang_thai === 'HOAN_THANH') { badgeClass = 'badge-completed'; statusText = 'Đã hoàn thành'; }
                    else if (p.trang_thai === 'TU_CHOI') { badgeClass = 'badge-rejected'; statusText = 'Từ chối'; }

                    const idVal = p.ma_yc || p.ma_kn;
                    const replyVal = p.phan_hoi || p.phan_hoi_bql;
                    tr.innerHTML = `
                        <td><code>KN-${idVal}</code></td>
                        <td><strong>${p.tieu_de}</strong></td>
                        <td><span class="badge badge-neutral">${p.loai_yeu_cau}</span></td>
                        <td>${p.ngay_gui || '---'}</td>
                        <td><span class="badge ${badgeClass}">${statusText}</span></td>
                        <td style="font-size:12.5px; color:var(--text-secondary); max-width:260px; white-space:normal; line-height:1.4;">${p.noi_dung || '---'}</td>
                        <td>
                            <div style="font-size:12.5px;">${replyVal || '<span style="color:var(--text-muted)">BQL chưa phản hồi</span>'}</div>
                            ${p.nguoi_duyet ? `<div style="font-size:11px; color:var(--primary); margin-top:2px;">Duyệt bởi: <strong>${p.nguoi_duyet}</strong>${p.ngay_duyet ? ` (${p.ngay_duyet})` : ''}</div>` : ''}
                        </td>
                    `;
                    tbodyProposals.appendChild(tr);
                });
            }
        }

    } catch (e) {
        showToast(`Lỗi nạp thông tin cư dân: ${e.message}`, 'error');
    }
}

function renderResidentBills() {
    const tbodyBills = document.getElementById('res-bills-tbody');
    if (!tbodyBills || !currentResidentPortalData) return;

    const apt = currentResidentPortalData.apartment;
    const filterVal = document.getElementById('filter-res-bills')?.value || 'ALL';
    const bills = (currentResidentPortalData.bills || []).filter(b => {
        if (filterVal === 'UNPAID') return b.con_no > 0;
        if (filterVal === 'PAID') return b.con_no <= 0;
        return true;
    });

    const checkAll = document.getElementById('res-check-all-bills');
    if (checkAll) checkAll.checked = false;

    tbodyBills.innerHTML = '';
    if (bills.length === 0) {
        tbodyBills.innerHTML = `<tr><td colspan="9" style="text-align:center; color:var(--text-muted); padding:20px;">Không có hóa đơn nào phù hợp bộ lọc hiện tại.</td></tr>`;
        updateResidentSelectedBillsUI();
        return;
    }

    bills.forEach((b) => {
        const tr = document.createElement('tr');
        const isPaid = b.con_no <= 0;
        const statusBadge = isPaid
            ? '<span class="badge badge-success">Đã nộp đủ</span>'
            : (b.so_tien_da_nop > 0 ? '<span class="badge badge-warning">Nộp thiếu</span>' : '<span class="badge badge-danger">Chưa nộp</span>');

        let deadlineBadge = `<span class="badge badge-neutral">${b.han_nop || 'Định kỳ'}</span>`;
        if (!isPaid && b.han_nop) {
            const today = new Date().toISOString().slice(0, 10);
            if (today > b.han_nop) {
                deadlineBadge = `<span class="badge badge-danger">⚠️ Quá hạn (${b.han_nop})</span>`;
            } else {
                deadlineBadge = `<span class="badge badge-warning">⏰ Hạn nộp: ${b.han_nop}</span>`;
            }
        }

        const checkboxCell = isPaid
            ? `<span title="Đã thanh toán">✅</span>`
            : `<input type="checkbox" class="res-bill-checkbox" data-ma-ct="${b.ma_ct}" data-amount="${b.con_no}" data-fee="${b.ten_khoan_thu.replace(/"/g, '&quot;')}" onchange="updateResidentSelectedBillsUI()">`;

        const payBtn = isPaid
            ? `<button class="btn btn-sm btn-info" onclick="exportOnlineInvoiceFromBill(${JSON.stringify(b).replace(/"/g, '&quot;')})">🧾 Hóa đơn điện tử</button>`
            : `<button class="btn btn-sm btn-success" onclick="openOnlinePayment(${b.ma_ct}, '${b.ten_khoan_thu.replace(/'/g, "\\'")}', ${b.con_no}, '${apt.so_can_ho}')">
                 📲 Nộp tiền Online
               </button>`;

        tr.innerHTML = `
            <td style="text-align:center;">${checkboxCell}</td>
            <td><strong>${b.ten_khoan_thu}</strong></td>
            <td><code>${b.ten_dot}</code></td>
            <td>${deadlineBadge}</td>
            <td>${formatVND(b.so_tien_phai_nop)}</td>
            <td style="color:var(--success);">${formatVND(b.so_tien_da_nop)}</td>
            <td style="color:var(--danger); font-weight:700;">${formatVND(b.con_no)}</td>
            <td>${statusBadge}</td>
            <td>${payBtn}</td>
        `;
        tbodyBills.appendChild(tr);
    });
    updateResidentSelectedBillsUI();
}

function updateResidentSelectedBillsUI() {
    const checkboxes = Array.from(document.querySelectorAll('.res-bill-checkbox'));
    const checked = checkboxes.filter(cb => cb.checked);
    const btn = document.getElementById('btn-resident-pay-selected');
    const countEl = document.getElementById('res-selected-count');
    const checkAll = document.getElementById('res-check-all-bills');

    if (countEl) countEl.textContent = checked.length;
    if (btn) btn.style.display = checked.length > 0 ? '' : 'none';
    if (checkAll && checkboxes.length > 0) {
        checkAll.checked = checked.length === checkboxes.length;
    }
}

let currentOnlinePaymentPayload = null;

function openOnlinePayment(maCt, feeTitle, amount, soCanHo, batchItems = null) {
    document.getElementById('online-pay-ma-ct').value = maCt;
    document.getElementById('online-pay-fee-title').textContent = feeTitle;
    document.getElementById('online-pay-amount').textContent = formatVND(amount);

    const todayStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
    const randSuffix = String(Math.floor(1000 + Math.random() * 9000));
    const maGiaoDich = `GD-${todayStr}-${randSuffix}`;

    currentOnlinePaymentPayload = {
        ma_giao_dich: maGiaoDich,
        ma_ct: maCt,
        so_tien: Math.round(amount),
        items: batchItems || [{ ma_ct: Number(maCt), so_tien: Math.round(amount) }]
    };
    
    // Tạo nội dung chuyển khoản tự động kèm Mã giao dịch (BR-14)
    const cleanFee = feeTitle.replace(/[^a-zA-Z0-9 ]/g, '').slice(0, 12);
    const memo = `BMFM ${soCanHo} ${maGiaoDich} ${cleanFee}`.toUpperCase();
    document.getElementById('online-pay-memo').textContent = memo;

    // Sinh mã QR ngân hàng chuẩn VietQR
    const qrUrl = `https://img.vietqr.io/image/970422-0987654321-compact2.png?amount=${Math.round(amount)}&addInfo=${encodeURIComponent(memo)}&accountName=BAN%20QUAN%20LY%20CHUNG%20CU%20BLUE%20MOON`;
    document.getElementById('vietqr-img').src = qrUrl;

    openModal('modal-resident-pay');
}

// ====================================================================
// CHỨC NĂNG CƯ DÂN: CẬP NHẬT CĂN HỘ, THÀNH VIÊN, XE, ĐỀ XUẤT
// ====================================================================

function openResidentApartmentModal() {
    if (!currentResidentPortalData || !currentResidentPortalData.apartment) return;
    const apt = currentResidentPortalData.apartment;
    const codeEl = document.getElementById('res-apt-code');
    const areaEl = document.getElementById('res-apt-area');
    const ownerEl = document.getElementById('res-apt-owner');
    const phoneEl = document.getElementById('res-apt-phone');

    if (codeEl) codeEl.value = apt.so_can_ho || '';
    if (areaEl) areaEl.value = apt.dien_tich || '';
    if (ownerEl) ownerEl.value = apt.ten_chu_ho || '';
    if (phoneEl) phoneEl.value = apt.sdt_chu_ho || '';
    openModal('modal-resident-apartment');
}

async function handleUpdateResidentApartment() {
    const phone = document.getElementById('res-apt-phone')?.value.trim();
    const owner = document.getElementById('res-apt-owner')?.value.trim();

    try {
        const res = await API.resident.updateApartment({
            so_dien_thoai: phone,
            ten_chu_ho: owner
        });
        showToast(res.message, 'success');
        closeModal('modal-resident-apartment');
        loadResidentPortal(state.currentUser.ma_ho || 6);
    } catch (e) {
        showToast(`Lỗi cập nhật căn hộ: ${e.message}`, 'error');
    }
}

function openResidentMemberModal() {
    document.getElementById('form-resident-member')?.reset();
    openModal('modal-resident-member');
}

async function handleAddResidentMember() {
    const hoTen = document.getElementById('res-mem-name')?.value.trim();
    const quanHe = document.getElementById('res-mem-relation')?.value;
    const gioiTinh = document.getElementById('res-mem-gender')?.value;
    const ngaySinh = document.getElementById('res-mem-dob')?.value;
    const soCccd = document.getElementById('res-mem-cccd')?.value.trim();
    const sdt = document.getElementById('res-mem-phone')?.value.trim();

    if (!hoTen || !quanHe || !ngaySinh) {
        showToast('Vui lòng nhập họ tên, quan hệ và ngày sinh!', 'error');
        return;
    }

    try {
        const res = await API.resident.addMember({
            ho_ten: hoTen,
            quan_he_chu_ho: quanHe,
            gioi_tinh: gioiTinh,
            ngay_sinh: ngaySinh,
            so_cccd: soCccd,
            so_dien_thoai: sdt
        });
        showToast(res.message, 'success');
        closeModal('modal-resident-member');
        document.getElementById('form-resident-member')?.reset();
        loadResidentPortal(state.currentUser.ma_ho || 6);
    } catch (e) {
        showToast(`Lỗi thêm thành viên: ${e.message}`, 'error');
    }
}

function openResidentVehicleModal() {
    document.getElementById('form-resident-vehicle')?.reset();
    openModal('modal-resident-vehicle');
}

async function handleAddResidentVehicle() {
    const loaiXe = document.getElementById('res-veh-type')?.value;
    const bienSo = document.getElementById('res-veh-plate')?.value.trim().toUpperCase();
    const tenXe = document.getElementById('res-veh-model')?.value.trim();

    if (!bienSo || !loaiXe) {
        showToast('Vui lòng nhập biển số và chọn loại phương tiện!', 'error');
        return;
    }

    try {
        const res = await API.resident.addVehicle({
            loai_xe: loaiXe,
            bien_so: bienSo,
            ten_xe: tenXe
        });
        showToast(res.message, 'success');
        closeModal('modal-resident-vehicle');
        document.getElementById('form-resident-vehicle')?.reset();
        loadResidentPortal(state.currentUser.ma_ho || 6);
    } catch (e) {
        showToast(`Lỗi đăng ký xe: ${e.message}`, 'error');
    }
}

function openResidentProposalModal() {
    document.getElementById('form-resident-proposal')?.reset();
    const senderEl = document.getElementById('res-prop-sender');
    if (senderEl) {
        senderEl.value = (currentResidentPortalData?.apartment?.ten_chu_ho || state.currentUser.fullname || '') + 
                         ` (Căn ${currentResidentPortalData?.apartment?.so_can_ho || ''})`;
    }
    openModal('modal-resident-proposal');
}

async function handleAddResidentProposal() {
    const tieuDe = document.getElementById('res-prop-title')?.value.trim();
    const loaiYeuCau = document.getElementById('res-prop-type')?.value;
    const noiDung = document.getElementById('res-prop-content')?.value.trim();

    if (!tieuDe || !noiDung) {
        showToast('Vui lòng nhập tiêu đề và nội dung kiến nghị/đề xuất!', 'error');
        return;
    }

    try {
        const res = await API.proposals.create({
            tieu_de: tieuDe,
            loai_yeu_cau: loaiYeuCau,
            noi_dung: noiDung,
            nguoi_gui: currentResidentPortalData?.apartment?.ten_chu_ho || state.currentUser.fullname,
            sdt_nguoi_gui: currentResidentPortalData?.apartment?.sdt_chu_ho || state.currentUser.so_dien_thoai
        });
        showToast(res.message, 'success');
        closeModal('modal-resident-proposal');
        document.getElementById('form-resident-proposal')?.reset();
        loadResidentPortal(state.currentUser.ma_ho || 6);
    } catch (e) {
        showToast(`Lỗi gửi đề xuất: ${e.message}`, 'error');
    }
}

// ====================================================================
// QUẢN LÝ DUYỆT ĐỀ XUẤT & KIẾN NGHỊ DÀNH CHO ADMIN & BAN QUẢN LÝ
// ====================================================================
let adminProposalsList = [];
let currentFilterProposalStatus = 'ALL';

async function loadAdminProposals() {
    try {
        const res = await API.proposals.getAll();
        adminProposalsList = res.data || [];
        const allEl = document.getElementById('count-prop-all');
        const pendingEl = document.getElementById('count-prop-pending');
        if (allEl) allEl.textContent = adminProposalsList.length;
        if (pendingEl) pendingEl.textContent = adminProposalsList.filter(p => p.trang_thai === 'CHO_DUYET').length;
        filterAdminProposals(currentFilterProposalStatus);
    } catch (e) {
        showToast(`Lỗi nạp danh sách đề xuất: ${e.message}`, 'error');
    }
}

function filterAdminProposals(status, btnEl = null) {
    currentFilterProposalStatus = status;
    document.querySelectorAll('#tab-proposals .filter-group .btn').forEach(b => {
        b.classList.remove('active');
        if (btnEl && b === btnEl) {
            b.classList.add('active');
        } else if (!btnEl && (b.getAttribute('onclick') || '').includes(`'${status}'`)) {
            b.classList.add('active');
        }
    });

    let filtered = adminProposalsList;
    if (status !== 'ALL') {
        filtered = adminProposalsList.filter(p => {
            if (status === 'DA_XU_LY') return p.trang_thai === 'DA_XU_LY' || p.trang_thai === 'HOAN_THANH';
            return p.trang_thai === status;
        });
    }
    renderAdminProposals(filtered);
}

function renderAdminProposals(list) {
    const tbody = document.getElementById('admin-proposals-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';

    if (list.length === 0) {
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center; color:var(--text-muted); padding:24px;">Không có đề xuất hoặc kiến nghị nào phù hợp với bộ lọc.</td></tr>`;
        return;
    }

    list.forEach(p => {
        const tr = document.createElement('tr');
        let badgeClass = 'badge-pending';
        let statusText = 'Chờ BQL duyệt';
        if (p.trang_thai === 'DA_DUYET') { badgeClass = 'badge-approved'; statusText = 'Đã duyệt'; }
        else if (p.trang_thai === 'DANG_XU_LY') { badgeClass = 'badge-processing'; statusText = 'Đang xử lý'; }
        else if (p.trang_thai === 'DA_XU_LY' || p.trang_thai === 'HOAN_THANH') { badgeClass = 'badge-completed'; statusText = 'Đã xử lý'; }
        else if (p.trang_thai === 'TU_CHOI') { badgeClass = 'badge-rejected'; statusText = 'Từ chối'; }

        const idVal = p.ma_yc || p.ma_kn;
        const replyVal = p.phan_hoi || p.phan_hoi_bql;

        tr.innerHTML = `
            <td><code>KN-${idVal}</code></td>
            <td><span class="badge badge-primary">Căn ${p.so_can_ho}</span></td>
            <td>
                <strong>${p.nguoi_gui || 'Cư dân'}</strong>
                ${p.sdt_nguoi_gui ? `<div style="font-size:11.5px; color:var(--text-muted);">${p.sdt_nguoi_gui}</div>` : ''}
            </td>
            <td>
                <strong>${p.tieu_de}</strong>
                <div style="font-size:12.5px; color:var(--text-secondary); margin-top:3px; max-width:300px; white-space:normal; line-height:1.4;">${p.noi_dung}</div>
            </td>
            <td><span class="badge badge-neutral">${p.loai_yeu_cau}</span></td>
            <td>${p.ngay_gui || '---'}</td>
            <td><span class="badge ${badgeClass}">${statusText}</span></td>
            <td>
                <div style="font-size:12.5px;">${replyVal || '<span style="color:var(--text-muted)">Chưa có phản hồi</span>'}</div>
                ${p.nguoi_duyet ? `<div style="font-size:11px; color:var(--primary); margin-top:2px;">Duyệt: <strong>${p.nguoi_duyet}</strong></div>` : ''}
            </td>
            <td>
                <button class="btn btn-sm btn-primary" onclick="openReviewProposalModal(${JSON.stringify(p).replace(/"/g, '&quot;')})">
                    ✍️ Duyệt & Trả lời
                </button>
            </td>
        `;
        tbody.appendChild(tr);
    });
}

function openReviewProposalModal(proposal) {
    const idEl = document.getElementById('rev-prop-id');
    const aptEl = document.getElementById('rev-prop-apt');
    const senderEl = document.getElementById('rev-prop-sender');
    const dateEl = document.getElementById('rev-prop-date');
    const titleEl = document.getElementById('rev-prop-title');
    const contentEl = document.getElementById('rev-prop-content');
    const statusEl = document.getElementById('rev-prop-status');
    const replyEl = document.getElementById('rev-prop-reply');

    if (idEl) idEl.value = proposal.ma_yc || proposal.ma_kn;
    if (aptEl) aptEl.textContent = proposal.so_can_ho || 'A1205';
    if (senderEl) senderEl.textContent = `${proposal.nguoi_gui || ''} ${proposal.sdt_nguoi_gui ? `(${proposal.sdt_nguoi_gui})` : ''}`;
    if (dateEl) dateEl.textContent = proposal.ngay_gui || '';
    if (titleEl) titleEl.textContent = proposal.tieu_de || '';
    if (contentEl) contentEl.textContent = proposal.noi_dung || '';
    if (statusEl) statusEl.value = proposal.trang_thai;
    if (replyEl) {
        replyEl.value = proposal.phan_hoi || proposal.phan_hoi_bql || '';
        const isBql = state.currentUser.role === 'BAN_QUAN_LY';
        replyEl.readOnly = !isBql;
        replyEl.required = isBql;
        replyEl.placeholder = isBql
            ? 'Nhập câu trả lời hoặc biện pháp giải quyết chính thức của Ban Quản Lý...'
            : 'Chỉ Ban Quản Lý (BAN_QUAN_LY) mới có thẩm quyền ghi nội dung trả lời kiến nghị (BR-15). Admin chỉ duyệt trạng thái.';
        replyEl.style.backgroundColor = isBql ? '' : 'var(--bg-subtle)';
    }

    openModal('modal-review-proposal');
}

async function handleSaveProposalReview() {
    const maKn = document.getElementById('rev-prop-id')?.value;
    const status = document.getElementById('rev-prop-status')?.value;
    const reply = document.getElementById('rev-prop-reply')?.value.trim();
    const isBql = state.currentUser.role === 'BAN_QUAN_LY';

    if (isBql && !reply) {
        showToast('Vui lòng nhập nội dung ý kiến hoặc giải pháp phản hồi của Ban Quản Lý cho cư dân!', 'error');
        return;
    }

    try {
        const payload = {
            ma_yc: maKn,
            ma_kn: maKn,
            trang_thai: status,
            nguoi_duyet: state.currentUser.fullname || (isBql ? 'Ban Quản Lý' : 'Admin Quản Lý')
        };
        if (isBql) {
            payload.phan_hoi = reply;
            payload.phan_hoi_bql = reply;
        }
        const res = await API.proposals.review(payload);
        showToast(res.message, 'success');
        closeModal('modal-review-proposal');
        loadAdminProposals();
    } catch (e) {
        showToast(`Lỗi duyệt đề xuất: ${e.message}`, 'error');
    }
}

// ====================================================================
// HÓA ĐƠN ĐIỆN TỬ ONLINE CHUẨN VAT (E-INVOICE VIEWER & PRINT)
// ====================================================================
function previewInvoice(data) {
    const invCode = data.ma_phieu
        ? String(data.ma_phieu).startsWith('PT-') ? String(data.ma_phieu) : `INV-2026-${String(data.ma_phieu).padStart(6, '0')}`
        : `INV-2026-${Math.floor(100000 + Math.random() * 900000)}`;
    const amount = Number(data.so_tien || data.so_tien_da_nop || data.so_tien_phai_nop || 0);
    const aptNumber = data.so_can_ho || (currentResidentPortalData?.apartment?.so_can_ho) || 'A1205';
    const customerName = data.nguoi_nop || (currentResidentPortalData?.apartment?.ten_chu_ho) || state.currentUser.fullname || 'Cư dân Blue Moon';
    const feeName = data.ten_khoan_thu || 'Phí quản lý & dịch vụ vận hành chung cư';
    const periodName = data.ten_dot || 'Kỳ thu hiện hành';
    const paymentMethod = data.phuong_thuc === 'CHUYEN_KHOAN' ? 'Chuyển khoản VietQR 24/7' : 'Tiền mặt tại văn phòng BQL';
    const dateStr = data.ngay_nop || new Date().toISOString().slice(0, 10);

    const setEl = (id, text) => {
        const el = document.getElementById(id);
        if (el) el.textContent = text;
    };

    setEl('inv-code', invCode);
    setEl('inv-date', `Ngày: ${dateStr}`);
    setEl('inv-customer', customerName);
    setEl('inv-apartment', `Căn hộ ${aptNumber}`);
    setEl('inv-method', paymentMethod);
    setEl('inv-period', periodName);
    setEl('inv-fee-name', feeName);
    setEl('inv-amount', formatVND(amount));
    setEl('inv-total', formatVND(amount));
    setEl('inv-words', numberToVietnameseWords(amount));
    setEl('inv-payer-sign', customerName);

    openModal('modal-invoice-preview');
}

function exportOnlineInvoiceFromBill(bill) {
    previewInvoice({
        ma_phieu: bill.ma_ct,
        ten_khoan_thu: bill.ten_khoan_thu,
        ten_dot: bill.ten_dot || 'Kỳ thu định kỳ',
        so_tien: bill.so_tien_da_nop > 0 ? bill.so_tien_da_nop : bill.so_tien_phai_nop,
        nguoi_nop: currentResidentPortalData?.apartment?.ten_chu_ho || state.currentUser.fullname,
        so_can_ho: currentResidentPortalData?.apartment?.so_can_ho,
        phuong_thuc: 'CHUYEN_KHOAN',
        ngay_nop: new Date().toISOString().slice(0, 10)
    });
}

// ====================================================================
// KHỞI TẠO CÁC SỰ KIỆN SUBMIT FORM & BỘ LỌC TÌM KIẾM
// ====================================================================
function initFormListeners() {
    // 1. Thêm / Cập nhật Căn hộ
    document.getElementById('btn-add-apartment')?.addEventListener('click', openCreateApartmentModal);
    document.getElementById('btn-save-apartment')?.addEventListener('click', async () => {
        const form = document.getElementById('form-apartment');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        const maHo = data.ma_ho;

        try {
            const res = maHo
                ? await API.apartments.update(maHo, data)
                : await API.apartments.create(data);
            showToast(res.message, 'success');
            closeModal('modal-apartment');
            form.reset();
            loadApartments();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 2. Thêm / Cập nhật Nhân khẩu
    document.getElementById('btn-add-resident')?.addEventListener('click', openCreateResidentModal);
    document.getElementById('btn-save-resident')?.addEventListener('click', async () => {
        const form = document.getElementById('form-resident');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        const maNk = data.ma_nk;

        try {
            const res = maNk
                ? await API.residents.update(maNk, data)
                : await API.residents.create(data);
            showToast(res.message, 'success');
            closeModal('modal-resident');
            form.reset();
            loadResidents();
            loadApartments();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 3. Đăng ký / Cập nhật Tạm trú / Tạm vắng
    document.getElementById('btn-add-temporary')?.addEventListener('click', openCreateTemporaryModal);
    document.getElementById('btn-save-temp')?.addEventListener('click', async () => {
        const form = document.getElementById('form-temporary-add');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        const maTtv = data.ma_ttv;

        try {
            const res = maTtv
                ? await API.temporary.update(maTtv, data)
                : await API.temporary.create(data);
            showToast(res.message, 'success');
            closeModal('modal-temporary-add');
            form.reset();
            loadTemporaryResidence();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 4. Đăng ký / Cập nhật Phương tiện
    document.getElementById('btn-add-vehicle')?.addEventListener('click', openCreateVehicleModal);
    document.getElementById('btn-save-vehicle')?.addEventListener('click', async () => {
        const form = document.getElementById('form-vehicle');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        const maPt = data.ma_pt;

        try {
            const res = maPt
                ? await API.vehicles.update(maPt, data)
                : await API.vehicles.create(data);
            showToast(res.message, 'success');
            closeModal('modal-vehicle');
            form.reset();
            loadVehicles();
            loadApartments();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 4b. Thêm / Cập nhật Danh mục khoản thu (UC06)
    document.getElementById('btn-add-fee')?.addEventListener('click', openCreateFeeModal);
    document.getElementById('btn-save-fee')?.addEventListener('click', async () => {
        const form = document.getElementById('form-fee');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        const maKt = data.ma_kt;

        try {
            const res = maKt
                ? await API.fees.update(maKt, data)
                : await API.fees.create(data);
            showToast(res.message, 'success');
            closeModal('modal-fee');
            form.reset();
            loadFees();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 5. Thêm Đợt thu phí & Lọc bảng kê chi tiết đợt thu
    document.getElementById('btn-add-period')?.addEventListener('click', () => openModal('modal-period'));
    document.getElementById('btn-save-period')?.addEventListener('click', async () => {
        const form = document.getElementById('form-period');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());

        try {
            const res = await API.periods.create(data);
            showToast(res.message, 'success');
            closeModal('modal-period');
            form.reset();
            loadPeriods();
            loadDashboard();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });
    document.getElementById('search-period-detail')?.addEventListener('input', renderPeriodDetails);
    document.getElementById('filter-period-detail-status')?.addEventListener('change', renderPeriodDetails);

    // 6. Nhập tiền điện nước & Bộ lọc đợt / căn hộ
    document.getElementById('select-utility-period')?.addEventListener('change', loadUtilities);
    document.getElementById('search-utility')?.addEventListener('input', renderUtilitiesTable);
    document.getElementById('btn-add-utility')?.addEventListener('click', () => {
        const form = document.getElementById('form-utility');
        form?.reset();
        const curPeriod = document.getElementById('select-utility-period')?.value;
        if (curPeriod && form?.querySelector('[name="ma_dot"]')) {
            form.querySelector('[name="ma_dot"]').value = curPeriod;
        }
        openModal('modal-utility');
    });
    document.getElementById('btn-save-utility')?.addEventListener('click', async () => {
        const form = document.getElementById('form-utility');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());

        try {
            const res = await API.utility.save(data);
            showToast(res.message, 'success');
            closeModal('modal-utility');
            form.reset();
            loadUtilities();
            loadPeriods();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 7. Tra cứu công nợ (hỗ trợ phím Enter), Thu tiền & Lịch sử phiếu thu
    document.getElementById('btn-find-debt')?.addEventListener('click', findApartmentDebt);
    document.getElementById('collect-search-apt')?.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            findApartmentDebt();
        }
    });
    document.getElementById('check-all-debts')?.addEventListener('change', (e) => {
        document.querySelectorAll('.debt-checkbox').forEach(cb => {
            cb.checked = e.target.checked;
        });
        updateSelectedDebtsUI();
    });
    document.getElementById('search-receipts')?.addEventListener('input', () => {
        state.receiptsPage = 1;
        renderReceiptsTable();
    });
    document.getElementById('btn-confirm-pay')?.addEventListener('click', async () => {
        const form = document.getElementById('form-collect-pay');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());
        data.ma_tk_thu = state.currentUser.ma_tk || state.currentUser.id;

        try {
            const res = await API.collection.collect(data);
            showToast(res.message, 'success');
            closeModal('modal-collect-pay');
            form.reset();

            // Tải lại công nợ căn hộ
            findApartmentDebt();
            loadCollectionHistory();
            loadDashboard();

            // Tự động mở xem trước biên lai in Laser
            if (res.receipt) {
                previewReceipt(res.receipt);
            }
        } catch (e) {
            showToast(e.message, 'error');
        }
    });

    // 8. Tạo cán bộ mới & Tìm kiếm/Lọc tài khoản
    document.getElementById('btn-add-user')?.addEventListener('click', () => openModal('modal-user'));
    document.getElementById('btn-save-user')?.addEventListener('click', async () => {
        const form = document.getElementById('form-user');
        const formData = new FormData(form);
        const data = Object.fromEntries(formData.entries());

        try {
            const res = await API.users.create(data);
            showToast(res.message, 'success');
            closeModal('modal-user');
            form.reset();
            loadUsers();
        } catch (e) {
            showToast(e.message, 'error');
        }
    });
    document.getElementById('search-user')?.addEventListener('input', renderUsersTable);
    document.getElementById('filter-user-role')?.addEventListener('change', renderUsersTable);
    document.getElementById('filter-user-status')?.addEventListener('change', renderUsersTable);

    // 9. Backup & Restore + Xem trước tệp JSON
    document.getElementById('btn-download-backup')?.addEventListener('click', downloadBackup);
    document.getElementById('btn-exec-restore')?.addEventListener('click', executeRestore);
    document.getElementById('file-restore')?.addEventListener('change', (e) => {
        previewRestoreFile(e.target.files && e.target.files[0]);
    });

    // 10. Xuất file CSV
    document.getElementById('btn-export-csv')?.addEventListener('click', () => {
        let csvContent = "data:text/csv;charset=utf-8,";
        csvContent += "Khoản Thu,Phân Loại,Phải Thu,Đã Thu,Còn Nợ\n";
        const rows = document.querySelectorAll('#report-fees-tbody tr');
        rows.forEach(r => {
            const cols = r.querySelectorAll('td');
            if (cols.length >= 5) {
                const row = [cols[0].innerText, cols[1].innerText, cols[2].innerText.replace(/[^0-9]/g,''), cols[3].innerText.replace(/[^0-9]/g,''), cols[4].innerText.replace(/[^0-9]/g,'')].join(",");
                csvContent += row + "\r\n";
            }
        });
        const encodedUri = encodeURI(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        link.setAttribute("download", `bao_cao_thu_phi_${new Date().toISOString().slice(0,10)}.csv`);
        document.body.appendChild(link);
        link.click();
        link.remove();
        showToast('Đã xuất báo cáo CSV thành công!', 'success');
    });

    // 11. Cư dân đóng tiền Online VietQR (đơn lẻ, chọn nhiều khoản, hoặc gộp toàn bộ)
    document.getElementById('btn-confirm-online-paid')?.addEventListener('click', async () => {
        const maCt = document.getElementById('online-pay-ma-ct').value;
        const feeTitle = document.getElementById('online-pay-fee-title').textContent;
        const amountText = document.getElementById('online-pay-amount').textContent;
        const amount = parseInt(amountText.replace(/[^0-9]/g, ''), 10) || 0;
        const payerName = state.currentUser.fullname || 'Nguyễn Văn An';

        if (!maCt || amount <= 0) {
            showToast('Không tìm thấy thông tin khoản thu cần thanh toán!', 'error');
            return;
        }

        try {
            const payload = {
                ma_giao_dich: currentOnlinePaymentPayload?.ma_giao_dich,
                ma_ct: Number(maCt),
                so_tien: amount,
                items: currentOnlinePaymentPayload?.items || [{ ma_ct: Number(maCt), so_tien: amount }],
                nguoi_nop: payerName,
                phuong_thuc: 'CHUYEN_KHOAN',
                ghi_chu: `Thanh toán Online VietQR 24/7 (${feeTitle})`
            };
            const res = await API.resident.payOnline(payload);

            showToast(res.message, 'success');
            closeModal('modal-resident-pay');

            // Tải lại đúng cổng Cư dân (không gọi API Dashboard để tránh lỗi 403)
            loadResidentPortal(state.currentUser.ma_ho || 6);

            // Mở biên lai điện tử
            if (res.receipt) {
                previewReceipt(res.receipt);
            }
        } catch (e) {
            showToast(`Lỗi thanh toán: ${e.message}`, 'error');
        }
    });

    document.getElementById('filter-res-bills')?.addEventListener('change', renderResidentBills);
    document.getElementById('res-check-all-bills')?.addEventListener('change', (e) => {
        document.querySelectorAll('.res-bill-checkbox').forEach(cb => {
            cb.checked = e.target.checked;
        });
        updateResidentSelectedBillsUI();
    });
    document.getElementById('btn-resident-pay-selected')?.addEventListener('click', () => {
        if (!currentResidentPortalData) return;
        const checked = Array.from(document.querySelectorAll('.res-bill-checkbox:checked'));
        if (checked.length === 0) return;
        const batchItems = checked.map(cb => ({ ma_ct: Number(cb.dataset.maCt), so_tien: Number(cb.dataset.amount) }));
        const total = batchItems.reduce((s, it) => s + it.so_tien, 0);
        const first = checked[0];
        const title = batchItems.length > 1
            ? `Gộp ${batchItems.length} khoản đã chọn căn ${currentResidentPortalData.apartment.so_can_ho}`
            : first.dataset.fee;
        openOnlinePayment(first.dataset.maCt, title, total, currentResidentPortalData.apartment.so_can_ho, batchItems);
    });

    // Nút đóng toàn bộ tiền bằng VietQR (Thanh toán gộp lô nhiều khoản nợ với 1 ma_giao_dich chung)
    document.getElementById('btn-resident-pay-all')?.addEventListener('click', () => {
        if (!currentResidentPortalData || !currentResidentPortalData.bills) return;
        const unpaidBills = currentResidentPortalData.bills.filter(b => b.con_no > 0);
        if (unpaidBills.length === 0) {
            showToast('Căn hộ của bạn không còn khoản nợ nào cần thanh toán!', 'success');
            return;
        }
        const totalDebt = unpaidBills.reduce((s, b) => s + b.con_no, 0);
        const batchItems = unpaidBills.map(b => ({ ma_ct: b.ma_ct, so_tien: b.con_no }));
        const first = unpaidBills[0];
        const title = unpaidBills.length > 1
            ? `Gộp ${unpaidBills.length} khoản nợ căn ${currentResidentPortalData.apartment.so_can_ho}`
            : first.ten_khoan_thu;
        openOnlinePayment(first.ma_ct, title, totalDebt, currentResidentPortalData.apartment.so_can_ho, batchItems);
    });

    // 12. Bộ lọc tìm kiếm nhanh cho Căn hộ, Nhân khẩu, Tạm trú/Tạm vắng, Phương tiện
    document.getElementById('search-apartment')?.addEventListener('input', applyApartmentFilters);
    document.getElementById('filter-apt-tower')?.addEventListener('change', applyApartmentFilters);
    document.getElementById('filter-apt-status')?.addEventListener('change', applyApartmentFilters);
    document.getElementById('search-resident')?.addEventListener('input', applyResidentFilter);
    document.getElementById('search-temporary')?.addEventListener('input', applyTemporaryFilter);
    document.getElementById('search-vehicle')?.addEventListener('input', applyVehicleFilter);
}

// ====================================================================
// ĐIỂM KHỞI ĐỘNG ỨNG DỤNG (INITIALIZATION)
// ====================================================================
document.addEventListener('DOMContentLoaded', async () => {
    console.log(">>> Khởi tạo ứng dụng Web Quản lý thu phí chung cư Blue Moon...");
    initNavigation();
    initFormListeners();

    const token = localStorage.getItem('bmfm_token');
    let hasValidSession = false;

    if (token) {
        try {
            const me = await API.auth.me();
            if (me && me.success && me.user) {
                state.currentUser = syncUserProperties(me.user);
                localStorage.setItem('bmfm_user', JSON.stringify(me.user));
                hasValidSession = true;
            }
        } catch (e) {
            localStorage.removeItem('bmfm_token');
            localStorage.removeItem('bmfm_user');
        }
    }

    // 1. Đồng bộ Role Switcher và áp dụng ma trận phân quyền RBAC
    syncRoleSwitcher(state.currentUser);
    applyRolePermissions(state.currentUser.role);

    // 2. Nạp trước các danh mục bổ trợ phù hợp với vai trò
    if (state.currentUser.role === 'CU_DAN') {
        loadFees();
    } else if (state.currentUser.role === 'ADMIN') {
        loadAdminProposals();
        loadSystemSummary();
    } else if (state.currentUser.role === 'BAN_QUAN_LY') {
        loadApartments();
        loadResidents();
        loadFees();
        loadPeriods();
    } else {
        loadApartments();
        loadFees();
        loadPeriods();
    }

    // 3. Nếu lần đầu truy cập chưa có phiên đăng nhập -> Mở hộp thoại Đăng nhập (vẫn có nút 1-Click)
    if (!hasValidSession) {
        openAuthModal('login');
    }
});

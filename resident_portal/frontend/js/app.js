/** Chức năng 01: đăng nhập, đăng xuất và hiển thị căn hộ của phiên hiện tại. */
import { authAPI } from './api.js';

const $ = id => document.getElementById(id);
let session = null;
let submitting = false;

function setText(id, value) {
  $(id).textContent = value ?? 'Chưa cập nhật';
}

function message(id, text) {
  setText(id, text);
  $(id).hidden = !text;
}

function showLogin(text = '') {
  session = null;
  setMenu(false);
  $('boot-view').hidden = true;
  $('resident-view').hidden = true;
  $('login-view').hidden = false;
  $('password').value = '';
  $('password').type = 'password';
  $('toggle-password').textContent = 'Hiện';
  $('toggle-password').setAttribute('aria-label', 'Hiện mật khẩu');
  $('toggle-password').setAttribute('aria-pressed', 'false');
  message('login-error', text);
  document.title = 'Đăng nhập — Blue Moon';
}

function formatDate(value) {
  if (!value) return 'Chưa cập nhật';
  const parts = value.split('-');
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : 'Chưa cập nhật';
}

function showResident(data) {
  session = data;
  const { user, apartment } = data;
  const nameParts = user.ho_ten.trim().split(/\s+/);
  setText('greeting', `Xin chào, ${nameParts.at(-1)}.`);
  setText('sidebar-name', user.ho_ten);
  setText('sidebar-avatar', nameParts.slice(-2).map(part => part[0]).join('').toUpperCase());
  setText('account-name', user.ho_ten);
  setText('account-username', user.ten_dang_nhap);
  setText('account-phone', user.so_dien_thoai || 'Chưa cập nhật');
  $('apartment-card').hidden = !apartment;
  $('apartment-stats').hidden = !apartment;
  $('unlinked-notice').hidden = Boolean(apartment);
  setText('household-owner', apartment?.ten_chu_ho);
  setText('household-phone', apartment?.so_dien_thoai || 'Chưa cập nhật');
  setText('household-number', apartment?.so_can_ho || 'Chưa liên kết');
  if (apartment) {
    setText('apartment-title', apartment.so_can_ho);
    setText('apartment-description', `Chủ hộ: ${apartment.ten_chu_ho} • Diện tích: ${new Intl.NumberFormat('vi-VN').format(apartment.dien_tich)} m² • Tầng: ${apartment.so_tang}`);
    setText('apartment-area', new Intl.NumberFormat('vi-VN').format(apartment.dien_tich));
    setText('apartment-floor', apartment.so_tang);
    setText('apartment-move-in', formatDate(apartment.ngay_chuyen_den));
    setText('apartment-status', { DANG_O: 'Đang sinh sống', CHO_THUE: 'Căn hộ cho thuê', TRONG: 'Căn hộ trống' }[apartment.trang_thai] || 'Chưa cập nhật');
  }
  message('session-message', '');
  $('boot-view').hidden = true;
  $('login-view').hidden = true;
  $('resident-view').hidden = false;
  document.title = `${apartment?.so_can_ho || 'Cư dân'} — Blue Moon`;
}

function validateLogin() {
  let valid = true;
  for (const id of ['username', 'password']) {
    const empty = id === 'password' ? !$('password').value : !$(id).value.trim();
    $(`${id}-error`).hidden = !empty;
    $(id).setAttribute('aria-invalid', String(empty));
    if (empty) valid = false;
  }
  if (!valid) document.querySelector('[aria-invalid="true"]').focus();
  return valid;
}

$('login-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (submitting || !validateLogin()) return;
  submitting = true;
  $('login-submit').disabled = true;
  $('login-form').setAttribute('aria-busy', 'true');
  $('login-submit').firstElementChild.textContent = 'Đang đăng nhập…';
  message('login-error', '');
  try {
    showResident(await authAPI.login($('username').value.trim(), $('password').value));
    $('password').value = '';
    window.scrollTo(0, 0);
  } catch (error) {
    message('login-error', error.message);
  } finally {
    submitting = false;
    $('login-submit').disabled = false;
    $('login-form').setAttribute('aria-busy', 'false');
    $('login-submit').firstElementChild.textContent = 'Đăng nhập';
  }
});

for (const id of ['username', 'password']) {
  $(id).addEventListener('input', () => {
    $(`${id}-error`).hidden = true;
    $(id).setAttribute('aria-invalid', 'false');
  });
}

$('toggle-password').addEventListener('click', () => {
  const show = $('password').type === 'password';
  $('password').type = show ? 'text' : 'password';
  $('toggle-password').textContent = show ? 'Ẩn' : 'Hiện';
  $('toggle-password').setAttribute('aria-label', show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
  $('toggle-password').setAttribute('aria-pressed', String(show));
});

$('help-button').addEventListener('click', () => {
  $('login-help').hidden = !$('login-help').hidden;
  $('help-button').setAttribute('aria-expanded', String(!$('login-help').hidden));
});

$('logout-button').addEventListener('click', async () => {
  if (!session) return;
  $('logout-button').disabled = true;
  try {
    await authAPI.logout(session.csrf_token);
    showLogin();
    $('username').value = '';
    window.history.replaceState(null, '', '/');
    window.scrollTo(0, 0);
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('session-message', error.message);
  } finally {
    $('logout-button').disabled = false;
  }
});

// Đồng bộ phiên khi quay lại tab; khóa tài khoản/đăng xuất ở tab khác có hiệu lực.
async function restoreSession(initial = false) {
  try {
    showResident(await authAPI.me());
  } catch (error) {
    if (error.status === 401) showLogin(initial ? '' : error.message);
    else if (session) message('session-message', error.message);
    else showLogin(error.message);
  }
}

document.addEventListener('visibilitychange', () => {
  if (!document.hidden && session && !submitting) restoreSession();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) restoreSession();
});

function setMenu(open) {
  $('sidebar').classList.toggle('open', open);
  $('menu-toggle').setAttribute('aria-expanded', String(open));
  $('menu-backdrop').hidden = !open;
}

$('menu-toggle').addEventListener('click', () => setMenu(!$('sidebar').classList.contains('open')));
$('menu-backdrop').addEventListener('click', () => setMenu(false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false);
});
document.querySelectorAll('.nav-item').forEach(link => {
  link.addEventListener('click', () => setMenu(false));
});
$('theme-toggle').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme !== 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $('theme-toggle').setAttribute('aria-pressed', String(dark));
  $('theme-toggle').setAttribute('aria-label', dark ? 'Bật giao diện sáng' : 'Bật giao diện tối');
});
restoreSession(true);

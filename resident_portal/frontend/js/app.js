/** Cổng cư dân: tài khoản, căn hộ, thành viên và phương tiện. */
import { authAPI, residentAPI } from './api.js';

const $ = id => document.getElementById(id);
let session = null;
let submitting = false;
let savingContact = false;
let savingMember = false;
let savingVehicle = false;
let viewVersion = 0;

function setText(id, value) {
  $(id).textContent = value ?? 'Chưa cập nhật';
}

function message(id, text) {
  setText(id, text);
  $(id).hidden = !text;
}

function showLogin(text = '') {
  viewVersion++;
  session = null;
  if ($('contact-dialog').open) $('contact-dialog').close();
  if ($('member-dialog').open) $('member-dialog').close();
  if ($('vehicle-dialog').open) $('vehicle-dialog').close();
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
  viewVersion++;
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
  $('edit-contact').disabled = !apartment;
  $('members-panel').hidden = !apartment;
  $('vehicles-panel').hidden = !apartment;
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
  message('contact-success', '');
  message('members-success', '');
  message('vehicles-success', '');
  $('boot-view').hidden = true;
  $('login-view').hidden = true;
  $('resident-view').hidden = false;
  document.title = `${apartment?.so_can_ho || 'Cư dân'} — Blue Moon`;
  if (apartment) { loadMembers(); loadVehicles(); }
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
  const version = viewVersion;
  try {
    const data = await authAPI.me();
    if (version === viewVersion) showResident(data);
  } catch (error) {
    if (version !== viewVersion) return;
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

function setContactSaving(busy) {
  savingContact = busy;
  $('contact-form').setAttribute('aria-busy', String(busy));
  $('contact-form').querySelectorAll('button').forEach(button => { button.disabled = busy; });
  $('contact-phone').readOnly = busy;
  $('save-contact').textContent = busy ? 'Đang lưu…' : 'Lưu thay đổi';
}

$('edit-contact').addEventListener('click', () => {
  if (!session?.apartment) return;
  $('contact-phone').value = session.apartment.so_dien_thoai || '';
  $('contact-phone').setAttribute('aria-invalid', 'false');
  $('contact-phone-error').hidden = true;
  message('contact-error', '');
  message('contact-success', '');
  $('contact-dialog').showModal();
});

document.querySelectorAll('[data-close-contact]').forEach(button => {
  button.addEventListener('click', () => { if (!savingContact) $('contact-dialog').close(); });
});
$('contact-dialog').addEventListener('cancel', event => {
  if (savingContact) event.preventDefault();
});
$('contact-phone').addEventListener('input', () => {
  $('contact-phone').setAttribute('aria-invalid', 'false');
  $('contact-phone-error').hidden = true;
});
$('contact-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingContact || !session?.apartment) return;
  const phone = $('contact-phone').value.trim();
  const valid = /^0[0-9]{9,10}$/.test(phone);
  $('contact-phone').setAttribute('aria-invalid', String(!valid));
  $('contact-phone-error').hidden = valid;
  if (!valid) { $('contact-phone').focus(); return; }

  const userId = session.user.ma_tk;
  setContactSaving(true);
  message('contact-error', '');
  try {
    const apartment = await residentAPI.updateContact(phone, session.csrf_token);
    if (!session || session.user.ma_tk !== userId) return;
    showResident({ ...session, apartment });
    $('contact-dialog').close();
    message('contact-success', 'Đã cập nhật số điện thoại liên hệ căn hộ.');
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('contact-error', error.message);
  } finally {
    setContactSaving(false);
  }
});

function setMenu(open) {
  $('sidebar').classList.toggle('open', open);
  $('menu-toggle').setAttribute('aria-expanded', String(open));
  $('menu-backdrop').hidden = !open;
}

function tableMessage(section, text) {
  const row = document.createElement('tr');
  const cell = document.createElement('td');
  cell.colSpan = $(`${section}-table`).tHead.rows[0].cells.length;
  cell.className = 'empty-row';
  cell.textContent = text;
  row.append(cell);
  $(`${section}-tbody`).replaceChildren(row);
}

function renderRows(section, rows) {
  $(`${section}-tbody`).replaceChildren();
  rows.forEach(values => {
    const row = document.createElement('tr');
    values.forEach(value => {
      const cell = document.createElement('td');
      cell.textContent = value;
      row.append(cell);
    });
    $(`${section}-tbody`).append(row);
  });
}

function renderMembers(members) {
  if (!members.length) { tableMessage('members', 'Chưa có thành viên được đăng ký.'); return; }
  renderRows('members', members.map((member, index) => [index + 1, member.ho_ten, formatDate(member.ngay_sinh),
    { NAM: 'Nam', NU: 'Nữ', KHAC: 'Khác' }[member.gioi_tinh] || 'Chưa cập nhật',
    member.quan_he_chu_ho, member.so_cccd || 'Chưa cập nhật', member.so_dien_thoai || 'Chưa cập nhật']));
}

function renderVehicles(vehicles) {
  if (!vehicles.length) { tableMessage('vehicles', 'Chưa có phương tiện đăng ký.'); return; }
  const labels = { XE_MAY: 'Xe máy', O_TO: 'Ô tô', XE_DAP_DIEN: 'Xe đạp điện' };
  renderRows('vehicles', vehicles.map((vehicle, index) => [index + 1, labels[vehicle.loai_xe],
    vehicle.bien_so, vehicle.ten_xe || 'Chưa cập nhật', formatDate(vehicle.ngay_dang_ky)]));
}

async function loadList(section, addButtonId, getData, render) {
  if (!session?.apartment) return;
  const version = viewVersion;
  let loaded = false;
  $(addButtonId).disabled = true;
  $(`retry-${section}`).hidden = true;
  $(`${section}-table`).setAttribute('aria-busy', 'true');
  message(`${section}-error`, '');
  tableMessage(section, 'Đang tải dữ liệu…');
  try {
    const data = await getData();
    if (version !== viewVersion) return;
    render(data);
    loaded = true;
  } catch (error) {
    if (version !== viewVersion) return;
    if (error.status === 401) showLogin(error.message);
    else {
      message(`${section}-error`, error.message);
      tableMessage(section, 'Không tải được dữ liệu.');
      $(`retry-${section}`).hidden = false;
    }
  } finally {
    if (version === viewVersion) {
      $(`${section}-table`).setAttribute('aria-busy', 'false');
      $(addButtonId).disabled = !loaded;
    }
  }
}

function loadMembers() {
  return loadList('members', 'add-member', residentAPI.getMembers, renderMembers);
}

function loadVehicles() {
  return loadList('vehicles', 'add-vehicle', residentAPI.getVehicles, renderVehicles);
}

function setMemberSaving(busy) {
  savingMember = busy;
  $('member-form').setAttribute('aria-busy', String(busy));
  $('member-form').querySelectorAll('button, input, select').forEach(field => { field.disabled = busy; });
  $('save-member').textContent = busy ? 'Đang đăng ký…' : 'Đăng ký';
}

$('retry-members').addEventListener('click', loadMembers);
$('add-member').addEventListener('click', () => {
  if (!session?.apartment) return;
  $('member-form').reset();
  $('member-birthday').max = new Date(Date.now() + 7 * 3600000).toISOString().slice(0, 10);
  message('member-error', '');
  message('members-success', '');
  $('member-dialog').showModal();
});
document.querySelectorAll('[data-close-member]').forEach(button => {
  button.addEventListener('click', () => { if (!savingMember) $('member-dialog').close(); });
});
$('member-dialog').addEventListener('cancel', event => {
  if (savingMember) event.preventDefault();
});
$('member-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingMember || !session?.apartment) return;
  $('member-name').value = $('member-name').value.trim();
  if (!$('member-form').reportValidity()) return;
  const data = Object.fromEntries(new FormData($('member-form')));
  const userId = session.user.ma_tk;
  setMemberSaving(true);
  message('member-error', '');
  try {
    await residentAPI.addMember(data, session.csrf_token);
    if (!session || session.user.ma_tk !== userId) return;
    $('member-dialog').close();
    showResident(session);
    message('members-success', 'Đã đăng ký thành viên gia đình.');
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('member-error', error.message);
  } finally {
    setMemberSaving(false);
  }
});

function setVehicleSaving(busy) {
  savingVehicle = busy;
  $('vehicle-form').setAttribute('aria-busy', String(busy));
  $('vehicle-form').querySelectorAll('button, input, select').forEach(field => { field.disabled = busy; });
  $('save-vehicle').textContent = busy ? 'Đang đăng ký…' : 'Đăng ký';
}

$('retry-vehicles').addEventListener('click', loadVehicles);
$('add-vehicle').addEventListener('click', () => {
  if (!session?.apartment) return;
  $('vehicle-form').reset();
  $('vehicle-plate').setCustomValidity('');
  message('vehicle-error', '');
  message('vehicles-success', '');
  $('vehicle-dialog').showModal();
});
document.querySelectorAll('[data-close-vehicle]').forEach(button => {
  button.addEventListener('click', () => { if (!savingVehicle) $('vehicle-dialog').close(); });
});
$('vehicle-dialog').addEventListener('cancel', event => {
  if (savingVehicle) event.preventDefault();
});
$('vehicle-plate').addEventListener('input', () => $('vehicle-plate').setCustomValidity(''));
$('vehicle-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingVehicle || !session?.apartment) return;
  const plate = $('vehicle-plate').value.trim().toUpperCase();
  const canonical = plate.replace(/[ .-]/g, '');
  const valid = /^[A-Z0-9 .-]{4,20}$/.test(plate) && /^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{4,12}$/.test(canonical);
  $('vehicle-plate').value = plate;
  $('vehicle-plate').setCustomValidity(valid ? '' : 'Biển số cần có 4–12 chữ/số, gồm cả chữ và số.');
  $('vehicle-name').value = $('vehicle-name').value.trim();
  if (!$('vehicle-form').reportValidity()) return;
  const data = Object.fromEntries(new FormData($('vehicle-form')));
  const userId = session.user.ma_tk;
  setVehicleSaving(true);
  message('vehicle-error', '');
  try {
    await residentAPI.addVehicle(data, session.csrf_token);
    if (!session || session.user.ma_tk !== userId) return;
    $('vehicle-dialog').close();
    showResident(session);
    message('vehicles-success', 'Đã đăng ký phương tiện gửi xe.');
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('vehicle-error', error.message);
  } finally {
    setVehicleSaving(false);
  }
});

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

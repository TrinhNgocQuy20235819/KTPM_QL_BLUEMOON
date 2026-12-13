/** Cổng cư dân: căn hộ, khai báo, kiến nghị và công nợ. */
import { authAPI, residentAPI } from './api.js';
import { createPaymentController } from './payments.js';
import { createReceiptsView } from './receipts.js';

const $ = id => document.getElementById(id);
let session = null;
let submitting = false;
let savingContact = false;
let savingMember = false;
let savingVehicle = false;
let savingProposal = false;
let viewVersion = 0;
let currentBills = [];
const selectedBillIds = new Set();
const moneyFormatter = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' });
const formatMoney = value => moneyFormatter.format(value);
const pageTitles = { overview: 'Tổng quan', 'household-panel': 'Căn hộ & thành viên',
  'receipts-panel': 'Lịch sử thanh toán', 'vehicles-panel': 'Phương tiện', 'bills-panel': 'Khoản thu & công nợ',
  'proposals-panel': 'Yêu cầu & kiến nghị', account: 'Thông tin tài khoản' };
const receiptsView = createReceiptsView({ getSession: () => session, onExpired: showLogin,
  renderRows, tableMessage, cellStack, formatMoney, formatDateTime });
const paymentController = createPaymentController({ getSession: () => session, onExpired: showLogin,
  onPaid: paymentSucceeded, onDebtChanged: loadBills, formatMoney });

function paymentSucceeded(result) {
  if (!session) return;
  if (window.location.hash !== '#bills-panel') window.history.pushState(null, '', '#bills-panel');
  receiptsView.reset();
  showResident(session);
  const total = result.receipts.reduce((sum, receipt) => sum + BigInt(receipt.so_tien), 0n);
  const notice = $('bills-success');
  notice.replaceChildren();
  const description = document.createElement('p');
  description.textContent = `${result.already_processed ? 'Giao dịch đã được ghi nhận trước đó' : 'Đã ghi nhận phiếu thu trên dữ liệu thử'}: ${formatMoney(total)} · ${result.receipts.length} phiếu thu. Mã giao dịch: ${result.ma_giao_dich}.`;
  const actions = document.createElement('div');
  actions.className = 'panel-actions receipt-shortcuts';
  result.receipts.forEach(receipt => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'btn btn-secondary btn-sm';
    button.textContent = `Xem ${receipt.ma_phieu}`;
    button.addEventListener('click', () => receiptsView.open(receipt.ma_phieu));
    actions.append(button);
  });
  notice.append(description, actions);
  notice.hidden = false;
  renderPage(true);
}

function renderPage(scroll = false) {
  if (!session) return;
  const requested = window.location.hash.slice(1) || 'overview';
  let page = Object.hasOwn(pageTitles, requested) ? requested : 'overview';
  if (!session.apartment && !['overview', 'account'].includes(page)) page = 'overview';
  document.querySelectorAll('[data-page]').forEach(section => { section.hidden = section.dataset.page !== page; });
  document.querySelectorAll('.nav-item[data-page-link]').forEach(link => {
    const active = link.hash === `#${page}`;
    link.classList.toggle('active', active);
    if (active) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
    const unavailable = !session.apartment && !['#overview', '#account'].includes(link.hash);
    link.setAttribute('aria-disabled', String(unavailable));
  });
  setText('page-title', pageTitles[page]);
  document.title = `${pageTitles[page]} — ${session.apartment?.so_can_ho || 'Cư dân'} — Blue Moon`;
  setMenu(false);
  if (scroll) {
    window.scrollTo(0, 0);
    $('page-title').focus({ preventScroll: true });
  }
}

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
  currentBills = [];
  selectedBillIds.clear();
  paymentController.reset();
  receiptsView.reset();
  if ($('contact-dialog').open) $('contact-dialog').close();
  if ($('member-dialog').open) $('member-dialog').close();
  if ($('vehicle-dialog').open) $('vehicle-dialog').close();
  if ($('proposal-dialog').open) $('proposal-dialog').close();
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
  if (session?.user.ma_tk !== data.user.ma_tk || session?.apartment?.ma_ho !== data.apartment?.ma_ho) {
    paymentController.reset();
    receiptsView.reset();
    $('bill-period').value = '';
    $('bill-payment-status').value = '';
  }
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
  $('proposals-panel').hidden = !apartment;
  $('bills-panel').hidden = !apartment;
  $('overview-details').hidden = !apartment;
  $('unlinked-notice').hidden = Boolean(apartment);
  setText('household-owner', apartment?.ten_chu_ho);
  setText('household-phone', apartment?.so_dien_thoai || 'Chưa cập nhật');
  setText('household-number', apartment?.so_can_ho || 'Chưa liên kết');
  setText('topbar-apartment', apartment ? `Căn hộ ${apartment.so_can_ho}` : 'Chưa liên kết căn hộ');
  if (apartment) {
    setText('apartment-title', apartment.so_can_ho);
    setText('apartment-description', `Chủ hộ: ${apartment.ten_chu_ho} • Diện tích: ${new Intl.NumberFormat('vi-VN').format(apartment.dien_tich)} m² • Tầng: ${apartment.so_tang}`);
    setText('apartment-area', new Intl.NumberFormat('vi-VN').format(apartment.dien_tich));
    setText('apartment-floor', apartment.so_tang);
    setText('apartment-move-in', formatDate(apartment.ngay_chuyen_den));
    const apartmentStatus = { DANG_O: 'Đang sinh sống', CHO_THUE: 'Căn hộ cho thuê', TRONG: 'Căn hộ trống' }[apartment.trang_thai] || 'Chưa cập nhật';
    setText('apartment-status', apartmentStatus);
    setText('household-status', apartmentStatus);
  }
  message('session-message', '');
  message('contact-success', '');
  message('members-success', '');
  message('vehicles-success', '');
  message('bills-success', '');
  message('proposals-success', '');
  $('boot-view').hidden = true;
  $('login-view').hidden = true;
  $('resident-view').hidden = false;
  if (apartment) { loadMembers(); loadVehicles(); loadBills(); loadProposals(); receiptsView.load(); }
  paymentController.restore();
  renderPage();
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
  const labels = Array.from($(`${section}-table`).tHead.rows[0].cells, cell => cell.textContent);
  $(`${section}-tbody`).replaceChildren();
  rows.forEach(values => {
    const row = document.createElement('tr');
    values.forEach((value, index) => {
      const cell = document.createElement('td');
      cell.dataset.label = labels[index];
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value;
      row.append(cell);
    });
    $(`${section}-tbody`).append(row);
  });
}

function renderMembers(members) {
  if (!members.length) { tableMessage('members', 'Chưa có thành viên được BQT ghi nhận. Khai báo mới được theo dõi tại Yêu cầu & kiến nghị.'); return; }
  renderRows('members', members.map((member, index) => [index + 1, member.ho_ten, formatDate(member.ngay_sinh),
    { NAM: 'Nam', NU: 'Nữ', KHAC: 'Khác' }[member.gioi_tinh] || 'Chưa cập nhật',
    member.quan_he_chu_ho, member.so_cccd || 'Chưa cập nhật', member.so_dien_thoai || 'Chưa cập nhật']));
}

function renderVehicles(vehicles) {
  if (!vehicles.length) { tableMessage('vehicles', 'Chưa có xe được BQT ghi nhận. Đăng ký mới được theo dõi tại Yêu cầu & kiến nghị.'); return; }
  const labels = { XE_MAY: 'Xe máy', O_TO: 'Ô tô', XE_DAP_DIEN: 'Xe đạp điện' };
  renderRows('vehicles', vehicles.map((vehicle, index) => [index + 1, labels[vehicle.loai_xe],
    vehicle.bien_so, vehicle.ten_xe || 'Chưa cập nhật', formatDate(vehicle.ngay_dang_ky)]));
}

const proposalTypes = { SUA_CHUA: 'Sửa chữa', AN_NINH: 'An ninh', VE_SINH: 'Vệ sinh',
  THU_PHI: 'Thu phí', TIEN_ICH: 'Tiện ích', KHAC: 'Khác' };
const proposalStatuses = { CHO_DUYET: ['Chờ duyệt', 'warning'], DA_DUYET: ['Đã duyệt', 'neutral'],
  DANG_XU_LY: ['Đang xử lý', 'warning'], DA_XU_LY: ['Đã xử lý', 'success'], TU_CHOI: ['Từ chối', 'danger'] };

function proposalDetails(text, label) {
  if (!text) return 'Chưa có phản hồi';
  const details = document.createElement('details');
  details.className = 'proposal-details';
  const summary = document.createElement('summary');
  summary.textContent = label;
  const content = document.createElement('p');
  content.textContent = text;
  details.append(summary, content);
  return details;
}

function formatDateTime(value) {
  if (!value) return 'Chưa cập nhật';
  // SQLite CURRENT_TIMESTAMP là UTC; ngày gửi mới có múi giờ +07:00.
  const date = new Date(value.includes('T') ? value : `${value.replace(' ', 'T')}Z`);
  return Number.isNaN(date.getTime()) ? 'Chưa cập nhật'
    : date.toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' });
}

function renderProposals(proposals) {
  if (!proposals.length) { tableMessage('proposals', 'Căn hộ chưa gửi yêu cầu nào.'); return; }
  renderRows('proposals', proposals.map(proposal => [cellStack(`#${proposal.ma_yc} · ${proposal.tieu_de}`,
    proposalTypes[proposal.loai_yeu_cau] || 'Khác'), cellStack(formatDateTime(proposal.ngay_gui), proposal.nguoi_gui || 'Chưa cập nhật người gửi'),
    statusBadge(proposal.trang_thai, proposalStatuses), proposalDetails(proposal.noi_dung, 'Xem nội dung'),
    proposalDetails(proposal.phan_hoi, 'Xem phản hồi')]));
}

async function loadList(section, addButtonId, getData, render) {
  if (!session?.apartment) return;
  const version = viewVersion;
  let loaded = false;
  $(addButtonId).disabled = true;
  $(`retry-${section}`).hidden = true;
  $(`${section}-table`).setAttribute('aria-busy', 'true');
  message(`${section}-error`, '');
  setText(`${section}-count`, 'Đang tải dữ liệu…');
  setText(`overview-${section}`, 'Đang tải…');
  tableMessage(section, 'Đang tải dữ liệu…');
  try {
    const data = await getData();
    if (version !== viewVersion) return;
    render(data);
    const units = { members: 'thành viên', vehicles: 'phương tiện', proposals: 'yêu cầu' };
    setText(`${section}-count`, `Tổng cộng ${data.length} ${units[section]}. Đang hiển thị đầy đủ danh sách.`);
    const pending = section === 'proposals'
      ? data.filter(item => ['CHO_DUYET', 'DA_DUYET', 'DANG_XU_LY'].includes(item.trang_thai)).length : 0;
    setText(`overview-${section}`, section === 'proposals'
      ? `${pending} yêu cầu chờ xử lý / ${data.length} đã gửi` : `${data.length} ${units[section]} đã ghi nhận`);
    loaded = true;
  } catch (error) {
    if (version !== viewVersion) return;
    if (error.status === 401) showLogin(error.message);
    else {
      message(`${section}-error`, error.message);
      setText(`${section}-count`, 'Chưa tải được dữ liệu. Dùng nút tải lại phía trên để thử lại.');
      setText(`overview-${section}`, 'Chưa tải được · mở mục để thử lại');
      tableMessage(section, 'Không tải được dữ liệu.');
      $(`retry-${section}`).hidden = false;
    }
  } finally {
    if (version === viewVersion) {
      $(`${section}-table`).setAttribute('aria-busy', 'false');
      $(addButtonId).disabled = !loaded;
      if (section === 'proposals') $(`retry-${section}`).hidden = false;
    }
  }
}

function loadMembers() {
  return loadList('members', 'add-member', residentAPI.getMembers, renderMembers);
}

function loadVehicles() {
  return loadList('vehicles', 'add-vehicle', residentAPI.getVehicles, renderVehicles);
}

function loadProposals() {
  return loadList('proposals', 'add-proposal', residentAPI.getProposals, renderProposals);
}

function statusBadge(code, labels) {
  const [text, color] = labels[code] || ['Chưa xác định', 'neutral'];
  const badge = document.createElement('span');
  badge.className = `badge badge-${color}`;
  badge.textContent = text;
  return badge;
}

function paymentButton(bill) {
  if (bill.con_no <= 0) return '—';
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'btn btn-primary btn-sm';
  button.textContent = 'Thanh toán';
  button.addEventListener('click', () => paymentController.open([bill.ma_ct]));
  return button;
}

function cellStack(...values) {
  const stack = document.createElement('div');
  stack.className = 'cell-stack';
  values.forEach((value, index) => {
    if (value instanceof Node) stack.append(value);
    else {
      const line = document.createElement(index ? 'small' : 'span');
      line.textContent = value;
      stack.append(line);
    }
  });
  return stack;
}

function renderBillOverview() {
  for (const [id, field] of [['due', 'so_tien_phai_nop'], ['paid', 'so_tien_da_nop'], ['debt', 'con_no']]) {
    setText(`overview-total-${id}`, formatMoney(currentBills.reduce((sum, bill) => sum + bill[field], 0)));
  }
  const unpaid = currentBills.filter(bill => bill.con_no > 0);
  const overdue = unpaid.filter(bill => bill.tinh_trang_han === 'QUA_HAN');
  message('overview-bills-notice', `${currentBills.length} khoản thu trong toàn bộ kỳ thu · ${unpaid.length} khoản còn nợ · ${overdue.length} khoản quá hạn.${currentBills.some(bill => bill.du_lieu_mau) ? ' Có dữ liệu minh họa phục vụ demo.' : ''}`);
  $('overview-bills-notice').classList.toggle('error', overdue.length > 0);
}

function filteredBills() {
  const period = $('bill-period').value;
  const status = $('bill-payment-status').value;
  return currentBills.filter(bill => (!period || String(bill.ma_dot) === period)
    && (!status || bill.trang_thai === status));
}

function updateSelection() {
  const eligible = filteredBills().filter(bill => bill.con_no > 0);
  const selected = eligible.filter(bill => selectedBillIds.has(bill.ma_ct));
  const all = $('select-all-bills');
  all.disabled = !eligible.length;
  all.checked = eligible.length > 0 && selected.length === eligible.length;
  all.indeterminate = selected.length > 0 && selected.length < eligible.length;
  $('pay-selected-bills').disabled = !selected.length || selected.length > 100;
  $('clear-selected-bills').disabled = !selected.length;
  setText('selected-bills-summary', selected.length
    ? `Đã chọn ${selected.length} khoản · Còn nợ ${formatMoney(selected.reduce((sum, bill) => sum + bill.con_no, 0))}${selected.length > 100 ? ' · Chọn tối đa 100 khoản/lần.' : ''}`
    : 'Chưa chọn khoản thu.');
}

function selectionBox(bill) {
  const input = document.createElement('input');
  input.type = 'checkbox';
  input.disabled = bill.con_no <= 0;
  input.checked = selectedBillIds.has(bill.ma_ct);
  input.setAttribute('aria-label', `Chọn ${bill.ten_khoan_thu}, kỳ ${bill.thang_nam}`);
  input.addEventListener('change', () => {
    if (input.checked) selectedBillIds.add(bill.ma_ct);
    else selectedBillIds.delete(bill.ma_ct);
    updateSelection();
  });
  return input;
}

function resetSelection() {
  selectedBillIds.clear();
  renderBills();
}

function renderBills() {
  const bills = filteredBills();
  updateSelection();
  const total = key => bills.reduce((sum, bill) => sum + bill[key], 0);
  setText('bills-total-due', formatMoney(total('so_tien_phai_nop')));
  setText('bills-total-paid', formatMoney(total('so_tien_da_nop')));
  setText('bills-total-debt', formatMoney(total('con_no')));
  setText('bills-count', `Hiển thị ${bills.length} / ${currentBills.length} khoản thu. Chọn Tất cả kỳ thu và Tất cả trạng thái để xem đầy đủ.`);
  $('bills-demo').hidden = !bills.some(bill => bill.du_lieu_mau);
  const overdue = bills.filter(bill => bill.tinh_trang_han === 'QUA_HAN');
  message('bills-warning', overdue.length
    ? `Có ${overdue.length} khoản quá hạn, tổng còn nợ ${formatMoney(overdue.reduce((sum, bill) => sum + bill.con_no, 0))}.`
    : '');
  if (!bills.length) {
    tableMessage('bills', currentBills.length ? 'Không có khoản thu phù hợp bộ lọc.' : 'Căn hộ chưa có khoản thu.');
    return;
  }
  const feeTypes = { BAT_BUOC: 'Bắt buộc', THU_HO: 'Thu hộ', TU_NGUYEN: 'Tự nguyện' };
  const paymentLabels = { CHUA_NOP: ['Chưa nộp', 'danger'], NOP_THIEU: ['Nộp thiếu', 'warning'], DA_NOP_DU: ['Đã nộp đủ', 'success'] };
  const deadlineLabels = { QUA_HAN: ['Đã quá hạn', 'danger'], SAP_DEN_HAN: ['Sắp đến hạn', 'warning'], TRONG_HAN: ['Còn trong hạn', 'success'], DA_HOAN_TAT: ['Đã hoàn tất', 'success'] };
  renderRows('bills', bills.map(bill => [selectionBox(bill), cellStack(bill.ten_khoan_thu, feeTypes[bill.loai]),
    cellStack(bill.thang_nam, `Hạn: ${formatDate(bill.han_nop)}`), formatMoney(bill.so_tien_phai_nop),
    formatMoney(bill.so_tien_da_nop), formatMoney(bill.con_no),
    cellStack(statusBadge(bill.trang_thai, paymentLabels), statusBadge(bill.tinh_trang_han, deadlineLabels)), paymentButton(bill)]));
}

async function loadBills() {
  if (!session?.apartment) return;
  const version = viewVersion;
  const previousPeriod = $('bill-period').value;
  let loaded = false;
  currentBills = [];
  selectedBillIds.clear();
  updateSelection();
  $('refresh-bills').disabled = true;
  $('bill-period').disabled = true;
  $('bill-payment-status').disabled = true;
  $('reset-bill-filters').disabled = true;
  $('bills-table').setAttribute('aria-busy', 'true');
  ['bills-total-due', 'bills-total-paid', 'bills-total-debt'].forEach(id => setText(id, '—'));
  ['due', 'paid', 'debt'].forEach(id => setText(`overview-total-${id}`, '—'));
  setText('bills-count', 'Đang tải khoản thu…');
  message('overview-bills-notice', 'Đang tải số liệu công nợ…');
  $('overview-bills-notice').classList.remove('error');
  message('bills-error', '');
  message('bills-warning', '');
  $('bills-demo').hidden = true;
  tableMessage('bills', 'Đang tải khoản thu…');
  try {
    const data = await residentAPI.getBills();
    if (version !== viewVersion) return;
    currentBills = data.items;
    renderBillOverview();
    $('bill-period').replaceChildren(new Option('Tất cả kỳ thu', ''));
    data.periods.forEach(period => $('bill-period').append(new Option(period.ten_dot, String(period.ma_dot))));
    $('bill-period').value = data.periods.some(period => String(period.ma_dot) === previousPeriod) ? previousPeriod : '';
    renderBills();
    loaded = true;
  } catch (error) {
    if (version !== viewVersion) return;
    if (error.status === 401) showLogin(error.message);
    else {
      message('bills-error', error.message);
      message('overview-bills-notice', 'Chưa tải được công nợ. Mở Khoản thu & công nợ và bấm Làm mới để thử lại.');
      $('overview-bills-notice').classList.add('error');
      setText('bills-count', 'Chưa tải được danh sách khoản thu.');
      tableMessage('bills', 'Không tải được khoản thu. Bấm Làm mới để thử lại.');
    }
  } finally {
    if (version === viewVersion) {
      $('refresh-bills').disabled = false;
      $('bill-period').disabled = !loaded;
      $('bill-payment-status').disabled = !loaded;
      $('reset-bill-filters').disabled = !loaded;
      $('bills-table').setAttribute('aria-busy', 'false');
    }
  }
}

$('refresh-bills').addEventListener('click', loadBills);
$('select-all-bills').addEventListener('change', event => {
  selectedBillIds.clear();
  if (event.target.checked) filteredBills().filter(bill => bill.con_no > 0).forEach(bill => selectedBillIds.add(bill.ma_ct));
  renderBills();
});
$('clear-selected-bills').addEventListener('click', resetSelection);
$('pay-selected-bills').addEventListener('click', () => {
  const ids = filteredBills().filter(bill => bill.con_no > 0 && selectedBillIds.has(bill.ma_ct)).map(bill => bill.ma_ct);
  if (ids.length && ids.length <= 100) paymentController.open(ids);
});
$('bill-period').addEventListener('change', resetSelection);
$('bill-payment-status').addEventListener('change', resetSelection);
$('reset-bill-filters').addEventListener('click', () => {
  $('bill-period').value = '';
  $('bill-payment-status').value = '';
  resetSelection();
});

function setMemberSaving(busy) {
  savingMember = busy;
  $('member-form').setAttribute('aria-busy', String(busy));
  $('member-form').querySelectorAll('button, input, select').forEach(field => { field.disabled = busy; });
  $('save-member').textContent = busy ? 'Đang gửi…' : 'Gửi yêu cầu';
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
    const proposal = await residentAPI.requestMember(data, session.csrf_token);
    if (!session || session.user.ma_tk !== userId) return;
    $('member-dialog').close();
    showResident(session);
    message('members-success', `Đã gửi yêu cầu #${proposal.ma_yc}, chờ BQT xử lý. Theo dõi tại mục Yêu cầu & kiến nghị.`);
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
  $('save-vehicle').textContent = busy ? 'Đang gửi…' : 'Gửi yêu cầu';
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
    const proposal = await residentAPI.requestVehicle(data, session.csrf_token);
    if (!session || session.user.ma_tk !== userId) return;
    $('vehicle-dialog').close();
    showResident(session);
    message('vehicles-success', `Đã gửi yêu cầu #${proposal.ma_yc}, chờ BQT xử lý. Theo dõi tại mục Yêu cầu & kiến nghị.`);
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('vehicle-error', error.message);
  } finally {
    setVehicleSaving(false);
  }
});

function setProposalSaving(busy) {
  savingProposal = busy;
  $('proposal-form').setAttribute('aria-busy', String(busy));
  $('proposal-form').querySelectorAll('button, input, select, textarea').forEach(field => { field.disabled = busy; });
  $('save-proposal').textContent = busy ? 'Đang gửi…' : 'Gửi yêu cầu';
}

$('retry-proposals').addEventListener('click', loadProposals);
$('add-proposal').addEventListener('click', () => {
  if (!session?.apartment) return;
  $('proposal-form').reset();
  message('proposal-error', '');
  message('proposals-success', '');
  $('proposal-dialog').showModal();
});
document.querySelectorAll('[data-close-proposal]').forEach(button => {
  button.addEventListener('click', () => { if (!savingProposal) $('proposal-dialog').close(); });
});
$('proposal-dialog').addEventListener('cancel', event => {
  if (savingProposal) event.preventDefault();
});
$('proposal-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (savingProposal || !session?.apartment) return;
  for (const id of ['proposal-subject', 'proposal-content']) $(id).value = $(id).value.trim();
  if (!$('proposal-form').reportValidity()) return;
  const data = Object.fromEntries(new FormData($('proposal-form')));
  const userId = session.user.ma_tk;
  setProposalSaving(true);
  message('proposal-error', '');
  try {
    const proposal = await residentAPI.createProposal(data, session.csrf_token);
    if (session?.user.ma_tk !== userId) return;
    $('proposal-dialog').close();
    showResident(session);
    message('proposals-success', `Đã gửi yêu cầu #${proposal.ma_yc}, chờ duyệt.`);
  } catch (error) {
    if (error.status === 401) showLogin(error.message);
    else message('proposal-error', error.message);
  } finally {
    setProposalSaving(false);
  }
});

$('menu-toggle').addEventListener('click', () => setMenu(!$('sidebar').classList.contains('open')));
$('menu-backdrop').addEventListener('click', () => setMenu(false));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') setMenu(false);
});
document.querySelectorAll('[data-page-link]').forEach(link => {
  link.addEventListener('click', event => {
    event.preventDefault();
    if (!session || (!session.apartment && !['#overview', '#account'].includes(link.hash))) return;
    if (window.location.hash !== link.hash) window.history.pushState(null, '', link.hash);
    renderPage(true);
  });
});
window.addEventListener('popstate', () => renderPage(true));
window.addEventListener('hashchange', () => renderPage(true));
$('theme-toggle').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme !== 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  try { localStorage.setItem('bmfm_theme', dark ? 'dark' : 'light'); } catch { /* Giao diện vẫn đổi khi bộ nhớ không khả dụng. */ }
  $('theme-toggle').setAttribute('aria-pressed', String(dark));
  $('theme-toggle').setAttribute('aria-label', dark ? 'Bật giao diện sáng' : 'Bật giao diện tối');
});
try { document.documentElement.dataset.theme = localStorage.getItem('bmfm_theme') === 'dark' ? 'dark' : 'light'; } catch { /* Dùng giao diện sáng mặc định. */ }
$('theme-toggle').setAttribute('aria-pressed', String(document.documentElement.dataset.theme === 'dark'));
$('theme-toggle').setAttribute('aria-label', document.documentElement.dataset.theme === 'dark' ? 'Bật giao diện sáng' : 'Bật giao diện tối');
restoreSession(true);

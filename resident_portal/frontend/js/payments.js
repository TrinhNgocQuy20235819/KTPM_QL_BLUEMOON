/** Modal nộp một phần/nhiều khoản và khôi phục lần xác nhận chưa rõ kết quả. */
import { residentAPI } from './api.js';

const $ = id => document.getElementById(id);
const text = (id, value) => { $(id).textContent = value; };
const message = value => { text('payment-error', value); $('payment-error').hidden = !value; };

export function createPaymentController({ getSession, onExpired, onPaid, onDebtChanged, formatMoney }) {
  let context = null;
  let pending = null;
  let busy = false;
  const storageKey = userId => `bmfm_pending_payment_${userId}_${getSession()?.apartment?.ma_ho}`;

  function restore() {
    const userId = getSession()?.user.ma_tk;
    const householdId = getSession()?.apartment?.ma_ho;
    if (pending?.userId !== userId || pending?.householdId !== householdId) pending = null;
    if (userId && householdId != null && !pending) {
      try {
        const saved = JSON.parse(sessionStorage.getItem(storageKey(userId)) || 'null');
        if (saved?.userId === userId && saved.householdId === householdId && typeof saved.preview?.ma_giao_dich === 'string'
            && Array.isArray(saved.preview.items) && saved.preview.items.length
            && Array.isArray(saved.preview.phan_bo)) pending = saved;
      } catch { /* Bộ nhớ trình duyệt không khả dụng: vẫn giữ giao dịch trong phiên hiện tại. */ }
    }
    $('pending-payment-notice').hidden = !pending || !getSession()?.apartment;
  }

  function remember(preview) {
    pending = { userId: getSession().user.ma_tk, householdId: getSession().apartment.ma_ho, preview };
    try { sessionStorage.setItem(storageKey(pending.userId), JSON.stringify(pending)); } catch { /* Giữ bản trong bộ nhớ. */ }
    restore();
  }

  function clearPending(userId) {
    if (pending?.userId === userId) pending = null;
    try { sessionStorage.removeItem(storageKey(userId)); } catch { /* Không có bản lưu trình duyệt. */ }
    $('pending-payment-notice').hidden = true;
  }

  function controls() {
    const loading = Boolean(context?.loading);
    $('payment-dialog').setAttribute('aria-busy', String(busy || loading));
    document.querySelectorAll('[data-close-payment]').forEach(button => { button.disabled = busy; });
    $('payment-items').querySelectorAll('input').forEach(input => { input.disabled = busy || loading || Boolean(context?.attempted); });
    $('refresh-payment').disabled = !context || busy || loading || context.attempted || !context.items.length;
    $('reload-payment-debt').disabled = !context || busy || loading || context.attempted;
    $('confirm-payment').disabled = busy || loading || !context?.preview;
    $('confirm-payment').textContent = busy ? 'Đang ghi nhận…' : context?.attempted ? 'Kiểm tra lại giao dịch' : 'Xác nhận giao dịch';
    text('payment-state', busy ? 'Đang xử lý' : loading ? 'Đang chuẩn bị' : context?.attempted ? 'Cần kiểm tra kết quả' : context?.preview ? 'Chờ xác nhận' : 'Cần cập nhật số tiền');
    document.querySelectorAll('[data-copy-payment]').forEach(button => { button.disabled = busy || loading || !context?.preview; });
    $('payment-edit-hint').hidden = !context?.items.length || Boolean(context?.attempted);
  }

  function allocations(report = false) {
    const values = [];
    for (const input of $('payment-items').querySelectorAll('input')) {
      const amount = Number(input.value);
      const valid = /^[0-9]+$/.test(input.value) && Number.isSafeInteger(amount) && amount > 0 && amount <= Number(input.dataset.debt);
      input.setCustomValidity(valid ? '' : 'Nhập số tiền nguyên VNĐ từ 1 đến số còn nợ, trong giới hạn số nguyên an toàn.');
      if (!valid) { if (report) input.reportValidity(); return null; }
      values.push({ ma_ct: Number(input.dataset.billId), so_tien: amount });
    }
    return values.length ? values : null;
  }

  function showPreview(preview) {
    context.items = preview.items;
    context.preview = preview;
    $('payment-items').replaceChildren();
    preview.items.forEach(item => {
      const row = document.createElement('div');
      row.className = 'payment-item';
      const description = document.createElement('label');
      description.htmlFor = `payment-input-${item.ma_ct}`;
      const name = document.createElement('strong');
      name.textContent = item.ten_khoan_thu;
      const detail = document.createElement('small');
      detail.textContent = `${item.ten_dot} · Còn nợ: ${formatMoney(item.con_no)}`;
      description.append(name, detail);
      const input = document.createElement('input');
      input.id = description.htmlFor;
      input.className = 'form-control';
      input.type = 'text';
      input.inputMode = 'numeric';
      input.maxLength = 16;
      input.value = String(item.so_tien);
      input.dataset.billId = item.ma_ct;
      input.dataset.debt = item.con_no;
      input.setAttribute('aria-label', `Số tiền nộp cho ${item.ten_khoan_thu}, ${item.ten_dot}`);
      input.addEventListener('input', () => {
        input.setCustomValidity('');
        context.preview = null;
        $('payment-qr').hidden = true;
        $('payment-qr-error').hidden = true;
        $('payment-qr').removeAttribute('src');
        text('payment-transaction', 'Cần cập nhật mã QR sau khi sửa số tiền');
        text('payment-content', 'Chưa chốt số tiền mới');
        const draft = allocations();
        const total = draft?.reduce((sum, value) => sum + value.so_tien, 0);
        text('payment-amount', Number.isSafeInteger(total) ? formatMoney(total) : 'Kiểm tra lại số tiền');
        message('Bấm Cập nhật mã QR để chốt số tiền trước khi xác nhận.');
        controls();
      });
      row.append(description, input);
      $('payment-items').append(row);
    });
    text('payment-transaction', preview.ma_giao_dich);
    text('payment-copy-status', '');
    text('payment-item-count', `${preview.items.length} khoản`);
    text('payment-apartment', preview.so_can_ho);
    text('payment-amount', formatMoney(preview.so_tien));
    text('payment-bank', preview.bank.name);
    text('payment-account', preview.bank.account_number);
    text('payment-account-name', preview.bank.account_name);
    text('payment-content', preview.noi_dung);
    const query = new URLSearchParams({ amount: String(preview.so_tien), addInfo: preview.noi_dung, accountName: preview.bank.account_name });
    $('payment-qr-error').hidden = true;
    $('payment-qr').hidden = false;
    $('payment-qr').src = `https://img.vietqr.io/image/${preview.bank.bin}-${preview.bank.account_number}-compact2.png?${query}`;
    $('payment-details').hidden = false;
    if (!Number.isSafeInteger(preview.so_tien) || !allocations()) {
      context.preview = null;
      $('payment-qr').hidden = true;
      message('Số tiền quá lớn để xác nhận chính xác trên trình duyệt. Hãy nhập số tiền nộp nhỏ hơn rồi cập nhật mã QR.');
    }
  }

  async function load(useDraft = false) {
    const active = context;
    if (!active || busy || active.loading || active.attempted || getSession()?.user.ma_tk !== active.userId) return;
    const draft = useDraft ? allocations(true) : null;
    if (useDraft && !draft) return;
    active.loading = true;
    active.preview = null;
    $('payment-details').hidden = true;
    $('payment-loading').hidden = false;
    message('');
    controls();
    try {
      const preview = await residentAPI.paymentPreview(useDraft ? { phan_bo: draft } : { ma_cts: active.billIds }, getSession().csrf_token);
      if (active !== context || getSession()?.user.ma_tk !== active.userId) return;
      showPreview(preview);
    } catch (error) {
      if (active !== context || getSession()?.user.ma_tk !== active.userId) return;
      if (error.status === 401) onExpired(error.message);
      else message(error.message);
    } finally {
      if (active === context) { active.loading = false; $('payment-loading').hidden = true; controls(); }
    }
  }

  function open(billIds = []) {
    if (!getSession()?.apartment || busy || $('payment-dialog').open) return;
    restore();
    context = { userId: getSession().user.ma_tk, billIds: pending ? pending.preview.items.map(item => item.ma_ct) : billIds,
      items: [], preview: null, attempted: Boolean(pending), loading: false };
    $('payment-items').replaceChildren();
    $('payment-details').hidden = true;
    $('payment-loading').hidden = true;
    text('payment-item-count', '');
    text('payment-copy-status', '');
    message('');
    $('payment-dialog').showModal();
    if (pending) {
      showPreview(pending.preview);
      message('Giao dịch này chưa xác định kết quả. Bấm Xác nhận lại giao dịch để lấy kết quả bằng đúng mã cũ.');
      controls();
    } else load();
  }

  function reset() {
    context = pending = null;
    busy = false;
    $('pending-payment-notice').hidden = true;
    if ($('payment-dialog').open) $('payment-dialog').close();
    controls();
  }

  $('confirm-payment').addEventListener('click', async () => {
    const active = context;
    if (busy || !active?.preview || getSession()?.user.ma_tk !== active.userId) return;
    active.attempted = true;
    remember(active.preview);
    busy = true;
    message('');
    controls();
    try {
      const result = await residentAPI.payOnline(active.preview, getSession().csrf_token);
      if (active !== context || getSession()?.user.ma_tk !== active.userId) return;
      clearPending(active.userId);
      $('payment-dialog').close();
      onPaid(result);
    } catch (error) {
      if (active !== context || getSession()?.user.ma_tk !== active.userId) return;
      if (error.status === 401) onExpired(error.message);
      else if (['ALREADY_PAID', 'DEBT_CHANGED', 'TRANSACTION_NOT_FOUND'].includes(error.code)) {
        clearPending(active.userId);
        active.attempted = false;
        active.preview = null;
        $('payment-details').hidden = true;
        onDebtChanged();
        message(`${error.message} Bạn có thể tải lại công nợ để tạo giao dịch mới.`);
      } else message(`${error.message} Giữ nguyên giao dịch và bấm Xác nhận lại giao dịch để kiểm tra kết quả.`);
    } finally {
      if (active === context) { busy = false; controls(); }
    }
  });
  $('refresh-payment').addEventListener('click', () => load(true));
  document.querySelectorAll('[data-copy-payment]').forEach(button => button.addEventListener('click', async () => {
    const preview = context?.preview;
    if (!preview) return;
    const values = { 'payment-account': preview.bank.account_number, 'payment-content': preview.noi_dung, 'payment-amount': String(preview.so_tien) };
    const value = values[button.dataset.copyPayment];
    try {
      await navigator.clipboard.writeText(value);
      if (context?.preview === preview) text('payment-copy-status', 'Đã sao chép vào bộ nhớ tạm.');
    } catch {
      if (context?.preview === preview) text('payment-copy-status', 'Chưa sao chép được. Bạn có thể chọn và sao chép thông tin hiển thị.');
    }
  }));
  $('reload-payment-debt').addEventListener('click', () => load());
  $('resume-payment').addEventListener('click', () => open());
  document.querySelectorAll('[data-close-payment]').forEach(button => button.addEventListener('click', () => {
    if (!busy) $('payment-dialog').close();
  }));
  $('payment-dialog').addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  $('payment-dialog').addEventListener('close', () => {
    if ($('payment-dialog').open) return;
    context = null;
    busy = false;
    $('payment-qr').removeAttribute('src');
    controls();
  });
  $('payment-qr').addEventListener('error', () => {
    if (!context?.preview) return;
    $('payment-qr').hidden = true;
    $('payment-qr-error').hidden = false;
  });
  return { open, restore, reset };
}

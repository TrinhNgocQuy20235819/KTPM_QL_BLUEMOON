/** Lịch sử, xem chi tiết và in lại phiếu đã lưu. */
import { residentAPI } from './api.js';

const $ = id => document.getElementById(id);
const methods = { MO_PHONG: 'Mô phỏng cũ', CHUYEN_KHOAN: 'Chuyển khoản', TIEN_MAT: 'Tiền mặt' };
const text = (id, value) => { $(id).textContent = value; };
const errorMessage = (id, value = '') => { text(id, value); $(id).hidden = !value; };

export function createReceiptsView({ getSession, onExpired, renderRows, tableMessage, cellStack, formatMoney, formatDateTime }) {
  let records = [];
  let listVersion = 0;
  let detailVersion = 0;
  let current = null;
  let loadedReceipt = null;

  function receiptButton(receipt) {
    const button = document.createElement('button');
    button.className = 'btn btn-secondary btn-sm';
    button.type = 'button';
    button.textContent = 'Xem phiếu';
    button.addEventListener('click', () => open(receipt.ma_phieu));
    return button;
  }

  function render() {
    const period = $('receipt-period').value;
    const search = $('receipt-search').value.trim().toLocaleLowerCase('vi-VN');
    const items = records.filter(item => (!period || String(item.ma_dot) === period)
      && (!search || `${item.ma_phieu} ${item.ma_giao_dich || ''}`.toLocaleLowerCase('vi-VN').includes(search)));
    text('receipts-count', `Hiển thị ${items.length} / ${records.length} phiếu thu.`);
    text('receipts-total', `Tổng đã ghi nhận theo bộ lọc: ${formatMoney(items.reduce((sum, item) => sum + BigInt(item.so_tien_chinh_xac), 0n))}`);
    if (!items.length) {
      tableMessage('receipts', records.length ? 'Không có phiếu phù hợp bộ lọc.' : 'Căn hộ chưa có phiếu thu. Thanh toán thành công sẽ xuất hiện tại đây.');
      return;
    }
    renderRows('receipts', items.map(item => [cellStack(item.ma_phieu, item.ma_giao_dich || 'Phiếu cũ chưa có mã giao dịch'),
      cellStack(item.ten_khoan_thu, item.ten_dot), formatDateTime(item.ngay_nop), formatMoney(BigInt(item.so_tien_chinh_xac)),
      cellStack(methods[item.phuong_thuc] || item.phuong_thuc, item.mo_phong ? 'MÔ PHỎNG' : 'Đã ghi nhận'), receiptButton(item)]));
  }

  async function load() {
    const userId = getSession()?.user.ma_tk;
    if (!getSession()?.apartment) return;
    const version = ++listVersion;
    const previousPeriod = $('receipt-period').value;
    records = [];
    for (const id of ['refresh-receipts', 'receipt-period', 'receipt-search', 'reset-receipt-filters']) $(id).disabled = true;
    $('receipts-table').setAttribute('aria-busy', 'true');
    errorMessage('receipts-error');
    tableMessage('receipts', 'Đang tải phiếu thu…');
    text('receipts-count', 'Đang tải phiếu thu…');
    text('receipts-total', '');
    let loaded = false;
    try {
      const data = await residentAPI.getReceipts();
      if (version !== listVersion || getSession()?.user.ma_tk !== userId) return;
      records = data.items;
      $('receipt-period').replaceChildren(new Option('Tất cả kỳ thu', ''));
      data.periods.forEach(period => $('receipt-period').append(new Option(period.ten_dot, String(period.ma_dot))));
      $('receipt-period').value = data.periods.some(period => String(period.ma_dot) === previousPeriod) ? previousPeriod : '';
      render();
      loaded = true;
    } catch (error) {
      if (version !== listVersion || getSession()?.user.ma_tk !== userId) return;
      if (error.status === 401) onExpired(error.message);
      else {
        errorMessage('receipts-error', error.message);
        tableMessage('receipts', 'Không tải được phiếu thu. Bấm Làm mới để thử lại.');
        text('receipts-count', 'Chưa tải được dữ liệu.');
      }
    } finally {
      if (version === listVersion) {
        $('refresh-receipts').disabled = false;
        for (const id of ['receipt-period', 'receipt-search', 'reset-receipt-filters']) $(id).disabled = !loaded;
        $('receipts-table').setAttribute('aria-busy', 'false');
      }
    }
  }

  async function open(receiptId) {
    if (!getSession()?.apartment) return;
    const userId = getSession().user.ma_tk;
    const version = ++detailVersion;
    current = receiptId;
    loadedReceipt = null;
    $('receipt-paper').hidden = true;
    $('receipt-loading').hidden = false;
    $('print-receipt').disabled = true;
    $('retry-receipt').hidden = true;
    errorMessage('receipt-error');
    if (!$('receipt-dialog').open) $('receipt-dialog').showModal();
    try {
      const receipt = await residentAPI.getReceipt(receiptId);
      if (version !== detailVersion || getSession()?.user.ma_tk !== userId) return;
      loadedReceipt = receipt;
      for (const [id, value] of Object.entries({
        'receipt-code': receipt.ma_phieu, 'receipt-date': formatDateTime(receipt.ngay_nop),
        'receipt-apartment': receipt.so_can_ho, 'receipt-payer': receipt.nguoi_nop,
        'receipt-transaction': receipt.ma_giao_dich || 'Phiếu cũ chưa có mã giao dịch',
        'receipt-method': methods[receipt.phuong_thuc] || receipt.phuong_thuc,
        'receipt-fee': receipt.ten_khoan_thu, 'receipt-period-name': receipt.ten_dot,
        'receipt-amount': formatMoney(BigInt(receipt.so_tien_chinh_xac)),
        'receipt-words': receipt.so_tien_bang_chu, 'receipt-note': receipt.ghi_chu || '',
      })) text(id, value);
      $('receipt-demo-label').hidden = !receipt.mo_phong;
      $('receipt-paper').hidden = false;
      $('print-receipt').disabled = false;
    } catch (error) {
      if (version !== detailVersion || getSession()?.user.ma_tk !== userId) return;
      if (error.status === 401) onExpired(error.message);
      else { errorMessage('receipt-error', error.message); $('retry-receipt').hidden = false; }
    } finally {
      if (version === detailVersion) $('receipt-loading').hidden = true;
    }
  }

  function reset() {
    listVersion++;
    detailVersion++;
    records = [];
    current = loadedReceipt = null;
    $('receipt-search').value = '';
    $('receipt-period').replaceChildren(new Option('Tất cả kỳ thu', ''));
    $('receipt-paper').hidden = true;
    if ($('receipt-dialog').open) $('receipt-dialog').close();
    document.body.classList.remove('printing-receipt');
  }

  $('refresh-receipts').addEventListener('click', load);
  $('receipt-period').addEventListener('change', render);
  $('receipt-search').addEventListener('input', render);
  $('reset-receipt-filters').addEventListener('click', () => {
    $('receipt-period').value = '';
    $('receipt-search').value = '';
    render();
  });
  $('retry-receipt').addEventListener('click', () => { if (current) open(current); });
  document.querySelectorAll('[data-close-receipt]').forEach(button => {
    button.addEventListener('click', () => $('receipt-dialog').close());
  });
  $('receipt-dialog').addEventListener('close', () => {
    if ($('receipt-dialog').open) return;
    detailVersion++;
    current = loadedReceipt = null;
    $('receipt-paper').hidden = true;
    document.body.classList.remove('printing-receipt');
  });
  function preparePrint() {
    if (!$('receipt-dialog').open || !loadedReceipt) return;
    document.body.dataset.printSize = $('receipt-paper-size').value;
    document.body.classList.add('printing-receipt');
  }
  $('print-receipt').addEventListener('click', () => {
    if (!loadedReceipt) return;
    preparePrint();
    window.print();
  });
  window.addEventListener('beforeprint', preparePrint);
  window.addEventListener('afterprint', () => document.body.classList.remove('printing-receipt'));
  return { load, open, reset };
}

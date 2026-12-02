/* API 客户端：只发 HTTP 请求，接口清单见 backend/docs/API接口文档.md。
 * 前端不含任何数据库地址或账号。 */
(function () {
  'use strict';

  const DEFAULT_BASE = 'http://127.0.0.1:8001/api/v1';
  const STORE_KEY = 'depot-sales.base-url';

  function readStored() {
    try { return localStorage.getItem(STORE_KEY); } catch (e) { return null; }
  }
  function writeStored(v) {
    try { localStorage.setItem(STORE_KEY, v); } catch (e) { /* 隐私模式下忽略 */ }
  }

  // 优先级：URL ?api=... > 本地记住的地址 > 默认 mock 地址
  let base = new URLSearchParams(location.search).get('api') || readStored() || DEFAULT_BASE;

  class ApiError extends Error {
    constructor(status, detail) {
      super(detail);
      this.status = status;
      this.detail = detail;
    }
  }

  function setBase(url) {
    base = url.trim().replace(/\/+$/, '');
    writeStored(base);
  }

  async function request(method, path, { query, body, headers } = {}) {
    let url = base + path;
    if (query) {
      const qs = new URLSearchParams();
      Object.entries(query).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== '') qs.set(k, v);
      });
      const s = qs.toString();
      if (s) url += '?' + s;
    }
    const init = { method, headers: { Accept: 'application/json', ...(headers || {}) } };
    if (body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    const started = performance.now();
    let resp;
    try {
      resp = await fetch(url, init);
    } catch (e) {
      throw new ApiError(0, '连不上 ' + base + '。请确认后端（:8000）或 mock_server（:8001）已经启动。');
    }
    const elapsed = performance.now() - started;
    let data = null;
    const text = await resp.text();
    if (text) {
      try { data = JSON.parse(text); } catch (e) { data = text; }
    }
    if (!resp.ok) {
      throw new ApiError(resp.status, describeError(resp.status, data));
    }
    return { data, status: resp.status, elapsed, url };
  }

  function describeError(status, data) {
    let detail = data && data.detail;
    // FastAPI 参数校验失败时 detail 是数组
    if (Array.isArray(detail)) {
      detail = detail.map(d => (d.loc ? d.loc.slice(1).join('.') + '：' : '') + d.msg).join('；');
    }
    detail = detail || (typeof data === 'string' ? data : '');
    const prefix = {
      400: '参数或业务规则不合法',
      404: '接口不存在',
      409: '库存不足',
      422: '参数格式不对',
      500: '数据库异常',
    }[status] || ('HTTP ' + status);
    return detail ? prefix + '：' + detail : prefix;
  }

  // 一个查询编号对应一个接口，和 API 文档的表格一一对应
  const endpoints = {
    health: () => request('GET', '/health'),
    Q1: p => request('GET', '/sales/monthly', { query: { start_date: p.start_date } }),
    Q2: p => request('GET', '/sales/depot', { query: { depot_id: p.depot_id, start_date: p.start_date } }),
    Q3: () => request('GET', '/items/top'),
    Q4: p => request('GET', '/buyers/' + encodeURIComponent(p.buyer_id) + '/orders'),
    Q5: p => request('GET', '/items/search', { query: { prefix: p.prefix } }),
    Q6: p => request('GET', '/audit/staff', { query: { staff_id: p.staff_id, start_date: p.start_date } }),
    Q7: p => request('GET', '/orders/recent', { query: { state: p.state, start_date: p.start_date } }),
    Q8: p => request('GET', '/depots/' + encodeURIComponent(p.depot_id) + '/orders/recent',
      { query: { start_date: p.start_date } }),
    V1: () => request('GET', '/views/low-stock'),
    V2: () => request('GET', '/views/depot-stock-value'),
    createOrder: (body, idemKey) => request('POST', '/orders',
      { body, headers: idemKey ? { 'Idempotency-Key': idemKey } : {} }),
  };

  window.Api = { getBase: () => base, setBase, endpoints, ApiError };
})();

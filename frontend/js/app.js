/* 页面逻辑：路由、表单 → 接口 → 表格/图表渲染、下单事务演示、索引对比。 */
(function () {
  'use strict';

  const { endpoints, ApiError } = window.Api;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  /* ---------- 工具 ---------- */
  function h(tag, attrs, ...children) {
    const n = document.createElement(tag);
    Object.entries(attrs || {}).forEach(([k, v]) => {
      if (v === undefined || v === null || v === false) return;
      if (k === 'class') n.className = v; else n.setAttribute(k, v);
    });
    children.flat().forEach(c => n.append(c instanceof Node ? c : document.createTextNode(String(c ?? ''))));
    return n;
  }
  const money = v => Number(v).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const int = v => Number(v).toLocaleString('zh-CN');
  const when = v => String(v || '').replace('T', ' ').slice(0, 16);
  // datetime-local（2026-05-01T00:00）→ 接口要求的 YYYY-MM-DD HH:MM:SS
  const toApiDate = v => v ? v.replace('T', ' ') + (v.length === 16 ? ':00' : '') : undefined;

  const STATE_LABEL = { placed: '已下单', paid: '已付款', shipped: '已发货', closed: '已完成', void: '已作废' };
  const stateTag = s => h('span', { class: 'state state-' + s }, (STATE_LABEL[s] || s) + ' ' + s);

  function table(columns, rows) {
    return h('div', { class: 'table-wrap' },
      h('table', {},
        h('thead', {}, h('tr', {}, columns.map(c => h('th', { class: c.num ? 'num' : null }, c.label)))),
        h('tbody', {}, rows.map(r => h('tr', {}, columns.map(c => {
          const v = c.render ? c.render(r) : r[c.key];
          return h('td', { class: c.num ? 'num' : null }, v);
        }))))));
  }

  function meta(res, n) {
    return h('p', { class: 'meta' }, `${n} 行 · 往返 ${res.elapsed.toFixed(0)} ms（浏览器端计时，含网络，不作为性能数据）`);
  }

  /* ---------- 各查询的渲染方式 ---------- */
  const renderers = {
    Q1(res, box) {
      const rows = res.data;
      if (!rows.length) return empty(box, '这个时间之后没有已成交订单，试着把起始时间往前调。');
      const chart = h('div', { class: 'chart' });
      box.replaceChildren(meta(res, rows.length), chart, table([
        { label: '月份', key: 'ym' },
        { label: '订单数', num: true, render: r => int(r.order_cnt) },
        { label: '销售额', num: true, render: r => money(r.revenue) },
      ], rows));
      Charts.monthly(chart, rows);
    },
    Q2(res, box) {
      const r = res.data[0] || {};
      if (!r.order_cnt) return empty(box, '该仓在这个时间段没有已成交订单。');
      box.replaceChildren(meta(res, res.data.length), h('div', { class: 'kpis' },
        h('div', { class: 'kpi' }, h('b', {}, int(r.order_cnt)), h('span', {}, '已成交订单')),
        h('div', { class: 'kpi' }, h('b', {}, money(r.revenue)), h('span', {}, '销售额'))));
    },
    Q3(res, box) {
      const rows = res.data;
      if (!rows.length) return empty(box, '还没有任何订单行。');
      const chart = h('div', { class: 'chart' });
      box.replaceChildren(meta(res, rows.length), chart, table([
        { label: 'SKU', key: 'sku' },
        { label: '商品', key: 'item_name' },
        { label: '销量', num: true, render: r => int(r.units_sold) },
        { label: '销售额', num: true, render: r => money(r.revenue) },
      ], rows));
      Charts.hbars(chart, rows.map(r => ({ label: r.item_name, value: Number(r.revenue) })),
        { ariaLabel: '商品销售额排行' });
    },
    Q4: simpleTable([
      { label: '订单号', key: 'order_id' },
      { label: '下单时间', render: r => when(r.ordered_at) },
      { label: '状态', render: r => stateTag(r.order_state) },
    ], '这个客户还没有订单，换一个客户 ID 试试。'),
    Q5: simpleTable([
      { label: 'SKU', key: 'sku' },
      { label: '商品', key: 'item_name' },
      { label: '标价', num: true, render: r => money(r.list_price) },
    ], '没有以这个前缀开头的商品。前缀区分大小写吗？取决于库的排序规则，可以换个写法再试。'),
    Q6: simpleTable([
      { label: '记录号', key: 'audit_id' },
      { label: '登录时间', render: r => when(r.signed_in_at) },
      { label: '来源 IP', key: 'client_ip' },
    ], '这个员工在该时间之后没有登录记录。'),
    Q7: simpleTable([
      { label: '订单号', key: 'order_id' },
      { label: '客户 ID', key: 'buyer_id' },
      { label: '下单时间', render: r => when(r.ordered_at) },
    ], '这个状态在该时间段内没有订单。'),
    Q8: simpleTable([
      { label: '订单号', key: 'order_id' },
      { label: '下单时间', render: r => when(r.ordered_at) },
      { label: '状态', render: r => stateTag(r.order_state) },
    ], '该仓在这个时间段没有订单。'),
    V1(res, box) {
      const rows = res.data;
      if (!rows.length) return empty(box, '所有库存都在补货点以上，暂时不用补货。');
      box.replaceChildren(meta(res, rows.length), table([
        { label: '仓库', render: r => `${r.depot_name}（#${r.depot_id}）` },
        { label: 'SKU', key: 'sku' },
        { label: '商品', key: 'item_name' },
        { label: '现有 / 补货点', render: gauge },
        { label: '供应商', key: 'vendor_name' },
      ], rows));
    },
    V2(res, box) {
      const rows = res.data;
      if (!rows.length) return empty(box, '还没有库存数据。');
      const chart = h('div', { class: 'chart' });
      box.replaceChildren(meta(res, rows.length), chart, table([
        { label: '仓库', render: r => `${r.depot_name}（#${r.depot_id}）` },
        { label: 'SKU 数', num: true, render: r => int(r.sku_count) },
        { label: '总件数', num: true, render: r => int(r.total_units) },
        { label: '库存货值', num: true, render: r => money(r.stock_value) },
      ], rows));
      Charts.hbars(chart, rows.map(r => ({ label: r.depot_name, value: Number(r.stock_value) })),
        { ariaLabel: '各仓库存货值' });
    },
  };

  function simpleTable(cols, emptyMsg) {
    return (res, box) => {
      if (!res.data.length) return empty(box, emptyMsg);
      box.replaceChildren(meta(res, res.data.length), table(cols, res.data));
    };
  }

  function gauge(r) {
    const ratio = r.reorder_point > 0 ? Math.min(1, r.qty_on_hand / r.reorder_point) : 1;
    const g = h('span', { class: 'gauge' + (ratio < 0.25 ? ' critical' : ''), role: 'img',
      'aria-label': `现有 ${r.qty_on_hand}，补货点 ${r.reorder_point}` }, h('i', {}));
    g.firstChild.style.width = (ratio * 100).toFixed(1) + '%';
    return h('span', { class: 'gauge-cell' }, g, h('span', {}, `${r.qty_on_hand} `, h('small', {}, `/ ${r.reorder_point}`)));
  }

  function empty(box, msg) { box.replaceChildren(h('p', { class: 'empty' }, msg)); }
  function fail(box, err) {
    box.replaceChildren(h('p', { class: 'error', role: 'alert' }, err instanceof ApiError ? err.detail : String(err)));
  }

  /* ---------- 查询表单 ---------- */
  function formParams(form) {
    const p = {};
    new FormData(form).forEach((v, k) => { p[k] = String(v).trim(); });
    if (p.start_date) p.start_date = toApiDate(p.start_date);
    if (form.dataset.query === 'Q5' && p.prefix && !p.prefix.includes('%')) p.prefix += '%';
    return p;
  }

  async function runQuery(form) {
    const q = form.dataset.query;
    const box = $(`[data-result="${q}"]`);
    const btn = $('button[type="submit"]', form);
    btn.disabled = true;
    box.setAttribute('aria-busy', 'true');
    try {
      const res = await endpoints[q](formParams(form));
      renderers[q](res, box);
    } catch (e) {
      fail(box, e);
    } finally {
      btn.disabled = false;
      box.removeAttribute('aria-busy');
    }
  }

  $$('form.q-form').forEach(f => f.addEventListener('submit', e => { e.preventDefault(); runQuery(f); }));

  /* ---------- 路由：每个页面首次打开时自动跑一次查询 ---------- */
  const loaded = new Set();
  function show(view) {
    if (!$('#view-' + view)) view = 'sales';
    $$('.view').forEach(v => { v.hidden = v.id !== 'view-' + view; });
    $$('.rail nav a').forEach(a => {
      if (a.dataset.view === view) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    document.title = $('#view-' + view).dataset.title + ' · Depot Sales 控制台';
    // 索引对比页的数值是真实实测留档，不受 mock 影响，不显示 mock 警示
    $('#mock-banner').hidden = !(isMock && view !== 'perf');
    if (view === 'perf') renderPerf();
    if (!loaded.has(view) && connected) {
      loaded.add(view);
      $$('#view-' + view + ' form.q-form').forEach(runQuery);
    }
  }
  window.addEventListener('hashchange', () => show(location.hash.slice(1)));

  /* ---------- 连接状态 ---------- */
  let connected = false;
  let isMock = false;
  const baseInput = $('#base-url');
  baseInput.value = Api.getBase();

  async function connect() {
    const status = $('#conn-status');
    status.dataset.state = 'idle';
    status.textContent = '连接中…';
    try {
      const { data } = await endpoints.health();
      isMock = /mock/i.test(data && data.stage || '');
      status.dataset.state = isMock ? 'mock' : 'ok';
      status.textContent = isMock ? '已连接 mock 替身' : '已连接后端 · ' + (data.stage || 'ok');
      connected = true;
      loaded.clear();
      show(location.hash.slice(1) || 'sales');
    } catch (e) {
      connected = false;
      isMock = false;
      status.dataset.state = 'down';
      status.textContent = '未连接';
      $('#mock-banner').hidden = true;
      $$('.view:not([hidden]) .result').forEach(b => fail(b, e));
    }
  }
  $('#conn-form').addEventListener('submit', e => {
    e.preventDefault();
    Api.setBase(baseInput.value);
    connect();
  });

  /* ---------- 下单 ---------- */
  const linesBody = $('#order-lines');
  function addLine(item = '', qty = 1) {
    const tr = h('tr', {},
      h('td', {}, h('input', { type: 'number', min: 1, name: 'item_id', value: item, required: true, 'aria-label': '商品 ID' })),
      h('td', {}, h('input', { type: 'number', min: 1, name: 'qty', value: qty, required: true, 'aria-label': '数量' })),
      h('td', {}, h('button', { type: 'button', class: 'ghost', 'aria-label': '删除这一行' }, '删除')));
    $('button', tr).addEventListener('click', () => {
      if (linesBody.rows.length > 1) tr.remove();
    });
    linesBody.append(tr);
  }
  addLine(101, 3);
  addLine(205, 1);
  $('#add-line').addEventListener('click', () => addLine());

  const newKey = () => (crypto.randomUUID ? crypto.randomUUID()
    : 'k-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10));
  const idemInput = $('#idem-key');
  idemInput.value = newKey();
  $('#new-key').addEventListener('click', () => { idemInput.value = newKey(); $('#resubmit-order').disabled = true; });

  let lastOrder = null; // { body, key }

  function buildOrder() {
    const f = $('#order-form');
    const lines = Array.from(linesBody.rows).map(tr => ({
      item_id: Number($('[name=item_id]', tr).value),
      qty: Number($('[name=qty]', tr).value),
    }));
    const bad = lines.find(l => !(l.item_id > 0) || !(Number.isInteger(l.qty) && l.qty > 0));
    if (bad) throw new Error('每行都要填正整数的商品 ID 和数量（数量必须大于 0）。');
    return {
      buyer_id: Number(f.buyer_id.value),
      fulfilled_by: Number(f.fulfilled_by.value),
      items: lines,
    };
  }

  function log(cls, text) {
    const t = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    $('#order-log').prepend(h('li', { class: cls }, h('time', {}, t), text));
  }

  async function submitOrder(body, key, isRetry) {
    const btns = [$('#submit-order'), $('#resubmit-order')];
    btns.forEach(b => { b.disabled = true; });
    try {
      const { data, status } = await endpoints.createOrder(body, key);
      const mockNote = data && data._mock ? '（mock 固定返回，未真正落库）' : '';
      let idemNote = '';
      if (isRetry && lastOrder) {
        idemNote = data.order_id === lastOrder.orderId
          ? '。订单号与上次相同，没有重复建单，幂等生效。'
          : `。订单号与上次（#${lastOrder.orderId}）不同，幂等没有生效，请检查后端。`;
      }
      log(isRetry && idemNote.includes('不同') ? 'fail' : 'ok',
        `${isRetry ? '重复提交' : '提交'}成功 ${status}：订单 #${data.order_id}，${data.lines} 行，发货仓 #${data.fulfilled_by}${mockNote}${idemNote}`);
      lastOrder = { body, key, orderId: data.order_id };
    } catch (e) {
      const st = e instanceof ApiError ? e.status : 0;
      log(st === 409 ? 'conflict' : 'fail',
        (e.detail || e.message) + (st === 409 ? '。整个事务已回滚，库存没有被扣减。' : ''));
    } finally {
      $('#submit-order').disabled = false;
      $('#resubmit-order').disabled = !lastOrder;
    }
  }

  $('#order-form').addEventListener('submit', e => {
    e.preventDefault();
    let body;
    try { body = buildOrder(); } catch (err) { log('fail', err.message); return; }
    const key = idemInput.value.trim() || undefined;
    submitOrder(body, key, false);
  });
  $('#resubmit-order').addEventListener('click', () => {
    if (lastOrder) submitOrder(lastOrder.body, lastOrder.key, true);
  });

  /* ---------- 索引对比（静态数据，来自 benchmark 派生表） ---------- */
  let perfScale = 'large';
  $$('#perf-scale button').forEach(b => b.addEventListener('click', () => {
    perfScale = b.dataset.scale;
    renderPerf();
  }));

  function renderPerf() {
    $$('#perf-scale button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.scale === perfScale)));
    const rows = (window.BENCH_DATA || []).filter(r => r.scale === perfScale);
    if (!rows.length) {
      $('#perf-chart').replaceChildren(h('p', { class: 'empty' }, '没有找到 bench_data.js，先运行 python3 frontend/scripts/build_bench_data.py。'));
      return;
    }
    $('#perf-title').textContent = `各查询耗时 · ${rows[0].scale_label}订单行`;
    Charts.benchPairs($('#perf-chart'), rows);
    $('#perf-table').replaceChildren(table([
      { label: '查询', render: r => Charts.shortQuery(r.query) },
      { label: '未加索引 ms', num: true, key: 'baseline_median_ms' },
      { label: '加索引 ms', num: true, key: 'indexed_median_ms' },
      { label: '倍数', num: true, render: r => h('span', { class: r.speedup_x < 1 ? 'speed-down' : 'speed-up' }, r.speedup_x.toFixed(2) + '×') },
      { label: '理论 QPS（加索引）', num: true, render: r => int(Math.round(r.indexed_qps)) },
    ], rows));
    $('#perf-source').textContent = `数据来源：${window.BENCH_SOURCE}（由 benchmark/results.csv 派生）。QPS = 1000 / 中位耗时，是单连接串行的理论上限，不是并发压测结果。倍数小于 1 表示加索引后反而变慢。`;
  }

  /* ---------- 启动 ---------- */
  show(location.hash.slice(1) || 'sales');
  connect();
})();

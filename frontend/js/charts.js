/* 无依赖 SVG 图表：月度柱线图、横向条形图、索引前后分组条形图（对数轴）。 */
(function () {
  'use strict';

  const NS = 'http://www.w3.org/2000/svg';

  function el(name, attrs, text) {
    const n = document.createElementNS(NS, name);
    Object.entries(attrs || {}).forEach(([k, v]) => n.setAttribute(k, v));
    if (text !== undefined) n.textContent = text;
    return n;
  }

  // 按容器实际宽度出图，避免 viewBox 缩放把文字压小
  function widthOf(container, fallback) {
    const w = container.clientWidth || (container.parentElement && container.parentElement.clientWidth) || fallback;
    return Math.max(360, Math.floor(w));
  }

  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const m = v / p;
    const step = m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10;
    return step * p;
  }

  function compact(v) {
    const a = Math.abs(v);
    if (a >= 1e8) return (v / 1e8).toFixed(a >= 1e9 ? 0 : 1) + '亿';
    if (a >= 1e4) return (v / 1e4).toFixed(a >= 1e5 ? 0 : 1) + '万';
    return String(Math.round(v * 100) / 100);
  }

  /* 月度销售：柱 = 销售额（左轴），线 = 订单数（右轴） */
  function monthly(container, rows) {
    const W = widthOf(container, 720), H = 280, L = 64, R = 56, T = 16, B = 34;
    const iw = W - L - R, ih = H - T - B;
    const maxRev = niceMax(Math.max(...rows.map(r => r.revenue)));
    const maxCnt = niceMax(Math.max(...rows.map(r => r.order_cnt)));
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img',
      'aria-label': '月度销售额（柱）与订单数（线）' });
    for (let i = 0; i <= 4; i++) {
      const y = T + ih - ih * i / 4;
      svg.append(el('line', { class: 'grid', x1: L, x2: L + iw, y1: y, y2: y }));
      svg.append(el('text', { x: L - 8, y: y + 4, 'text-anchor': 'end' }, compact(maxRev * i / 4)));
      svg.append(el('text', { x: L + iw + 8, y: y + 4 }, compact(maxCnt * i / 4)));
    }
    const band = iw / rows.length;
    const bw = Math.min(46, band * 0.6);
    const pts = [];
    rows.forEach((r, i) => {
      const cx = L + band * i + band / 2;
      const h = ih * r.revenue / maxRev;
      const bar = el('rect', { class: 'bar', x: cx - bw / 2, y: T + ih - h, width: bw, height: h, rx: 2 });
      bar.append(el('title', {}, `${r.ym}：销售额 ${r.revenue.toLocaleString()}，订单 ${r.order_cnt}`));
      svg.append(bar);
      if (rows.length <= 14 || i % 2 === 0) {
        svg.append(el('text', { x: cx, y: H - 12, 'text-anchor': 'middle' }, r.ym));
      }
      pts.push([cx, T + ih - ih * r.order_cnt / maxCnt]);
    });
    svg.append(el('polyline', { class: 'line', points: pts.map(p => p.join(',')).join(' ') }));
    pts.forEach(p => svg.append(el('circle', { class: 'dot', cx: p[0], cy: p[1], r: 4 })));
    svg.append(el('line', { class: 'axis', x1: L, x2: L + iw, y1: T + ih, y2: T + ih }));
    container.replaceChildren(legend([['销售额（左轴）', 'var(--steel)'], ['订单数（右轴）', 'var(--tag)']]), svg);
  }

  /* 横向条形图：rows = [{label, value, note}] */
  function hbars(container, rows, { valueFmt = compact, ariaLabel = '' } = {}) {
    const W = widthOf(container, 720);
    const rowH = 30, L = Math.min(210, W * 0.32), R = 70, T = 6;
    const H = T * 2 + rowH * rows.length;
    const iw = W - L - R;
    const max = Math.max(...rows.map(r => r.value), 1);
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': ariaLabel });
    rows.forEach((r, i) => {
      const y = T + i * rowH;
      const w = Math.max(1, iw * r.value / max);
      svg.append(el('text', { class: 'label', x: L - 10, y: y + rowH / 2 + 4, 'text-anchor': 'end' }, truncate(r.label, Math.floor(L / 8))));
      const bar = el('rect', { class: 'bar', x: L, y: y + 6, width: w, height: rowH - 12, rx: 2 });
      bar.append(el('title', {}, r.label + '：' + r.value.toLocaleString()));
      svg.append(bar);
      svg.append(el('text', { x: L + w + 8, y: y + rowH / 2 + 4 }, valueFmt(r.value)));
    });
    container.replaceChildren(svg);
  }

  /* 索引前后对比：每条查询两根横条，对数轴（0.1ms 到 1 万 ms 跨度太大，线性轴会把小值压没） */
  function benchPairs(container, rows) {
    const W = widthOf(container, 760);
    const rowH = 44, L = 110, R = 72, T = 24;
    const H = T + rowH * rows.length + 8;
    const iw = W - L - R;
    const all = rows.flatMap(r => [r.baseline_median_ms, r.indexed_median_ms]);
    const lo = Math.pow(10, Math.floor(Math.log10(Math.min(...all))));
    const hi = Math.pow(10, Math.ceil(Math.log10(Math.max(...all))));
    const x = v => iw * (Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo));
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img',
      'aria-label': '加索引前后各查询中位耗时，对数刻度' });
    for (let d = lo; d <= hi * 1.0001; d *= 10) {
      const gx = L + x(d);
      svg.append(el('line', { class: 'grid', x1: gx, x2: gx, y1: T - 6, y2: H - 6 }));
      svg.append(el('text', { x: gx, y: T - 10, 'text-anchor': 'middle' }, fmtMs(d)));
    }
    rows.forEach((r, i) => {
      const y = T + i * rowH;
      svg.append(el('text', { class: 'label', x: L - 10, y: y + rowH / 2 + 4, 'text-anchor': 'end' }, shortQuery(r.query)));
      [['bar-base', r.baseline_median_ms, '未加索引', 6], ['bar-idx', r.indexed_median_ms, '加索引', 22]].forEach(([cls, v, name, off]) => {
        const w = Math.max(2, x(v));
        const bar = el('rect', { class: cls, x: L, y: y + off, width: w, height: 14, rx: 2 });
        bar.append(el('title', {}, `${r.query} ${name}：${v} ms`));
        svg.append(bar);
      });
      const slower = r.speedup_x < 1;
      svg.append(el('text', {
        class: slower ? 'neg' : 'label', x: W - 8, y: y + rowH / 2 + 4, 'text-anchor': 'end',
      }, slower ? `慢 ${Math.round((r.indexed_median_ms / r.baseline_median_ms - 1) * 100)}%` : `${r.speedup_x.toFixed(2)}×`));
    });
    container.replaceChildren(legend([['未加索引', 'var(--base-bar)'], ['加索引', 'var(--idx-bar)'], ['右侧为提速倍数', 'transparent']]), svg);
  }

  function legend(items) {
    const d = document.createElement('div');
    d.className = 'legend';
    items.forEach(([t, c]) => {
      const s = document.createElement('span');
      s.style.setProperty('--c', c);
      s.textContent = t;
      d.append(s);
    });
    return d;
  }

  function fmtMs(v) { return v >= 1000 ? (v / 1000) + ' s' : v + ' ms'; }
  function truncate(s, n) { s = String(s); return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  const QUERY_NAMES = {
    Q1_monthly_sales: 'Q1 月度销售', Q2_depot_sales: 'Q2 单仓销售', Q3_top_items: 'Q3 商品排行',
    Q4_buyer_history: 'Q4 客户历史', Q5_name_prefix: 'Q5 名称前缀', Q6_staff_audit: 'Q6 登录审计',
    Q7_recent_state: 'Q7 状态近期', Q8_depot_recent: 'Q8 单仓近期',
  };
  function shortQuery(q) { return QUERY_NAMES[q] || q; }

  window.Charts = { monthly, hbars, benchPairs, compact, shortQuery };
})();

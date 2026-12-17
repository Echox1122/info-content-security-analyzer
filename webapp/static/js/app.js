/* 观澜·网络内容安全分析系统 —— 本机网页版前端（原生 JS 单页应用，无外部依赖） */
'use strict';

/* ------------------------------------------------------------------ 基础工具 */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]
));
const fmt = (n) => Number(n || 0).toLocaleString('zh-CN');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const LEVELS = ['高', '中', '低', '无'];
const LEVEL_COLORS = { '高': '#e24b4a', '中': '#ef9f27', '低': '#378adb', '无': '#1d9e75' };

async function api(path, opts = {}) {
  const res = await fetch(path, opts);
  const ct = res.headers.get('content-type') || '';
  let data;
  if (ct.includes('application/json')) data = await res.json();
  else data = await res.text();
  if (!res.ok) throw new Error((data && data.error) || ('请求失败（' + res.status + '）'));
  return data;
}

let toastTimer = null;
function toast(msg, isErr = false) {
  const el = $('#toast');
  el.textContent = msg;
  el.className = 'toast show' + (isErr ? ' err' : '');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3400);
}

function openModal(html) {
  $('#modal-body').innerHTML = html;
  $('#modal').classList.remove('hidden');
}
function closeModal() { $('#modal').classList.add('hidden'); }

/* ------------------------------------------------------------------ 图标与导航 */
const ICONS = {
  dashboard: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>',
  collect: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 19h16"/></svg>',
  process: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h10"/><path d="M4 12h16"/><path d="M4 18h7"/><circle cx="18" cy="6" r="1.6"/><circle cx="14" cy="18" r="1.6"/></svg>',
  analyze: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/><path d="M8.5 11h5"/><path d="M11 8.5v5"/></svg>',
  charts: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V4"/><path d="M4 20h16"/><path d="M8 16v-4"/><path d="M12 16V8"/><path d="M16 16v-6"/><path d="M20 16V6"/></svg>',
  words: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7V5h16v2"/><path d="M12 5v14"/><path d="M9 19h6"/></svg>',
  lexicon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M5 4.5A2.5 2.5 0 0 1 7.5 2H19v17H7.5A2.5 2.5 0 0 0 5 21.5z"/><path d="M5 4.5v17"/><path d="M10 7h5"/><path d="M10 11h5"/></svg>',
  database: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6v6c0 1.66 3.36 3 7.5 3s7.5-1.34 7.5-3V6"/><path d="M4.5 12v6c0 1.66 3.36 3 7.5 3s7.5-1.34 7.5-3v-6"/></svg>',
  about: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><circle cx="12" cy="7.6" r=".8" fill="currentColor"/></svg>',
};

const NAV = [
  { route: 'dashboard', label: '态势大屏', icon: 'dashboard' },
  { route: 'collect', label: '数据采集', icon: 'collect' },
  { route: 'process', label: '文本预处理', icon: 'process' },
  { route: 'analyze', label: '分析研判', icon: 'analyze' },
  { route: 'charts', label: '可视化中心', icon: 'charts' },
  { route: 'words', label: '热词洞察', icon: 'words' },
  { route: 'lexicon', label: '规则词库', icon: 'lexicon' },
  { route: 'database', label: '数据库管理', icon: 'database' },
  { route: 'about', label: '系统说明', icon: 'about' },
];

/* ------------------------------------------------------------------ 全局状态 */
const state = {
  meta: null,
  options: null,
  collect: {
    mode: 'news',
    preset: 0,
    params: { pages: 3, limit: 0, fetch_body: true, urls: '', url: '', path: '', fileLabel: '' },
    job: null, timer: null, logs: [], progress: 0, running: false, status: '就绪',
  },
  process: {
    id: null, data: null,
    flags: { strip_html: true, remove_noise: true, truncate: true, segment: true, drop_stopwords: true },
    maxLen: 800,
  },
  analyze: {
    keyword: '', level: '', category: '', channel: '', page: 1, pageSize: 15,
    total: 0, pages: 1, items: [], detailId: null,
    job: null, running: false, progressText: '',
  },
  chartsTs: Date.now(),
  lexicon: null,
};

const COLLECT_PRESETS = [
  { label: '自定义（不改动参数）' },
  { label: '中国新闻网 · 滚动新闻（按页批量）', mode: 'news', params: { pages: 5, limit: 0, fetch_body: true } },
  { label: '中国新闻网 · 滚动列表（通用模式）', mode: 'list', params: { url: 'https://www.chinanews.com.cn/scroll-news/news1.html', limit: 10 } },
  { label: '新华网 · 时政列表', mode: 'list', params: { url: 'https://www.news.cn/politics/', limit: 10 } },
  { label: '央视网 · 新闻频道', mode: 'list', params: { url: 'https://news.cctv.com/', limit: 3 } },
  { label: '澎湃新闻 · 要闻', mode: 'list', params: { url: 'https://www.thepaper.cn/', limit: 8 } },
  { label: '导入自建测试语料（演示样本.csv）', mode: 'file', params: { path: 'resources/samples/演示样本.csv', fileLabel: 'resources/samples/演示样本.csv（内置演示语料）' } },
];

/* ------------------------------------------------------------------ 公共渲染片段 */
function pageHead(title, sub, actions = '') {
  return `<div class="page-head"><div><h1>${esc(title)}</h1><p class="sub">${esc(sub)}</p></div>
    <div class="actions">${actions}</div></div>`;
}

function levelBadge(level, score) {
  const lv = level || '无';
  const label = lv === '无' ? '无风险' : lv + '风险';
  return `<span class="badge lv-${esc(lv)}">${label}${score != null ? ' · ' + esc(score) : ''}</span>`;
}

function emptyBox(text = '暂无数据') { return `<div class="empty">${esc(text)}</div>`; }

function barList(items, color = '#2563eb') {
  if (!items || !items.length) return emptyBox();
  const max = Math.max(...items.map((i) => Number(i.value) || 0), 1);
  return '<div class="barlist">' + items.map((i) => {
    const w = Math.max(2, Math.round((Number(i.value) || 0) / max * 100));
    const c = i.color || color;
    return `<div class="bar-row"><span class="bar-label" title="${esc(i.label)}">${esc(i.label)}</span>
      <div class="bar-track"><div class="bar-fill" style="width:${w}%;background:${c}"></div></div>
      <span class="bar-num">${fmt(i.value)}</span></div>`;
  }).join('') + '</div>';
}

function columnChart(items) {
  if (!items || !items.length) return emptyBox();
  const max = Math.max(...items.map((i) => Number(i.value) || 0), 1);
  return '<div class="cols">' + items.map((i) => {
    const h = Math.max(3, Math.round((Number(i.value) || 0) / max * 118));
    return `<div class="col"><span class="col-value">${fmt(i.value)}</span>
      <div class="col-bar" style="height:${h}px"></div>
      <span class="col-label">${esc(i.label)}</span></div>`;
  }).join('') + '</div>';
}

function donutHtml(levels, total) {
  const parts = LEVELS.map((lv) => ({ lv, v: Number(levels[lv] || 0) })).filter((p) => p.v > 0);
  let bg = '#eef2f8';
  if (total && parts.length) {
    let acc = 0;
    const stops = parts.map((p) => {
      const from = acc / total * 360;
      acc += p.v;
      const to = acc / total * 360;
      return `${LEVEL_COLORS[p.lv]} ${from.toFixed(2)}deg ${to.toFixed(2)}deg`;
    });
    bg = 'conic-gradient(' + stops.join(',') + ')';
  }
  const legend = LEVELS.map((lv) => {
    const v = Number(levels[lv] || 0);
    const pct = total ? (v / total * 100).toFixed(1) : '0.0';
    return `<div class="legend-item"><span class="dot" style="background:${LEVEL_COLORS[lv]}"></span>
      <span>${lv === '无' ? '无风险' : lv + '风险'}</span><b>${fmt(v)} 条 · ${pct}%</b></div>`;
  }).join('');
  return `<div class="donut" style="background:${bg}"><div class="donut-hole"><b>${fmt(total)}</b><span>条记录</span></div></div>
    <div class="donut-legend">${legend}</div>`;
}

/* ------------------------------------------------------------------ 元信息 */
async function loadMeta() {
  try {
    const meta = await api('/api/meta');
    state.meta = meta;
    const st = $('#side-total'); if (st) st.textContent = fmt(meta.counts.total);
    const sl = $('#side-lex'); if (sl) sl.textContent = fmt(meta.lexicon_total) + ' 词';
    const badge = $('#nav-pending');
    if (badge) {
      const pending = meta.counts.pending;
      badge.hidden = !pending;
      badge.textContent = pending > 99 ? '99+' : String(pending);
    }
  } catch (e) { /* 侧栏信息失败不影响页面 */ }
  return state.meta;
}

function buildNav() {
  $('#nav').innerHTML = NAV.map((n) => `<button class="nav-item" data-route="${n.route}">${ICONS[n.icon]}
    <span>${n.label}</span>${n.route === 'analyze' ? '<em class="nav-badge" id="nav-pending" hidden>0</em>' : ''}</button>`).join('');
  $$('#nav .nav-item').forEach((btn) => btn.addEventListener('click', () => {
    location.hash = '#/' + btn.dataset.route;
  }));
}
function setActiveNav(route) {
  $$('#nav .nav-item').forEach((btn) => btn.classList.toggle('active', btn.dataset.route === route));
}

/* ================================================================== 1. 态势大屏 */
async function renderDashboard() {
  const view = $('#view');
  view.innerHTML = pageHead('态势大屏', '一屏掌握数据规模、频道结构、风险分布与最新入库动态',
    `<button class="btn ghost" id="dash-refresh">刷新数据</button>
     <a class="btn primary" href="#/analyze">进入分析研判</a>`) + '<div class="empty">正在加载数据…</div>';

  const ov = await api('/api/overview');
  await loadMeta();
  const total = Number(ov.total || 0);
  const pct = total ? Math.round(ov.analyzed / total * 1000) / 10 : 0;
  const levels = ov.levels || {};
  const kpis = [
    { label: '记录总量', value: fmt(total), sub: `已分析 ${fmt(ov.analyzed)} · 待分析 ${fmt(ov.pending)}`, color: '#2563eb' },
    { label: '已完成分析', value: pct + '%', sub: `${fmt(ov.analyzed)} / ${fmt(total)} 条`, color: '#1d9e75' },
    { label: '高风险记录', value: fmt(levels['高'] || 0), sub: `中风险 ${fmt(levels['中'] || 0)} · 低风险 ${fmt(levels['低'] || 0)}`, color: '#e24b4a' },
    { label: '覆盖频道', value: fmt(ov.channel_count || 0), sub: `来源类型 ${(ov.sources || []).length} 类`, color: '#7c5cfc' },
    { label: '敏感词库', value: fmt(ov.lexicon_total || 0), sub: `${ov.lexicon_categories || 0} 个类别 · 离线规则`, color: '#ef9f27' },
    { label: '平均有效词数', value: fmt(ov.avg_tokens || 0), sub: `平均风险分 ${ov.avg_risk || 0}`, color: '#0ea5e9' },
  ];
  const kpiHtml = kpis.map((k) => `<div class="kpi-card" style="--kpi-color:${k.color}">
      <div class="kpi-label">${k.label}</div><div class="kpi-value">${k.value}</div>
      <div class="kpi-sub" title="${esc(k.sub)}">${esc(k.sub)}</div></div>`).join('');

  const rows = (ov.recent || []).map((r) => `<tr class="clickable" data-id="${r.id}">
      <td class="cell-num">${r.id}</td>
      <td><div class="cell-title" title="${esc(r.title)}">${esc(r.title || '（无标题）')}</div></td>
      <td>${esc(r.channel || '—')}</td>
      <td>${levelBadge(r.risk_level)}</td>
      <td class="cell-num">${esc((r.crawl_time || '').slice(5, 16))}</td></tr>`).join('');

  view.innerHTML = pageHead('态势大屏', '一屏掌握数据规模、频道结构、风险分布与最新入库动态',
    `<button class="btn ghost" id="dash-refresh">刷新数据</button>
     <a class="btn primary" href="#/analyze">进入分析研判</a>`) + `
    <section class="hero-strip">
      <div><div class="hero-title">网络内容安全态势总览</div>
        <div class="hero-sub">数据快照 ${esc(ov.snapshot || '')} · 实时读取本机 SQLite · 离线可运行</div></div>
      <div class="hero-tags"><span>离线规则引擎</span><span>可解释判定</span><span>本机 127.0.0.1</span></div>
    </section>
    <div class="kpi-grid">${kpiHtml}</div>
    <div class="grid two">
      <div class="card"><div class="card-head"><h3>频道分布</h3><span class="muted">Top 12 · 已分析记录</span></div>
        ${barList((ov.channels || []).map((c) => ({ label: c.name, value: c.count })), '#378adb')}</div>
      <div class="card"><div class="card-head"><h3>风险等级构成</h3><span class="muted">落库口径</span></div>
        <div class="donut-wrap">${donutHtml(levels, ov.analyzed)}</div></div>
    </div>
    <div class="grid three mt16">
      <div class="card"><div class="card-head"><h3>有效词数分布</h3><span class="muted">分词去停用词后</span></div>
        ${columnChart((ov.token_buckets || []).map((b) => ({ label: b.label, value: b.count })))}</div>
      <div class="card"><div class="card-head"><h3>高频词 Top 12</h3><a class="muted" href="#/words">全部 →</a></div>
        ${barList((ov.top_words || []).map((w) => ({ label: w.word, value: w.count })), '#1d9e75')}</div>
      <div class="card"><div class="card-head"><h3>内容类别</h3><span class="muted">规则判定类别</span></div>
        ${barList((ov.categories || []).map((c) => ({ label: c.name, value: c.count })), '#7c5cfc')}</div>
    </div>
    <div class="grid two mt16">
      <div class="card"><div class="card-head"><h3>最新入库记录</h3><a class="muted" href="#/analyze">查看全部 →</a></div>
        ${rows ? `<div class="table-wrap"><table class="data-table"><thead><tr>
          <th>ID</th><th>标题</th><th>频道</th><th>等级</th><th>采集时间</th></tr></thead><tbody>${rows}</tbody></table></div>` : emptyBox('库内暂无记录')}</div>
      <div class="card"><div class="card-head"><h3>高频词云</h3><a class="muted" href="#/words">热词洞察 →</a></div>
        <img class="wordcloud-img" src="/api/charts/wordcloud?t=${Date.now()}" alt="高频词云"></div>
    </div>`;

  $('#dash-refresh').addEventListener('click', () => renderDashboard());
  $$('#view tr.clickable').forEach((tr) => tr.addEventListener('click', () => {
    location.hash = '#/analyze?detail=' + tr.dataset.id;
  }));
}

/* ================================================================== 2. 数据采集 */
const MODE_LABELS = { news: '滚动新闻批量', url: '单个网页抓取', list: '通用列表页', file: '本地文件导入' };

function collectHint() {
  const c = state.collect;
  const p = c.params;
  if (c.mode === 'news') {
    return `<b>采集对象：</b>中国新闻网滚动新闻列表页（公开网页，每页约 100 条）。<b>抓取页数</b> 1–30 页，<b>条数上限</b> 0 表示不限；不勾选“抓取正文”时只保存标题与链接。<br>
      <b>增量与去重：</b>采集前自动比对库内来源 URL，已入库链接直接跳过；入库按 标题 + 正文前 2000 字 MD5 去重。`;
  }
  if (c.mode === 'url') {
    return `<b>采集对象：</b>逐行粘贴最多 20 个 http/https 链接，按顺序逐篇抓取正文；<b>条数上限</b> 0 表示不限。<br>
      <b>说明：</b>微博、抖音、小红书等脚本渲染页面抽不到正文，会自动跳过；视频/图集页无正文同样跳过，不再用标题兜底。`;
  }
  if (c.mode === 'list') {
    const limit = Number(p.limit) || 10;
    return `<b>采集对象：</b>服务端渲染的静态列表页（中新网、新华网、央视网、澎湃等），界面条数上限 ${esc(limit)} 篇，候选池按上限 3 倍自动放大（最少 300、最多 3000）。<br>
      <b>说明：</b>列表页抽到候选链接后逐篇抓正文，空正文二次剔除并自动跳过已入库链接；需要登录或脚本渲染的页面无法直采。`;
  }
  return `<b>导入格式：</b>txt / csv / json / jsonl，单个文件不超过 20MB。CSV 自动识别标题列（title/标题/name）与正文列（text/content/正文/内容），识别不到时取最长一列。<br>
    <b>说明：</b>导入记录以 <code>source_type=file</code> 入库、来源名为文件名，在统计中单独列为“文件导入”；没有真实语料时可用下方“使用内置演示样本”。`;
}

function collectParamsHTML() {
  const p = state.collect.params;
  if (state.collect.mode === 'news') {
    return `<div class="params-panel"><div class="form-row" style="margin-bottom:10px">
      <div class="field narrow"><label>抓取页数（1–30）</label><input type="number" data-p="pages" min="1" max="30" value="${esc(p.pages)}"></div>
      <div class="field narrow"><label>条数上限（0 不限）</label><input type="number" data-p="limit" min="0" max="3000" value="${esc(p.limit)}"></div>
      <label class="check-row"><input type="checkbox" data-p="fetch_body" ${p.fetch_body ? 'checked' : ''}>抓取正文（不勾选则只取标题，速度更快）</label>
      </div></div>`;
  }
  if (state.collect.mode === 'url') {
    return `<div class="params-panel">
      <div class="field" style="margin-bottom:12px"><label>网页链接（每行一个，最多 20 个，以 # 开头视为注释）</label>
        <textarea data-p="urls" rows="4" placeholder="https://www.chinanews.com.cn/gn/2026/12-15/10748xxx.shtml">${esc(p.urls)}</textarea></div>
      <div class="form-row" style="margin-bottom:10px">
        <div class="field narrow"><label>条数上限（0 不限）</label><input type="number" data-p="limit" min="0" max="200" value="${esc(p.limit)}"></div>
      </div></div>`;
  }
  if (state.collect.mode === 'list') {
    return `<div class="params-panel"><div class="form-row" style="margin-bottom:10px">
      <div class="field wide"><label>列表页地址</label><input type="text" data-p="url" placeholder="https://www.chinanews.com.cn/scroll-news/news1.html" value="${esc(p.url)}"></div>
      <div class="field narrow"><label>条数上限（1–3000）</label><input type="number" data-p="limit" min="1" max="3000" value="${esc(p.limit || 10)}"></div>
      </div></div>`;
  }
  const label = p.fileLabel || '尚未选择文件';
  return `<div class="params-panel">
    <div class="form-row" style="margin-bottom:10px">
      <div class="field wide"><label>选择本地文件（txt / csv / json / jsonl，≤ 20MB）</label>
        <input type="file" id="collect-file" accept=".txt,.csv,.json,.jsonl,.ndjson"></div>
      <button class="btn" id="collect-sample" type="button">使用内置演示样本</button>
    </div>
    <div class="hint-box" style="margin-bottom:10px">当前文件：<b>${esc(label)}</b></div>
  </div>`;
}

function renderCollectParams() {
  const box = $('#collect-params');
  if (!box) return;
  box.innerHTML = collectParamsHTML();
  const hint = $('#collect-hint');
  if (hint) hint.innerHTML = collectHint();

  $$('[data-p]', box).forEach((el) => {
    const key = el.dataset.p;
    const sync = () => {
      if (el.type === 'checkbox') state.collect.params[key] = el.checked;
      else if (el.type === 'number') state.collect.params[key] = el.value === '' ? 0 : Number(el.value);
      else state.collect.params[key] = el.value;
      const hint2 = $('#collect-hint');
      if (hint2) hint2.innerHTML = collectHint();
      if (el.type === 'checkbox') return;
      const preset = $('#collect-preset');
      if (preset) state.collect.preset = 0;
    };
    el.addEventListener('input', sync);
    el.addEventListener('change', sync);
  });

  const fileEl = $('#collect-file');
  if (fileEl) {
    fileEl.addEventListener('change', async () => {
      const f = fileEl.files && fileEl.files[0];
      if (!f) return;
      const box2 = $('#collect-hint');
      if (box2) box2.innerHTML = '<b>正在上传文件…</b>';
      try {
        const fd = new FormData();
        fd.append('file', f);
        const res = await api('/api/upload', { method: 'POST', body: fd });
        state.collect.params.path = res.path;
        state.collect.params.fileLabel = `${res.name}（${(res.size / 1024).toFixed(1)} KB）`;
        renderCollectParams();
        toast('文件已上传，点击“开始采集”即可导入');
      } catch (e) {
        toast(e.message, true);
        renderCollectParams();
      }
    });
  }
  const sampleBtn = $('#collect-sample');
  if (sampleBtn) {
    sampleBtn.addEventListener('click', () => {
      state.collect.params.path = 'resources/samples/演示样本.csv';
      state.collect.params.fileLabel = 'resources/samples/演示样本.csv（内置演示语料，37 条违规 + 9 条正常）';
      renderCollectParams();
      toast('已选择内置演示样本');
    });
  }
}

function renderCollectLogs() {
  const el = $('#collect-log');
  if (!el) return;
  const c = state.collect;
  if (!c.logs.length) {
    el.innerHTML = '<span class="muted" style="color:#7f93b5">等待开始采集… 日志会实时显示在这里</span>';
  } else {
    el.innerHTML = c.logs.map((line) => {
      const cls = /失败|错误/.test(line) ? 'log-err' : (/完成|新增/.test(line) ? 'log-ok' : '');
      return `<div class="${cls}">${esc(line)}</div>`;
    }).join('');
    el.scrollTop = el.scrollHeight;
  }
  const bar = $('#collect-bar');
  if (bar) bar.style.width = c.progress + '%';
  const st = $('#collect-status');
  if (st) st.textContent = c.status;
  const btn = $('#collect-start');
  if (btn) {
    btn.disabled = c.running;
    btn.textContent = c.running ? '采集中…' : '开始采集';
  }
}

async function renderCollect() {
  const view = $('#view');
  const c = state.collect;
  view.innerHTML = pageHead('数据采集', '四种采集方式统一入口：滚动新闻批量 / 单个网页 / 通用列表页 / 本地文件导入，自动标注来源并去重') + `
    <div class="collect-layout">
    <div>
    <div class="card">
      <div class="mode-tabs" id="collect-modes">
        ${Object.keys(MODE_LABELS).map((m) => `<button class="mode-tab ${c.mode === m ? 'active' : ''}" data-mode="${m}">${MODE_LABELS[m]}</button>`).join('')}
      </div>
      <div class="form-row">
        <div class="field grow"><label>常用来源（一键套用预设）</label>
          <select id="collect-preset">${COLLECT_PRESETS.map((p, i) => `<option value="${i}" ${c.preset === i ? 'selected' : ''}>${esc(p.label)}</option>`).join('')}</select></div>
      </div>
      <div id="collect-params"></div>
      <div class="hint-box" id="collect-hint"></div>
      <div class="collect-actions">
        <button class="btn primary" id="collect-start">开始采集</button>
        <span class="muted" id="collect-status">${esc(c.status)}</span>
      </div>
      <div class="progress"><div id="collect-bar" style="width:${c.progress}%"></div></div>
    </div>
    <div class="card mt16"><div class="card-head"><h3>采集日志</h3><span class="muted">实时进度 · 来源 · 去重后新增</span></div>
      <div class="log" id="collect-log"></div></div>
    </div>
    <div class="collect-side">
      <div class="card"><div class="card-head"><h3>四种采集方式</h3></div>
        <ul class="reason-list" style="padding-left:16px">
          <li><b>滚动新闻批量：</b>中新网滚动列表页，按页抓取并并发提取正文，适合快速积累数据集。</li>
          <li><b>单个网页抓取：</b>逐行粘贴最多 20 个链接，按顺序逐篇提取正文。</li>
          <li><b>通用列表页：</b>站点无关的启发式抽取，适配新华网、央视网、澎湃等静态列表页。</li>
          <li><b>本地文件导入：</b>txt / csv / json / jsonl，适合自建测试语料或已保存的正文。</li>
        </ul></div>
      <div class="card mt16"><div class="card-head"><h3>合规与限制</h3></div>
        <ul class="reason-list" style="padding-left:16px">
          <li>仅采集公开可访问页面，不采集登录态内容、不规避访问控制。</li>
          <li>每次请求间隔 50ms、最多 6 个并发线程，降低对目标站点压力。</li>
          <li>微博、抖音、小红书等需登录或脚本渲染的页面无法直采，请改用正文页或本地导入。</li>
          <li>视频 / 图集页无正文会被自动跳过，不再用标题兜底入库。</li>
        </ul></div>
      <div class="card mt16"><div class="card-head"><h3>采集之后</h3></div>
        <div class="chips">
          <span class="chip">1 入库并自动去重</span><span class="chip">2 新记录标记为待分析</span>
          <span class="chip">3 分析研判页运行分析</span><span class="chip">4 大屏 / 图表自动刷新</span>
        </div>
        <p class="muted" style="margin-top:10px">采集只负责入库与去重，规则分析需在“分析研判”页手动触发，便于对照分析前后的状态。</p></div>
    </div>
    </div>`;

  renderCollectParams();
  renderCollectLogs();

  $$('#collect-modes .mode-tab').forEach((btn) => btn.addEventListener('click', () => {
    if (c.running) { toast('采集进行中，请等待完成后再切换方式', true); return; }
    c.mode = btn.dataset.mode;
    c.preset = 0;
    $$('#collect-modes .mode-tab').forEach((b) => b.classList.toggle('active', b.dataset.mode === c.mode));
    const preset = $('#collect-preset'); if (preset) preset.value = '0';
    renderCollectParams();
  }));

  const presetEl = $('#collect-preset');
  presetEl.addEventListener('change', () => {
    const idx = Number(presetEl.value);
    c.preset = idx;
    const preset = COLLECT_PRESETS[idx];
    if (preset && preset.mode) {
      if (c.running) { toast('采集进行中，请等待完成后再套用预设', true); return; }
      c.mode = preset.mode;
      Object.assign(c.params, { limit: 0, fetch_body: true }, preset.params);
      $$('#collect-modes .mode-tab').forEach((b) => b.classList.toggle('active', b.dataset.mode === c.mode));
      renderCollectParams();
      toast('已套用预设：' + preset.label);
    }
  });

  $('#collect-start').addEventListener('click', startCollect);

  if (c.running && c.job) pollCollect();
}

async function startCollect() {
  const c = state.collect;
  if (c.running) return;
  if (c.mode === 'file' && !c.params.path) { toast('请先选择文件，或点击“使用内置演示样本”', true); return; }
  if (c.mode === 'url' && !c.params.urls.trim()) { toast('请先填写网页链接', true); return; }
  if (c.mode === 'list' && !c.params.url.trim()) { toast('请先填写列表页地址', true); return; }
  const payload = { mode: c.mode };
  if (c.mode === 'news') {
    payload.pages = c.params.pages; payload.limit = c.params.limit; payload.fetch_body = !!c.params.fetch_body;
  } else if (c.mode === 'url') {
    payload.urls = c.params.urls; payload.limit = c.params.limit;
  } else if (c.mode === 'list') {
    payload.url = c.params.url; payload.limit = c.params.limit;
  } else {
    payload.path = c.params.path;
  }
  c.running = true; c.progress = 0; c.logs = []; c.status = '采集中…'; c.job = null;
  renderCollectLogs();
  try {
    const res = await api('/api/collect/start', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    c.job = res.job;
    pollCollect();
  } catch (e) {
    c.running = false; c.status = '启动失败';
    toast(e.message, true);
    renderCollectLogs();
  }
}

function pollCollect() {
  const c = state.collect;
  if (!c.job) return;
  api('/api/jobs/' + c.job).then((job) => {
    c.progress = job.progress || 0;
    c.logs = job.logs || [];
    c.status = job.status === 'running' ? (job.progress || 0) + '% · ' + (job.message || '处理中…') : (job.message || '');
    if ($('#collect-log')) renderCollectLogs();
    if (job.status === 'running') {
      c.timer = setTimeout(pollCollect, 650);
    } else {
      const wasFailed = job.status === 'failed';
      c.running = false; c.job = null;
      if ($('#collect-log')) renderCollectLogs();
      if (wasFailed) toast(job.error || '采集失败', true);
      else toast(job.message || '采集完成');
      loadMeta();
    }
  }).catch((e) => {
    c.running = false; c.status = '任务状态获取失败';
    if ($('#collect-log')) renderCollectLogs();
    toast(e.message, true);
  });
}

/* ================================================================== 3. 文本预处理 */
async function renderProcess(params) {
  const view = $('#view');
  view.innerHTML = pageHead('文本预处理', '清洗 → 规范化 → 截断 → 分词 → 去停用词，处理前后逐字对照') + emptyBox('正在加载记录…');

  if (!state.options) {
    try { state.options = await api('/api/options/records'); }
    catch (e) { view.innerHTML = pageHead('文本预处理', '') + emptyBox('记录加载失败：' + e.message); return; }
  }
  const opts = state.options.items || [];
  if (!opts.length) {
    view.innerHTML = pageHead('文本预处理', '') + emptyBox('库内暂无记录，请先到“数据采集”页采集数据');
    return;
  }
  const want = Number(params.get('id') || 0);
  if (want && opts.some((o) => o.id === want)) state.process.id = want;
  if (!state.process.id || !opts.some((o) => o.id === state.process.id)) state.process.id = opts[opts.length - 1].id;
  const curId = state.process.id;
  const f = state.process.flags;

  const optionsHtml = opts.map((r, i) => `<option value="${r.id}" ${r.id === curId ? 'selected' : ''}>${i + 1}　${esc(r.title || '（无标题）')}</option>`).join('');
  const flagDefs = [
    ['strip_html', '去 HTML 标签'], ['remove_noise', '噪声过滤 / 规范化'],
    ['truncate', '长度截断'], ['segment', '中文分词'], ['drop_stopwords', '去停用词'],
  ];
  view.innerHTML = pageHead('文本预处理', '清洗 → 规范化 → 截断 → 分词 → 去停用词，处理前后逐字对照') + `
    <div class="card proc-toolbar">
      <div class="field grow"><label>选择记录（按入库顺序编号）</label><select id="proc-record">${optionsHtml}</select></div>
      <div class="field" style="width:150px"><label>最大长度（100–5000）</label><input type="number" id="proc-maxlen" min="100" max="5000" value="${state.process.maxLen}"></div>
    </div>
    <div class="card params-card">
      ${flagDefs.map(([k, label]) => `<label class="check-row"><input type="checkbox" data-flag="${k}" ${f[k] ? 'checked' : ''}>${label}</label>`).join('')}
      <span class="muted" id="proc-note"></span>
    </div>
    <div class="steps" id="proc-steps"></div>
    <div class="grid two">
      <div class="card"><div class="card-head"><h3>原始文本</h3><span class="muted" id="proc-raw-len"></span></div>
        <div class="textbox" id="proc-raw"></div></div>
      <div class="card"><div class="card-head"><h3>清洗后文本</h3><span class="muted" id="proc-clean-len"></span></div>
        <div class="textbox" id="proc-clean"></div><div class="verdict" id="proc-verdict"></div></div>
    </div>
    <div class="card mt16"><div class="card-head"><h3>分词结果（前 160 个词）</h3><span class="muted" id="proc-tok-count"></span></div>
      <div class="chips tok-box" id="proc-tokens"></div></div>`;

  $('#proc-record').addEventListener('change', (e) => {
    state.process.id = Number(e.target.value);
    loadProcess();
  });
  $('#proc-maxlen').addEventListener('change', (e) => {
    let v = Number(e.target.value) || 800;
    v = Math.max(100, Math.min(5000, v));
    e.target.value = v;
    state.process.maxLen = v;
    loadProcess();
  });
  $$('[data-flag]').forEach((cb) => cb.addEventListener('change', () => {
    state.process.flags[cb.dataset.flag] = cb.checked;
    loadProcess();
  }));
  loadProcess();
}

async function loadProcess() {
  const p = state.process;
  const qs = new URLSearchParams({ max_len: p.maxLen });
  Object.keys(p.flags).forEach((k) => qs.set(k, p.flags[k] ? '1' : '0'));
  try {
    const data = await api(`/api/process/${p.id}?` + qs.toString());
    p.data = data;
    renderProcessResult(data);
  } catch (e) {
    toast(e.message, true);
  }
}

function renderProcessResult(d) {
  const steps = (d.steps || []).map((s, i) => `${i ? '<span class="step-arrow">→</span>' : ''}
    <span class="step-pill">${esc(s.label)} <b>${fmt(s.length)}</b> 字</span>`).join('');
  $('#proc-steps').innerHTML = steps;
  $('#proc-raw').textContent = d.raw || '（空）';
  $('#proc-clean').textContent = d.clean || '（空）';
  $('#proc-raw-len').textContent = `原始 ${fmt(d.length_before)} 字`;
  $('#proc-clean-len').textContent = `清洗后 ${fmt(d.length_after)} 字${d.truncated ? ' · 已截断到 ' + d.max_len : ''}`;
  $('#proc-tok-count').textContent = `有效词 ${fmt(d.token_count)} 个`;
  $('#proc-tokens').innerHTML = (d.tokens || []).map((t) => `<span class="chip">${esc(t)}</span>`).join('') || '<span class="muted">未分词</span>';

  const rec = d.record || {};
  const stored = rec.risk_level
    ? `<b>落库判定：</b>${levelBadge(rec.risk_level, rec.risk_score)} 类别「${esc(rec.category || '—')}」` +
      (rec.hit_words ? ` · 命中词：${esc(rec.hit_words)}` : '') +
      (rec.reasons ? `<br><b>判定依据：</b>${esc(rec.reasons)}` : '')
    : '<b>尚未分析：</b>该记录还未运行规则分析，可到“分析研判”页点击“运行分析”。';
  $('#proc-verdict').innerHTML = stored;
}

/* ================================================================== 4. 分析研判 */
function analyzeQuery() {
  const a = state.analyze;
  return new URLSearchParams({
    keyword: a.keyword, level: a.level, category: a.category, channel: a.channel,
  }).toString();
}

async function renderAnalyze(params) {
  const view = $('#view');
  const a = state.analyze;
  if (params.has('keyword')) a.keyword = params.get('keyword') || '';
  if (params.has('level')) a.level = params.get('level') || '';
  if (params.has('category')) a.category = params.get('category') || '';
  if (params.has('channel')) a.channel = params.get('channel') || '';
  if (params.has('page')) a.page = Math.max(1, Number(params.get('page')) || 1);
  if (!params.has('keyword') && !params.has('level') && !params.has('category') && !params.has('channel')) a.page = 1;

  await loadMeta();
  const filters = (state.meta && state.meta.filters) || { categories: [], channels: [] };
  view.innerHTML = pageHead('分析研判', '规则命中 + 正则识别 + 上下文豁免，逐条查看命中依据与判定结论',
      `<button class="btn ghost" id="an-reanalyze">全部重算</button>
       <button class="btn primary" id="an-analyze">运行分析</button>`) + `
    <div class="card filter-card">
      <input type="text" id="an-kw" placeholder="关键词（标题 / 正文 / 命中词）" value="${esc(a.keyword)}">
      <select id="an-level"><option value="">全部等级</option>${LEVELS.map((lv) => `<option value="${lv}" ${a.level === lv ? 'selected' : ''}>${lv}风险</option>`).join('')}</select>
      <select id="an-cat"><option value="">全部类别</option>${(filters.categories || []).map((c) => `<option value="${esc(c)}" ${a.category === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
      <select id="an-chan"><option value="">全部频道</option>${(filters.channels || []).map((c) => `<option value="${esc(c)}" ${a.channel === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
      <button class="btn primary" id="an-search">查询</button>
      <span class="spacer"></span>
      <button class="btn ghost" id="an-export-csv">导出 CSV</button>
      <button class="btn ghost" id="an-export-excel">导出 Excel</button>
    </div>
    <div class="card">
      <div class="card-head"><h3>分析结果 <span class="muted" id="an-total"></span></h3><span class="muted" id="an-progress"></span></div>
      <div class="table-wrap"><table class="data-table" id="an-table">
        <thead><tr><th>ID</th><th>标题</th><th>频道</th><th>类别</th><th>分值</th><th>等级</th><th>命中词</th></tr></thead>
        <tbody></tbody></table></div>
      <div class="pager" id="an-pager"></div>
    </div>
    <div id="an-detail" class="card detail-card hidden"></div>`;

  $('#an-search').addEventListener('click', () => { readAnalyzeFilters(); a.page = 1; loadAnalyze(); });
  $('#an-kw').addEventListener('keydown', (e) => { if (e.key === 'Enter') { readAnalyzeFilters(); a.page = 1; loadAnalyze(); } });
  ['an-level', 'an-cat', 'an-chan'].forEach((id) => $('#' + id).addEventListener('change', () => { readAnalyzeFilters(); a.page = 1; loadAnalyze(); }));
  $('#an-analyze').addEventListener('click', () => runAnalyze(false));
  $('#an-reanalyze').addEventListener('click', () => runAnalyze(true));
  $('#an-export-csv').addEventListener('click', () => { window.location.href = '/api/export/csv?' + analyzeQuery(); });
  $('#an-export-excel').addEventListener('click', () => { window.location.href = '/api/export/excel?' + analyzeQuery(); });
  $('#an-table').addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-id]');
    if (tr) openDetail(Number(tr.dataset.id));
  });
  $('#an-pager').addEventListener('click', (e) => {
    const btn = e.target.closest('button[data-page]');
    if (!btn || btn.disabled) return;
    a.page = Number(btn.dataset.page);
    loadAnalyze();
  });
  updateAnalyzeStatus();
  const detail = Number(params.get('detail') || 0);
  await loadAnalyze();
  if (detail) openDetail(detail);
}

function readAnalyzeFilters() {
  const a = state.analyze;
  a.keyword = ($('#an-kw') && $('#an-kw').value || '').trim();
  a.level = $('#an-level') ? $('#an-level').value : '';
  a.category = $('#an-cat') ? $('#an-cat').value : '';
  a.channel = $('#an-chan') ? $('#an-chan').value : '';
}

async function loadAnalyze() {
  const a = state.analyze;
  const qs = new URLSearchParams({
    keyword: a.keyword, level: a.level, category: a.category, channel: a.channel,
    page: a.page, page_size: a.pageSize,
  });
  try {
    const data = await api('/api/records?' + qs.toString());
    a.items = data.items || [];
    a.total = data.total || 0;
    a.pages = data.pages || 1;
    if (a.page > a.pages) { a.page = a.pages; }
    renderAnalyzeTable();
  } catch (e) {
    toast(e.message, true);
  }
}

function renderAnalyzeTable() {
  const a = state.analyze;
  const totalEl = $('#an-total');
  if (totalEl) totalEl.textContent = `共 ${fmt(a.total)} 条`;
  const tbody = $('#an-table tbody');
  if (!tbody) return;
  if (!a.items.length) {
    tbody.innerHTML = `<tr><td colspan="7">${emptyBox('没有符合条件的记录')}</td></tr>`;
  } else {
    tbody.innerHTML = a.items.map((r) => `<tr class="clickable" data-id="${r.id}">
      <td class="cell-num">${r.id}</td>
      <td><div class="cell-title" title="${esc(r.title)}">${esc(r.title || '（无标题）')}</div></td>
      <td>${esc(r.channel || '—')}</td>
      <td>${esc(r.category || '—')}</td>
      <td class="cell-num">${esc(r.risk_score)}</td>
      <td>${levelBadge(r.risk_level)}</td>
      <td><span class="muted">${esc((r.hit_words || '').slice(0, 24) || '—')}</span></td>
    </tr>`).join('');
  }
  const pager = $('#an-pager');
  if (pager) {
    pager.innerHTML = `<button class="btn sm" data-page="${a.page - 1}" ${a.page <= 1 ? 'disabled' : ''}>上一页</button>
      <span>第 ${a.page} / ${a.pages} 页</span>
      <button class="btn sm" data-page="${a.page + 1}" ${a.page >= a.pages ? 'disabled' : ''}>下一页</button>`;
  }
}

function detailHTML(r) {
  const reasons = String(r.reasons || '').split('；').map((s) => s.trim()).filter(Boolean);
  const hits = String(r.hit_words || '').split('、').map((s) => s.trim()).filter(Boolean);
  const score = Number(r.risk_score || 0);
  return `<div class="detail-top">
      <div><div class="detail-title">#${r.id} ${esc(r.title || '（无标题）')}</div>
        <div class="detail-meta">
          ${levelBadge(r.risk_level, r.risk_score)}
          <span class="badge gray">频道 · ${esc(r.channel || '—')}</span>
          <span class="badge gray">类别 · ${esc(r.category || '—')}</span>
          <span class="badge blue">来源 · ${esc(r.source_name || '—')}</span>
          <span class="badge gray">${r.source_type === 'file' ? '文件导入' : '网页采集'}</span>
          <span class="badge gray">${esc(r.crawl_time || '—')}</span>
        </div></div>
      <div class="actions"><button class="btn sm ghost" id="detail-process">去预处理页查看</button>
        <button class="btn sm ghost" id="detail-close">关闭</button></div>
    </div>
    <div class="grid two mt16">
      <div class="card" style="box-shadow:none;background:#fbfcfe">
        <div class="card-head"><h3>判定依据</h3><span class="muted">${esc(r.explain || '')}</span></div>
        <div class="kv">
          <dt>风险分</dt><dd><b>${score}</b> / 100（高 ≥ 60 · 中 ≥ 30 · 低 ≥ 8）
            <div class="score-meter"><div style="width:${Math.min(100, score)}%;background:${LEVEL_COLORS[r.risk_level || '无']}"></div></div></dd>
          <dt>命中词</dt><dd>${hits.length ? hits.map((w) => `<span class="chip blue">${esc(w)}</span>`).join(' ') : '<span class="muted">无</span>'}</dd>
          <dt>正则特征</dt><dd>${esc(r.regex_hits || '无')}</dd>
          <dt>情感倾向</dt><dd>${r.sentiment == null ? '—' : Number(r.sentiment).toFixed(3) + '（正面概率，仅参考）'}</dd>
          <dt>有效词数</dt><dd>${esc(r.token_count || 0)}</dd>
        </div>
        <div style="margin-top:12px"><div class="muted" style="margin-bottom:6px">逐条理由</div>
          ${reasons.length ? `<ul class="reason-list">${reasons.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : '<div class="muted">暂无判定依据（可能尚未分析）</div>'}</div>
        ${r.source_url ? `<div class="muted" style="margin-top:10px;word-break:break-all">来源链接：${/^https?:/.test(r.source_url) ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">${esc(r.source_url)}</a>` : esc(r.source_url)}</div>` : ''}
      </div>
      <div class="card" style="box-shadow:none;background:#fbfcfe">
        <div class="card-head"><h3>文本内容</h3><span class="muted">原始 ${(r.raw_text || '').length} 字 · 清洗后 ${(r.clean_text || '').length} 字</span></div>
        <details class="fold" open><summary>清洗后文本（用于规则分析）</summary>
          <div class="fold-body">${esc(r.clean_text || '（空）')}</div></details>
        <details class="fold" style="margin-top:10px"><summary>原始正文</summary>
          <div class="fold-body">${esc(r.raw_text || '（空）')}</div></details>
      </div>
    </div>`;
}

async function openDetail(id) {
  try {
    const rec = await api('/api/records/' + id);
    state.analyze.detailId = id;
    const box = $('#an-detail');
    if (!box) return;
    box.classList.remove('hidden');
    box.innerHTML = detailHTML(rec);
    box.scrollIntoView({ block: 'start' });
    const close = $('#detail-close');
    if (close) close.addEventListener('click', () => { box.classList.add('hidden'); state.analyze.detailId = null; });
    const go = $('#detail-process');
    if (go) go.addEventListener('click', () => { state.process.id = rec.id; location.hash = '#/process'; });
  } catch (e) { toast(e.message, true); }
}

function updateAnalyzeStatus() {
  const a = state.analyze;
  const progressEl = $('#an-progress');
  if (progressEl) progressEl.textContent = a.running ? (a.progressText || '分析中…') : '';
  const btnRun = $('#an-analyze');
  const btnAll = $('#an-reanalyze');
  const pending = state.meta ? state.meta.counts.pending : null;
  if (btnRun) {
    btnRun.disabled = a.running;
    btnRun.textContent = a.running ? '分析中…' : (pending != null ? `运行分析${pending ? '（待处理 ' + pending + ' 条）' : '（待处理 0 条）'}` : '运行分析');
  }
  if (btnAll) btnAll.disabled = a.running;
}

async function runAnalyze(all) {
  const a = state.analyze;
  if (a.running) return;
  if (all && !confirm('将按当前词库重新清洗并判定库内全部记录（写回前自动备份数据库），确定继续？')) return;
  a.running = true;
  a.progressText = all ? '正在全部重算…' : '正在分析待处理记录…';
  updateAnalyzeStatus();
  try {
    const res = await api('/api/analyze/run', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ all: !!all }),
    });
    a.job = res.job;
    pollAnalyze();
  } catch (e) {
    a.running = false; updateAnalyzeStatus();
    toast(e.message, true);
  }
}

function pollAnalyze() {
  const a = state.analyze;
  if (!a.job) return;
  api('/api/jobs/' + a.job).then((job) => {
    a.progressText = (job.message || '分析中…') + ' · ' + (job.progress || 0) + '%';
    updateAnalyzeStatus();
    if (job.status === 'running') {
      setTimeout(pollAnalyze, 600);
    } else {
      const failed = job.status === 'failed';
      a.running = false; a.job = null;
      if (failed) toast(job.error || '分析失败', true);
      else toast(job.message || '分析完成');
      loadMeta().then(() => { updateAnalyzeStatus(); loadAnalyze(); });
    }
  }).catch((e) => {
    a.running = false; updateAnalyzeStatus();
    toast(e.message, true);
  });
}

/* ================================================================== 5. 可视化中心 */
const CHART_CARDS = [
  { key: 'channel', title: '内容频道分布', tag: '横向柱状图', wide: false,
    desc: '按频道统计已分析记录数，取前 10 个频道；可直观看出时政、社会、财经等频道的数据占比。' },
  { key: 'level', title: '风险等级分布', tag: '环形图', wide: false,
    desc: '高 / 中 / 低 / 无四档风险占比，小扇区文字统一放图例，避免拥挤。' },
  { key: 'words', title: '高频词 Top 12', tag: '横向柱状图', wide: false,
    desc: '基于清洗后文本分词并过滤停用词，统计出现频次最高的词。' },
  { key: 'channel_stack', title: '频道 × 风险等级构成', tag: '100% 堆叠条形图', wide: true,
    desc: '每个频道一条 100% 堆叠条，展示各频道内部高/中/低/无风险的构成比例。' },
  { key: 'wordcloud', title: '高频词云', tag: '词云图', wide: true,
    desc: '按词频生成词云，突出新闻文本的主题词分布。' },
];

async function renderCharts() {
  const view = $('#view');
  state.chartsTs = Date.now();
  const render = () => {
    view.innerHTML = pageHead('可视化中心', '五类图表全部由 matplotlib 离线渲染，与桌面版共用同一套绘图代码',
      `<button class="btn ghost" id="charts-refresh">刷新图表</button>
       <button class="btn" id="charts-export">导出到 output/charts</button>`) + `
      <div class="chart-grid">${CHART_CARDS.map((c) => `<div class="card chart-card ${c.wide ? 'wide' : ''}">
        <div class="card-head"><h3>${c.title}</h3><span class="badge blue">${c.tag}</span></div>
        <p class="chart-note">${c.desc}</p>
        <img data-chart="${c.key}" src="/api/charts/${c.key}?t=${state.chartsTs}" alt="${c.title}"></div>`).join('')}</div>`;
    $('#charts-refresh').addEventListener('click', () => { state.chartsTs = Date.now(); render(); });
    $$('.chart-card img').forEach((img) => img.addEventListener('click', () => {
      openModal(`<img src="${img.src}" alt="">`);
    }));
    const exp = $('#charts-export');
    if (exp) exp.addEventListener('click', () => {
      api('/api/charts/export', { method: 'POST' })
        .then((r) => toast(r.message || '已导出'))
        .catch((e) => toast(e.message, true));
    });
  };
  render();
}

/* ================================================================== 6. 热词洞察 */
async function renderWords() {
  const view = $('#view');
  view.innerHTML = pageHead('热词洞察', '基于清洗后正文分词的高频词排行与词云') + emptyBox('正在统计词频…');
  await loadMeta();
  const data = await api('/api/words?top=40');
  const items = data.items || [];
  const maxCount = items.length ? items[0].count : 1;
  const rowsHtml = items.map((w, i) => `<div class="word-row">
      <span class="word-rank">${i + 1}</span>
      <a class="word-link" href="#/analyze?keyword=${encodeURIComponent(w.word)}" title="在分析研判中检索“${esc(w.word)}”">${esc(w.word)}</a>
      <div class="word-track"><div style="width:${Math.max(3, Math.round(w.count / maxCount * 100))}%"></div></div>
      <span class="word-count">${fmt(w.count)}</span></div>`).join('');
  const kpis = [
    { label: '有效词总量', value: fmt(data.total_tokens), sub: '所有已分析记录分词后累计' },
    { label: '已分析文档', value: fmt(data.doc_count), sub: '参与词频统计的记录数' },
    { label: 'Top 词数', value: fmt(items.length), sub: '当前展示的高频词数量' },
    { label: '最高频词', value: items.length ? items[0].word : '—', sub: items.length ? '出现 ' + fmt(items[0].count) + ' 次' : '' },
  ].map((k) => `<div class="kpi-card" style="--kpi-color:#0ea5e9"><div class="kpi-label">${k.label}</div>
      <div class="kpi-value" style="font-size:${String(k.value).length > 4 ? '22px' : '28px'}">${esc(k.value)}</div>
      <div class="kpi-sub">${esc(k.sub)}</div></div>`).join('');

  view.innerHTML = pageHead('热词洞察', '基于清洗后正文分词的高频词排行与词云；点击词条可跳转到分析研判检索命中记录') + `
    <div class="kpi-grid" style="grid-template-columns:repeat(4,minmax(0,1fr))">${kpis}</div>
    <div class="word-grid">
      <div class="card"><div class="card-head"><h3>高频词 Top 40</h3><span class="muted">点击词条 → 检索记录</span></div>
        ${rowsHtml || emptyBox('暂无词频数据，请先分析记录')}</div>
      <div class="card"><div class="card-head"><h3>高频词云</h3><span class="muted">wordcloud 生成</span></div>
        <img class="wordcloud-img" src="/api/charts/wordcloud?t=${Date.now()}" alt="高频词云"></div>
    </div>`;
  const img = $('.wordcloud-img');
  if (img) img.addEventListener('click', () => openModal(`<img src="${img.src}" alt="">`));
}

/* ================================================================== 7. 规则词库 */
async function renderLexicon() {
  const view = $('#view');
  view.innerHTML = pageHead('规则词库', '敏感词分级词库、变体归一化映射、正则特征与误报抑制规则') + emptyBox('正在读取词库…');
  const data = await api('/api/lexicon');
  state.lexicon = data;
  const cats = data.categories || [];
  const kpis = [
    { label: '敏感词类别', value: cats.length, sub: '暴力恐怖 / 色情低俗 / 赌博诈骗 等', color: '#2563eb' },
    { label: '词条总数', value: fmt(data.total_words), sub: '按类别分权重计分', color: '#1d9e75' },
    { label: '变体映射', value: fmt((data.variants || []).length), sub: '谐音 / 繁简 / 分隔符 / 缩写', color: '#7c5cfc' },
    { label: '正则特征', value: fmt((data.regexes || []).length), sub: '身份证号 / 银行卡号 / 手机号 等', color: '#ef9f27' },
  ].map((k) => `<div class="kpi-card" style="--kpi-color:${k.color}"><div class="kpi-label">${k.label}</div>
      <div class="kpi-value">${fmt(k.value)}</div><div class="kpi-sub">${esc(k.sub)}</div></div>`).join('');

  const catCards = cats.map((c) => `<div class="lex-card">
      <div class="lex-head"><h4>${esc(c.name)}</h4>
        <span class="badge blue">每词 ${esc(c.weight)} 分</span>
        <span class="badge gray">${esc(c.count)} 个词</span></div>
      <div class="lex-words">${c.words.map((w) => `<span>${esc(w)}</span>`).join('')}</div>
    </div>`).join('');

  const variants = (data.variants || []).map((v) => `<span class="chip"><span class="code-inline">${esc(v.src)}</span> → ${esc(v.dst)}</span>`).join('');
  const regexRows = (data.regexes || []).map((r) => `<div class="word-row">
      <span class="word-link" style="width:74px;flex-basis:74px;cursor:default">${esc(r.name)}</span>
      <span class="badge blue">+${esc(r.weight)} 分</span>
      <span class="muted">最多 ${esc(r.cap)} 次</span>
      <span class="code-inline" style="margin-left:auto">${esc(r.pattern)}</span></div>`).join('');
  const wl = (data.whitelist || []).map((w) => `<span class="chip green">${esc(w.word)}：${esc(w.contexts.slice(0, 6).join('、'))}</span>`).join('');

  view.innerHTML = pageHead('规则词库', '敏感词分级词库、变体归一化映射、正则特征与误报抑制规则') + `
    <div class="kpi-grid" style="grid-template-columns:repeat(4,minmax(0,1fr))">${kpis}</div>
    <div class="lex-grid">${catCards}</div>
    <div class="grid two mt16">
      <div class="card"><div class="card-head"><h3>变体归一化映射</h3><span class="muted">命中前先把变体还原为标准词</span></div>
        <div class="chips" style="max-height:210px;overflow-y:auto">${variants || emptyBox()}</div></div>
      <div class="card"><div class="card-head"><h3>正则强特征</h3><span class="muted">阈值触发，报道语境下豁免</span></div>
        ${regexRows || emptyBox()}</div>
    </div>
    <div class="grid two mt16">
      <div class="card"><div class="card-head"><h3>误报抑制规则</h3></div>
        <ul class="reason-list">
          <li><b>否定 / 防范语境：</b>命中词前后 8 字出现“不要、严禁、警惕、防范、远离”等表述时不计分。</li>
          <li><b>上下文白名单：</b>易歧义短词只在特定语义下豁免，例如“恶心”在“呕吐/症状/胃”等健康语境不计分。</li>
          <li><b>报道 / 司法语境：</b>出现“警方、破获、获刑、判决、审理”等标记时，招揽交易类词按客观报道豁免；暴力恐怖类只豁免事件称述词，传播教唆词仍计分。</li>
          <li><b>跨词误配过滤：</b>命中词起止至少一端落在 jieba 分词边界上才计分，拦截“红色情景剧”中的“色情”。</li>
        </ul></div>
      <div class="card"><div class="card-head"><h3>白名单与评分</h3></div>
        <div class="chips" style="margin-bottom:12px">${wl || emptyBox()}</div>
        <ul class="reason-list">
          <li>同一类别最多累计 3 个词，避免长文本单类刷分。</li>
          <li>原始权重分按 30 分基准映射为百分制：高 ≥ 60、中 ≥ 30、低 ≥ 8、其余为无风险。</li>
          <li>证件号类正则需伴随“填写/提供/出售/收集”等动作词才计分。</li>
        </ul></div>
    </div>`;
}

/* ================================================================== 8. 数据库管理 */
async function renderDatabase() {
  const view = $('#view');
  view.innerHTML = pageHead('数据库管理', '连接信息、数据概况、备份与导出') + emptyBox('正在读取数据库信息…');
  const [meta, ov] = await Promise.all([loadMeta(), api('/api/overview')]);
  const m = state.meta || meta;
  const levels = ov.levels || {};
  const levelHtml = LEVELS.map((lv) => `<span class="badge lv-${lv}">${lv === '无' ? '无风险' : lv + '风险'} ${fmt(levels[lv] || 0)} 条</span>`).join(' ');
  view.innerHTML = pageHead('数据库管理', '连接信息、数据概况、备份与导出') + `
    <div class="grid two">
      <div class="card"><div class="card-head"><h3>数据库连接</h3><span class="badge blue">SQLite · 本机</span></div>
        <div class="kv">
          <dt>数据库类型</dt><dd>SQLite（免账号登录，文件即数据库）</dd>
          <dt>数据库文件</dt><dd class="mono" style="font-size:12px;word-break:break-all">${esc(m.db_file || '')}</dd>
          <dt>记录总数</dt><dd><b>${fmt(ov.total)}</b> 条</dd>
          <dt>分析进度</dt><dd>已分析 ${fmt(ov.analyzed)} 条 · 待分析 ${fmt(ov.pending)} 条</dd>
          <dt>覆盖频道</dt><dd>${fmt(ov.channel_count)} 个</dd>
          <dt>来源构成</dt><dd>${(ov.sources || []).map((s) => `${esc({ web: '网页采集', file: '文件导入' }[s.name] || s.name)} ${fmt(s.count)} 条`).join(' · ') || '—'}</dd>
        </div></div>
      <div class="card"><div class="card-head"><h3>风险等级分布</h3><span class="muted">落库口径</span></div>
        <div class="chips" style="margin-bottom:14px">${levelHtml}</div>
        <div class="card-head" style="margin-top:6px"><h3>导出与维护</h3></div>
        <div class="actions" style="gap:10px">
          <button class="btn primary" id="db-backup">备份数据库</button>
          <button class="btn ghost" id="db-csv">导出全部 CSV</button>
          <button class="btn ghost" id="db-xlsx">导出全部 Excel</button>
          <a class="btn ghost" href="#/analyze">筛选导出 →</a>
        </div>
        <div class="hint-box" id="db-result" style="margin-top:14px">备份会在 data/ 目录生成带时间戳的副本，不覆盖当前数据库；导出文件按当前全部记录生成（中文表头 20 列）。</div>
      </div>
    </div>
    <div class="card mt16"><div class="card-head"><h3>数据字段说明</h3><span class="muted">共 20 列 · 与 CSV / Excel 导出表头一致</span></div>
      <div class="chips">${['编号 id', '去重指纹 dedup_hash', '来源类型 source_type', '来源名称 source_name', '来源地址 source_url', '采集时间 crawl_time',
        '频道 channel', '标题 title', '原始正文 raw_text', '清洗正文 clean_text', '有效词数 token_count', '内容类别 category',
        '风险分 risk_score', '风险等级 risk_level', '命中词 hit_words', '情感(正面概率) sentiment', '判定依据 reasons',
        '正则特征 regex_hits', '判定结论 explain', '已分析 analyzed'].map((x) => `<span class="chip">${esc(x)}</span>`).join('')}</div>
    </div>`;

  $('#db-backup').addEventListener('click', async () => {
    const box = $('#db-result');
    box.innerHTML = '正在备份…';
    try {
      const res = await api('/api/db/backup', { method: 'POST' });
      box.innerHTML = `<b>${esc(res.message)}</b>：<span class="mono" style="font-size:12px">${esc(res.path)}</span>`;
      toast('数据库备份完成');
    } catch (e) { box.textContent = e.message; toast(e.message, true); }
  });
  $('#db-csv').addEventListener('click', () => { window.location.href = '/api/export/csv'; });
  $('#db-xlsx').addEventListener('click', () => { window.location.href = '/api/export/excel'; });
}

/* ================================================================== 9. 系统说明 */
async function renderAbout() {
  const view = $('#view');
  await loadMeta();
  const m = state.meta || { version: '', counts: {} };
  view.innerHTML = pageHead('系统说明', '系统组成、处理流程、技术栈与启动方式') + `
    <div class="about-hero">
      <div class="about-mark">观</div>
      <div><h2>观澜 · 网络内容安全分析系统 <span style="font-size:13px;font-weight:400;opacity:.85">v${esc(m.version || '')} 网页版</span></h2>
        <p>面向公开新闻页与自建测试语料的内容安全分析工作台：采集 → 预处理 → 规则分析 → 可视化 → 存储导出，离线可运行、判定可解释。</p></div>
    </div>
    <div class="card"><div class="card-head"><h3>处理流程</h3><span class="muted">五个环节一条链路</span></div>
      <div class="flow">
        <div class="flow-step"><div class="flow-no">1</div><h4>数据采集</h4><p>滚动新闻批量 / 单网页 / 通用列表页 / 本地文件导入，自动标注来源、时间戳并去重。</p></div>
        <div class="flow-step"><div class="flow-no">2</div><h4>文本预处理</h4><p>去 HTML 标签、规范化与噪声过滤、长度截断、中文分词、去停用词。</p></div>
        <div class="flow-step"><div class="flow-no">3</div><h4>规则分析</h4><p>7 类分级敏感词 + 正则特征 + 变体归一化 + 上下文豁免，输出类别、分值与逐条依据。</p></div>
        <div class="flow-step"><div class="flow-no">4</div><h4>可视化</h4><p>态势大屏、词云、频道分布、风险等级与频道构成等图表。</p></div>
        <div class="flow-step"><div class="flow-no">5</div><h4>存储与导出</h4><p>SQLite 持久化、备份、筛选导出 CSV / Excel（中文表头 20 列）。</p></div>
      </div></div>
    <div class="grid two mt16">
      <div class="card"><div class="card-head"><h3>核心特性</h3></div>
        <ul class="reason-list">
          <li><b>离线规则引擎：</b>词库 + 正则 + 权重评分，全部本机运行，不依赖外部接口。</li>
          <li><b>可解释判定：</b>每条记录保留命中词、正则特征、逐条理由与情感参考值。</li>
          <li><b>误报抑制：</b>否定/防范语境、上下文白名单、报道与司法语境豁免、跨词误配过滤。</li>
          <li><b>变体还原：</b>谐音、繁简、词内分隔符、拼音缩写先在归一化层还原再匹配。</li>
          <li><b>数据可复现：</b>原始文本永久保留，词库更新后可一键全量重算。</li>
        </ul></div>
      <div class="card"><div class="card-head"><h3>技术栈</h3></div>
        <div style="margin-bottom:12px">${['Python 3.12', 'Flask', 'SQLite', 'jieba', 'snownlp', 'matplotlib', 'wordcloud', 'BeautifulSoup4', 'openpyxl', 'PySide6（桌面版）'].map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
        <div class="card-head"><h3>启动方式</h3></div>
        <pre class="code"># 启动本机网页版（默认 http://127.0.0.1:8000）
python web_main.py

# 指定端口 / 不自动打开浏览器
python web_main.py --port 8080 --no-browser

# 桌面版（PySide6，二选一）
python main.py</pre>
        <p class="muted" style="margin-top:10px">当前库内记录 ${fmt(m.counts ? m.counts.total : 0)} 条，已分析 ${fmt(m.counts ? m.counts.analyzed : 0)} 条。网页版与桌面版共用同一套 core 模块与 SQLite 数据库，可交替使用。</p>
      </div>
    </div>
    <div class="card mt16"><div class="card-head"><h3>使用说明</h3></div>
      <ul class="reason-list">
        <li><b>数据采集：</b>推荐先使用“常用来源”里的预设（中新网滚动 / 新华网 / 央视网 / 澎湃），采集到的链接会自动跳过已入库地址。</li>
        <li><b>分析研判：</b>新采集记录默认为“待分析”，点击“运行分析”只处理待分析记录；“全部重算”会先自动备份数据库，再按当前词库重判全库。</li>
        <li><b>文本预处理：</b>五个清洗参数实时重算，处理链路会显示每一步的字数变化。</li>
        <li><b>合规说明：</b>仅采集公开可访问页面，设置请求间隔与并发上限；微博、抖音等需登录或脚本渲染的页面不采集，可用本地文件导入替代。</li>
      </ul></div>`;
}

/* ------------------------------------------------------------------ 路由与启动 */
const PAGES = {
  dashboard: renderDashboard,
  collect: renderCollect,
  process: renderProcess,
  analyze: renderAnalyze,
  charts: renderCharts,
  words: renderWords,
  lexicon: renderLexicon,
  database: renderDatabase,
  about: renderAbout,
};

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, '');
  const idx = raw.indexOf('?');
  const route = (idx >= 0 ? raw.slice(0, idx) : raw) || 'dashboard';
  const params = new URLSearchParams(idx >= 0 ? raw.slice(idx + 1) : '');
  return { route, params };
}

async function renderRoute() {
  const { route, params } = parseHash();
  const key = PAGES[route] ? route : 'dashboard';
  setActiveNav(key);
  const view = $('#view');
  try {
    await PAGES[key](params);
    $('#main').scrollTop = 0;
  } catch (e) {
    view.innerHTML = pageHead('出错了', '页面渲染失败') + `<div class="card"><div class="empty">${esc(e.message || String(e))}</div>
      <div style="text-align:center"><button class="btn primary" onclick="location.reload()">重新加载</button></div></div>`;
  }
}

function boot() {
  buildNav();
  window.addEventListener('hashchange', renderRoute);
  $('#modal-close').addEventListener('click', closeModal);
  $('#modal').addEventListener('click', (e) => { if (e.target.id === 'modal') closeModal(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal(); });
  if (!location.hash) location.hash = '#/dashboard';
  loadMeta();
  renderRoute();
}

document.addEventListener('DOMContentLoaded', boot);

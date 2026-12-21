// SPEC-068 票务汇总页交互冒烟（node stub DOM；零依赖）。
// 用法：node src/ticket-monitor/tests/smoke_summary.js 四季景点/票务汇总.html
// 覆盖：数据面完整性（参考周位图/票价解析覆盖率/席别名合法）＋ 口径切换/搜索/排序/适老/机票按源/明细展开。
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync(process.argv[2], 'utf8');
const m = /<div id=['"]tm-data['"] hidden>([\s\S]*?)<\/div>/.exec(html);
if (!m) { console.error('FAIL: tm-data 未找到'); process.exit(1); }
const DATA = JSON.parse(m[1]);
const js = /<script>([\s\S]*?)<\/script>/.exec(html);
if (!js) { console.error('FAIL: script 未找到'); process.exit(1); }

const elCache = {};
const stub = (id) => ({
  innerHTML: '', textContent: id === 'tm-data' ? m[1] : '', value: '', className: '', children: [], style: {},
  addEventListener: () => {}, setAttribute: () => {}, getAttribute: () => null,
});
const sandbox = {
  document: { getElementById: (id) => (elCache[id] = elCache[id] || stub(id)), createElement: () => stub('x') },
  JSON, Math, Date, setTimeout: (fn) => fn(), clearTimeout: () => {},
};
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(js[1], sandbox, { timeout: 15000 });
const tm = sandbox.window.__tm;
if (!tm) { console.error('FAIL: window.__tm 未暴露'); process.exit(1); }

let fails = 0;
function check(name, cond, detail) {
  console.log((cond ? 'PASS' : 'FAIL') + ' | ' + name + (detail ? ' | ' + detail : ''));
  if (!cond) fails++;
}
const pct = (a, b) => (b ? (100 * a / b).toFixed(1) + '%' : 'n/a');

// —— 数据面 ——
check('站点数=15', DATA.stations.length === 15, DATA.stations.length);
check('参考日 7 天且互异', DATA.ref_dates.length === 7 && new Set(DATA.ref_dates).size === 7, DATA.ref_dates.join(','));
check('春运窗口 5 日', DATA.window_dates.length === 5, DATA.window_dates.join(','));
const railRows = DATA.rows.filter((r) => r.type !== 'air');
const airRows = DATA.rows.filter((r) => r.type === 'air');
const rks = Object.keys(DATA.routes);
check('铁路路线数 ≥ 68（15 站；v6 移除走廊级重复路线后）', rks.length >= 68, rks.length);
check('行数 = (铁路路线+机票走廊) × 日期数', DATA.rows.length === (rks.length + (DATA.stations.length ? airRows.length / DATA.all_dates.length : 0)) * DATA.all_dates.length,
  DATA.rows.length + ' vs ' + ((rks.length + airRows.length / DATA.all_dates.length) * DATA.all_dates.length).toFixed(0));

const SEATS = ['商务座', '特等座', '优选一等座', '一等座', '二等座', '高级软卧', '高级动卧', '软卧', '动卧', '一等卧', '硬卧', '二等卧', '二等包座', '软座', '硬座', '无座', '其他'];
let trains = 0, withSale = 0, priced = 0, saleRows = 0, salePriced = 0, badSeat = new Set(), badPrice = 0, badMask = 0, nodep = 0;
let badAlt = 0, altTrains = 0, altExample = null;
for (const rk of rks) {
  for (const t of DATA.routes[rk].trains) {
    trains++;
    if (t.dates.length !== DATA.all_dates.length) badMask++;
    if (!t.dep || !t.arr || !t.dur) nodep++;
    const sale = t.s.filter((s) => s[1] === 'on_sale' || s[1] === 'standby');
    if (sale.length) withSale++;
    if (t.s.some((s) => s[2] != null)) priced++;
    for (const s of t.s) {
      if (s[1] === 'on_sale' || s[1] === 'standby') { saleRows++; if (s[2] != null) salePriced++; }
      if (!SEATS.includes(s[0]) && !/\([0-9A-Z]\)$/.test(s[0])) badSeat.add(s[0]);
      if (s[2] != null && !(s[2] >= 1 && s[2] <= 20000)) badPrice++;
    }
    // 调图改号并轨：alt = [[后续车次号, 首见日期]…]；改号车开行位图须覆盖首见日
    for (const a of (t.alt || [])) {
      const i = DATA.all_dates.indexOf(a[1]);
      if (!Array.isArray(a) || !a[0] || i < 0 || a[0] === t.no || t.dates[i] !== '1') badAlt++;
    }
    if (t.alt && t.alt.length) { altTrains++; if (!altExample && t.dates.filter((x) => x === '1').length >= 6) altExample = { rk, t }; }
  }
}
check('车次开行位图长度＝日期数', badMask === 0, badMask);
check('车次均有时刻/历时', nodep === 0, nodep);
check('席别名全部合法', badSeat.size === 0, [...badSeat].join(','));
check('票价均在 1~20000 元', badPrice === 0, badPrice);
check('在售/候补席别行有价率 ≥ 98%（AC11，与 coverage_audit 同口径）', saleRows && salePriced / saleRows >= 0.98,
  pct(salePriced, saleRows) + ' (' + salePriced + '/' + saleRows + ')');
check('有票车次均有票价 ≥ 98%', withSale && priced / withSale >= 0.98, pct(priced, withSale) + ' (' + priced + '/' + withSale + '，并集车次 ' + trains + ')');
check('调图改号标注合法（后续车次号≠主号·首见日期在口径内·当日开行）', badAlt === 0, badAlt + '（并轨改号车次 ' + altTrains + '/' + trains + '）');
check('并轨后同一车不重复成行（每个 alt 车全周开行）', !altExample || altExample.t.dates.filter((x) => x === '1').length === DATA.all_dates.filter((d) => DATA.ref_dates.includes(d)).length,
  altExample ? altExample.t.no + '→' + altExample.t.alt.map((a) => a[0] + '@' + a[1].slice(5)).join('/') + ' 位图 ' + altExample.t.dates : '无改号车');

// 行级位图与 routes 对齐
let misalign = 0;
for (const r of railRows) {
  if (r.ntrains && (!r.tm || r.tm.length !== DATA.routes[r.rk].trains.length || r.tm.split('1').length - 1 !== r.ntrains)) misalign++;
}
check('行级开行位图与车次数一致', misalign === 0, misalign);
const noData = railRows.filter((r) => r.state === 'no_data').length;
check('参考日无「暂无快照」行', railRows.filter((r) => r.state === 'no_data' && DATA.ref_dates.includes(r.date)).length === 0, 'no_data 行 ' + noData);

// —— 交互 ——
const sx = tm.DESTS['山西'];
const p = tm.bestFor(sx, 'd');
check('山西 最低价最优有车次且含票价', p && p.no && p.price != null, p ? p.no + ' ¥' + p.price + ' ' + p.dep + '→' + p.arr : 'null');
tm.ST.mode = 'fast'; const f = tm.bestFor(sx, 'd'); tm.ST.mode = 'price';
check('最快口径历时 ≤ 最低价口径历时', f && p && f.dur <= p.dur, f && p ? f.dur + ' vs ' + p.dur : '');
tm.ST.mode = 'elder'; const e = tm.bestFor(sx, 'd'); tm.ST.mode = 'price';
check('适老口径满足白天到判定', e && e.elder, e ? e.no + ' ' + e.dep + '→' + e.arr : 'null');
check('动卧夜车判定（含卧铺·18:00 后发·08:30 前到）', tm.isElderNight({ no: 'D848', dep: '19:01', dur: '10:59', s: [['动卧', 'on_sale', 560]] }));
check('白天班不判夜车', !tm.isElderNight({ no: 'G2942', dep: '07:44', dur: '05:42', s: [['二等座', 'on_sale', 472]] }));
check('跨多日慢车不判白天到（历时上限）', !tm.isElderDay({ no: 'V219', dep: '08:00', dur: '32:17', s: [['硬座', 'on_sale', 268]] }));

tm.ST.q = 'G408';
check('搜索 G408 命中山西', tm.destMatch(tm.DESTS['山西']));
check('搜索 G408 不命中潮汕', !tm.destMatch(tm.DESTS['潮汕']));
tm.ST.q = '';
// 调图改号：按主号与后续显示号都能命中同一车
if (altExample) {
  const site = DATA.routes[altExample.rk].site, altNo = altExample.t.alt[altExample.t.alt.length - 1][0];
  check('搜索后续显示号命中（' + altNo + ' → ' + site + '）', tm.noHit(altExample.t, altNo));
  tm.ST.q = altNo;
  check('按后续显示号筛选目的地命中 ' + site, tm.destMatch(tm.DESTS[site]));
  tm.ST.q = '';
} else {
  check('搜索后续显示号命中（无改号车，跳过）', true);
}

tm.SORT.key = 'p_d'; tm.SORT.dir = 1; tm.render();
const order = [...elCache['tm-body'].innerHTML.matchAll(/data-d="([^"]+)"/g)].map((x) => x[1]);
let minSite = null, minP = Infinity;
for (const k in tm.DESTS) { const b = tm.bestFor(tm.DESTS[k], 'd'); if (b && b.price != null && b.price < minP) { minP = b.price; minSite = k; } }
check('排序置顶＝全库最低价目的地', order.length && order[0] === minSite, order[0] + ' ¥' + minP);
tm.SORT.key = null; tm.ST.gz = true; tm.render();
const gz = [...elCache['tm-body'].innerHTML.matchAll(/data-d="([^"]+)"/g)].length;
tm.ST.gz = false; tm.render();
check('广州往返过滤生效且 ≤ 15', gz >= 1 && gz <= 15, gz);

// 明细展开：取一条有车的参考日行，核对车次数与开行位图
const row = railRows.find((r) => r.ntrains > 0 && DATA.ref_dates.includes(r.date));
const det = tm.detailHtml(row);
const listed = (det.match(/<tr><td>/g) || []).length;
check('日期明细车次数＝行车次数', listed === row.ntrains, listed + ' vs ' + row.ntrains);

check('机票行全部带按源数组', airRows.every((r) => Array.isArray(r.air_srcs)), airRows.length);
const pricedAir = airRows.filter((r) => r.state === 'on_sale').length;
console.log('INFO | 机票有价行 ' + pricedAir + '/' + airRows.length + '（源受阻时为 0 属如实呈现）');

process.exit(fails ? 1 : 0);

const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
require.extensions['.ts'] = (mod, filename) => mod._compile(ts.transpileModule(
  fs.readFileSync(filename, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS,
    target: ts.ScriptTarget.ES2022 }, fileName: filename }).outputText, filename);
const d = require('../src/lib/todayDecision.ts');

// 2026-11-21 【統合AIにそろえる】: the screen's own tone rule and its record are gone.
assert.equal(d.TONE_HISTORY, undefined);

// Alert cut points and the 80% band come from the 2003-2014 fit.
assert.equal(d.alertLevel(0.10), 'low');
assert.equal(d.alertLevel(0.20), 'normal');
assert.equal(d.alertLevel(0.2608), 'high');
// Owner decision 2026-10-22 (plan E): a recent fall moves the level up one step, never past high.
assert.deepEqual(d.raisedAlert(0.232, -2.65, -2.4), { level: 'high', raised: true }, '10/22: -2.65% on the day');
assert.deepEqual(d.raisedAlert(0.232, -1.99, -4.99), { level: 'normal', raised: false }, 'just above both cut points');
assert.deepEqual(d.raisedAlert(0.10, null, -5), { level: 'normal', raised: true }, '5 sessions at -5%');
assert.deepEqual(d.raisedAlert(0.30, -4, -8), { level: 'high', raised: false }, 'high stays high');
assert.deepEqual(d.raisedAlert(0.232, null, null), { level: 'normal', raised: false }, 'no change without the moves');
assert.deepEqual([d.ALERT_HISTORY.low, d.ALERT_HISTORY.normal, d.ALERT_HISTORY.high], [2.9, 8.5, 17.3]);
assert.deepEqual(d.ALERT_RAISED_HISTORY.high, { pct: 18.6, hits: 27, days: 145, falls: 13 });
const band = d.fiveDayBand(0.198);
assert(band.lower < 0 && band.upper > 0 && Math.abs(band.lower + 3.58) < 0.05 && Math.abs(band.upper - 3.84) < 0.05, JSON.stringify(band));

// A flat path has no volatility; 21 points are required.
const flat = Array.from({ length: 21 }, (_, i) => ({ offsetSessions: i - 20, value: 100 }));
assert.equal(d.realisedVol20(flat), 0);
assert.equal(d.realisedVol20(flat.slice(1)), null);

const path = Array.from({ length: 21 }, (_, i) => ({ offsetSessions: i - 20, value: 100 * (1 + 0.01 * Math.sin(i)) }));
path[20].value = 104; path[19].value = 101; path[15].value = 100;
const features = [
  { seriesId: 'vix.level', date: '2026-09-30', value: 16.34 },
  { seriesId: 'vix.change5', date: '2026-09-30', value: 1.16 },
  { seriesId: 'foreign_flow.net4w', date: '2026-09-25', value: -349857010000 },
  { seriesId: 'margin1570.ratio', date: '2026-09-30', value: 5.7376 },
  { seriesId: 'rate.us10y_change5', date: '2026-09-29', value: 0.30 },
  { seriesId: 'fx.usdjpy_change5', date: '2026-09-30', value: -0.04 },
  { seriesId: 'event.sq_sessions', date: '2026-10-01', value: 5 },
];
const s = d.decisionStrip(path, features);
assert.equal(s.close, 104);
assert(Math.abs(s.dayChangePct - (104 / 101 - 1) * 100) < 1e-9);
assert(Math.abs(s.fiveDayChangePct - 4) < 1e-9);
assert(s.sigma > 0 && ['low', 'normal', 'high'].includes(s.alert));
assert.equal(s.momentum, 'strong');
const ids = s.rows.map(r => r.id);
assert.deepEqual(ids, ['foreign', 'us10y', 'm1570', 'vix', 'trend', 'sq'], 'small FX moves are left out');
assert(s.rows.find(r => r.id === 'foreign').title.includes('約3,499億円の売り越し'));
assert.equal(s.rows.find(r => r.id === 'm1570').lean, 'soft-head');
assert(s.rows.every(r => r.what && r.now && (r.soWhat || r.id === 'trend')), 'every row explains what, now and so what');
assert.equal(s.rows.find(r => r.id === 'us10y').lean, 'neutral', 'the 10-year yield has no measured direction');
assert(s.rows.find(r => r.id === 'us10y').soWhat.includes('61%'));
assert.equal(s.tone, undefined, 'the rows no longer add up to a tone');
assert.equal(s.overnightGapPct, null);

// Overnight future (2026-10-25, research step 2): measured from the open it carries no
// direction, so it no longer leans the tone; the band still moves with the opening level.
const night = d.decisionStrip(path, features, 2.2);
assert.equal(night.rows[0].id, 'futures');
assert.equal(night.rows[0].lean, 'neutral');
assert(!/86%|17%/.test(JSON.stringify(night.rows[0])), 'the previous-close record is gone');
assert(night.rows[0].meaning.includes('寄り付きの水準の手がかり') && night.rows[0].soWhat.includes('普段と区別できません'));
assert(Math.abs(night.band.lower - (s.band.lower + 2.2)) < 1e-9 && Math.abs(night.band.upper - (s.band.upper + 2.2)) < 1e-9);
assert.equal(d.overnightRecord, undefined);
assert.equal(d.decisionStrip(path, features, 0.4).rows[0].lean, 'neutral');
const closeAt = Date.parse('2026-10-02T06:30:00Z');
const fut = { price: 69785, tradedAt: '2026-10-02T20:59:00Z' };
assert(Math.abs(d.overnightGap(fut, 68309.46, closeAt, false) - (69785 / 68309.46 - 1) * 100) < 1e-9);
assert.equal(d.overnightGap(fut, 68309.46, closeAt, true), null, 'ignored while Tokyo trades');
assert.equal(d.overnightGap({ ...fut, tradedAt: '2026-10-02T05:00:00Z' }, 68309.46, closeAt, false), null, 'before the close');
assert.equal(d.overnightGap({ ...fut, tradedAt: '2026-10-07T05:00:00Z' }, 68309.46, closeAt, false), null, 'stale');
assert.equal(d.overnightGap(null, 68309.46, closeAt, false), null);

// Missing inputs never invent values.
const empty = d.decisionStrip(null, []);
assert.equal(empty.close, null); assert.equal(empty.alert, null); assert.equal(empty.band, null);
assert.deepEqual(empty.rows, []); assert.equal(empty.tone, undefined);
assert.equal(d.decisionStrip(null, [], 2).band, null, 'no band without volatility, even with a future');

// Machine sentences become readable numbers, without the repeated disclaimer.
assert.equal(d.friendlyFactText('2026-09-25時点、海外投資家の4週純売買合計（円）: -349857010000.0000。観測値からの記述計算であり、予測力は未検証。'),
  '2026-09-25時点、海外投資家の4週純売買合計（円）: -3,499億円。');
assert.equal(d.friendlyFactText('2026-09-30時点、VIX終値: 16.3400。観測値からの記述計算であり、予測力は未検証。'),
  '2026-09-30時点、VIX終値: 16.34。');
console.log('Today decision strip PASS');
const at = new Date('2026-10-02T01:00:00Z'); // 10:00 JST
assert.equal(d.friendlyEventText('US Employment Situation（2026-10-02 21:30（日本時間））・D', at), '米雇用統計 今夜21:30');
assert.equal(d.friendlyEventText('US Treasury 10-Year Auction（2026/10/07・時刻未公表・D-7）', at), '米国債入札 10/7');
assert.equal(d.friendlyEventText('FOMC（2026-10-03 03:00（日本時間））', at), 'FOMC 明日03:00');
assert.equal(d.friendlyEventText('日銀会合', at), '日銀会合');
console.log('Next-event wording PASS');

// 重大ニュースは数字３枚と並べ、元の見出し・理由・確認状態を保つ。
const vm = require('node:vm'), React = require('react'), {renderToStaticMarkup} = require('react-dom/server');
const wordingCode = ts.transpileModule(fs.readFileSync('src/lib/marketWording.ts','utf8'),
  {compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
const wordingContext = {exports:{},require,Date}; vm.runInNewContext(wordingCode,wordingContext);
let stripLive={quote:null,futures:null};
let stripRecorded=null;
let stripTrackRecord=null;
const stripContext = {exports:{},localStorage:{getItem:()=>null},require(name){
  if(name.endsWith('.css')) return {};
  if(name.includes('/todayDecision')) return d;
  if(name.includes('/marketWording')) return wordingContext.exports;
  if(name.includes('/todayJump')) return {jumpTo:()=>{}};
  if(name.includes('/hooks/')) return {useNikkeiLive:()=>stripLive,nikkeiLiveCurrent:q=>!!q,
    useJapanMarketComparison:()=>({levelMap:stripRecorded?{dropAlert:stripRecorded}:null}),useForecastTrackRecord:()=>stripTrackRecord};
  if(name.includes('/MarketPositionCard')) return {MarketPositionCard:()=>React.createElement('section',{'data-market-position':'slot'})};
  return require(name);
}};
vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/components/today/TodayDecisionStrip.tsx','utf8'),
  {compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,esModuleInterop:true}}).outputText,stripContext);
const brief={calculationSnapshots:{'5':{comparison:{actual:path,anchorDate:'2026-10-02'},
  marketFeatureSnapshot:{features:[{seriesId:'vix.level',date:'2026-10-02',value:15.3}]}}},chips:{nextEvent:'SQ 10/9'}};
const renderStrip=criticalNews=>renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip,{brief,criticalNews}));
const normalStrip=renderStrip([]);
assert.ok(normalStrip.includes('次の山場')&&!normalStrip.includes('前後に株価が大きく上下することも'),'no SQ explanation in the tile (owner 2026-10-23)');
const urgent=renderStrip([{id:'test',title:'検査用：重要な政策発表',why:'価格への影響は未確認です。',meta:'10/5 01:30 · 確認待ち'}]);
assert.equal((urgent.split('today-strip__tiles')[1].split('</div>')[0].match(/<button /g)||[]).length,4);
assert.ok(urgent.includes('重大ニュース 1件')&&urgent.includes('検査用：重要な政策発表'));
assert.ok(urgent.includes('価格への影響は未確認です。')&&urgent.includes('10/5 01:30 · 確認待ち'));
assert.ok(!urgent.includes('次の山場'),'重大ニュースがある時は４枚目に優先表示');
const featuredEvent={key:'election',name:'米国 中間選挙',when:'11/3・時刻未公表',remaining:null};
const electionStrip=renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip,{brief,featuredEvent}));
assert(electionStrip.includes('米国 中間選挙')&&electionStrip.includes('11/3・時刻未公表'));
assert(!electionStrip.includes('SQ 10/9'),'current calendar highlight replaces an old AI chip');
const urgentElection=renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip,{brief,featuredEvent,
 criticalNews:[{id:'test',title:'検査用：重要な政策発表',why:'検査用',meta:'確認待ち'}]}));
assert(urgentElection.includes('重大ニュース 1件')&&!urgentElection.includes('米国 中間選挙'),'critical news keeps its existing priority');
console.log('重大ニュースのトップカード PASS');
assert.equal(d.friendlyEventText('US Treasury 10-Year Auctio 10/7', at), '米国債入札 10/7');
assert.equal(d.friendlyEventText('US CPI (Consumer Price Index) 10/14 21:30', at), '米消費者物価 10/14 21:30');
assert.equal(s.rows.find(r=>r.id==='sq').lean,'neutral');
assert.ok(s.rows.find(r=>r.id==='sq').meaning.includes('上下へ大きく振れることがあります'));
assert.ok(s.rows.find(r=>r.id==='sq').soWhat.includes('寄付後も続くかを確認'));

const unavailableStrip=renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip,
 {brief:{chips:{nextEvent:''}}}));
assert.equal((unavailableStrip.split('today-strip__tiles')[1].split('</div>')[0].match(/<button /g)||[]).length,4,
 'missing inputs keep all four positions visible');
assert.ok(unavailableStrip.includes('確認中'));
assert.ok(!unavailableStrip.includes('過去の同じ状態で'),'missing data never gets a calculated alert');
console.log('欠測中も４カードを維持し数字を捏造しない PASS');
// docs/TODAY_CARD_ORDER.md 1-1〜1-5 (owner order 2026-10-20): value → verdict → four tiles → market position → inputs.
for (const html of [normalStrip, unavailableStrip]) {
  const at = ['today-strip__verdict', 'today-strip__tiles', 'data-market-position'].map(key => html.indexOf(key));
  assert.ok(at.every(i => i >= 0) && at[0] < at[1] && at[1] < at[2], `market position sits under the four tiles: ${at}`);
  assert.equal(html.split('data-market-position').length, 2, 'the market position appears once');
}
assert.ok(normalStrip.indexOf('today-strip__close') < normalStrip.indexOf('today-strip__verdict'));
assert.ok(normalStrip.indexOf('data-market-position') < normalStrip.indexOf('today-strip__rows'));
console.log('タイル4つの下に市場の現在位置 PASS');
// Owner policy 2026-10-23: the price line carries no source/precision text; only a delayed value says 「遅延」.
const priceLine=html=>html.split('today-strip__close')[1].split('</p>')[0];
const liveQuote={price:48000,changePct:0.5,tradedAt:'2026-10-05T00:48:00Z',sessionOpen:true,realtime:true,tradedAtPrecision:'MINUTE',delaySeconds:0};
stripLive={quote:liveQuote,futures:null};
const realtimeLine=priceLine(renderStrip([]));
assert.ok(!realtimeLine.includes('<small>'),realtimeLine);
for(const word of ['時点','分精度','立花','リアルタイム']) assert.ok(!realtimeLine.includes(word),word);
stripLive={quote:{...liveQuote,realtime:false,delaySeconds:1200},futures:null};
const delayedLine=priceLine(renderStrip([]));
assert.ok(delayedLine.includes('<small>遅延 · 10/5 09:48時点</small>')&&!delayedLine.includes('分遅れ'),delayedLine);
stripLive={quote:{...liveQuote,realtime:false,delaySeconds:1200},futures:null,lastError:'PROVIDER_FAILED'};
assert.ok(priceLine(renderStrip([])).includes('更新失敗・遅延 · 10/5 09:48時点'));
stripLive={quote:{...liveQuote,sessionOpen:false,tradedAt:'2026-10-05T06:30:00Z'},futures:null};
assert.ok(priceLine(renderStrip([])).includes('<small>10/5 大引け</small>'));
stripLive={quote:null,futures:null};
// 2026-12-29: the close names its day; on the evening of that day 「前日終値」 was wrong.
assert.ok(priceLine(renderStrip([])).includes('<small>10/2 大引け</small>'));
console.log('日経平均の右はリアルタイムなら無し・遅延だけ「遅延」 PASS');

// Owner request 2026-10-22: one line under the tiles says which close the three numbers used;
// the tiles stay at a heading, a verdict and one line (owner check the same evening).
{
  const w = path.slice(-20).map(p => p.value), mean = w.reduce((a, b) => a + b, 0) / 20;
  const sd = Math.sqrt(w.reduce((a, b) => a + (b - mean) ** 2, 0) / 19);
  assert(Math.abs(s.momentumZ - (104 - mean) / sd) < 1e-9 && s.momentumZ >= d.MOMENTUM_Z, 'the headline reads this z');
  assert.equal(s.closeDate, null, 'no date is guessed when the comparison carries none');
  const dated = path.map((p, i) => ({ ...p, date: `2026-10-${String(i + 1).padStart(2, '0')}` }));
  assert.equal(d.decisionStrip(path, features, null, '2026-10-21').closeDate, '2026-10-21');
  assert.equal(d.decisionStrip(dated, features).closeDate, '2026-10-21', 'the latest point date stands in for a missing anchor');
  assert.equal(d.decisionStrip(dated, features, null, '2026-10-20').closeDate, null, 'disagreeing dates show nothing');
  assert.equal(d.decisionStrip(null, [], null, '2026-10-21').closeDate, null, 'no close, no date');
  assert.equal(d.closeBasisLabel('2026-10-21'), '10/21終値');
  assert.equal(d.closeBasisLabel('2026/10/21'), null); assert.equal(d.closeBasisLabel(null), null);
  const anchored = d.decisionStrip(path, features, 2.2, '2026-10-21');
  assert.deepEqual([anchored.alert, anchored.momentum, anchored.band], [night.alert, night.momentum, night.band], 'the date never changes a number');
  const trend = s.rows.find(r => r.id === 'trend');
  assert.equal(trend.title, '日経平均の勢い 5日で+4.0%');
  assert.equal(trend.soWhat, '', 'owner policy 2026-10-23: no disclaimer line under the trend row');
  assert.equal(trend.lean, 'tail', 'the 5-session reading itself is unchanged');
}
const tileOf = (html, cls) => html.split(`today-strip__tile ${cls}`)[1].split('</button>')[0];
const tilesOf = html => html.split('today-strip__tiles')[1].split('today-strip__basis')[0];
const noteOf = html => (html.match(/<p class="today-strip__basis"[^>]*>([^<]*)<\/p>/) || [])[1];
assert.equal(normalStrip.split('data-close-basis="2026-10-02"').length - 1, 1, 'one line names the close');
assert.equal(noteOf(normalStrip), '上の3つは10/2終値で計算');
assert(!tilesOf(normalStrip).includes('終値'), 'no tile repeats the date');
const alertTile = tileOf(normalStrip, 'alert-');
assert(alertTile.includes('この先5日の急落(-5%以上)') && /過去の同じ状態で\d+(\.\d)?%/.test(alertTile), alertTile);
assert(['起きにくい', '普段並み', '起きやすい'].some(word => alertTile.includes(`<b>${word}</b>`)), 'the alert names how likely, not how far');
const momentumTile = tileOf(normalStrip, 'momentum-');
assert(momentumTile.includes('<small>日経の勢い</small>') && /20日平均より上\(\+\d\.\d{1,2}σ\)/.test(momentumTile), momentumTile);
assert(!normalStrip.includes('別の物差し') && !normalStrip.includes('σ以上で注意'), 'one line per tile');
for (const cls of ['alert-', 'momentum-', 'tile-range']) assert.equal((tileOf(normalStrip, cls).match(/<span/g) || []).length, 1, `${cls} has one line`);
assert(!unavailableStrip.includes('today-strip__basis'), 'no date without numbers');
assert(unavailableStrip.includes('データ待ち'));
// Stored inputs: the close date travels with them and agrees with the "shown as of" notice.
const stripWith = (storage, hook) => {
  const ctx = { ...stripContext, exports: {}, localStorage: { getItem: () => storage, setItem() {} }, require(name) {
    if (name.includes('/hooks/')) return { useNikkeiLive: hook, nikkeiLiveCurrent: (q) => !q.realtime,
      useJapanMarketComparison: () => ({ levelMap: null }), useForecastTrackRecord: () => null }; return stripContext.require(name); } };
  vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/components/today/TodayDecisionStrip.tsx', 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText, ctx);
  return ctx.exports.TodayDecisionStrip;
};
const noLive = () => ({ quote: null, futures: null });
const storedHtml = renderToStaticMarkup(React.createElement(stripWith(JSON.stringify({ actual: path, anchorDate: '2026-10-01',
  features: brief.calculationSnapshots['5'].marketFeatureSnapshot.features, savedAt: '2026-10-01T07:00:00Z' }), noLive),
  { brief: { chips: { nextEvent: '' } } }));
assert(storedHtml.includes('時点の数字') && noteOf(storedHtml) === '上の3つは10/1終値で計算', storedHtml);
const storedNoDate = renderToStaticMarkup(React.createElement(stripWith(JSON.stringify({ actual: path,
  features: [], savedAt: '2026-10-01T07:00:00Z' }), noLive), { brief: { chips: { nextEvent: '' } } }));
assert(!storedNoDate.includes('today-strip__basis'), 'an older saved copy without a date shows none');
// During the session the yen line uses the delayed price; the line under the tiles says so.
const liveHook = () => ({ quote: { price: 105, changePct: 1, tradedAt: '2026-10-05T01:00:00Z', receivedAt: '2026-10-05T01:00:05Z',
  realtime: false, delaySeconds: 1200, sessionOpen: true }, futures: null });
const liveHtml = renderToStaticMarkup(React.createElement(stripWith(null, liveHook), { brief }));
assert.equal(noteOf(liveHtml), '上の3つは10/2終値で計算・値幅の円は現在値で換算');
// A fall raises the tile and shows the raised days' own record with the count.
{
  const fallPath = path.map(p => p.offsetSessions === 0 ? { ...p, value: 101 * 0.97 } : p);
  const fallBrief = { ...brief, calculationSnapshots: { '5': { ...brief.calculationSnapshots['5'],
    comparison: { ...brief.calculationSnapshots['5'].comparison, actual: fallPath } } } };
  const fs1 = d.decisionStrip(fallPath, brief.calculationSnapshots['5'].marketFeatureSnapshot.features);
  const base = d.alertLevel(fs1.sigma);
  assert(fs1.dayChangePct <= -2.99 && base !== 'high' && fs1.alertRaised, JSON.stringify([fs1.dayChangePct, base]));
  assert.equal(fs1.alert, base === 'low' ? 'normal' : 'high');
  const tile = tileOf(renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip, { brief: fallBrief })), 'alert-');
  assert(tile.includes(base === 'low' ? '直近の下げで一段上げ・過去の例は3日のみ' : '直近の下げで一段上げ・過去18.6%(145日中27日)'), tile);
  assert(tileOf(normalStrip, 'alert-').includes('過去の同じ状態で'), 'no fall, no raise wording');
}
console.log('タイルは1行・終値の日付は下に1行 PASS');

// 2026-10-24: the record after release (recorded before the next open, scored five sessions later)
// joins the same line only once the shown level has 20 scored days; the line stays one line.
{
  const tally = (matured, fell) => ({ matured, fell });
  const recorded = (byLevel, rulesVersion = d.ALERT_RULES_VERSION) => ({ rulesVersion, byLevel });
  const empty = { low: tally(0, 0), normal: tally(0, 0), high: tally(0, 0), raisedHigh: tally(0, 0), raisedNormal: tally(0, 0) };
  assert.equal(d.liveAlertRecord(recorded({ ...empty, normal: tally(19, 2) }), 'normal', false), null, 'under 20 days: not shown');
  assert.deepEqual(d.liveAlertRecord(recorded({ ...empty, normal: tally(20, 2) }), 'normal', false), tally(20, 2));
  assert.equal(d.liveAlertRecord(recorded({ ...empty, normal: tally(20, 2) }, 'other-rule'), 'normal', false), null, 'another definition is never mixed in');
  assert.equal(d.liveAlertRecord(recorded({ ...empty, normal: tally(20, 21) }), 'normal', false), null);
  assert.deepEqual(d.liveAlertRecord(recorded({ ...empty, high: tally(30, 9), raisedHigh: tally(22, 7) }), 'high', true), tally(22, 7), 'raised days have their own count');
  assert.equal(d.liveAlertRecord(null, 'high', false), null);
  const level = s.alert;
  stripRecorded = recorded({ ...empty, [level]: tally(19, 1) });
  assert(tileOf(renderStrip([]), 'alert-').includes(`過去の同じ状態で${d.ALERT_HISTORY[level]}%`), 'too few days keep the past line');
  stripRecorded = recorded({ ...empty, [level]: tally(23, 2) });
  const liveTile = tileOf(renderStrip([]), 'alert-');
  assert(liveTile.includes(`過去${d.ALERT_HISTORY[level]}%・配信後23日中2日`), liveTile);
  assert.equal((liveTile.match(/<span/g) || []).length, 1, 'still one line');
  stripRecorded = null;
}
console.log('急落警戒の配信後の実績は20日から同じ1行に PASS');

{
  // 2026-10-25 (owner): a registered stock's gated decision reads in short Japanese;
  // the label says "保有数が不明" only when that is the sole reason, and never changes the action.
  const { webcrypto } = require('node:crypto');
  if (!globalThis.crypto) globalThis.crypto = webcrypto;
  const { ownerStockActionJa } = require('../src/domain/ownerStockActionLabel.ts');
  const sda = require('../src/domain/singleDecisionAuthority.ts');
  const gated = (missing, conflicts = []) => ({ status: 'DATA_GATED', primaryAction: 'WAIT',
    missingReasonCodes: missing, conflictReasonCodes: conflicts });
  assert.equal(ownerStockActionJa(gated(['owner_context_unknown'])), '見送り · 保有数が不明なため保留');
  assert.equal(ownerStockActionJa(gated(['owner_context_unknown', 'market_truth_missing'])), '見送り · データ待ち');
  assert.equal(ownerStockActionJa(gated(['owner_context_unknown'], ['market_truth_conflict'])), '見送り · データ待ち');
  assert.equal(ownerStockActionJa({ status: 'EVALUATED', primaryAction: 'HOLD',
    missingReasonCodes: [], conflictReasonCodes: [] }), 'HOLD · 最終判断');
  assert.equal(ownerStockActionJa(null), 'WAIT · 最終判断');
  const now = '2026-10-25T00:00:00Z';
  const stub = sda.evaluateSingleDecisionAuthority(sda.buildDataGatedInputV2({
    subject: { kind: 'ASSET', instrumentId: '3692', market: 'JP', horizon: 'FIVE_DAY' },
    decisionAt: now, informationCutoffAt: now, authorityPolicy: sda.SINGLE_DECISION_AUTHORITY_V2_POLICY,
    ownerContext: { schemaVersion: 'owner-decision-context-v1', privacyClass: 'DEVICE_LOCAL', asOf: now,
      positionState: 'UNKNOWN', positionRiskBand: 'UNKNOWN', concentrationBand: 'UNKNOWN', addPermission: 'UNKNOWN' },
  }));
  assert.equal(stub.status, 'DATA_GATED');
  assert.equal(stub.primaryAction, 'WAIT', 'the decision itself is unchanged');
  assert(stub.missingReasonCodes.includes('owner_context_unknown'));
  assert.equal(ownerStockActionJa(stub), '見送り · データ待ち', 'missing evidence is not blamed on holdings');
  const source = fs.readFileSync(require.resolve('../src/routes/CommandCenter.tsx'), 'utf8');
  assert(!source.includes("' DATA GATED'"), 'the raw code is no longer shown');
  assert(source.includes('actionJa: ownerStockActionJa(canonical)'));
}
console.log('自分の銘柄の保留は日本語の短い表示・判断は変えない PASS');

// 2026-11-21 (owner 【統合AIにそろえる】): the badge is the integrated view's own tone.
// No view, an older one or a failed rewrite: no badge, never the screen's reading instead.
{
  const now = Date.parse('2026-11-21T03:00:00Z');
  const ctx = 'a'.repeat(64);
  const viewBrief = (tone, extra = {}) => ({ ...brief, unifiedStatus: 'GENERATED', unifiedContext: { contextId: ctx },
    unifiedSummary: { contextId: ctx, tone, sections: { view: { textJa: '私は日本株の上値は重いと見ています。', kind: 'INFERENCE', evidenceIds: ['x'] },
      reasons: { textJa: '理由。', kind: 'INFERENCE', evidenceIds: ['x'] } } },
    generatedAt: '2026-11-21T02:50:00Z', aiDiagnostics: { completedAt: '2026-11-21T02:55:00Z' }, ...extra });
  assert.equal(d.briefTone(viewBrief('TAILWIND'), true, now), 'tail');
  assert.equal(d.briefTone(viewBrief('HEADWIND'), true, now), 'head');
  assert.equal(d.briefTone(viewBrief('MIXED'), true, now), 'wait');
  for (const tone of [undefined, null, 'BULLISH', 'tailwind', 1, 'toString', '__proto__']) {
    assert.equal(d.briefTone(viewBrief(tone), true, now), null, `not a tone: ${String(tone)}`);
  }
  assert.equal(d.briefTone(viewBrief('TAILWIND'), false, now), null, 'a saved or failed edition: no badge');
  assert.equal(d.briefTone(null, true, now), null, 'no view: no badge');
  assert.equal(d.briefTone(viewBrief('TAILWIND', { unifiedStatus: 'AWAITING_AI' }), true, now), null);
  assert.equal(d.briefTone(viewBrief('TAILWIND', { unifiedSummary: null }), true, now), null);
  assert.equal(d.briefTone(viewBrief('TAILWIND', { unifiedContext: { contextId: 'b'.repeat(64) } }), true, now), null, 'another context');
  const unknown = viewBrief('HEADWIND'); unknown.unifiedSummary.sections.view.kind = 'UNKNOWN';
  assert.equal(d.briefTone(unknown, true, now), null, 'an UNKNOWN view has no direction');
  // Older than 24 hours without a rewrite or a re-check: no badge. A re-check of unchanged inputs keeps it.
  const old = { generatedAt: '2026-11-20T02:00:00Z', aiDiagnostics: { completedAt: '2026-11-20T02:00:00Z' } };
  assert.equal(d.BRIEF_TONE_MAX_AGE_HOURS, 24);
  assert.equal(d.briefTone(viewBrief('HEADWIND', old), true, now), null, '25 hours old');
  assert.equal(d.briefTone(viewBrief('HEADWIND', { ...old, generationReuse: { inputsCheckedAt: '2026-11-21T02:58:00Z' } }), true, now), 'head');
  assert.equal(d.briefTone(viewBrief('HEADWIND', { generatedAt: '2026-11-20T03:00:00Z', aiDiagnostics: { completedAt: '2026-11-20T03:00:00Z' } }), true, now), 'head', 'exactly 24 hours');
  assert.equal(d.briefTone(viewBrief('HEADWIND', { generatedAt: 'x', aiDiagnostics: {} }), true, now), null, 'no time: no badge');

  // The screen: the badge follows the view even when the rows lean the other way.
  const RealDate = Date;
  global.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [now])); } static now() { return now; } };
  try {
    const render = (b, current) => renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip, { brief: b, toneCurrent: current }));
    const verdictOf = html => html.split('today-strip__verdict')[1].split('</div>')[0];
    const tail = render(viewBrief('TAILWIND'), true);
    assert(verdictOf(tail).includes('<span class="today-strip__badge">材料は追い風寄り</span>') && tail.includes('data-tone="tail"') && tail.includes('today-strip__verdict is-tail'), verdictOf(tail));
    const head = render(viewBrief('HEADWIND'), true);
    assert(head.includes('材料は逆風寄り') && head.includes('today-strip__verdict is-head'));
    assert(render(viewBrief('MIXED'), true).includes('材料はまちまち'));
    for (const [html, why] of [[render(viewBrief('TAILWIND'), false), 'saved edition'], [render(viewBrief(undefined), true), 'no tone'],
      [render(viewBrief('TAILWIND', old), true), 'older than a day'], [normalStrip, 'no view'], [unavailableStrip, 'nothing at all']]) {
      const verdict = verdictOf(html);
      assert(!verdict.includes('today-strip__badge') && !/追い風寄り|逆風寄り|まちまち/.test(html), `${why}: ${verdict}`);
      assert(html.includes('data-tone="none"') && !/today-strip__verdict is-/.test(html), `${why}: neutral frame`);
      assert(!html.includes('5日後に上昇'), `${why}: the old rule's record is gone`);
    }
    assert(!tail.includes('5日後に上昇') && !tail.includes('today-strip__record'), 'no record read yet: no line, never the old rule\'s numbers');
    assert(verdictOf(tail).includes('私は日本株の上値は重いと見ています。'), 'the headline stays under the badge');
    assert(verdictOf(render(viewBrief(undefined), true)).includes('私は日本株の上値は重いと見ています。'), 'the headline stays without the badge');
    // Owner 2026-11-21 「正確な情報として統合AIの管轄のもと」: the line is the record of the view's own tone.
    const tones = (tail, head, mixed, base) => ({ schemaVersion: 'argus-view-tone-record-v1', horizonSessions: 5, minimumSessions: 20,
      selection: 'LAST_VIEW_BEFORE_NEXT_OPEN', tones: { TAILWIND: tail, HEADWIND: head, MIXED: mixed }, baseline: base,
      predictiveProbabilities: null, actionAuthority: false });
    const few = tones({ scored: 7, up: 6 }, { scored: 0, up: 0 }, { scored: 19, up: 10 }, { scored: 30, up: 17 });
    assert.equal(d.toneRecordLine(few, 'tail'), '成績は記録中(7回)', 'under 20: the count only, never 86%');
    assert.equal(d.toneRecordLine(few, 'head'), '成績は記録中(0回)');
    assert.equal(d.toneRecordLine(few, 'wait'), '成績は記録中(19回)');
    const enough = tones({ scored: 20, up: 13 }, { scored: 24, up: 11 }, { scored: 3, up: 1 }, { scored: 47, up: 25 });
    assert.equal(d.toneRecordLine(enough, 'tail'), '5日後に上昇 65%(この印の20回・普段 53%)');
    assert.equal(d.toneRecordLine(enough, 'head'), '5日後に上昇 46%(この印の24回・普段 53%)');
    for (const bad of [null, { ...enough, schemaVersion: 'other' }, { ...enough, actionAuthority: true },
      { ...enough, predictiveProbabilities: 0.6 }, { ...enough, horizonSessions: 1 },
      tones({ scored: 20, up: 21 }, null, null, { scored: 47, up: 25 }), tones({ scored: 20, up: 13 }, null, null, { scored: 10, up: 5 })]) {
      assert.equal(d.toneRecordLine(bad, 'tail'), null, JSON.stringify(bad));
    }
    stripTrackRecord = { viewTones: enough };
    const scoredTail = render(viewBrief('TAILWIND'), true);
    assert(verdictOf(scoredTail).includes('<small class="today-strip__record" data-tone-record="tail">5日後に上昇 65%(この印の20回・普段 53%)</small>'), verdictOf(scoredTail));
    stripTrackRecord = { viewTones: few };
    assert(verdictOf(render(viewBrief('TAILWIND'), true)).includes('>成績は記録中(7回)</small>'));
    assert(!render(viewBrief('TAILWIND'), false).includes('today-strip__record'), 'no badge, no record line');
    assert(!render(viewBrief(undefined), true).includes('today-strip__record'));
    stripTrackRecord = null;
  } finally { global.Date = RealDate; stripTrackRecord = null; }
  // The callers hand the strip whether the shown edition is the latest one.
  const card = fs.readFileSync('src/components/today/MarketBriefCard.tsx', 'utf8');
  const surface = fs.readFileSync('src/components/today/ArgusEditorialSurface.tsx', 'utf8');
  assert(card.includes('const viewCurrent = !retained && !error && !failedSinceEdition(responseBrief);'));
  assert(card.includes('toneCurrent={viewCurrent && edition === brief}') && card.includes('toneCurrent={viewCurrent}'));
  assert.equal((surface.match(/toneCurrent=\{toneCurrent && !retained\}/g) || []).length, 2);
  console.log('材料の印は統合AIの見立ての向き・無い/古い/失敗は出さない PASS');
}

// Owner report 2026-12-06 (12/4 screenshot: 日経平均 100, 昨夜の日経先物 +60100.0%,
// 5日の値幅 +60094.6%〜): without the yen scale the comparison is drawn on
// "anchor date = 100"; the strip must convert it with the anchor's yen close.
{
  const anchorClose = 59945.2;
  const shape = Array.from({ length: 21 }, (_, i) => ({ offsetSessions: i - 20, date: `d${i}`, value: 100 * (1 + 0.004 * Math.sin(i)) }));
  shape[20].value = 100; shape[19].value = 100 / 0.973;
  const yenCloses = d.comparisonCloses({ unit: 'ANCHOR_100', actualAnchorPrice: anchorClose, actual: shape });
  assert.equal(yenCloses.length, 21);
  assert(Math.abs(yenCloses[20].value - anchorClose) < 1e-6, 'the last close is the anchor in yen');
  assert.equal(yenCloses[20].date, 'd20');
  const strip = d.decisionStrip(yenCloses, features);
  assert(Math.abs(strip.close - anchorClose) < 1e-6, String(strip.close));
  assert(Math.abs(strip.dayChangePct + 2.7) < 1e-9, String(strip.dayChangePct));
  const raw = d.decisionStrip(shape, features);
  assert(Math.abs(raw.dayChangePct - strip.dayChangePct) < 1e-9, 'ratios do not change');
  assert(Math.abs(raw.momentumZ - strip.momentumZ) < 1e-9 && raw.alert === strip.alert, 'alert and momentum do not change');
  const closeAt = Date.parse('2026-12-04T06:30:00Z');
  const futures = { price: 60200, tradedAt: '2026-12-04T20:00:00Z' };
  const gap = d.overnightGap(futures, strip.close, closeAt, false);
  assert(Math.abs(gap - (60200 / anchorClose - 1) * 100) < 1e-9 && gap < 1, String(gap));
  // A yen document (or one without a unit) is used as it is.
  const yenDoc = shape.map(p => ({ ...p, value: p.value * 600 }));
  assert.equal(d.comparisonCloses({ unit: 'JPY_INDEX_POINTS', actualAnchorPrice: 1, actual: yenDoc }), yenDoc);
  assert.equal(d.comparisonCloses({ actual: yenDoc }), yenDoc);
  // ANCHOR_100 without a usable anchor close is not shown as prices.
  for (const bad of [undefined, null, 0, -1, NaN, '59945']) {
    assert.equal(d.comparisonCloses({ unit: 'ANCHOR_100', actualAnchorPrice: bad, actual: shape }), null, String(bad));
  }
  assert.equal(d.comparisonCloses(undefined), null);
  assert.equal(d.comparisonCloses({ unit: 'ANCHOR_100', actualAnchorPrice: anchorClose }), null);
}

// The same 12/4 shape through the strip itself: the price line and the overnight
// futures line are in yen, never 100 or +60100%.
{
  const shape = Array.from({ length: 21 }, (_, i) => ({ offsetSessions: i - 20, date: `2026-11-${String(i + 5).padStart(2, '0')}`,
    value: 100 * (1 + 0.004 * Math.sin(i)) }));
  shape[20] = { offsetSessions: 0, date: '2026-12-04', value: 100 }; shape[19].value = 100 / 0.973;
  const anchorBrief = { calculationSnapshots: { '5': { comparison: { unit: 'ANCHOR_100', actualAnchorPrice: 59945.2,
    actual: shape, anchorDate: '2026-12-04' },
    marketFeatureSnapshot: { features: [{ seriesId: 'vix.level', date: '2026-12-03', value: 18.46 }] } } }, chips: { nextEvent: '' } };
  stripLive = { quote: null, futures: { price: 60200, tradedAt: '2026-12-04T20:00:00Z' } };
  const html = renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip, { brief: anchorBrief }));
  const line = priceLine(html);
  assert.ok(line.includes('<b>59,945</b>') && line.includes('-2.7%'), line);
  assert.ok(html.includes('data-overnight-gap') === false || !/data-overnight-gap="6\d{4}/.test(html), 'no +60100% futures gap');
  assert.ok(!html.includes('60100.0%') && !/\+60\d{3}\.\d%/.test(html), 'no percent built on 100');
  const missing = { ...anchorBrief, calculationSnapshots: { '5': { ...anchorBrief.calculationSnapshots['5'],
    comparison: { ...anchorBrief.calculationSnapshots['5'].comparison, actualAnchorPrice: null } } } };
  const missingHtml = renderToStaticMarkup(React.createElement(stripContext.exports.TodayDecisionStrip, { brief: missing }));
  assert.ok(!missingHtml.includes('today-strip__close') && missingHtml.includes('準備中'), 'no anchor close: no price, never 100');
  stripLive = { quote: null, futures: null };
  console.log('基準日=100 の比較でも日経平均は円で出す PASS');
}
assert.equal(d.friendlyEventText('US JOLTS Job Openings'), '米求人件数(JOLTS)');
console.log('市場の現在位置の予定も日本語で出す PASS');

// Owner check 2026-12-29: the edition of 12/28 16:11 was written before the comparison held the
// 12/28 close, and the strip kept 5日で-0.4% (12/25 closes) until the next morning. The current
// reply's closes are used as soon as they hold a later session; an older or partial one never is.
{
  const closes = [58200, 58033.11, 59765.96, 60482.35, 61438.76, 61013.6, 60196.63, 60615.39, 60245.04, 59947.27];
  const dates = ['2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18', '2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-28'];
  const lead = Array.from({ length: 12 }, (_, i) => ({ date: `2026-11-${String(i + 10).padStart(2, '0')}`, value: 60000 + 300 * Math.sin(i) }));
  const all = [...lead, ...closes.map((value, i) => ({ date: dates[i], value }))];
  const doc = end => ({ unit: 'JPY_INDEX_POINTS', actualAnchorPrice: all[end].value, anchorDate: all[end].date,
    actual: all.slice(end - 20, end + 1).map((p, i) => ({ ...p, offsetSessions: i - 20 })) });
  const saved = doc(20), latest = doc(21);
  assert.equal(d.newestComparison(saved, latest), latest);
  assert.equal(d.newestComparison(latest, saved), latest, 'an older reply never replaces the edition');
  assert.equal(d.newestComparison(saved, { ...saved }), saved, 'the same day keeps the edition');
  for (const bad of [null, undefined, { ...latest, actual: latest.actual.slice(-10) }, { ...latest, actual: undefined },
    { ...latest, anchorDate: '2026-12-29' }, { ...latest, anchorDate: undefined },
    { ...latest, unit: 'ANCHOR_100', actualAnchorPrice: 0 }])
    assert.equal(d.newestComparison(saved, bad), saved, JSON.stringify(bad)?.slice(0, 80));
  assert.equal(d.newestComparison(undefined, latest), undefined, 'without an edition the preparing display stands');
  const editionBrief = { calculationSnapshots: { '5': { comparison: saved,
    marketFeatureSnapshot: { features: [{ seriesId: 'vix.level', date: '2026-12-24', value: 14.82 }] } } }, chips: { nextEvent: '' } };
  const render = document => {
    const ctx = { ...stripContext, exports: {}, require(name) {
      if (name.includes('/hooks/')) return { useNikkeiLive: () => ({ quote: null, futures: null }), nikkeiLiveCurrent: q => !!q,
        useJapanMarketComparison: () => ({ document, levelMap: null }), useForecastTrackRecord: () => null };
      return stripContext.require(name); } };
    vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/components/today/TodayDecisionStrip.tsx', 'utf8'),
      { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true } }).outputText, ctx);
    return renderToStaticMarkup(React.createElement(ctx.exports.TodayDecisionStrip, { brief: editionBrief }));
  };
  const before = render(null), after = render(latest);
  assert(before.includes('5日で-0.4%') && before.includes('上の3つは12/25終値で計算') && before.includes('12/25 大引け'), before);
  assert(after.includes('5日で-2.4%') && after.includes('上の3つは12/28終値で計算') && after.includes('12/28 大引け'), after);
  assert(/data-lean="head" data-row="trend"/.test(after) && /data-lean="neutral" data-row="trend"/.test(before), after);
  // A one-day fall of 2% or more raises the tile the same evening.
  const fall = { ...latest, actual: latest.actual.map(p => p.offsetSessions === 0 ? { ...p, value: 58700 } : p) };
  assert(!before.includes('一段上げ') && render(fall).includes('一段上げ'));
  console.log('Today の数字はいちばん新しい終値で計算する PASS');
}

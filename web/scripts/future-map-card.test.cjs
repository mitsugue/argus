// FUTURE MAP: three boxes, the table with the seven tags, the current row,
// the emphasised row, four rows first and the "show all" button, no names.
const assert = require('node:assert/strict'), path = require('node:path'), esbuild = require('esbuild'), Module = require('node:module');
const React = require('react'), { renderToStaticMarkup } = require('react-dom/server');
const entry = path.resolve('src/components/today/FutureMapCard.tsx');
const code = esbuild.buildSync({ entryPoints: [entry], bundle: true, write: false, platform: 'node', format: 'cjs',
  jsx: 'automatic', external: ['react', 'react-dom', 'react/jsx-runtime'], loader: { '.css': 'empty' },
  define: { 'import.meta.env': JSON.stringify({ VITE_ARGUS_BACKEND_URL: '' }) }, logLevel: 'silent' }).outputFiles[0].text;
const mod = new Module(entry, module); mod.filename = entry; mod.paths = module.paths; mod._compile(code, entry);
const { FutureMapView, futureMapUpdateAge } = mod.exports;
const tone = { '売り時': 'red', '急落': 'red', '下落': 'red', '戻り': 'amber', '注意': 'amber', '底': 'green', '大底': 'green', '―': 'grey' };
const row = (id, periodLabel, view, tag, extra = {}) => ({ id, periodLabel, start: '2026-10-01', end: '2026-10-10', view,
  reason: null, alt: null, level: null, tag, tone: tone[tag], agree: 1, emphasis: false, changed: false, result: null,
  isNow: false, past: false, ...extra });
const doc = { schemaVersion: 'argus-future-map-public-v1', updatedAt: '2026-10-04T21:00:00+09:00', today: '2026-10-04',
  status: { position: '天井圏', nextAlert: { date: '2026-10-14', label: '米CPI' }, nextBottom: { date: '2026-10-30', label: '10/30ごろ' } },
  rows: [row('a', '10/1〜10/10', '天井。上がっても7万円前後まで', '売り時', { isNow: true, agree: 2, level: { low: 69700, high: 72000 } }),
    row('b', '10/14前後', '米CPIで急落の恐れ', '急落'),
    row('c', '10月中旬〜', '下げ相場に入る', '下落', { reason: 'AI投資の反動' }),
    row('d', '10/19ごろ', '一時的な戻り', '戻り', { level: { low: 65500, high: 65500 } }),
    row('e', '11/3', '中間選挙。結果しだいで急落', '急落', { alt: '選挙後は上がる' }),
    row('f', '12/25前後', 'クリスマスが底', '大底', { emphasis: true }),
    row('g', '1月〜', '見立てなし', '―', { agree: 0 })],
  record: { scored: 0, reached: 0 }, argusValidated: false, actionAuthority: false };
const NOW = Date.parse('2026-10-04T12:01:00Z');
const html = renderToStaticMarkup(React.createElement(FutureMapView, { doc, nowMs: NOW }));
assert.ok(html.includes('FUTURE MAP') && html.includes('外部の見立て') && !html.includes('未検証') && html.includes('10/4更新'));
assert.ok(html.includes('いまの位置') && html.includes('天井圏') && html.includes('10/14 米CPI') && html.includes('10/30ごろ'));
assert.ok(html.includes('いまここ') && html.includes('●●') && html.includes('69,700〜72,000'));
assert.ok(html.includes('AI投資の反動') && html.includes('別の見方: 選挙後は上がる') === false, 'only four rows at first');
assert.ok(html.includes('すべて表示（残り3件・12/25前後 クリスマスが底まで）'));
assert.ok(html.includes('答え合わせ: 0件（まだ成績なし）') && html.includes('●＝同じ見立ての数'));
for (const word of ['src_a', 'src_b', 'BUY', '確率']) assert.ok(!html.includes(word), word);
assert.equal(renderToStaticMarkup(React.createElement(FutureMapView, { doc: null })), '');
const scored = renderToStaticMarkup(React.createElement(FutureMapView, { doc: { ...doc, record: { scored: 3, reached: 2 } }, nowMs: NOW }));
assert.ok(scored.includes('答え合わせ: 3件中2件到達（件数不足）'));
const at = stamp => Date.parse(stamp);
assert.deepEqual(futureMapUpdateAge(doc.updatedAt, at('2026-10-05T11:59:59Z')),
  { days: 0, warning: false, label: '24時間以内の更新' });
assert.deepEqual(futureMapUpdateAge(doc.updatedAt, at('2026-10-06T11:59:59Z')),
  { days: 1, warning: false, label: '1日前の更新' });
assert.deepEqual(futureMapUpdateAge(doc.updatedAt, at('2026-10-06T12:00:00Z')),
  { days: 2, warning: true, label: 'データ未更新 ・ 最終更新 10/4' });
for (const stamp of ['', 'not-a-time', '2026-10-04T21:00:00', '2026-10-08T12:00:00Z',
  '2026-02-30T12:00:00Z', '2026-10-04T24:00:00Z', '2026-10-04T12:00:00+24:00']) {
  assert.deepEqual(futureMapUpdateAge(stamp, at('2026-10-07T12:00:00Z')),
    { days: null, warning: true, label: '更新日時不明' });
}
const stale = renderToStaticMarkup(React.createElement(FutureMapView,
  { doc, nowMs: at('2026-10-07T12:00:00Z') }));
assert.ok(stale.includes('データ未更新 ・ 最終更新 10/4') && stale.includes('fm-age is-warning') && !stale.includes('10/4更新'));
assert.ok(stale.includes('69,700〜72,000') && stale.includes('いまここ'), 'stale warning preserves saved view');
const fresh = renderToStaticMarkup(React.createElement(FutureMapView,
  { doc, nowMs: at('2026-10-04T12:01:00Z') }));
assert.ok(!fresh.includes('24時間以内の更新') && !fresh.includes('fm-age'), 'a fresh table says nothing about its age (owner 2026-10-23)');
console.log('Future map card: exact age threshold, unknown clock, saved table preservation PASS');

const utcMidnight = renderToStaticMarkup(React.createElement(FutureMapView,
  { doc: { ...doc, updatedAt: '2026-10-04T16:00:00Z' }, nowMs: at('2026-10-05T00:00:00Z') }));
assert.ok(utcMidnight.includes('10/5更新'), 'source update date uses Japan time');
const malformed = renderToStaticMarkup(React.createElement(FutureMapView,
  { doc: { ...doc, updatedAt: '2026-02-30T12:00:00Z' }, nowMs: at('2026-10-05T00:00:00Z') }));
assert.ok(malformed.includes('更新日時不明') && !malformed.includes('NaN'),
  'invalid calendar date is unknown, while saved forecasts remain visible');

// 2026-10-23: the server picks the first rows (not ended, from "いまここ") and
// the long views; ended rows and the rest stay behind "show all".
const marked = { ...doc, today: '2026-10-23',
  rows: [row('p1', '10/14〜10/20', '終わった行', '注意', { past: true }),
    row('p2', '10月中旬〜', '続いている行', '下落'),
    row('L1', '今後1年', '長い見方その1', '注意', { long: true }),
    row('n1', '10/19〜10/30', '今の行', '下落', { isNow: true }),
    row('L2', '年末まで', '長い見方その2', '注意', { long: true }),
    row('n2', '10/27〜28', '次の行', '注意'), row('n3', '10/30ごろ', '底の行', '底'),
    row('n4', '11/3', '四つ目の行', '急落'), row('n5', '11/8〜11/12', '五つ目の行', '戻り'),
    row('f', '12/25前後', 'クリスマスが底', '大底', { emphasis: true })],
  leadIds: ['n1', 'n2', 'n3', 'n4'], outlookIds: ['L2', 'L1'] };
const first = renderToStaticMarkup(React.createElement(FutureMapView, { doc: marked, nowMs: at('2026-10-23T01:00:00Z') }));
const tableRows = [...first.matchAll(/<tr class="fm-row[^"]*" data-row="([^"]+)"/g)].map(m => m[1]);
assert.deepEqual(tableRows, ['n1', 'n2', 'n3', 'n4'], 'the first rows are the four marked rows from いまここ');
assert.ok(!first.includes('終わった行') && !first.includes('続いている行') && !first.includes('五つ目の行'));
const longLine = /<p class="fm-long"[^>]*>(.*?)<\/p>/.exec(first);
assert.ok(longLine && longLine[1].includes('長い目の見方'), 'one line of long views under the rows');
assert.ok(longLine[1].indexOf('年末まで 長い見方その2') < longLine[1].indexOf('今後1年 長い見方その1'));
assert.ok(first.includes('すべて表示（残り4件・12/25前後 クリスマスが底まで）'));
assert.ok(first.indexOf('いまここ') < first.indexOf('次の行'));
// No first rows (only a long period contains today): no empty table, the long view carries いまここ.
const onlyLong = renderToStaticMarkup(React.createElement(FutureMapView, { doc: { ...marked,
  rows: [row('L1', '今後1年', '長い見方その1', '注意', { long: true, isNow: true })], leadIds: [], outlookIds: ['L1'] },
  nowMs: at('2026-10-23T01:00:00Z') }));
assert.ok(!onlyLong.includes('<table') && onlyLong.includes('今後1年 長い見方その1') && onlyLong.includes('いまここ')
  && !onlyLong.includes('すべて表示'));
console.log('Future map card: first rows from いまここ, ended rows hidden, long views in one line PASS');

// 2026-12-24: no priced point from today on -> one line with the last point's day; the chart is untouched.
const point = (id, start, end) => row(id, '点', '谷', '底', { start, end, level: { low: 56900, high: 56900 } });
const pointsHtml = (today, rows) => renderToStaticMarkup(React.createElement(FutureMapView,
  { doc: { ...doc, today, rows }, nowMs: at('2026-12-24T01:00:00Z') }));
const ended = [point('fm-line-y-1', '2026-12-06', '2026-12-12'), point('fm-line-y-2', '2026-12-13', '2026-12-19'), row('t', '1月', '文字だけ', '注意')];
assert.ok(pointsHtml('2026-12-24', ended).includes('この先の値段の点はなし（最後は 12/16）'));
assert.ok(!pointsHtml('2026-12-16', ended).includes('この先の値段の点はなし'), 'a point on today still counts');
assert.ok(!pointsHtml('2026-12-24', [...ended, point('fm-line-y-3', '2026-12-28', '2027-01-03')]).includes('この先の値段の点はなし'));
assert.ok(pointsHtml('2026-12-24', [ended[2]]).includes('この先の値段の点はなし</p>'));
assert.ok(!html.includes('この先の値段の点はなし'));
console.log('Future map card: no-future-points line PASS');

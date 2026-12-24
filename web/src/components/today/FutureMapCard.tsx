import React, { useEffect, useState } from 'react';
import { FUTURE_MAP_POLL_MS, useFutureMap, type FutureMapDoc, type FutureMapRow } from '../../hooks/useFutureMap';
import './FutureMapCard.css';

// FUTURE MAP (owner-approved 2026-10-04): a table of external views of the
// coming weeks, not ARGUS's judgment. No probability, no trading decision.
const md = (iso: string) => { const [, m, d] = iso.split('-'); return `${Number(m)}/${Number(d)}`; };
const yen = (v: number) => Math.round(v).toLocaleString('ja-JP');
const levelText = (row: FutureMapRow) => !row.level ? '―'
  : row.level.low === row.level.high ? yen(row.level.low) : `${yen(row.level.low)}〜${yen(row.level.high)}`;
const RESULT_JA = { reached: '到達', missed: '外れ' } as const;
const SCORE_WAIT_JA: Record<string, string> = { LATE_REGISTRATION: '成績対象外',
  PRICES_INCOMPLETE: '価格待ち', DIRECTION_NOT_DEFINED: '採点なし' };

function sourceUpdateTimestamp(updatedAt: string) {
  const parts = typeof updatedAt === 'string'
    ? /^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?(?:Z|([+-])(\d{2}):(\d{2}))$/.exec(updatedAt) : null;
  if (!parts || Number(parts[2]) > 23 || Number(parts[3]) > 59 || Number(parts[4]) > 59
    || Number(parts[6] ?? 0) > 23 || Number(parts[7] ?? 0) > 59) return NaN;
  const day = Date.parse(`${parts[1]}T00:00:00Z`);
  if (!Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== parts[1]) return NaN;
  return Date.parse(updatedAt);
}

const jstMonthDay = (stamp: number) => new Date(stamp).toLocaleDateString('ja-JP',
  { timeZone: 'Asia/Tokyo', month: 'numeric', day: 'numeric' });

/** Source update age, never the time this browser fetched the table. The research
 *  side stamps updatedAt on every successful run, so two days without a stamp
 *  means the data was not updated. */
export function futureMapUpdateAge(updatedAt: string, nowMs: number) {
  const stamp = sourceUpdateTimestamp(updatedAt);
  if (!Number.isFinite(stamp) || !Number.isFinite(nowMs) || stamp > nowMs) {
    return { days: null, warning: true, label: '更新日時不明' };
  }
  const days = Math.floor((nowMs - stamp) / 86_400_000);
  return { days, warning: days >= 2,
    label: days >= 2 ? `データ未更新 ・ 最終更新 ${jstMonthDay(stamp)}`
      : days === 0 ? '24時間以内の更新' : `${days}日前の更新` };
}

function Row({ row }: { row: FutureMapRow }) {
  return <tr className={`fm-row${row.isNow ? ' is-now' : ''}${row.emphasis ? ' is-emphasis' : ''}${row.past ? ' is-past' : ''}`}
    data-row={row.id} data-tag={row.tag}>
    <td className="fm-period">{row.periodLabel}{row.isNow && <small className="fm-here">いまここ</small>}</td>
    <td className="fm-view">
      <span>{row.view}</span>{row.agree > 0 && <span className="fm-agree" aria-label={`同じ見立て ${row.agree}`}>{'●'.repeat(row.agree)}</span>}
      {row.changed && <small className="fm-changed">変</small>}
      {row.result && <small className={`fm-result is-${row.result}`}>{RESULT_JA[row.result]}</small>}
      {!row.result && row.scoringStatus && SCORE_WAIT_JA[row.scoringStatus] && <small className="fm-sub">{SCORE_WAIT_JA[row.scoringStatus]}</small>}
      {row.reason && <small className="fm-sub">{row.reason}</small>}
      {row.alt && <small className="fm-sub">別の見方: {row.alt}</small>}
    </td>
    <td className="fm-level">{levelText(row)}</td>
    <td className="fm-tagcell"><span className={`fm-tag tone-${row.tone}`}>{row.tag}</span></td>
  </tr>;
}

/** The first rows and the long views as the server marked them (2026-10-23):
 *  rows not yet ended from "いまここ", long periods apart. A table from an older
 *  server without the marks keeps the former four rows from "いまここ". */
export function firstRows(doc: FutureMapDoc): { lead: FutureMapRow[]; outlook: FutureMapRow[] } {
  const byId = new Map(doc.rows.map(r => [r.id, r] as const));
  const pick = (ids: string[]) => ids.map(id => byId.get(id)).filter((r): r is FutureMapRow => !!r);
  if (Array.isArray(doc.leadIds) && Array.isArray(doc.outlookIds)) {
    return { lead: pick(doc.leadIds), outlook: pick(doc.outlookIds) };
  }
  const nowIndex = Math.max(0, doc.rows.findIndex(r => r.isNow));
  return { lead: doc.rows.slice(nowIndex, nowIndex + 4), outlook: [] };
}

/** 値段の点は時期の真ん中の日に置く(チャートと同じ)。今日から先の点が1つも無い時だけ、
 *  最後の点の日を一行で出す(2026-12-24 あなた・チャートは変えない)。 */
export function noFuturePoints(doc: FutureMapDoc): string | null {
  const days = doc.rows.filter(r => r.level)
    .map(r => new Date((Date.parse(r.start) + Date.parse(r.end)) / 2).toISOString().slice(0, 10)).sort();
  const last = days.at(-1);
  if (!last) return 'この先の値段の点はなし';
  return last >= doc.today ? null : `この先の値段の点はなし（最後は ${md(last)}）`;
}

export function FutureMapView({ doc, nowMs }: { doc: FutureMapDoc | null; nowMs?: number }) {
  const [open, setOpen] = useState(false);
  const [clock, setClock] = useState(() => Date.now());
  useEffect(() => {
    const tick = () => { if (document.visibilityState === 'visible') setClock(Date.now()); };
    const timer = window.setInterval(tick, FUTURE_MAP_POLL_MS);
    document.addEventListener('visibilitychange', tick);
    return () => { window.clearInterval(timer); document.removeEventListener('visibilitychange', tick); };
  }, []);
  if (!doc || !doc.rows.length) return null;
  const age = futureMapUpdateAge(doc.updatedAt, nowMs ?? clock);
  const updatedStamp = sourceUpdateTimestamp(doc.updatedAt);
  const updateDate = Number.isFinite(updatedStamp) ? jstMonthDay(updatedStamp) : '―';
  const { lead, outlook } = firstRows(doc);
  const shown = open ? doc.rows : lead;
  const hidden = doc.rows.length - lead.length - outlook.length;
  const goal = [...doc.rows].reverse().find(r => r.emphasis);
  const { position, nextAlert, nextBottom } = doc.status;
  const noPoints = noFuturePoints(doc);
  return <section className="fm-card card" aria-label="FUTURE MAP" data-argus-contract="future-map-v1">
    <div className="fm-head"><b>FUTURE MAP</b>
      <span>外部の見立て{age.warning ? '' : ` ・ ${updateDate}更新`}</span>
      {age.warning && <span className="fm-age is-warning" role="status">{age.label}</span>}</div>
    <div className="fm-boxes">
      <div className="fm-box tone-red"><small>いまの位置</small><b>{position}</b></div>
      <div className="fm-box tone-amber"><small>次の警戒日</small><b>{md(nextAlert.date)} {nextAlert.label}</b></div>
      <div className="fm-box tone-green"><small>次の買い場</small><b>{nextBottom.label}</b></div>
    </div>
    {shown.length > 0 && <table className="fm-table">
      <thead><tr><th>時期</th><th>見立て</th><th>目安(円)</th><th>警戒</th></tr></thead>
      <tbody>{shown.map(row => <Row key={row.id} row={row} />)}</tbody>
    </table>}
    {!open && outlook.length > 0 && <p className="fm-long" data-argus-contract="future-map-long-view">
      <b>長い目の見方</b>{outlook.map(row => <span key={row.id} data-row={row.id}>
        {row.periodLabel} {row.view}{row.isNow && <small className="fm-here">いまここ</small>}</span>)}</p>}
    {hidden > 0 && <button type="button" className="fm-more" aria-expanded={open} onClick={() => setOpen(v => !v)}>
      {open ? '閉じる' : `すべて表示（残り${hidden}件${goal ? `・${goal.periodLabel} ${goal.view.split('。')[0]}まで` : ''}）`}</button>}
    {noPoints && <p className="fm-foot" data-argus-contract="future-map-no-future-points">{noPoints}</p>}
    <p className="fm-foot">●＝同じ見立ての数 ・ {doc.record.scored > 0
      ? `答え合わせ: ${doc.record.scored}件中${doc.record.reached}件到達${doc.record.scored < 10 ? '（件数不足）' : ''}` : '答え合わせ: 0件（まだ成績なし）'}</p>
    {doc.scoring?.status === 'FAILED' && <p role="status" className="fm-foot">答え合わせ: 更新失敗・前回分</p>}
  </section>;
}

export function FutureMapCard() {
  return <FutureMapView doc={useFutureMap()} />;
}

/**
 * Plain-language decision strip for the Today page (owner request 2026-10-02:
 * fewer words, a coloured conclusion, numbers that matter for multi-day
 * Nikkei ETF trades, and "so what" next to every input).
 *
 * Everything here is deterministic arithmetic on values the brief already
 * carries. Directions are the conventional reading of each input, not a
 * validated forecast; only the drop alert and the expected range were checked
 * out of sample (2003-2014 design, 2015-2026 report; see docs below).
 */
import { eventTitleJa } from '../domain/eventTitleJa';
import type { ComparisonPoint } from '../types/japanMarketComparison';
import type { MarketBrief } from './marketBrief';

export type Lean = 'tail' | 'head' | 'soft-head' | 'neutral';
export interface FeatureRow { seriesId: string; date: string; value: number }
export interface MaterialRow { id: string; lean: Lean; title: string; meaning: string;
  what: string; now: string; soWhat: string }
export interface DecisionStrip {
  close: number | null; dayChangePct: number | null; fiveDayChangePct: number | null;
  sigma: number | null; alert: 'low' | 'normal' | 'high' | null;
  /** True when a recent fall moved the alert up one step from the volatility level (owner decision 2026-10-22). */
  alertRaised: boolean;
  band: { lower: number; upper: number } | null;
  momentum: 'strong' | 'normal' | 'weak' | null;
  /** The yardstick behind `momentum`: the latest close against the last 20 closes, in standard deviations. */
  momentumZ: number | null;
  /** The session date of the latest close the drop alert, momentum and band were computed from (YYYY-MM-DD). */
  closeDate: string | null;
  rows: MaterialRow[];
  overnightGapPct: number | null;
}

/** Drop-alert cut points and the 80% band multipliers fitted on 2003-2014 only;
 *  81% of 2015-2026 outcomes fell inside the band. */
export const ALERT_LOW_BELOW = 0.1473;
export const ALERT_HIGH_FROM = 0.2608;
/**
 * Owner decision 2026-10-22: a close at -2% or lower on the day, or -5% or lower
 * over 5 sessions, moves the volatility level up one step (low→normal, normal→high).
 * The rule was fixed once before measuring and not tuned. Out of sample 2015-01 to
 * 2026-10-15 (n=2878, 56 separate falls), the share of days followed by a low at
 * -5% or more within the next 5 sessions, for the resulting level: 24/818 2.9%,
 * 136/1592 8.5%, 81/468 17.3% (volatility level alone: 2.9 / 9.4 / 16.7%). Better in
 * both halves, but the block-bootstrap interval of the gain touches zero
 * (research/alert_measure, 2026-10-22). The raised days are shown with their own record.
 */
export const ALERT_RAISE = { dayPct: -2, fiveDayPct: -5 } as const;
export const ALERT_HISTORY = { low: 2.9, normal: 8.5, high: 17.3 } as const;
export const ALERT_RAISED_HISTORY = {
  normal: { pct: 0, hits: 0, days: 3, falls: 0 },
  high: { pct: 18.6, hits: 27, days: 145, falls: 13 },
} as const;
/**
 * 2026-10-24: the server records each close's level before the next open and
 * scores it five sessions later with the same rule (jp_market_drop_alert.py).
 * A level's record after release is shown once it has 20 scored days.
 */
export const ALERT_RULES_VERSION = 'alert-e-forward-2026-10-22';
export const LIVE_ALERT_MINIMUM = 20;
export type LiveAlertTally = { matured: number; fell: number };
export function liveAlertRecord(value: unknown, level: 'low' | 'normal' | 'high', raised: boolean): LiveAlertTally | null {
  const v = value as { rulesVersion?: unknown; byLevel?: Record<string, unknown> } | null | undefined;
  if (!v || v.rulesVersion !== ALERT_RULES_VERSION || !v.byLevel) return null;
  const key = raised && level !== 'low' ? `raised${level[0].toUpperCase()}${level.slice(1)}` : level;
  const row = v.byLevel[key] as LiveAlertTally | undefined;
  if (!row || !Number.isInteger(row.matured) || !Number.isInteger(row.fell) || row.fell < 0 || row.fell > row.matured) return null;
  return row.matured >= LIVE_ALERT_MINIMUM ? row : null;
}
/**
 * Owner decision 2026-11-21 【統合AIにそろえる】: the badge 「材料は追い風寄り・逆風寄り・
 * まちまち」 is the integrated view's own tone (unifiedSummary.tone, written in the
 * same reply as the view). The screen rule that added up the rows' leans and its
 * measured record (2012-2026, no tone beat the base rate) are gone: that record
 * belonged to the rule, not to the view. Without a current view the badge is not
 * shown; the rows' own leans are unchanged.
 */
export type StripTone = 'tail' | 'head' | 'wait';
const TONE_OF_VIEW: Record<string, StripTone> = { TAILWIND: 'tail', HEADWIND: 'head', MIXED: 'wait' };
/**
 * Owner 2026-11-21 「見出しとしてわかりやすいので出して欲しいが 正確な情報として統合AIの管轄のもと
 * 出してほしい」: the line under the badge is the record of the view's own tone
 * (argus_analysis_history.view_tone_record: one session per Nikkei close, the last view
 * saved before the next open, scored on the 5th close once received). Below the
 * server's minimum only the count is shown; nothing when the record is unreadable.
 */
const TONE_KEY: Record<StripTone, string> = { tail: 'TAILWIND', head: 'HEADWIND', wait: 'MIXED' };
const tally = (v: unknown): v is { scored: number; up: number } => {
  const row = v as { scored?: unknown; up?: unknown } | null;
  return !!row && Number.isInteger(row.scored) && Number.isInteger(row.up)
    && (row.up as number) >= 0 && (row.up as number) <= (row.scored as number);
};
export function toneRecordLine(record: unknown, tone: StripTone): string | null {
  const v = record as { schemaVersion?: unknown; horizonSessions?: unknown; minimumSessions?: unknown;
    tones?: Record<string, unknown>; baseline?: unknown; actionAuthority?: unknown; predictiveProbabilities?: unknown } | null;
  if (!v || v.schemaVersion !== 'argus-view-tone-record-v1' || v.horizonSessions !== 5
    || !Number.isInteger(v.minimumSessions) || (v.minimumSessions as number) < 1
    || v.actionAuthority !== false || v.predictiveProbabilities !== null || !v.tones) return null;
  const row = v.tones[TONE_KEY[tone]];
  if (!tally(row)) return null;
  if (row.scored < (v.minimumSessions as number)) return `成績は記録中(${row.scored}回)`;
  const base = v.baseline;
  if (!tally(base) || base.scored < row.scored) return null;
  const pct = (up: number, n: number) => Math.round(up / n * 100);
  return `5日後に上昇 ${pct(row.up, row.scored)}%(この印の${row.scored}回・普段 ${pct(base.up, base.scored)}%)`;
}
/**
 * The view is rewritten or re-confirmed at least once a day at 08:00 JST (trading
 * days 08:00, 12:00, 16:10; other days 08:00, 20:00; argus_brief_schedule.py), and the
 * longest gap is 16:10 to 08:00, about 16 hours. A view not written or re-confirmed
 * for 24 hours has missed an update time, so its tone is not shown.
 */
export const BRIEF_TONE_MAX_AGE_HOURS = 24;
const instantMs = (value: unknown) => typeof value === 'string' ? Date.parse(value) : NaN;
export function briefTone(brief: Pick<MarketBrief, 'unifiedStatus' | 'unifiedSummary' | 'unifiedContext'
  | 'aiDiagnostics' | 'generationReuse' | 'generatedAt'> | null | undefined,
                          current: boolean, now = Date.now()): StripTone | null {
  const summary = brief?.unifiedSummary;
  if (!current || !brief || brief.unifiedStatus !== 'GENERATED' || !summary
    || summary.contextId !== brief.unifiedContext?.contextId || summary.sections?.view?.kind === 'UNKNOWN') return null;
  const tone = typeof summary.tone === 'string' && Object.prototype.hasOwnProperty.call(TONE_OF_VIEW, summary.tone)
    ? TONE_OF_VIEW[summary.tone] : null;
  if (!tone) return null;
  const checked = [brief.aiDiagnostics?.completedAt, brief.generationReuse?.inputsCheckedAt, brief.generatedAt]
    .map(instantMs).filter(Number.isFinite);
  if (!checked.length) return null;
  const age = now - Math.max(...checked);
  return age <= BRIEF_TONE_MAX_AGE_HOURS * 3600_000 ? tone : null;
}
/**
 * Overnight CME Nikkei future against the Tokyo close, 2012-2026 (owner check
 * 2026-10-03, n=3475 nights): share of 5-session moves from that close that
 * went up, and the median move. Both halves (2012-2019, 2020-2026) agree.
 * The next session reflects about 0.9x the gap; shifting the 80% band by the
 * gap kept 84% of outcomes inside after +2% nights (65% without the shift).
 * The former screen tone rule's record was re-measured with this row (weight 2)
 * and the US 10-year row read as neutral; it still did not beat the base rate.
 */
// 2026-10-25 (research step 2, owner: 「もっとも理にかなった方」): the old record
// (+2% night → 86% up five days later) was measured from the previous close, so it
// counted the overnight move itself, which the next open already prices in. Measured
// from the ETF's open (2010-2026, 3,771 nights) no band differs from the usual rate
// beyond chance (+2% or more: 64.5% of 107 against 55.8%). The night says where the
// market opens; it is not a direction for the following days.
export const OVERNIGHT_OPEN_SHARE_PCT = 90;
/** US 10-year 5-session change of +0.15 points or more, 2012-2026 (n=293): up 61% five sessions later. */
export const US10Y_RISE_HISTORY = { upPct: 61, n: 293, baseUpPct: 57 } as const;
/** The momentum headline: the latest close this many standard deviations from the 20-close mean. */
export const MOMENTUM_Z = 1.8;
const BAND_LOWER = 1.278; const BAND_UPPER = 1.371;

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** Annualised volatility of the last 20 session returns of the actual path. */
export function realisedVol20(actual: ComparisonPoint[]): number | null {
  const pts = [...actual].filter(p => finite(p.value) && finite(p.offsetSessions) && p.offsetSessions <= 0)
    .sort((a, b) => a.offsetSessions - b.offsetSessions).slice(-21);
  if (pts.length < 21) return null;
  const r = pts.slice(1).map((p, i) => p.value / pts[i].value - 1);
  const mean = r.reduce((a, b) => a + b, 0) / r.length;
  const variance = r.reduce((a, b) => a + (b - mean) ** 2, 0) / (r.length - 1);
  return Math.sqrt(variance) * Math.sqrt(250);
}

export function alertLevel(sigma: number): 'low' | 'normal' | 'high' {
  return sigma < ALERT_LOW_BELOW ? 'low' : sigma >= ALERT_HIGH_FROM ? 'high' : 'normal';
}

/** The volatility level, one step higher after a recent fall; `raised` says whether the fall moved it. */
export function raisedAlert(sigma: number, dayChangePct: number | null, fiveDayChangePct: number | null) {
  const base = alertLevel(sigma);
  const fell = (dayChangePct !== null && dayChangePct <= ALERT_RAISE.dayPct)
    || (fiveDayChangePct !== null && fiveDayChangePct <= ALERT_RAISE.fiveDayPct);
  const level = fell && base === 'low' ? 'normal' : fell && base === 'normal' ? 'high' : base;
  return { level, raised: level !== base };
}

/** Central 80% band of the 5-session return, in percent. */
export function fiveDayBand(sigma: number) {
  const s5 = sigma * Math.sqrt(5 / 250);
  return { lower: -BAND_LOWER * s5 * 100, upper: BAND_UPPER * s5 * 100 };
}

const oku = (yen: number) => `${Math.round(Math.abs(yen) / 1e8).toLocaleString('ja-JP')}億円`;
const pct = (v: number, digits = 1) => `${v > 0 ? '+' : ''}${v.toFixed(digits)}%`;

/** One row per input the owner can act on; absent inputs are simply left out. */
export function materialRows(features: FeatureRow[], fiveDayChangePct: number | null,
                             overnightGapPct: number | null = null): MaterialRow[] {
  const f = (id: string) => features.find(row => row.seriesId === id && finite(row.value))?.value;
  const rows: MaterialRow[] = [];
  if (overnightGapPct !== null) {
    rows.push({ id: 'futures', lean: 'neutral',
      title: `夜間の日経先物 終値比${pct(overnightGapPct)}`,
      meaning: '寄り付きの水準の手がかり。その後の向きの材料にはなっていません。',
      what: `東京の取引が終わった後、米国の時間帯に取引される日経平均先物(CME)です。翌営業日の寄り付きは、この差のおよそ${OVERNIGHT_OPEN_SHARE_PCT / 10}割をそのまま反映してきました。`,
      now: `前回の終値より${pct(overnightGapPct)}の水準です。`,
      soWhat: Math.abs(overnightGapPct) >= 1
        ? '寄り付きから数えると、同じ程度の夜のあとに5日後に上がっていた割合は普段と区別できません。'
        : '夜間の動きは小さく、次の寄り付きへの影響も小さい状態です。' });
  }
  const foreign = f('foreign_flow.net4w');
  if (foreign !== undefined) rows.push({ id: 'foreign', lean: foreign < 0 ? 'head' : 'tail',
    title: `海外投資家 4週で約${oku(foreign)}の${foreign < 0 ? '売り越し' : '買い越し'}`,
    meaning: foreign < 0 ? '相場を動かす主役が売り側。上値を追う力は弱め。' : '相場を動かす主役が買い側。下値は支えられやすい。',
    what: '日本株の売買の約6〜7割を占める海外投資家が、直近4週で買ったか売ったかの合計です。',
    now: `${foreign < 0 ? '売り' : '買い'}が約${oku(foreign)}上回っています。`,
    soWhat: foreign < 0 ? '大きく買い上がる力は出にくい状態です。' : '押し目で買いが入りやすい状態です。' });
  const us10 = f('rate.us10y_change5');
  // Owner check 2026-10-03: neither a rise nor a fall of the 10-year yield told
  // the Nikkei's 5-session direction, so it is shown without a direction.
  if (us10 !== undefined && Math.abs(us10) >= 0.1) rows.push({ id: 'us10y', lean: 'neutral',
    title: `米国10年金利 5日で${us10 > 0 ? '+' : ''}${us10.toFixed(2)}ポイント`,
    meaning: '過去の成績では、日経の方向の材料になっていません。',
    what: '世界のお金の値段の基準になる米国の長期金利です。利上げの見通しは、より短い期間の金利に表れます。',
    now: `直近5営業日で${us10 > 0 ? '上昇' : '低下'}しています。`,
    soWhat: `5日で+0.15ポイント以上上がった後も、日経が5日後に上がっていたのは${US10Y_RISE_HISTORY.upPct}%(普段${US10Y_RISE_HISTORY.baseUpPct}%)で、逆風とはみなしません。` });
  const m1570 = f('margin1570.ratio');
  if (m1570 !== undefined) rows.push({ id: 'm1570', lean: m1570 >= 1 ? 'soft-head' : 'tail',
    title: `日経レバの信用倍率(制度+一般の合計) ${m1570.toFixed(1)}倍(${m1570 >= 1 ? '買いが多い' : '売りが多い'})`,
    meaning: m1570 >= 1 ? '上がった所で利益確定の売りが出やすい。' : '下がった所で買い戻しが入りやすい。',
    what: '日経平均の2倍型ETF(1570)を、借金で買っている量÷借りて売っている量です。',
    now: `買い残が売り残の${m1570.toFixed(1)}倍です。`,
    soWhat: m1570 >= 1 ? '上昇しても売りに押されやすく、勢いが続きにくい状態です。' : '売り方の買い戻しが上昇の燃料になりうる状態です。' });
  const vixChange = f('vix.change5'); const vix = f('vix.level');
  if (vix !== undefined) rows.push({ id: 'vix', lean: vix >= 25 || (vixChange ?? 0) >= 3 ? 'head' : vix < 15 ? 'tail' : 'neutral',
    title: `米国の恐怖指数(VIX) ${vix.toFixed(1)}${vixChange !== undefined ? `(5日で${vixChange > 0 ? '+' : ''}${vixChange.toFixed(1)})` : ''}`,
    meaning: vix >= 25 ? '市場は大きな値動きを警戒している。' : vix < 15 ? '市場は落ち着いている。' : '警戒はふつうの水準。',
    what: '米国株がこの先どれだけ動くと市場が見込んでいるかを表す指数です。20前後が平常です。',
    now: `${vix.toFixed(1)}です。`,
    soWhat: vix >= 25 ? '日経も大きく振れやすく、持つ量を控えめにする局面です。' : '値動きの大きさはふつうか小さめです。' });
  const fx = f('fx.usdjpy_change5');
  if (fx !== undefined && Math.abs(fx) >= 1) rows.push({ id: 'fx', lean: fx > 0 ? 'tail' : 'head',
    title: `ドル円 5日で${pct(fx)}(${fx > 0 ? '円安' : '円高'})`,
    meaning: fx > 0 ? '輸出企業の利益が増えやすい。' : '輸出企業の利益が目減りしやすい。',
    what: '1ドルが何円かの動きです。日経平均は輸出企業の比重が大きく、円安で上がりやすい傾向があります。',
    now: `${fx > 0 ? '円安' : '円高'}方向に動いています。`, soWhat: fx > 0 ? '日経には追い風です。' : '日経には逆風です。' });
  if (fiveDayChangePct !== null) rows.push({ id: 'trend', lean: fiveDayChangePct >= 1.5 ? 'tail' : fiveDayChangePct <= -1.5 ? 'head' : 'neutral',
    title: `日経平均の勢い 5日で${pct(fiveDayChangePct)}`,
    meaning: fiveDayChangePct >= 1.5 ? '上昇の流れが続いている。' : fiveDayChangePct <= -1.5 ? '下落の流れが続いている。' : '方向感は小さい。',
    what: '直近5営業日の日経平均の騰落率です。',
    // Owner check 2026-10-22: the tile headline reads the 20-close deviation, this row the 5-session change.
    now: `${pct(fiveDayChangePct)}です。`, soWhat: '' });
  const sq = f('event.sq_sessions');
  if (sq !== undefined && sq <= 5) rows.push({ id: 'sq', lean: 'neutral',
    title: `SQ(先物・オプションの清算日)まであと${Math.round(sq)}営業日`,
    meaning: '清算に向けた売買が重なり、前後に株価が上下へ大きく振れることがあります。',
    what: 'SQは満期を迎える先物・オプションの決済に使う価格です。日経平均の構成銘柄の寄付の値段から計算します。通常の月次SQは第2金曜日（休業日は前倒し）。3・6・9・12月は主要な先物とオプションの期限が重なります。',
    now: `あと${Math.round(sq)}営業日です。`, soWhat: '期限が近づくと、先物・オプションの持ち替えや損益を清算する売買が重なります。当日の寄付で大きく動いた場合は、その動きが寄付後も続くかを確認します。' });
  return rows;
}

const isDate = (v: unknown): v is string => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
/**
 * The saved comparison's anchor date is its latest close. The point's own date
 * stands in when the anchor is absent; when the two disagree nothing is shown.
 */
/**
 * The comparison's own closes in yen. When the yen scale (same-session index
 * PER) is unavailable the comparison is drawn on "anchor date = 100"; the
 * strip then multiplies by the anchor's yen close (owner report 2026-12-06:
 * the Today strip showed 日経平均 100 and 昨夜の日経先物 +60100.0% on 12/4).
 * Null when an ANCHOR_100 document carries no usable anchor close.
 */
export function comparisonCloses(comparison: { actual?: unknown; unit?: unknown; actualAnchorPrice?: unknown } | null | undefined): ComparisonPoint[] | null {
  if (!comparison || !Array.isArray(comparison.actual)) return null;
  const actual = comparison.actual as ComparisonPoint[];
  if (comparison.unit !== 'ANCHOR_100') return actual;
  const anchor = comparison.actualAnchorPrice;
  if (!finite(anchor) || anchor <= 0) return null;
  return actual.map(p => ({ ...p, value: finite(p.value) ? p.value * anchor / 100 : p.value }));
}

type StripComparison = { actual?: unknown; anchorDate?: unknown; unit?: unknown; actualAnchorPrice?: unknown };
/**
 * The comparison with the later close. The edition keeps the calculation it was
 * written with, so after the close the strip could stay one session behind until
 * the next morning's edition (owner report 2026-12-29: 5日で-0.4% on 12/25 closes
 * while the 12/28 close made it -2.4%). The saved one stands unless the current
 * reply is complete and its latest close is on a later day.
 */
export function newestComparison<T extends StripComparison>(saved: T | null | undefined, latest: T | null | undefined): T | undefined {
  const savedCloses = comparisonCloses(saved);
  if (!saved || !savedCloses || !isDate(saved.anchorDate)) return saved ?? undefined;
  const closes = comparisonCloses(latest);
  if (!latest || !closes || !isDate(latest.anchorDate) || latest.anchorDate <= saved.anchorDate) return saved;
  const past = closes.filter(p => finite(p.value) && p.value > 0 && p.offsetSessions <= 0);
  const complete = past.length >= 21 && past.find(p => p.offsetSessions === 0)?.date === latest.anchorDate;
  return complete ? latest : saved;
}

function closeDate(sorted: ComparisonPoint[], anchorDate: string | null): string | null {
  const latest = sorted.find(p => p.offsetSessions === 0);
  if (!latest) return null;
  if (isDate(anchorDate) && isDate(latest.date) && anchorDate !== latest.date) return null;
  return isDate(anchorDate) ? anchorDate : isDate(latest.date) ? latest.date : null;
}
/** "2026-10-21" → "10/21終値時点"; nothing when the date is unknown (never guessed). */
export function closeBasisLabel(date: string | null): string | null {
  if (!isDate(date)) return null;
  const [, month, day] = date.split('-').map(Number);
  return `${month}/${day}終値`;
}

export function decisionStrip(actual: ComparisonPoint[] | null, features: FeatureRow[],
                              overnightGapPct: number | null = null, anchorDate: string | null = null): DecisionStrip {
  const sorted = (actual ?? []).filter(p => finite(p.value) && p.offsetSessions <= 0)
    .sort((a, b) => a.offsetSessions - b.offsetSessions);
  const at = (o: number) => sorted.find(p => p.offsetSessions === o)?.value;
  const last = at(0), prev = at(-1), five = at(-5);
  const dayChangePct = last && prev ? (last / prev - 1) * 100 : null;
  const fiveDayChangePct = last && five ? (last / five - 1) * 100 : null;
  const rv = realisedVol20(sorted);
  const vix = features.find(row => row.seriesId === 'vix.level' && finite(row.value))?.value;
  const sigma = rv !== null && vix !== undefined ? (vix / 100 + rv) / 2 : null;
  let momentum: DecisionStrip['momentum'] = null; let momentumZ: number | null = null;
  const window = sorted.slice(-20).map(p => p.value);
  if (window.length === 20 && last) {
    const mean = window.reduce((a, b) => a + b, 0) / 20;
    const sd = Math.sqrt(window.reduce((a, b) => a + (b - mean) ** 2, 0) / 19);
    const z = sd > 0 ? (last - mean) / sd : 0;
    momentum = z >= MOMENTUM_Z ? 'strong' : z <= -MOMENTUM_Z ? 'weak' : 'normal';
    momentumZ = z;
  }
  const gap = overnightGapPct !== null && finite(overnightGapPct) ? overnightGapPct : null;
  const rows = materialRows(features, fiveDayChangePct, gap);
  const base = sigma === null ? null : fiveDayBand(sigma);
  const drop = sigma === null ? null : raisedAlert(sigma, dayChangePct, fiveDayChangePct);
  return { close: last ?? null, dayChangePct, fiveDayChangePct, sigma, momentumZ,
    closeDate: closeDate(sorted, anchorDate),
    alert: drop?.level ?? null, alertRaised: drop?.raised ?? false,
    band: base && gap !== null ? { lower: base.lower + gap, upper: base.upper + gap } : base, momentum,
    rows, overnightGapPct: gap };
}

/**
 * The overnight future applies to the latest Tokyo close it followed: after
 * that close, before the next session opens, and within four days.
 */
export function overnightGap(futures: { price: number; tradedAt: string } | null, close: number | null,
                             closeAt: number, tokyoSessionOpen: boolean): number | null {
  if (!futures || close === null || !(close > 0) || tokyoSessionOpen || !Number.isFinite(closeAt)) return null;
  const traded = Date.parse(futures.tradedAt);
  if (!Number.isFinite(traded) || traded <= closeAt || traded - closeAt > 4 * 86400_000) return null;
  return (futures.price / close - 1) * 100;
}

/** Feature facts arrive as long machine sentences; show the number the way a person reads it. */
export function friendlyFactText(text: string): string {
  const cleaned = text.replace(/観測値からの記述計算であり、予測力は未検証。?/g, '').trim();
  return cleaned.replace(/(-?\d{9,}(?:\.\d+)?)/g, raw => {
    const v = Number(raw); return Number.isFinite(v) ? `${v < 0 ? '-' : ''}${oku(v)}` : raw;
  }).replace(/(\d+\.\d{3,})/g, raw => String(Number(Number(raw).toFixed(2))));
}

const EVENT_NAMES: Array<[RegExp, string]> = [
  [/Employment Situation|Nonfarm|NFP/i, '米雇用統計'], [/Consumer Price|\bCPI\b/i, '米消費者物価'],
  [/FOMC|Federal Open Market/i, 'FOMC'], [/Producer Price|\bPPI\b/i, '米生産者物価'],
  [/Retail Sales/i, '米小売売上高'], [/\bGDP\b/i, '米GDP'], [/PCE/i, '米PCE物価'],
  [/Bank of Japan|BOJ|日銀/i, '日銀会合'], [/Treasury (\d+)-Year Auctio(?:n)?/i, '米国債入札'], [/ISM/i, '米ISM景況感'],
];

/** "US Employment Situation（2026-10-02 21:30（日本時間））・D" → "米雇用統計 今夜21:30". */
export function friendlyEventText(text: string, now = new Date()): string {
  const name = EVENT_NAMES.find(([re]) => re.test(text))?.[1]
    ?? eventTitleJa(null, text.replace(/[（(].*$/, '').replace(/・D(-\d+)?$/, '').trim());
  const m = /(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}:\d{2}))?/.exec(text);
  if (!m) {
    const shortDate = /\b(\d{1,2}\/\d{1,2})(?:\s+(\d{1,2}:\d{2}))?/.exec(text);
    return shortDate && !name.includes(shortDate[1]) ? `${name} ${shortDate[0]}` : name;
  }
  const jst = (d: Date) => new Date(d.getTime() + 9 * 3600_000).toISOString().slice(0, 10);
  const day = `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`;
  const today = jst(now); const tomorrow = jst(new Date(now.getTime() + 86_400_000));
  const hour = m[4] ? Number(m[4].split(':')[0]) : null;
  const when = day === today ? (hour !== null && hour >= 17 ? '今夜' : '今日') : day === tomorrow ? '明日' : `${Number(m[2])}/${Number(m[3])}`;
  return `${name} ${when}${m[4] ? ` ${m[4]}` : ''}`.replace(/(今夜|今日|明日) /, '$1');
}

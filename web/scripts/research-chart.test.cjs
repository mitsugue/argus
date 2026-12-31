const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const ts = require('typescript'), React = require('react'), {renderToStaticMarkup} = require('react-dom/server');
function load(file, requireModule = require) {
  const ctx = {exports:{}, require:requireModule, Date, Number, Array};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(file,'utf8'), {
    compilerOptions:{module:ts.ModuleKind.CommonJS,jsx:ts.JsxEmit.ReactJSX,esModuleInterop:true,target:ts.ScriptTarget.ES2022}
  }).outputText, ctx);return ctx.exports;
}
const levelLib = load('src/lib/levelMap.ts');
const lib = load('src/lib/researchChart.ts', name => name === './levelMap' ? levelLib : require(name));
const chart = {schemaVersion:'jp-market-chart-layers-v1',today:'2026-10-05',start:'2026-04-04',end:'2027-01-05',
 points:[{date:'2026-10-01',close:68957,eps:3900,epsDate:'2026-09-30'}, {date:'2026-10-02',close:68309,eps:null,epsDate:null}],
 current:{morningOf:'2026-10-05',eps:3932.61,epsDate:'2026-10-02',previousClose:68309,previousSession:'2026-10-02',atr14:1235},
 pivots:[],pending:{date:'2026-10-01',kind:'TOP',price:68957,confirmPrice:66198.72},candidates:[],nearest:[],actionAuthority:false,automaticAiCalls:0};
assert.equal(lib.validResearchChart(chart),true);
const recentWindow=lib.chartWindow(chart,true);
assert.equal(recentWindow.start,Date.parse('2026-09-05T00:00:00Z'));
assert.equal(recentWindow.end,Date.parse('2026-12-04T00:00:00Z'));
assert.equal(lib.chartWindow(chart,true,9999).end,lib.dayNumber(chart.end));
assert.equal(lib.chartWindow(chart,true,-9999).start,lib.dayNumber(chart.start));
assert.equal(lib.chartWindow(chart,false).start,lib.dayNumber(chart.start));
const view=lib.researchViewport(chart);
const zoomed=lib.zoomResearchViewport(chart,view,2,.25);
assert.equal(zoomed.end-zoomed.start,(view.end-view.start)/2);
assert.equal(zoomed.start+.25*(zoomed.end-zoomed.start),view.start+.25*(view.end-view.start),'指を置いた日付を保つ');
assert.equal(lib.researchViewport(chart,1).end-lib.researchViewport(chart,1).start,14*86400000);
assert.equal(lib.researchViewport(chart,90,0).start,lib.dayNumber(chart.start));
assert.equal(lib.researchViewport(chart,90,Infinity).end,lib.dayNumber(chart.end));
assert.equal(lib.validResearchChart({...chart,actionAuthority:true}),false);
assert.equal(lib.validResearchChart({...chart,points:[{...chart.points[0],epsDate:'2026-10-01'}]}),false);
assert.equal(lib.validResearchChart({...chart,candidates:[{id:'c',label:'R1',start:'2026-10-05',end:'2026-10-01',target:100,stop:200}]}),false);
const segments=lib.perSegments(chart,18);
assert.equal(segments.length,2,'欠測をまたいでPER線をつながない');
assert.equal(segments[0][0].value,70200);
assert.equal(segments[1][0].value,3932.61*18);
const future={rows:[{id:'a',start:'2026-10-30',end:'2026-10-30',level:{low:63300,high:63300},tag:'谷'},
 {id:'b',start:'2026-11-21',end:'2026-11-24',level:{low:63500,high:63700},tag:'底'},
 {id:'old',start:'2026-10-01',end:'2026-10-02',level:{low:60000,high:60000},tag:'過去'},
 {id:'missing',start:'2026-11-01',end:'2026-11-02',level:null,tag:'水準なし'},
 {id:'bad',start:'2026-11-01',end:'2026-11-02',level:{low:70000,high:60000},tag:'逆転'},
 {id:'far',start:'2027-05-01',end:'2027-05-01',level:{low:70000,high:70000},tag:'範囲外'}]};
const points=lib.externalPoints(future,chart);
assert.equal(points.length,2);assert.equal(points[0].value,63300);assert.equal(points[1].value,63600);
assert.equal(points[1].at,(Date.parse('2026-11-21T00:00:00Z')+Date.parse('2026-11-24T00:00:00Z'))/2);
const lineRow=(id,start,end,price,reason)=>({id,start,end,level:{low:price,high:price},tag:'線',reason});
const oldLine=[lineRow('fm-line-2026-08-30','2026-08-27','2026-09-02',70000,'8/30の動画の線')];
const curLine=[lineRow('fm-line-2026-09-20','2026-09-17','2026-09-23',61000,'9/30の動画の線'),
 lineRow('fm-line-2026-09-28','2026-09-25','2026-10-01',65000,'9/30の動画の線'),
 lineRow('fm-line-2026-10-12','2026-10-09','2026-10-15',59140,'9/30の動画の線')];
const plain={id:'plain-past',start:'2026-09-29',end:'2026-10-03',level:{low:61000,high:61000},tag:'過去',reason:'9/30の動画の線'};
const ids=ps=>JSON.stringify(ps.map(p=>p.id));
assert.equal(ids(lib.externalPoints({rows:[...oldLine,...curLine,plain]},chart)),ids(curLine),'いちばん新しい白線を全部結ぶ(古い線・白線でない行は除く)');
assert.equal(ids(lib.externalPoints({rows:[...oldLine,...curLine.slice(0,2),plain]},chart)),ids(curLine.slice(0,2)),'未来の点が無くても、最新の白線は消さない');
assert.equal(ids(lib.externalPoints({rows:[...oldLine,...curLine.slice(0,2)]},{...chart,today:'2027-03-01',end:'2027-06-01'})),ids(curLine.slice(0,2)),'何か月たっても、最新の白線は残す');
const two=lib.externalLines([{id:'fm-line-2026-11-26'},{id:'fm-line-y-2026-11-25'},{id:'fm-line-y-2026-12-03'},{id:'fm-line-2026-11-17'}]);
assert.equal(JSON.stringify(two.map(l=>[l.className,l.points.map(p=>p.id)])),JSON.stringify([['nr-external',['fm-line-2026-11-26','fm-line-2026-11-17']],['nr-external nr-external-yellow',['fm-line-y-2026-11-25','fm-line-y-2026-12-03']]]),'白い線と黄色の線は別々に結ぶ');
assert.equal(lib.externalLines([{id:'fm-line-2026-11-26'}]).length,1,'黄色の点が無ければ黄色の線は出さない');
const currentPeriod={rows:[{id:'current',start:'2026-10-01',end:'2026-10-10',level:{low:69700,high:72000},tag:'天井圏'}]};
assert.equal(lib.externalPoints(currentPeriod,{...chart,today:'2026-10-07'}).length,1,'中央の日を過ぎても予測期間中は消さない');
assert.equal(lib.externalPoints(currentPeriod,{...chart,today:'2026-10-11'}).length,0,'期間終了後は最新の参考予測から外す');
const marks={rows:[{id:'short',start:'2026-10-20',end:'2026-10-24',periodLabel:'10/22前後',level:null,tag:'警戒',view:'見本'},
 {id:'priced',start:'2026-10-20',end:'2026-10-24',level:{low:60000,high:60000},tag:'価格付き'},
 {id:'long',start:'2026-10-06',end:'2027-10-05',level:null,tag:'長期'},
 {id:'ended',start:'2026-09-20',end:'2026-10-01',level:null,tag:'終了'},
 {id:'past',start:'2026-10-20',end:'2026-10-24',level:null,tag:'済',past:true},
 {id:'edge',start:'2026-11-01',end:'2026-12-16',level:null,tag:'45日',periodLabel:'11月'},
 {id:'over',start:'2026-11-01',end:'2026-12-17',level:null,tag:'46日'},
 {id:'later',start:'2027-03-01',end:'2027-03-10',level:null,tag:'範囲外'},
 {id:'dash',start:'2026-12-01',end:'2026-12-10',level:null,tag:'―',periodLabel:'12月上旬'}]};
assert.deepEqual(lib.externalPeriods(marks,chart).map(p=>p.tag),['警戒','45日','12月上旬'],'価格の無い短い見立てだけを時期の印にする');
const box=lib.textBox(100,50,'撤回','start');
assert.ok(lib.segmentHitsBox({x1:90,y1:45,x2:140,y2:45},box),'文字の箱を横切る線を見つける');
assert.ok(!lib.segmentHitsBox({x1:90,y1:60,x2:140,y2:60},box),'下を通る線は当たらない');
const layout=lib.labelLayout({x1:0,y1:0,x2:300,y2:200},[{x1:0,y1:45,x2:300,y2:45}],[]);
assert.equal(layout.free(box),false,'線の上には置かない');
assert.equal(layout.free(lib.textBox(100,80,'撤回','start')),true);
layout.place(lib.textBox(100,80,'撤回','start'));
assert.equal(layout.free(lib.textBox(105,82,'目標','start')),false,'置いた文字には重ねない');
const components=load('src/components/chart/NikkeiResearchChart.tsx',name=>name.endsWith('.css')?{}:
 name.includes('/researchChart')?lib:name.includes('/hooks/')?{}:
 name==='./MaterialReactionLine'?{MaterialReactionLine:()=>null,NoAnalogLine:()=>null}:require(name));
const html=renderToStaticMarkup(React.createElement(components.NikkeiResearchChartView,{chart,future}));
assert.ok(html.includes('PER18 70,787円'));
assert.ok(html.includes('>参考予測<')&&!html.includes('参考予測（未検証）'),'凡例は短く「参考予測」');
assert.ok(html.includes('決算データから計算したARGUS推計'));
assert.ok(html.includes('公式は日経の予想利益') && html.includes('公式PERから引いた線ではありません'));
assert.ok(html.includes('1 谷')&&html.includes('2 底'));
assert.ok(html.includes('EPSがない日はPER線を途切れさせています'));
assert.ok(html.includes('aria-label="拡大"')&&html.includes('今日へ戻る'));
assert.ok(html.includes('前日終値より下')&&html.includes('10/30〜10/30'));
// 2026-10-23 オーナー指示(画面の言葉の基本方針): 断り書きは出さない。
assert.ok(!html.includes('特定の日の到達予想ではありません') && !html.includes('予測の成績は未検証です'));
assert.ok(!html.includes('NaN')&&!html.includes('Infinity'));
assert.ok(html.includes('10/1の山は未確定'),'高値・安値は初期状態で表示する');
assert.ok(!html.includes('aria-label="チャートに重ねる情報"'),'不要な線の切り替えは出さない');
assert.ok(html.includes('今日10/5の現在値は、この図には含まれていません'));
console.log('研究チャートの日付・水準・欠測・未検証表示 PASS');

const latestClose = {...chart,points:[...chart.points,{date:'2026-10-05',close:70000,eps:3932.61,epsDate:'2026-10-02'}]};
const closeHtml = renderToStaticMarkup(React.createElement(components.NikkeiResearchChartView,{chart:latestClose,future}));
assert.ok(closeHtml.includes('当日終値 70,000円'));
assert.ok(!closeHtml.includes('前日終値 68,309円'));
assert.ok(closeHtml.includes('当日終値より下'));
assert.ok(!closeHtml.includes('今日10/5の現在値は'));

// 2026-12-27: 見立ての中で話に出た価格は、動画の線と結ばず、紫の線・帯と一覧で出す。
const note=(id,start,end,low,high,label)=>({id,start,end,low,high,label});
const withNotes={...future,priceNotes:[note('n-top','2026-11-01','2026-12-20',72000,72000,'近づくと売られる'),
 note('n-up','2026-09-20','2026-10-25',69800,69800,'抜ければ底入れ'),note('n-band','2026-11-20','2026-11-30',66000,67000,'11月末'),
 note('n-old','2026-09-01','2026-10-04',69000,69000,'終わった'),note('n-far','2026-11-01','2026-12-01',90000,90000,'遠い価格'),
 note('n-bad','2026-11-01','2026-12-01',70000,69000,'逆転')]};
const notes=lib.externalPriceNotes(withNotes,chart);
assert.equal(JSON.stringify(notes.map(n=>[n.id,n.drawn])),JSON.stringify([['n-up',true],['n-far',false],['n-top',true],['n-band',true]]),'終わった物と不正な物は出さず、遠い価格は図に描かない');
assert.equal(notes[0].from,lib.dayNumber(chart.today),'過ぎた日には線を引かない');
assert.equal(lib.externalPriceNotes(future,chart).length,0);assert.equal(lib.externalPriceNotes(null,chart).length,0);
assert.equal(JSON.stringify(lib.externalPoints(withNotes,chart)),JSON.stringify(points),'動画の線の点は変わらない');
const noteHtml=renderToStaticMarkup(React.createElement(components.NikkeiResearchChartView,{chart,future:withNotes}));
const count=(text,part)=>text.split(part).length-1;
assert.equal(count(noteHtml,'class="nr-note-line"'),2);assert.equal(count(noteHtml,'class="nr-note-band"'),1);
assert.ok(noteHtml.includes('>話に出た価格</span>')&&noteHtml.includes('72,000円 近づくと売られる</li>')&&noteHtml.includes('66,000〜67,000円 11月末</li>'));
assert.ok(noteHtml.includes('90,000円 遠い価格</li>')&&!noteHtml.includes('終わった')&&!noteHtml.includes('NaN'));
assert.ok(!html.includes('nr-note-line')&&!html.includes('nr-note-list')&&!html.includes('>話に出た価格</span>'),'価格の話が無い表では何も足さない');
console.log('話に出た価格の線・一覧 PASS');

// 2026-12-31: 予想の言葉の線。最後の終値から、これからの点だけを結ぶ。見方ごとに別の線。
const wp=(date,price,said,label)=>({date,price,low:price*.97,high:price*1.03,said,label});
const withWords={...future,wordLines:[{id:'w1',label:'3人の見方',points:[wp('2026-10-03',69000,true,'過ぎた点'),wp('2026-10-30',71000,true,'天井'),wp('2026-12-10',67000,false,'落ちやすい')]},
 {id:'w2',label:'1人の別の見方',points:[wp('2026-11-20',64000,false,null)]},{id:'w3',label:'全部過ぎた',points:[wp('2026-10-05',64000,false,'今日')]},
 {id:'w4',label:'壊れた',points:[{...wp('2026-11-20',64000,false,'x'),low:65000}]}]};
const words=lib.wordLines(withWords,chart);
assert.equal(JSON.stringify(words.map(l=>[l.id,l.points.map(p=>p.price)])),JSON.stringify([['w1',[68309,71000,67000]],['w2',[68309,64000]]]),'最後の終値から始め、過ぎた点と不正な点は結ばない');
assert.equal(lib.wordLines(future,chart).length,0);assert.equal(lib.wordLines(null,chart).length,0);
assert.equal(JSON.stringify(lib.externalPoints(withWords,chart)),JSON.stringify(points),'動画の線の点は変わらない');
const wordHtml=renderToStaticMarkup(React.createElement(components.NikkeiResearchChartView,{chart,future:withWords}));
assert.equal(count(wordHtml,'class="nr-word-line"'),2);assert.equal(count(wordHtml,'class="nr-word-band"'),1);
assert.equal(count(wordHtml,'class="nr-word-point is-said"'),1);assert.equal(count(wordHtml,'class="nr-word-point"'),2);
assert.ok(wordHtml.includes('>3人の見方</span>')&&wordHtml.includes('〜10/30 · 天井 71,000円</li>')&&wordHtml.includes('〜12/10 · 落ちやすい</li>'),'向きだけの点は金額を書かない');
assert.ok(!wordHtml.includes('過ぎた')&&!wordHtml.includes('壊れた')&&!wordHtml.includes('NaN'));
assert.ok(!html.includes('nr-word'),'言葉の線が無い表では何も足さない');
console.log('予想の言葉の線 PASS');

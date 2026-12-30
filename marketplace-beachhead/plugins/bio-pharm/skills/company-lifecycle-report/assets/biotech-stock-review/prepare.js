// Biotech Stock Review 1.0 • one contract for the offline generator and the CLI.
function prepare(input){
 const D=JSON.parse(JSON.stringify(input)),version='Biotech Stock Review 1.0';
 const check=(ok,what)=>{if(!ok)throw Error(what)},id=(s)=>typeof s==='string'&&/^[A-Za-z0-9_.-]+$/.test(s)&&!Object.hasOwn(Object.prototype,s),num=Number.isFinite;
 const validDay=(s,k)=>{check(typeof s==='string'&&/^\d{4}-\d\d-\d\d$/.test(s)&&!isNaN(Date.parse(s))&&new Date(s).toISOString().slice(0,10)===s,k+' 需要有效日期 YYYY-MM-DD');return s};
 const list=(v,name)=>{check(Array.isArray(v),name+' 需要数组');return v};
 const url=(s,k)=>check(!s||typeof s==='string'&&/^https?:\/\/[^<>\s"]+$/i.test(s),k+' 需要公开网页链接');
 check(D&&typeof D==='object','请载入单家公司 JSON');
 check(!D.version||D.version===version,'数据版本与 1.0 不符');D.version=version;
 check(id(D.ticker)&&D.company?.trim(),'请填写 ticker 和 company');
 D.ticker=D.ticker.toUpperCase();D.exchange??='';D.listingType||='上市';
 const w=D.window||{},start=validDay(w.ipo,'上市首日'),end=validDay(w.delist||w.asOf,'摘牌日或截至日');
 check(start<=end,'上市首日晚于观察终点'); w.end=end;
 for(const k of ['delist','close','lastTrade','maAnnouncement','asOf'])if(w[k]){validDay(w[k],k);check(w[k]>=start&&w[k]<=end,k+' 超出上市观察区间')}
 if(w.close&&w.maAnnouncement)check(w.close>=w.maAnnouncement,'交割早于并购公告');url(w.source,'退市来源');
 D.daily??={};let q=D.daily;
 check(['USD',undefined,''].includes(q.currency)&&['America/New_York',undefined,''].includes(q.zone)&&['shares',undefined,''].includes(q.unit),'1.0 使用美东日期、美元及股数');
 q.zone='America/New_York';q.currency='USD';q.unit='shares';q.fields=['date','open','high','low','close','volume'];
 q.series=list(q.series||[],'daily.series');q.references=list(q.references||[],'daily.references');
 for(const x of q.references){check(Array.isArray(x)&&x.length>=3&&typeof x[0]==='string','来源需包含编号、名称、URL');url(x[2],'行情来源')}
 const px=new Map();let prev='';
 for(let [i,b] of q.series.entries()){
  check(Array.isArray(b)&&b.length===6,'第 '+(i+1)+' 条日线需六列');let [d,o,h,l,c,v]=b;
  validDay(d,'日线日期');check(d>=start&&d<=(w.lastTrade||end)&&d>prev,d+' 超界、重复或顺序错误');
  check([o,h,l,c].every(num)&&l>0&&h>=Math.max(o,c)&&l<=Math.min(o,c)&&Number.isSafeInteger(v)&&v>0,d+' 请核对 OHLCV，停牌日期不填日线');
  px.set(d,i);prev=d
 }
 const ps=new Set(),ids=new Set(),rel=new Map(),groups=['A','Q','B','C','D','E'];
 D.programs=list(D.programs||[],'programs');
 for(let p of D.programs){
  check(id(p.id)&&!ps.has(p.id)&&p.drug&&p.indication,'管线需唯一编号、药物和适应症 '+p.id);ps.add(p.id);
  p.modality??='';p.route??='';p.application??='';p.short||=p.drug+' · '+p.indication;
  if(p.drugCard)check(typeof p.drugCard==='string'&&/^https:\/\/agentii\.ai\/v\/CHEMBL\d+\/med1\/page1$/.test(p.drugCard),p.id+' drugCard 需为 https://agentii.ai/v/CHEMBL…/med1/page1')
 }
 D.trials=list(D.trials||[],'trials');
 for(let t of D.trials){
  check(Array.isArray(t)&&t.length===10&&ps.has(t[0])&&id(t[2]),'试验需 10 列及有效路径、登记编号');
  for(let i=3;i<9;i++)if(t[i])validDay(t[i],'试验日期')
 }
 D.events=list(D.events||[],'events');
 for(let e of D.events){
  check(id(e.id)&&!ids.has(e.id)&&groups.includes(e.group)&&e.label,'事件缺字段或编号重复 '+e.id);ids.add(e.id);
  for(const k of ['project','stage','code','phase','actual','actualText','announcement','timeET','timeSource','target','deal','source','source2','note','basis'])e[k]??='';
  check(!e.project||ps.has(e.project),e.id+' 管线引用错误');
  for(let p of list(e.alsoProjects||[],e.id+' 关联路径'))check(ps.has(p),e.id+' 关联路径未知');
  check(e.actual||e.announcement||e.actualText,e.id+' 未填写日期或区间');
  for(const k of ['actual','announcement','target'])if(e[k])validDay(e[k],e.id+' '+k);
  for(const k of ['source','source2','timeSource'])url(e[k],e.id);
  for(const k of ['netM','cashM','periodAmount'])check(e[k]==null||num(e[k]),e.id+' 金额应为数字或 null');
  if(e.group==='E'){check(e.announcement&&!rel.has(e.announcement),'财报缺日期或重复 '+e.id);rel.set(e.announcement,e)}
  if(e.group==='B'){
   e.kind=e.kind||(/^FO/.test(e.deal)?'FO':/^P0/.test(e.deal)?'PIPE':/^ATM/.test(e.deal)?'ATM':e.deal==='IPO'?'IPO':'OTHER');
   check(!(e.netM!=null&&e.periodAmount!=null),e.id+' 同一笔融资不得重复填写净额和期间金额')
  }
 }
 D.events.sort((x,y)=>(x.announcement||x.actual||'9999').localeCompare(y.announcement||y.actual||'9999'));
 D.earnings=list(D.earnings||[],'earnings');D.earningsNotices=list(D.earningsNotices||[],'earningsNotices');
 for(let row of D.earningsNotices){validDay(row[0],'预告日');url(row[3],'会期预告')}
 let used=new Set(),fiscal=new Set();
 const change=i=>i>0?+(100*(q.series[i][4]/q.series[i-1][4]-1)).toFixed(5):null;
 for(let r of D.earnings){
  let d=validDay(r.release,'财报发布日');validDay(r.period,'报告期末');
  check(r.period<=d&&d>=start&&d<=end&&/^\d{4} Q[1-4]$/.test(r.quarter)&&!used.has(d)&&!fiscal.has(r.quarter),'财季或日期错误、重复 '+d);
  used.add(d);fiscal.add(r.quarter);
  for(const k of ['session','timeET','releaseTime','form','filing','filingTime','secTime','statement','sec8k','secForm','epsSource','revSource','altRevSource','revProvider','summary','comment','call','schedule','scheduleSource','callSource','timingSource'])r[k]??='';
  for(const k of ['filing','schedule'])if(r[k])validDay(r[k],k);
  for(const k of ['statement','sec8k','secForm','epsSource','revSource','altRevSource','scheduleSource','callSource','timingSource'])url(r[k],d+' '+k);
  check(!r.releaseTime||/^([01]\d|2[0-3]):[0-5]\d$/.test(r.releaseTime),d+' 发布时刻格式应为 HH:MM');
  check(!r.session||['盘前','盘中','盘后'].includes(r.session),d+' 时段应为盘前、盘中或盘后');
  let ev=rel.get(d);r.id||=ev?.id||'E-'+d;
  check(id(r.id)&&(!ev?!ids.has(r.id):ev.id===r.id),d+' 财报编号冲突');
  for(let k of ['eps','rev']){
   let p=k==='eps'?2:3,x=r[k],y=r[k+'Est'];check([x,y].every(v=>v==null||num(v)),d+' 实际与预期请使用数值或 null');
   let dif=x==null||y==null?null:+(Number(x.toFixed(p))-Number(y.toFixed(p))).toFixed(p);
   r[k+'Delta']=dif;r[k+'Mark']=dif==null?null:dif>0?'+':dif<0?'-':'*'
  }
  r.sensitive=r.revMark!=null&&num(r.altRevEst)&&Math.sign(r.revDelta)!==Math.sign(+r.rev.toFixed(3)-+r.altRevEst.toFixed(3));
  let i=px.get(d),next=q.series.findIndex(b=>b[0]>d),t=r.releaseTime;
  r.session=r.session||(t?t<'09:30'?'盘前':t>='16:00'?'盘后':'盘中':'');
  let use=r.session==='盘前'?i:r.session==='盘后'?next:null;
  for(let [k,v] of [['close',q.series[i]?.[4]],['change',change(i)],['volume',q.series[i]?.[5]],['nextDate',q.series[next]?.[0]||''],['nextClose',q.series[next]?.[4]],['nextReturn',change(next)],['nextVolume',q.series[next]?.[5]],['reactionDate',q.series[use]?.[0]||''],['reactionReturn',change(use)]])r[k]=v??null;
  if(!ev){
   ev={id:r.id,group:'E',code:'EARNINGS',stage:r.quarter,actual:d,announcement:d,project:'',deal:'',target:'',actualText:'',phase:'',basis:'正式业绩稿',note:r.summary,source:r.statement,source2:r.sec8k,timeET:t,timeSource:r.timingSource};
   D.events.push(ev);ids.add(ev.id)
  }
  ev.label=r.quarter+' 业绩发布 · EPS '+(r.epsMark||'NA')+' · 营收 '+(r.revMark||'NA')
 }
 for(let d of rel.keys())check(used.has(d),d+' 有 E 组事件但缺少季度业绩数据');
 D.earnings.sort((a,b)=>a.release.localeCompare(b.release));
 D.events.sort((x,y)=>(x.announcement||x.actual||'9999').localeCompare(y.announcement||y.actual||'9999'));
 const find=(code,f)=>D.events.find(e=>e.code===code&&e[f]>=start&&e[f]<=end)?.[f]||'';
 w.maAnnouncement||=find('MA_ANN','announcement');w.close||=find('MA_CLOSE','actual');
 check(!w.maAnnouncement||!w.close||w.maAnnouncement<=w.close,'核对并购公告和交割日期');
 const marks=new Map();
 const put=(d,t)=>{if(d&&d>=start&&d<=end)marks.set(d,marks.has(d)?marks.get(d)+' / '+t:t)};
 put(start,'首日交易');put(find('SUB','announcement'),'递交公告');put(find('APPROVAL','announcement'),'FDA 批准');put(w.maAnnouncement,'收购公告');put(w.lastTrade,'最后交易');put(w.close,'并购交割');if(w.delist)put(w.delist,/推算/.test(w.delistBasis||'')?'摘牌 · 推算':'摘牌');else if(!marks.has(end))put(end,'截至日');
 D.dates=[...marks].sort((a,b)=>a[0].localeCompare(b[0]));
 D.highlights=list(D.highlights||[],'highlights');
 for(let v of D.highlights){check(Array.isArray(v)&&v.length===4&&groups.includes(v[3])&&v[1],'重点事件需要日期、短标题、注释和类别');validDay(v[0],'重点公告');check(D.events.some(e=>e.announcement===v[0]&&e.group===v[3]),v[0]+' 重点公告与事件表不符')}
 D.highlights=D.highlights.filter(v=>v[0]>=start&&v[0]<=end&&q.series.some(b=>b[0]>v[0]));
 return D
}
if(typeof module!=='undefined')module.exports=prepare;

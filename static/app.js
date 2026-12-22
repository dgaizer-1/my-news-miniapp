"use strict";
const TOPICS={all:{label:"Сегодня",icon:"◉",symbol:"С.",desc:"Главное из всех твоих источников."},afisha:{label:"Афиша",icon:"▦",symbol:"А.",desc:"Спланируй досуг и проверь билеты заранее."},restaurants:{label:"Рестораны",icon:"◒",symbol:"Р.",desc:"Новые открытия, меню и интересные места."},city_life:{label:"Город",icon:"⌂",symbol:"Г.",desc:"Москва, маршруты и культурная жизнь."},movies:{label:"Фильмы",icon:"▣",symbol:"К.",desc:"Новинки, редакционные подборки и анонсы премьер."},series:{label:"Сериалы",icon:"▤",symbol:"С.",desc:"Свежие сериалы, рецензии и что посмотреть дальше."},ai:{label:"ИИ и технологии",icon:"✳",symbol:"AI",desc:"Релизы, агенты, открытые модели и практическое применение."},saved:{label:"Сохранённое",icon:"◇",symbol:"◇",desc:"Материалы, к которым хочется вернуться."},sources:{label:"Источники",icon:"◎",symbol:"◎",desc:"Откуда приходят материалы и как работают подключения."}};
const COLORS={afisha:"#d6dfcc",restaurants:"#ead9c3",city_life:"#d8ded4",movies:"#d9d4e4",series:"#d6e2e2",ai:"#c5ddca"};
const $=id=>document.getElementById(id);
const storage={get(k){try{return localStorage.getItem(k)}catch{return null}},set(k,v){try{localStorage.setItem(k,v)}catch{}}};
function stored(k){try{const v=JSON.parse(storage.get(k)||"{}");return v&&typeof v==="object"&&!Array.isArray(v)?v:{}}catch{return {}}}
let localActions=stored("svodka_actions"),localSaved=stored("svodka_saved"),localVotes=stored("svodka_votes"),snapshots=stored("svodka_feeds_v22"),sourceRuns=stored("svodka_source_runs_v22");
const DAY=86400000,MSK_OFFSET=10800000;
function mskDay(t=Date.now()){return new Date(t+MSK_OFFSET).toISOString().slice(0,10)}
function parsedDate(v){const x=Date.parse(v);return Number.isFinite(x)?x:null}
function eventForPeriod(item,period,n=Date.now()){
 if(item.extra?.ticket_notice){
  if(!["all","sales"].includes(period))return null;
  const pub=parsedDate(item.published),sale=parsedDate(item.extra.ticket_sale_at);
  if(pub===null||pub>n+600000)return null;
  const valid=sale!==null?(sale>=n-3*DAY&&sale<=n+60*DAY&&pub>=n-60*DAY):pub>=n-7*DAY;
  return valid?{...item,start:null,end:null}:null;
 }
 if(period==="sales")return null;
 const mid=Math.floor((n+MSK_OFFSET)/DAY)*DAY-MSK_OFFSET;
 const sessions=(item.extra?.sessions?.length?item.extra.sessions:item.start?[{start:item.start,end:item.end}]:[]).map(s=>({start:parsedDate(s.start),end:parsedDate(s.end)})).filter(s=>s.start!==null);
 if(!sessions.length)return period==="all"||period==="announcements" ? ((parsedDate(item.published)||0)>=n-7*DAY?item:null):null;
 if(period==="announcements")return null;
 const lo=period==="next3"?mid+DAY:n,hi=period==="today"?mid+DAY:period==="next3"?mid+4*DAY:n+7*DAY;
 const valid=sessions.filter(s=>s.start<hi&&(s.end!==null&&s.end>s.start?s.end>lo:s.start>=lo)).sort((a,b)=>Math.max(a.start,lo)-Math.max(b.start,lo)||a.start-b.start);
 if(!valid.length)return null;
 const q=valid[0];return {...item,start:new Date(q.start).toISOString(),end:q.end===null?null:new Date(q.end).toISOString(),display_day:mskDay(Math.max(q.start,lo)),ongoing:!!(q.start<=n&&q.end!==null&&q.end>n&&!item.extra?.time_unknown)};
}
function cacheFresh(item,period,n=Date.now()){
 if(item.topic==="afisha")return eventForPeriod(item,period,n);
 const limit=item.topic==="movies"||item.topic==="series"?(item.extra?.content_kind==="editorial"?14:183):({ai:7,restaurants:30,city_life:14}[item.topic]||7);
 const d=parsedDate(item.published)||((item.topic==="restaurants"&&!item.published)?parsedDate(item.observed):null);
 return d!==null&&d>=n-limit*DAY&&d<=n+10*60000?item:null;
}
function preferencePayload(){
 const prefs={};
 for(const [id,tags] of Object.entries(localVotes)){
  if(!Array.isArray(tags))continue;
  const a=localActions[id]||[],v=a.includes("like")?1:a.includes("dislike")?-1:0;
  for(const tag of tags)if(typeof tag==="string"&&tag.length<=64)prefs[tag]=(prefs[tag]||0)+v;
 }
 const keys=Object.keys(prefs).slice(0,50);if(!keys.length)return "";
 return JSON.stringify(Object.fromEntries(keys.map(k=>[k,Math.max(-12,Math.min(12,prefs[k]))])));
}
const AI_FILTERS={agents:"Агенты",open:"Открытые модели",local:"Локальный ИИ",gpu:"GPU и инфраструктура",business:"Корпоративный ИИ",tools:"Инструменты",models:"Модели",research:"Исследования"};
const SERVER_FILTERS=new Set([...Object.keys(AI_FILTERS),"family","tickets","catalog","editorial","upcoming","week_releases","seasons"]);
function serverSection(){return SERVER_FILTERS.has(viewFilter)?viewFilter:"all"}
function viewKey(){const base=current==="afisha"?"afisha:"+calendarWindow:current;return serverSection()==="all"?base:base+":"+serverSection()}
function saveSnapshot(items,updated,counts){
 if(current==="saved"||current==="sources")return;
 snapshots[viewKey()]={items,updated:updated||null,counts,savedAt:Date.now()};
 let keys=Object.keys(snapshots).sort((a,b)=>snapshots[a].savedAt-snapshots[b].savedAt);
 while(keys.length>20||JSON.stringify(snapshots).length>1500000){delete snapshots[keys.shift()];if(!keys.length)break}
 storage.set("svodka_feeds_v22",JSON.stringify(snapshots));
}
function restoreSnapshot(){
 cachedView=false;
 if(current==="saved"){data=mergeLocal([]);return}
 const rec=snapshots[viewKey()]||snapshots[current==="afisha"?"afisha:"+calendarWindow:current];
 if(!rec||!Array.isArray(rec.items))return;
 data=mergeLocal(rec.items.map(i=>cacheFresh(i,current==="afisha"?calendarWindow:"all")).filter(Boolean));
 counts={...counts,...rec.counts};cachedView=!!data.length;
 if(cachedView)$("update").textContent=rec.updated?"Сохранено "+fmt(rec.updated*1000):"Сохранённая лента";
}
async function fetchJSON(url,opts={},ms=80000,controller=new AbortController()){
 const timer=setTimeout(()=>controller.abort(),ms);
 try{const response=await fetch(url,{...opts,signal:controller.signal});if(!response.ok)throw Error("HTTP "+response.status);return await response.json()}
 finally{clearTimeout(timer)}
}

let profile=storage.get("svodka_profile");if(!profile){profile=crypto.randomUUID?.().replaceAll("-","")||Array.from(crypto.getRandomValues(new Uint8Array(20)),v=>v.toString(16).padStart(2,"0")).join("");storage.set("svodka_profile",profile);}
let calendarWindow="next3";
let current="all",data=[],viewFilter="all",mode="relevant",counts={},seq=0,pollTimer,toastTimer,latestSources=null,loadingFeed=true,cachedView=false,feedController=null,lastSourceFetch=0,sourceRequest=null;
function node(tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el}
function safeUrl(s){try{let u=new URL(s);return ["https:","http:"].includes(u.protocol)&&!u.username&&!u.password?u.href:""}catch{return ""}}
function button(text,cls,fn,label){let b=node("button",cls,text);b.type="button";if(label)b.setAttribute("aria-label",label);b.onclick=fn;return b}
function navBtn(key,kind="nav-btn"){const t=TOPICS[key],b=button("",kind+(current===key?" active":""),()=>navigate(key),t.label);const span=node(kind==="bottom"?"strong":"span","ic",t.icon);b.append(span,document.createTextNode(t.label));if(kind==="nav-btn"&&counts[key])b.append(node("span","nav-end",counts[key]));return b}
function renderNav(){const nav=$("nav");nav.replaceChildren(navBtn("all"),navBtn("saved"),node("div","nav-label","ТЕМЫ"));Object.keys(TOPICS).slice(1,7).forEach(k=>nav.append(navBtn(k)));$("sourceNav").classList.toggle("active",current==="sources");const tabs=$("mobileTabs");tabs.replaceChildren();Object.keys(TOPICS).slice(0,7).forEach(k=>tabs.append(button(TOPICS[k].label,"chip"+(current===k?" active":""),()=>navigate(k))));const bottom=$("bottomNav");bottom.replaceChildren(...["all","afisha","ai","saved","sources"].map(k=>navBtn(k,"bottom")))}
function theme(){const next=document.documentElement.dataset.theme==="dark"?"light":"dark";document.documentElement.dataset.theme=next;storage.set("svodka_theme",next)}
document.documentElement.dataset.theme=storage.get("svodka_theme")||"light";$("theme").onclick=theme;$("themeMobile").onclick=theme;$("sourceNav").onclick=()=>navigate("sources");
$("dateText").textContent=new Intl.DateTimeFormat("ru-RU",{weekday:"long",day:"numeric",month:"long",timeZone:"Europe/Moscow"}).format(new Date());
function toast(s){$("toast").textContent=s;$("toast").classList.remove("hidden");clearTimeout(toastTimer);toastTimer=setTimeout(()=>$("toast").classList.add("hidden"),2200)}
function notice(s){$("notice").textContent=s;$("notice").classList.toggle("hidden",!s)}
const PERIODS=[["today","Сегодня"],["next3","Следующие 3 дня"],["week","7 дней"],["sales","Старт продаж"],["announcements","Анонсы без даты"]];
function renderPeriods(){
 const bar=$("periodBar"),scroll=bar.querySelector?.(".period-chips")?.scrollLeft||0;bar.classList.toggle("hidden",current!=="afisha");bar.replaceChildren();
 if(current!=="afisha")return;
 let group=node("div","period-chips");
 for(const [key,label] of PERIODS){
  const b=button(label,"period-chip"+(calendarWindow===key?" active":""),()=>{if(calendarWindow===key)return;calendarWindow=key;seq++;clearTimeout(pollTimer);feedController?.abort();data=[];loadingFeed=true;$("update").textContent="";restoreSnapshot();renderPeriods();renderFeed();load(false,0)});
  b.setAttribute("aria-pressed",String(calendarWindow===key));group.append(b);
 }
 bar.append(group,node("div","period-hint",calendarWindow==="next3"?"Три следующих календарных дня по Москве. Мероприятия с датой — чтобы успеть с билетами.":calendarWindow==="sales"?"Объявления организаторов о начале продаж и регистрации. Само событие может быть позже.":calendarWindow==="announcements"?"Дата не подтверждена: проверь оригинальные публикации.":"Указанные источниками даты; наличие билетов нужно проверить."));group.scrollLeft=scroll;
}
function isEditorial(item){return item.extra?.content_kind==="editorial"}
function isRelease(item){return !isEditorial(item)||item.extra?.editorial_kind==="release"}
function selectFilter(key){
 const before=serverSection();if(viewFilter===key)return;
 viewFilter=key;renderFilters();
 if(serverSection()!==before){
  seq++;clearTimeout(pollTimer);feedController?.abort();data=[];loadingFeed=true;restoreSnapshot();renderFeed();load(false,0);
 }else renderFeed()
}
function renderFilters(){
 let list=[["all","Все"],["unread","Непрочитанные"],["important","Высокий интерес"]];
 if(current==="afisha")list.push(["family","С детьми"],["tickets","Билеты / регистрация"]);
 if(current==="movies"||current==="series"){
  list.push(["week_releases","Новинки недели"],["catalog","Все новинки"],["editorial","Что посмотреть"],["upcoming","Скоро"]);
  if(current==="series")list.push(["seasons","Новые сезоны"])
 }
 if(current==="ai")list.push(...Object.entries(AI_FILTERS));
 const bar=$("filters"),scroll=bar.scrollLeft||0;bar.replaceChildren(...list.map(([key,lab])=>button(lab,"chip"+(viewFilter===key?" active":""),()=>selectFilter(key))));bar.scrollLeft=scroll
}
function navigate(key){if(!TOPICS[key])return;current=key;seq++;clearTimeout(pollTimer);feedController?.abort();viewFilter="all";$("search").value="";$("pageTitle").replaceChildren(document.createTextNode(TOPICS[key].label),node("span","","."));
 $("subtitle").textContent=TOPICS[key].desc;$("sectionEyebrow").textContent=key==="all"?"ПЕРСОНАЛЬНАЯ ЛЕНТА":key==="sources"?"МОНИТОРИНГ":key==="saved"?"МОЯ КОЛЛЕКЦИЯ":"МОЯ ПОДБОРКА";renderNav();renderFilters();renderPeriods();$("sort").options[1].textContent=key==="afisha"?"По времени":"По дате";$("layout").classList.toggle("hidden",key==="sources");$("sourcePanel").classList.toggle("hidden",key!=="sources");$("filters").parentElement.classList.toggle("hidden",key==="sources");$("update").textContent="";data=[];notice("");
 if(key==="sources"){loadingFeed=false;loadSources(true)}else{loadingFeed=true;restoreSnapshot();renderFeed();load(false,0)}window.scrollTo({top:0,behavior:"instant"});
}
function fmtDay(v){if(!v)return "";let d=new Date(v);return Number.isNaN(+d)?"":new Intl.DateTimeFormat("ru-RU",{weekday:"long",day:"numeric",month:"long",timeZone:"Europe/Moscow"}).format(d)}
function fmt(v){if(!v)return "";let d=new Date(v);return Number.isNaN(+d)?"":new Intl.DateTimeFormat("ru-RU",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",timeZone:"Europe/Moscow"}).format(d)}
function filtered(){const q=$("search").value.toLowerCase().trim();let items=data.filter(x=>!q||[x.title,x.summary,x.source,...(x.tags||[])].join(" ").toLowerCase().includes(q));if(viewFilter==="unread")items=items.filter(x=>!x.actions?.includes("seen"));if(viewFilter==="important")items=items.filter(x=>x.score>=75);if(viewFilter==="family")items=items.filter(x=>x.tags?.includes("С детьми"));if(viewFilter==="tickets")items=items.filter(x=>safeUrl(x.extra?.ticket_url)&&x.extra?.ticket_status!=="sold_out");if(AI_FILTERS[viewFilter])items=items.filter(x=>x.tags?.includes(AI_FILTERS[viewFilter]));if(viewFilter==="week_releases")items=items.filter(x=>isRelease(x)&&parsedDate(x.published)>=Date.now()-7*DAY);if(viewFilter==="seasons")items=items.filter(x=>x.extra?.new_season||x.extra?.release_label==="Старт нового сезона");if(viewFilter==="catalog")items=items.filter(isRelease);if(viewFilter==="editorial")items=items.filter(x=>isEditorial(x)&&["recommendation","review"].includes(x.extra?.editorial_kind));if(viewFilter==="upcoming")items=items.filter(x=>isEditorial(x)&&x.extra?.editorial_kind==="upcoming");if(mode==="latest"&&calendarWindow!=="sales")items.sort((a,b)=>current==="afisha"?new Date(a.start||"9999-12-31")-new Date(b.start||"9999-12-31"):new Date(b.published||b.start||0)-new Date(a.published||a.start||0));return items}
function cover(i,hero){let fall=node("div","cover-fallback");fall.style.setProperty("--cover",COLORS[i.topic]||"#d6dfcc");fall.append(node("span","",TOPICS[i.topic]?.symbol||"•"));let u=safeUrl(i.image);if(!u)return fall;let img=node("img",hero?"hero-photo":"card-image");img.src=u;img.alt="";img.loading=hero?"eager":"lazy";img.referrerPolicy="no-referrer";img.onerror=()=>img.replaceWith(fall);return img}
function persistLocal(i){localActions[i.id]=i.actions||[];if(i.actions?.includes("save"))localSaved[i.id]=i;else delete localSaved[i.id];let ids=Object.keys(localActions);if(ids.length>600)ids.slice(0,ids.length-600).forEach(id=>{if(!localSaved[id]){delete localActions[id];delete localVotes[id]}});let savedIds=Object.keys(localSaved);if(savedIds.length>200)savedIds.slice(0,savedIds.length-200).forEach(id=>delete localSaved[id]);storage.set("svodka_actions",JSON.stringify(localActions));storage.set("svodka_saved",JSON.stringify(localSaved));storage.set("svodka_votes",JSON.stringify(localVotes))}
async function feedback(i,action,active=true,silent=false){
 if(["like","dislike"].includes(action))localVotes[i.id]=(i.tags||[]).slice(0,8);
 i.actions=i.actions||[];if(active){if(["like","dislike"].includes(action))i.actions=i.actions.filter(x=>!["like","dislike"].includes(x));if(!i.actions.includes(action))i.actions.push(action)}else i.actions=i.actions.filter(x=>x!==action);
 persistLocal(i);if(action==="hide"&&active)data=data.filter(x=>x.id!==i.id);if(action==="save"&&!active&&current==="saved")data=data.filter(x=>x.id!==i.id);
 if(!silent){renderFeed();toast(action==="save"?(active?"Сохранено":"Удалено из сохранённого"):action==="hide"?"Скрыто":action==="like"?"Учтём этот интерес":action==="dislike"?"Будем реже показывать похожее":"Готово")}
 try{await fetchJSON("/api/feedback",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({profile,id:i.id,action,active})},20000)}catch{if(!silent)toast("Действие сохранено на устройстве; сервер недоступен")}
}
function mergeLocal(items){let changed=false;let out=items.map(i=>{let a=localActions[i.id]??i.actions??[];if((a.includes("like")||a.includes("dislike"))&&!localVotes[i.id]&&localActions[i.id]){localVotes[i.id]=(i.tags||[]).slice(0,8);changed=true}return {...i,actions:a}});if(changed)storage.set("svodka_votes",JSON.stringify(localVotes));if(current==="saved"){let seen=new Set(out.map(i=>i.id));for(let i of Object.values(localSaved)){if(!seen.has(i.id))out.push(i)}out=out.filter(i=>i.actions.includes("save"))}else out=out.filter(i=>!i.actions.includes("hide"));return out}
function story(i,hero=false){const outer=node("article",hero?"hero":"card");const body=node("div",hero?"hero-text":"card-text");let top=node("div","card-top");top.append(node("span","badge",i.extra?.ticket_notice?"Старт продаж":isEditorial(i)?(i.extra.editorial_label||"Редакционный материал"):TOPICS[i.topic]?.label||i.topic),node("span",hero?"hero-meta":"source",i.source),node("span","score","Интерес "+Math.round(i.score)+" / 100"));body.append(top,node(hero?"h2":"h3","",i.title));if(i.summary)body.append(node("p","",i.summary));let meta=node("div",hero?"hero-meta":"meta-line");if(i.start)meta.append(node("span","",i.ongoing?"◷ Уже идёт"+(i.end?" · до "+fmtDay(i.end):""):"◷ "+(i.extra?.time_unknown?fmtDay(i.start)+" · время уточнить":fmt(i.start))));else if(i.published)meta.append(node("span","",(i.topic==="movies"||i.topic==="series")?(isEditorial(i)?"Опубликовано: "+fmt(i.published):(i.extra?.release_label||"Дата выхода")+": "+fmtDay(i.extra?.release_date||i.published)):fmt(i.published)));if(i.extra?.ticket_sale_at)meta.append(node("span","", "Начало продаж: "+fmt(i.extra.ticket_sale_at)));if(i.extra?.age_rating)meta.append(node("span","",i.extra.age_rating));if(i.location||i.place||i.address)meta.append(node("span","",i.place||i.address));if(i.price)meta.append(node("span","",i.price));if(i.rating!=null)meta.append(node("span","","★ "+Number(i.rating).toFixed(1)+(i.votes?" · "+i.votes+" оценок":"")));if(i.extra?.date_note)meta.append(node("span","",i.extra.date_note));if(meta.childNodes.length)body.append(meta);
 if(i.why)body.append(node("div","why",i.why));if(i.next_step)body.append(node("div","details",i.next_step));if(i.extra?.duration||i.extra?.country)body.append(node("div","meta-line",[i.extra.duration,i.extra.country].filter(Boolean).join(" · ")));if(i.extra?.availability)body.append(node("div","details",i.extra.availability));if(i.extra?.local_evidence)body.append(node("p","",i.extra.local_evidence));
 let actions=node("div","actions"),url=safeUrl(i.url);if(url){let a=node("a","action read",i.topic==="afisha"?(safeUrl(i.extra?.ticket_url)?"Подробнее ↗":"Проверить билеты ↗"):isEditorial(i)?"Читать материал ↗":(i.topic==="movies"||i.topic==="series")?"О проекте ↗":"Читать ↗");a.href=url;a.target="_blank";a.rel="noopener noreferrer";a.onclick=()=>feedback(i,"seen",true,true);actions.append(a)}
 for(const [key,icon,lab] of [["save","◇","Сохранить"],["like","↑","Больше похожего"],["dislike","↓","Меньше похожего"],["hide","×","Скрыть"]]){let active=i.actions?.includes(key);const b=button(key==="save"&&active?"◆":icon,"action"+(active?" selected":""),()=>feedback(i,key,!active),lab);b.title=lab;actions.append(b)}body.append(actions);
 if(i.topic==="afisha"&&safeUrl(i.extra?.ticket_url)){let ticket=node("a","action ticket-link",i.extra?.ticket_status==="sold_out"?"Проверить билеты ↗":"Билеты / регистрация ↗");ticket.href=safeUrl(i.extra.ticket_url);ticket.target="_blank";ticket.rel="noopener noreferrer";actions.append(ticket)}
 if(safeUrl(i.extra?.watch_url)){let watch=node("a","action","Где смотреть ↗");watch.href=safeUrl(i.extra.watch_url);watch.target="_blank";watch.rel="noopener noreferrer";actions.append(watch)}
 if(i.topic==="afisha"&&i.extra?.sessions?.length>1){let sessions=i.extra.sessions.filter(s=>new Date(s.end||s.start)>new Date()).slice(0,12);if(sessions.length>1){let details=node("details","details");details.append(node("summary","","Другие сеансы · "+sessions.length));for(const s of sessions)details.append(node("div","session-line",fmt(s.start)+(s.end?" — "+fmt(s.end):"")));body.append(details)}}
 if(i.sources?.length>1){let det=node("details","details");det.append(node("summary","",i.sources.length+" публикации об этом"));i.sources.forEach(s=>{let u=safeUrl(s.url);if(u){let a=node("a","",s.name);a.href=u;a.target="_blank";a.rel="noopener noreferrer";det.append(a)}});body.append(det)}
 outer.append(body,cover(i,hero));return outer}
function renderFeed(){
 let items=filtered(),feed=$("feed");feed.replaceChildren();
 if(!items.length){
  let e=node("div","empty"),waiting=loadingFeed&&!data.length;
  e.append(node("h3","",waiting?"Загружаем подборку…":"Пока нет материалов"),node("p","",waiting?"Проверяем источники. Первые материалы появятся, не дожидаясь завершения всех проверок.":current==="afisha"&&calendarWindow==="sales"?"Пока нет подходящих объявлений о старте продаж. Проверь «Афишу» на следующие 3 дня.":current==="afisha"?"На этот период нет подтверждённых мероприятий. Попробуй другую дату или фильтр.":"Попробуй выбрать другой раздел или убрать фильтр."));
  if(waiting)e.append(node("div","loading-line"));
  feed.append(e);renderRail();return
 }
 function group(label,rows,allowEmpty=false){if(!rows.length&&!allowEmpty)return;let head=node("div","section-head");head.append(node("h2","",label),node("span","",rows.length+" материалов"));feed.append(head);let cards=node("div","cards");rows.forEach(i=>cards.append(story(i)));if(!rows.length)cards.append(node("div","day-empty","Подтверждённых событий пока нет."));feed.append(cards)}
 if(current==="afisha"&&calendarWindow==="sales"){group("Билеты и регистрация",items)}else if(current==="afisha"&&calendarWindow!=="announcements"){
   const groups=new Map();
   if(calendarWindow==="next3"){const day=new Date(Date.now()+3*3600000);day.setUTCHours(0,0,0,0);for(let n=1;n<=3;n++)groups.set(new Date(+day+n*86400000).toISOString().slice(0,10),[])}
   for(const i of items){const key=i.display_day||i.start?.slice(0,10)||"";if(!groups.has(key))groups.set(key,[]);groups.get(key).push(i)}
   [...groups.entries()].sort((a,b)=>a[0].localeCompare(b[0])).forEach(([key,rows])=>group(key?fmtDay(key):"Дата уточняется",rows,calendarWindow==="next3"));
 }else if((current==="movies"||current==="series")&&viewFilter==="all"&&!$("search").value){
   group(current==="movies"?"Новинки и новости премьер":"Новые сериалы и сезоны",items.filter(isRelease));
   group("Что посмотреть · мнения и рецензии",items.filter(i=>isEditorial(i)&&["recommendation","review"].includes(i.extra?.editorial_kind)));
   group("Ожидаемые премьеры · анонсы",items.filter(i=>isEditorial(i)&&i.extra?.editorial_kind==="upcoming"));
 }else{
   let main=current==="all"&&viewFilter==="all"&&!$("search").value&&mode==="relevant";
   if(main){feed.append(story(items[0],true));items=items.slice(1)}
   group(main?"В твоей ленте":TOPICS[current].label,items);
 }
 renderRail()
}
function renderRail(){let rail=$("rail");rail.replaceChildren();let card=node("section","rail-card");card.append(node("h3","","Темы"));Object.keys(TOPICS).slice(1,7).forEach(k=>{let r=node("div","rail-row");r.append(node("span","ic",TOPICS[k].icon),button(TOPICS[k].label,"",()=>navigate(k)),node("span","num",counts[k]??"—"));card.append(r)});rail.append(card);let status=node("section","rail-card");status.append(node("h3","","Источники"));if(latestSources){const ok=latestSources.latest.filter(x=>["ok","empty"].includes(x.state)&&!x.partial_errors).length;const errors=latestSources.latest.filter(x=>x.state==="error"||x.partial_errors).length;status.append(node("p","",ok+" успешных · "+errors+" ошибок загрузки"))}else status.append(node("p","","Проверка доступности и свежести материала."));status.append(button("Посмотреть состояние →","rail-link",()=>navigate("sources")));rail.append(status)}
async function load(force=false,tryNo=0){
 const my=++seq;clearTimeout(pollTimer);feedController?.abort();const controller=new AbortController();feedController=controller;
 loadingFeed=true;$("refresh").classList.add("busy");
 if(tryNo===0){notice(cachedView?"Показываем сохранённую подборку. Проверяем актуальность…":data.length?"Проверяем источники…":"Подключаемся к серверу. Первый запуск бесплатного сервера может занять около минуты.");renderFeed()}
 try{
  const params=new URLSearchParams({topic:current,profile,window:current==="afisha"?calendarWindow:"all",section:serverSection(),force:force?"true":"false"});
  const prefs=preferencePayload();if(prefs)params.set("prefs_local",prefs);
  const j=await fetchJSON("/api/feed?"+params,{cache:"no-store"},80000,controller);
  if(my!==seq)return;
  const raw=Array.isArray(j.items)?j.items:[],progress=j.progress||[],done=progress.reduce((n,x)=>n+(x.done||0),0),total=progress.reduce((n,x)=>n+(x.total||0),0);
  const errors=progress.reduce((n,x)=>n+(x.errors||0),0),healthy=progress.reduce((n,x)=>n+(x.healthy||0),0),cancelled=progress.reduce((n,x)=>n+(x.cancelled||0),0);
  const allFailed=!j.loading&&progress.length>0&&healthy===0&&(errors>0||progress.some(x=>x.failed));
  const keepOffline=raw.length===0&&data.length>0&&cancelled===0&&(j.loading||allFailed);
  if(keepOffline)cachedView=true;else{data=mergeLocal(raw);cachedView=false;if(!j.demo&&current!=="saved"&&((!j.loading&&!allFailed)||(raw.length&&!snapshots[viewKey()])||cancelled>0))saveSnapshot(raw,j.updated,j.counts)}
  counts={...counts,...j.counts};$("demoBanner").classList.toggle("hidden",!j.demo);loadingFeed=!!j.loading;
  if(!keepOffline)$("update").textContent=j.updated?"Обновлено "+fmt(j.updated*1000):j.loading?"Обновление данных":"Нет свежей подборки";
  $("refresh").classList.toggle("busy",!!j.loading);
  const checked=total?" · обработано "+done+" из "+total:"";
  let msg=j.loading?(keepOffline?"Сохранённая лента · проверяем актуальность":data.length?"Новые материалы появляются по мере загрузки источников":"Собираем первую подборку")+checked:allFailed?(data.length?"Источники не ответили. Показываем последнюю доступную ленту.":"Источники пока не ответили. Проверь раздел «Источники»."):errors?"Часть источников недоступна · "+errors+" ошибок. Остальные материалы показаны.":"";
  notice(msg);renderNav();renderFeed();
  if(j.loading&&tryNo<72)pollTimer=setTimeout(()=>load(false,tryNo+1),2500);
  else if(j.loading){loadingFeed=false;notice("Сбор ещё продолжается. Можно обновить экран позже."+checked);$("refresh").classList.remove("busy");renderFeed()}
  if(Date.now()-lastSourceFetch>20000||!j.loading)loadSources(false)
 }catch(e){
  if(my!==seq)return;
  loadingFeed=false;if(current==="saved")data=mergeLocal([]);
  if(data.length)cachedView=true;
  notice(data.length?"Нет связи с сервером. Показываем последнюю доступную подборку.":"Сервер пока не ответил. Нажми «Обновить», чтобы попробовать снова.");
  $("refresh").classList.remove("busy");renderFeed()
 }
}
function rememberSourceRuns(j){
 const cutoff=Date.now()/1000-14*86400;
 for(const st of j.latest||[]){
  if(st.in_progress||st.reused||st.state==="optional"||!Number.isFinite(st.at)||st.at<cutoff)continue;
  const key=st.id+":"+st.topic+":"+st.at;
  sourceRuns[key]={id:st.id,at:st.at,state:st.state,partial_errors:st.partial_errors||0,found:st.found||0,selected:st.selected||0,grouped:st.grouped||0,scanned:st.scanned,ad_excluded:st.ad_excluded||0,age_count:st.age_count||0,mean_age_hours:st.mean_age_hours};
 }
 let keys=Object.keys(sourceRuns).filter(k=>sourceRuns[k].at>=cutoff).sort((a,b)=>sourceRuns[b].at-sourceRuns[a].at).slice(0,2500);
 sourceRuns=Object.fromEntries(keys.map(k=>[k,sourceRuns[k]]));
 storage.set("svodka_source_runs_v22",JSON.stringify(sourceRuns));
}
function observedSourceStats(id){
 const cutoff=Date.now()/1000-14*86400;
 const rows=Object.values(sourceRuns).filter(x=>x.id===id&&x.at>=cutoff);
 if(!rows.length)return null;
 return {runs:rows.length,success:rows.filter(x=>["ok","empty"].includes(x.state)&&!x.partial_errors).length,found:rows.reduce((n,x)=>n+x.found,0),selected:rows.reduce((n,x)=>n+x.selected,0),grouped:rows.reduce((n,x)=>n+x.grouped,0),last_useful:Math.max(0,...rows.filter(x=>x.found).map(x=>x.at)),first_at:Math.min(...rows.map(x=>x.at)),scanned:rows.reduce((n,x)=>n+(x.scanned||0),0),ad_excluded:rows.reduce((n,x)=>n+(x.ad_excluded||0),0),scan_runs:rows.filter(x=>Number.isFinite(x.scanned)).length,age_count:rows.reduce((n,x)=>n+(x.age_count||0),0),age_hours_sum:rows.reduce((n,x)=>n+Math.max(0,x.mean_age_hours||0)*(x.age_count||0),0)};

}
function sourceUsefulness(r,n=Date.now()/1000){
 if(!r||r.runs<5||!r.first_at||n-r.first_at<7*86400||r.found<5)return null;
 const clamp=x=>Math.min(1,Math.max(0,x));
 // Proxies, not fact checking: selection yield, contribution vs overlap,
 // technical accessibility, recency and explicit ad markers (when observed).
 const components=[[30,clamp((r.selected||0)/r.found)],[20,clamp(r.success/r.runs)]];
 if((r.selected||0)+(r.grouped||0)>0)components.push([25,clamp(r.selected/(r.selected+r.grouped))]);
 if(r.age_count>0)components.push([15,1-clamp(r.age_hours_sum/r.age_count/168)]);
 if(r.scan_runs>=3&&r.scanned>0)components.push([10,1-clamp(r.ad_excluded/r.scanned)]);
 return Math.round(100*components.reduce((n,[w,v])=>n+w*v,0)/components.reduce((n,[w,v])=>n+w,0));
}
function sourceRows(j){
 const p=$("sourcePanel");p.replaceChildren();let list=node("div","source-list");
 for(const s of j.sources){
  let st=j.latest.filter(x=>x.id===s.id),ok=st.filter(x=>["ok","empty"].includes(x.state)&&!x.partial_errors).length,err=st.filter(x=>x.state==="error").length,partial=st.filter(x=>x.partial_errors&&x.state!=="error").length;
  let card=node("div","source-card"),left=node("div"),title=node("h3","",s.name),link=safeUrl(s.url);
  if(link){let a=node("a","",s.name+" ↗");a.href=link;a.target="_blank";a.rel="noopener noreferrer";title.replaceChildren(a)}
  left.append(title,node("p","",s.topics.map(k=>TOPICS[k]?.label||k).join(" · ")));
  let right=node("div","stat"),summary=!s.enabled?"Нужен необязательный ключ":!st.length?"Ещё не проверен":err&&ok?ok+" успешн. · "+err+" ошибок":err?"Ошибка загрузки":partial?"Неполная загрузка":st.some(x=>x.state==="ok")?"Есть материалы":"Нет новых материалов";
  right.append(node("div","",summary),node("div","",st.length?st.map(x=>(TOPICS[x.topic]?.label||x.topic)+": "+x.found).join(" · "):""));
  const observed=observedSourceStats(s.id),r=observed&&observed.runs>=(s.stats?.runs||0)?observed:s.stats;if(r?.runs){right.append(node("div","",Math.round(100*r.success/r.runs)+"% успешных · "+r.runs+(observed?" проверок на устройстве":" замеров сервера")+" (до 14 дн.)"));right.append(node("div","",r.found+" найдено · "+r.selected+" отобрано · "+r.grouped+" объединено"));if(r.last_useful)right.append(node("div","","Последний найденный материал: "+fmt(r.last_useful*1000)));let merit=sourceUsefulness(r);right.append(node("div","",merit===null?(r.runs>=5&&r.first_at&&Date.now()/1000-r.first_at>=7*86400&&r.found<5?"Полезность: пока мало материалов":"Полезность: накапливаем данные (от 7 дней)"):"Индекс полезности: "+merit+" / 100"));if(r.scan_runs&&r.scanned)right.append(node("div","",r.ad_excluded+" с рекламными маркерами из "+r.scanned+" проверенных публикаций"));}
  if(err||partial)right.append(node("div","",st.filter(x=>x.state==="error"||x.partial_errors).map(x=>x.detail).join(" · ")));
  card.append(left,right);list.append(card)
 }
 p.append(list);$("update").textContent="Источники · "+j.sources.length+" · полезность и доступность, не проверка фактов";
}
async function loadSources(show){
 if(show){notice("Проверяем состояние источников…");if(latestSources)sourceRows(latestSources);else $("sourcePanel").replaceChildren(node("div","empty","Загружаем статистику…"))}
 if(!show&&Date.now()-lastSourceFetch<20000)return;
 try{
  if(!sourceRequest){lastSourceFetch=Date.now();sourceRequest=fetchJSON("/api/sources",{cache:"no-store"},80000).finally(()=>{sourceRequest=null})}
  const j=await sourceRequest;latestSources=j;if(!j.demo)rememberSourceRuns(j);
  if(current==="sources"){sourceRows(j);notice("")}else if(!show)renderRail();
 }catch{if(show&&current==="sources")notice("Не удалось получить состояние источников. Попробуй обновить.")}
}
$("refresh").onclick=()=>current==="sources"?loadSources(true):load(true);$("search").oninput=()=>renderFeed();$("sort").onchange=e=>{mode=e.target.value;renderFeed()};
renderNav();renderFilters();renderPeriods();restoreSnapshot();renderFeed();load();if("serviceWorker"in navigator)navigator.serviceWorker.register("/sw.js",{scope:"/"}).catch(()=>{});

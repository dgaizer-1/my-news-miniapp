"""Public and optional free-key source adapters. No vendor-paid APIs."""
from __future__ import annotations
import asyncio, copy, json, os, re, time
from datetime import timedelta
from urllib.parse import urlsplit, urljoin
from xml.etree import ElementTree as ET
import httpx
from lxml import html as lx
from .core import *

UA=os.getenv("NEWS_USER_AGENT","MyNewsMiniapp/2.3 (personal news reader; limited requests)")
def source(id,name,kind,topics,weight,url,**kw):
    return dict(id=id,name=name,kind=kind,topics=topics,weight=weight,url=url,**kw)

SOURCES=[
 source("kudago","KudaGo","aggregator",["afisha"],.85,"https://kudago.com/public-api/v1.4/events/",adapter="kudago"),
 source("timepad","Timepad","aggregator",["afisha"],.84,"https://api.timepad.ru/v1/events.json",adapter="timepad",optional="TIMEPAD_API_TOKEN"),
 source("mosbilet","Мосбилет","primary",["afisha"],.95,"https://t.me/s/mosbilet",adapter="telegram",moscow=True),
 source("ges2","ГЭС-2","primary",["afisha"],.98,"https://ges-2.org/calendar",adapter="site",moscow=True,pattern=r"/(event|exhibition|project|program|calendar|[a-z0-9-]{8,})"),
 source("mosmuseum","Музей Москвы","primary",["afisha"],.98,"https://mosmuseum.ru/",adapter="site",moscow=True,pattern=r"/(events?|exhibitions?|afisha|activities|news)/"),
 source("tretyakov","Третьяковская галерея","primary",["afisha"],.98,"https://www.tretyakovgallery.ru/exhibitions/",adapter="site",moscow=True,pattern=r"/(exhibitions|events)/"),
 source("restoclub","Restoclub","aggregator",["restaurants"],.81,"https://www.restoclub.ru/msk/search/novye-restorany-kafe-i-bary-v-moskve",adapter="site",moscow=True,current_list=True,pattern=r"/msk/place/"),
 source("greatlist","GreatList","editorial",["restaurants"],.86,"https://greatlist.ru/msk/new/",adapter="site",moscow=True,current_list=True,pattern=r"/msk/(?!new/?$|search|map|category)"),
 source("afisha_rest","Афиша Restaurants","editorial",["restaurants"],.78,"https://www.afisha.ru/msk/restaurants/",adapter="site",moscow=True,pattern=r"/(article|restaurant|msk/restaurant)/"),
 source("city","The City","editorial",["afisha","restaurants","city_life"],.83,"https://thecity.m24.ru/",adapter="site",moscow=True,pattern=r"/articles/\d+"),
 source("moskvich","Москвич Mag","editorial",["restaurants","city_life"],.83,"https://moskvichmag.ru/",adapter="site",moscow=True,pattern=r"/(gorod|restorany-i-bary|kultura)/"),
 source("mos","mos.ru","primary",["city_life"],.91,"https://www.mos.ru/news/",adapter="site",moscow=True,pattern=r"/news/item/"),
 source("sysoev","СысоевFM","editorial",["restaurants"],.78,"https://t.me/s/sysoevfm",adapter="telegram"),
 source("instafood","Instafoodpassion","editorial",["restaurants"],.70,"https://t.me/s/instafoodpassion",adapter="telegram"),
 source("tasty","Tasty Food Moscow","editorial",["restaurants"],.70,"https://t.me/s/tastyfoodmsk",adapter="telegram",moscow=True),
 source("tvoya","Твоя Москва","editorial",["city_life","restaurants","afisha"],.73,"https://t.me/s/tvoya_moscow",adapter="telegram",moscow=True),
 source("restin","Rest in Moscow","editorial",["restaurants"],.70,"https://t.me/s/restinmsk",adapter="telegram",moscow=True),
 source("barin","Bar in Moscow","editorial",["restaurants"],.70,"https://t.me/s/barinmsk",adapter="telegram",moscow=True),
 source("moskvich_tg","Москвич Mag · Telegram","editorial",["city_life","restaurants"],.83,"https://t.me/s/moskvichmag",adapter="telegram",moscow=True),
 source("openai","OpenAI","primary",["ai"],.97,"https://openai.com/news/rss.xml",adapter="rss",fallback="https://openai.com/news/",pattern=r"/index/"),
 source("anthropic","Anthropic","primary",["ai"],.97,"https://www.anthropic.com/news",adapter="site",pattern=r"/news/"),
 source("deepmind","Google DeepMind","primary",["ai"],.96,"https://deepmind.google/blog/rss.xml",adapter="rss",fallback="https://deepmind.google/blog/",pattern=r"/blog/"),
 source("hf","Hugging Face","primary",["ai"],.92,"https://huggingface.co/blog/feed.xml",adapter="rss",fallback="https://huggingface.co/blog",pattern=r"/blog/"),
 source("deepseek","DeepSeek","primary",["ai"],.96,"https://api-docs.deepseek.com/updates/",adapter="site",pattern=r"/news/"),
 source("qwen","Qwen","primary",["ai"],.96,"https://qwen.ai/blog",adapter="site",pattern=r"/blog"),
 source("mistral","Mistral AI","primary",["ai"],.96,"https://mistral.ai/news/",adapter="site",pattern=r"/news/"),
 source("habr","Хабр · ИИ","editorial",["ai"],.77,"https://habr.com/ru/rss/hubs/artificial_intelligence/all/?fl=ru",adapter="rss",fallback="https://habr.com/ru/hubs/artificial_intelligence/articles/",pattern=r"/ru/(articles|news)/\d+"),
 source("verge","The Verge","editorial",["ai"],.82,"https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",adapter="rss",fallback="https://www.theverge.com/artificial-intelligence",pattern=r"/(news|ai-artificial-intelligence|tech)/"),
 source("techcrunch","TechCrunch","editorial",["ai"],.83,"https://techcrunch.com/category/artificial-intelligence/feed/",adapter="rss",fallback="https://techcrunch.com/category/artificial-intelligence/",pattern=r"/\d{4}/\d{2}/\d{2}/"),
 source("kp_tg","Кинопоиск · Telegram","editorial",["movies","series"],.89,"https://t.me/s/kinopoisk",adapter="telegram"),
 source("filmru_tg","Film.ru · Telegram","editorial",["movies","series"],.84,"https://t.me/s/filmru",adapter="telegram"),
 source("kinoafisha_tg","КиноАфиша · Telegram","editorial",["movies","series"],.80,"https://t.me/s/kinoafishainfo",adapter="telegram"),
 source("kinoteatr_tg","Кино-Театр.Ру · Telegram","editorial",["movies","series"],.84,"https://t.me/s/kino_teatrru",adapter="telegram"),
 source("kinotv_tg","КИНОТВ · Telegram","editorial",["movies","series"],.85,"https://t.me/s/kinotvnews",adapter="telegram"),
 source("kinoart_tg","Искусство кино · Telegram","editorial",["movies"],.89,"https://t.me/s/kinoartru",adapter="telegram"),
 source("seance_tg","Сеанс · Telegram","editorial",["movies"],.87,"https://t.me/s/seance_light",adapter="telegram"),
 source("ohmyshows_tg","Oh, my shows! · авторский канал","editorial",["series"],.70,"https://t.me/s/myshows_daily",adapter="telegram",editorial_hint="series"),
 source("tmdb","TMDB","aggregator",["movies","series"],.90,"https://api.themoviedb.org/3/discover/",adapter="tmdb",optional="TMDB_API_KEY"),
 source("tvmaze","TVmaze","aggregator",["series"],.83,"https://api.tvmaze.com/schedule/web",adapter="tvmaze"),
 # 2.3 — public endpoints only. No required keys; slower independent sources
 # have their own bounded polling interval so they do not burden each AI refresh.
 source("ollama","Ollama · релизы","primary",["ai"],.96,"https://api.github.com/repos/ollama/ollama/releases",adapter="github",interval=10800),
 source("vllm","vLLM · релизы","primary",["ai"],.96,"https://api.github.com/repos/vllm-project/vllm/releases",adapter="github",interval=10800),
 source("lmstudio","LM Studio","primary",["ai"],.95,"https://lmstudio.ai/blog",adapter="site",pattern=r"^/blog/[^/]+/?$",interval=10800,detail_limit=4,list_date=True),
 source("nvidia_dev","NVIDIA Developer Blog","primary",["ai"],.95,"https://developer.nvidia.com/blog/feed/",adapter="rss",interval=10800,feed_only=True),
 source("simonw","Simon Willison","editorial",["ai"],.88,"https://simonwillison.net/atom/everything/",adapter="rss",interval=3600,feed_only=True),
 source("kimi","Moonshot AI · Kimi","primary",["ai"],.96,"https://www.kimi.com/en/blog/",adapter="site",pattern=r"^/en/blog/[^/]+/?$",interval=10800,detail_limit=4,list_date=True),
 source("hf_papers","Hugging Face · Daily Papers","aggregator",["ai"],.83,"https://huggingface.co/api/daily_papers",adapter="papers",interval=21600),
 source("latent","Latent Space","editorial",["ai"],.85,"https://latent.space/feeds/no-ainews.xml",adapter="rss",interval=10800,feed_only=True),
 source("bolshoi","Большой театр","primary",["afisha"],.98,"https://t.me/s/bolshoi_theatre",adapter="telegram",moscow=True,venue="Большой театр",interval=3600),
 source("philarmonia","Московская филармония","primary",["afisha"],.97,"https://t.me/s/mosfilarmonia",adapter="telegram",moscow=True,interval=3600),
 source("pushkin","Пушкинский музей","primary",["afisha"],.98,"https://t.me/s/TheArtsMuseum",adapter="telegram",moscow=True,venue="Пушкинский музей",interval=3600),
 source("rusimp","Музей русского импрессионизма","primary",["afisha"],.98,"https://t.me/s/rusimp_museum",adapter="telegram",moscow=True,venue="Музей русского импрессионизма",interval=3600),
 source("planetarium","Московский планетарий","primary",["afisha"],.98,"https://t.me/s/planetarium_mos",adapter="telegram",moscow=True,venue="Московский планетарий",interval=3600),
 source("zaryadye","Парк Зарядье","primary",["afisha"],.97,"https://t.me/s/zaryadye_official",adapter="telegram",moscow=True,interval=3600),
 source("okko","Okko Кино","primary",["movies","series"],.91,"https://t.me/s/okkomovies",adapter="telegram",platform=True,interval=21600),
 source("start","START","primary",["movies","series"],.91,"https://t.me/s/start_shows",adapter="telegram",platform=True,interval=21600),
 source("premier","PREMIER","primary",["movies","series"],.91,"https://t.me/s/premieronline",adapter="telegram",platform=True,interval=21600),
 source("streamingverse","Into the streaming-verse","editorial",["movies","series"],.76,"https://t.me/s/streamingverse",adapter="telegram",interval=21600),
 source("kinokotik","КиноКотик","editorial",["movies","series"],.76,"https://t.me/s/kinokotik",adapter="telegram",interval=21600),
 source("myshows","MyShows · редакция","editorial",["series"],.86,"https://myshows.me/news/",adapter="site",pattern=r"^/news/\d+/[^/]+/?$",interval=21600,detail_limit=4),
 source("timeout","Time Out Москва","editorial",["restaurants","city_life","afisha"],.78,"https://t.me/s/timeoutmoscow",adapter="telegram",moscow=True,interval=7200),
 source("deptrans","Дептранс Москвы","primary",["city_life"],.91,"https://t.me/s/dtroad",adapter="telegram",moscow=True,transport=True,interval=7200)
]
class SourceError(Exception): pass

def domain(u):return (urlsplit(u).hostname or "").lower().removeprefix("www.")
def same_domain(a,b):return domain(a)==domain(b)
def allowed_for(u,s):
    return bool(safe_url(u) and any(same_domain(u,z) for z in [s["url"],s.get("fallback",s["url"])]))

class Collector:
    def __init__(self,client,concurrency=8):
        self.client=client;self.sem=asyncio.Semaphore(concurrency);self.host_sems={};self.page_cache={};self.page_locks={}
        # Bound entire adapters as well as requests. Wait for a slot before timing the HTTP operation.
        self.source_sem=asyncio.Semaphore(6);self.topic_sems={};self.results={};self.host_cooldown={}
    async def get(self,url,s,params=None,headers=None):
        # A channel used for both movies and series is fetched only once during a refresh.
        if s.get("adapter")=="telegram" and params is None and headers is None:
            async with self.page_locks.setdefault(url,asyncio.Lock()):
                cached=self.page_cache.get(url)
                if cached and time.monotonic()-cached[0]<120:return cached[1]
                raw=await self._get_uncached(url,s)
                if len(raw)<1_500_000:
                    self.page_cache={k:v for k,v in self.page_cache.items() if time.monotonic()-v[0]<120}
                    if len(self.page_cache)>=24:self.page_cache.pop(next(iter(self.page_cache)))
                    self.page_cache[url]=(time.monotonic(),raw)
                return raw
        return await self._get_uncached(url,s,params,headers)
    async def _get_uncached(self,url,s,params=None,headers=None):
        # Only known source domains; never follow arbitrary remote redirect URLs.
        next_url=url
        for _ in range(3):
            if not allowed_for(next_url,s):raise SourceError("redirect outside source domain")
            async with self.host_sems.setdefault(domain(next_url),asyncio.Semaphore(2)),self.sem,asyncio.timeout(15):
                if self.host_cooldown.get(domain(next_url),0)>time.monotonic():raise SourceError("HTTP 429: временно отложено")
                async with self.client.stream("GET",next_url,params=params,headers=headers) as r:
                    if r.status_code in {301,302,303,307,308}:
                        next_url=urljoin(str(r.url),r.headers.get("location",""));params=None;continue
                    if r.status_code==429:
                        try:delay=max(60,min(3600,int(r.headers.get("retry-after","300"))))
                        except ValueError:delay=300
                        self.host_cooldown[domain(next_url)]=time.monotonic()+delay
                    if r.status_code!=200:raise SourceError(f"HTTP {r.status_code}")
                    chunks=[];size=0
                    async for chunk in r.aiter_bytes():
                        size+=len(chunk)
                        if size>3_000_000:raise SourceError("response too large")
                        chunks.append(chunk)
                    return b"".join(chunks).decode(r.encoding or "utf-8","replace")
        raise SourceError("redirect loop")
    async def json(self,url,s,params=None,headers=None):
        return json.loads(await self.get(url,s,params,headers))

def tree(raw):return lx.fromstring(raw)
def node_text(n):return plain(" ".join(n.itertext()))
def first(arr):return arr[0] if arr else None
def meta(doc,*names):
    for name in names:
        hit=doc.xpath('//meta[@property=$n or @name=$n or @itemprop=$n]/@content',n=name)
        if hit:return hit[0]
    return ""
def dt(v):return parse_date(v)
def jsonld(doc):
    records=[]
    def walk(v):
        if isinstance(v,list):
            for x in v:walk(x)
        elif isinstance(v,dict):
            if "@type" in v:records.append(v)
            for k in ("@graph","itemListElement","item","mainEntity","subjectOf"):
                if k in v:walk(v[k])
    for script in doc.xpath('//script[@type="application/ld+json"]/text()'):
        try:walk(json.loads(script))
        except (ValueError,TypeError):continue
    return records
def image_of(r):
    v=r.get("image","")
    if isinstance(v,list):v=first(v) or ""
    if isinstance(v,dict):v=v.get("url") or v.get("contentUrl") or ""
    return v if isinstance(v,str) else ""
def event_record(r):return "event" in str(r.get("@type","")).lower()
def place_of(r):
    loc=r.get("location")
    if not isinstance(loc,dict):return str(loc or ""),""
    addr=loc.get("address")
    if isinstance(addr,dict):addr=", ".join(str(addr.get(k,"")) for k in ("streetAddress","addressLocality") if addr.get(k))
    return loc.get("name",""),str(addr or "")

def make_checked(topic,s,title,url,**fields):
    title=plain(title)
    for k in ("place","address"):fields[k]=plain(fields.get(k))
    venue=fields["place"]+" "+fields["address"]
    if topic in ("afisha","restaurants","city_life") and match(venue,OTHER_CITY) and not match(venue,Moscow):return None
    txt=title+" "+plain(fields.get("text"))+" "+venue
    if not relevant(topic,txt,moscow=s.get("moscow",False),primary=s["kind"]=="primary"):return None
    if topic=="city_life" and s.get("transport") and not (match(txt,TRANSPORT_CHANGE) and match(txt,["нов*","откро*","откры*","запуст*","измен*","перекро*","перекры*","огранич*","закро*","закры*","ремонт*","возобнов*","продл*"])):return None
    if topic=="ai" and s.get("id")=="nvidia_dev" and not match(txt,AI_TERMS):return None
    if topic=="afisha" and fields.get("extra",{}).get("ticket_notice"):
        if not ticket_notice_fresh(fields.get("published"),fields["extra"]):return None
        return make_item(topic,s,title,url,**fields)
    if topic in ("movies","series"):
        kind=film_editorial_kind(topic,txt,s.get("editorial_hint"))
        if s.get("platform") and not film_noise(txt):
            # Platform teasers often say "с 5 января" rather than "выйдет".
            # Only treat as upcoming when title/type and clear forward date coexist.
            if kind is None and match(txt,SERIES_TERMS if topic=="series" else FILM_TERMS) and match(txt,["смотрите","смотреть","премьер*"]):
                hits=set(re.findall(r"\bс\s+(\d{1,2})\s+("+"|".join(MONTHS)+r")\b",txt.lower()))
                pub=fields.get("published")
                if len(hits)==1 and pub:
                    day,month=next(iter(hits));pub=pub.astimezone(MSK)
                    for year in (pub.year,pub.year+1):
                        try:release=datetime(year,MONTHS[month],int(day),tzinfo=MSK)
                        except ValueError:continue
                        if pub.date()<release.date() and now().astimezone(MSK).date()<release.date() and (release-pub).days<=60:
                            kind="upcoming";break
        if not kind or not editorial_fresh(fields.get("published")):return None
        if s.get("platform") and kind not in ("release","upcoming"):return None
        fields.setdefault("extra",{}).update(content_kind="editorial",editorial_kind=kind,editorial_label=FILM_KIND_LABEL[kind],date_note="Дата публикации, а не премьеры")
        # Recommendations can include films of any release year. Never infer title ratings.
        fields["genres"]=[FILM_KIND_LABEL[kind]]
        if s.get("platform"):
            fields["extra"].update(platform_announcement=True,editorial_label="Анонс площадки" if kind=="upcoming" else "Новинка площадки")
        if topic=="series" and match(txt,NEW_SEASON):fields["extra"]["new_season"]=True
    elif not fresh(topic,fields.get("published"),fields.get("start"),fields.get("end")):
        if not (topic=="restaurants" and s.get("current_list") and not fields.get("published")):return None
        fields.setdefault("extra",{})["date_note"]="В разделе новых заведений; дата открытия не указана"
    return make_item(topic,s,title,url,**fields)

MONTHS={"января":1,"февраля":2,"марта":3,"апреля":4,"мая":5,"июня":6,"июля":7,"августа":8,"сентября":9,"октября":10,"ноября":11,"декабря":12}

def telegram_event_date(text,published):
    """Only one unambiguous calendar date with explicit clock time from the post."""
    if not published:return None
    pattern=r"(?<!\d)(\d{1,2})\s+("+"|".join(MONTHS)+r")(?:\s+(20\d{2}))?\s*[,—–-]?\s*(?:в\s+)?([01]?\d|2[0-3]):([0-5]\d)\b"
    hits=set(re.findall(pattern,text.lower()))
    if len(hits)!=1:return None
    # A single date accompanying a sale/registration launch need not be the show date.
    if is_ticket_notice(text):return None
    day,month,year,hour,minute=next(iter(hits));pub=published.astimezone(MSK)
    for y in ([int(year)] if year else [pub.year,pub.year+1]):
        try:d=datetime(y,MONTHS[month],int(day),int(hour),int(minute),tzinfo=MSK)
        except ValueError:continue
        if d.date()<pub.date() or (d-pub).days>60:continue
        return d
    return None

def telegram_sale_date(text,published):
    if not published:return None
    # Parse only opening language immediately before an explicit date and time.
    opening=r"(?:старт продаж|начало продаж|продажа билетов (?:начн[её]тся|откроется)|билеты поступят в продажу|регистрация (?:начн[её]тся|откроется))"
    dates=r"(\d{1,2})\s+("+"|".join(MONTHS)+r")(?:\s+(20\d{2}))?\s*[,—–-]?\s*(?:в\s+)?([01]?\d|2[0-3]):([0-5]\d)\b"
    hits=set(re.findall(opening+r"\s*[:—–-]?\s*"+dates,text.lower()))
    if len(hits)!=1:return None
    day,month,year,hour,minute=next(iter(hits));pub=published.astimezone(MSK)
    for y in ([int(year)] if year else [pub.year,pub.year+1]):
        try:d=datetime(y,MONTHS[month],int(day),int(hour),int(minute),tzinfo=MSK)
        except ValueError:continue
        if pub.date()<=d.date() and (d-pub).days<=60:return d
    return None

def ticket_link_from_text(txt):
    for a in txt.xpath(".//a[@href]"):
        label=node_text(a).lower()
        link=safe_url(a.get("href"))
        if link and match(label,["билет*","регистраци*","зарегистрир*","записаться","купить билет","бронь","забронировать"]):
            return link
    return ""

def event_fields(record,base):
    start_raw=record.get("startDate");end_raw=record.get("endDate")
    start=dt(start_raw);end=dt(end_raw)
    extra={}
    if start and isinstance(start_raw,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",start_raw):
        extra["time_unknown"]=True
        if not end:end=start+timedelta(days=1)-timedelta(seconds=1)
    if end and isinstance(end_raw,str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}",end_raw):
        end=end+timedelta(days=1)-timedelta(seconds=1)
    offers=record.get("offers") or {}
    if isinstance(offers,list):offers=first(offers) or {}
    price=""
    if isinstance(offers,dict):
        if offers.get("price") is not None:price=str(offers["price"])+" "+str(offers.get("priceCurrency",""))
        u=safe_url(offers.get("url"),base)
        if u:extra["ticket_url"]=u
        status=str(offers.get("availability","")).lower()
        if "soldout" in status or "outofstock" in status:extra["ticket_status"]="sold_out"
    if any(v in str(record.get("eventStatus","")).lower() for v in ("cancelled","canceled","postponed")):return None
    return dict(start=start,end=end,price=price,extra=extra)

def telegram_items(raw,s,topic,cancelled=None,diagnostics=None):
    doc=tree(raw);out=[];invalid=set();scanned=0;ads=0
    messages=doc.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," tgme_widget_message ")]')
    if not messages and s.get("interval"):raise SourceError("Нет публичной ленты сообщений / требуется проверка разметки")
    for msg in messages:
        txt=first(msg.xpath('.//*[contains(concat(" ",normalize-space(@class)," ")," tgme_widget_message_text ")]'))
        if txt is None:continue
        text=node_text(txt); published=dt(first(msg.xpath('.//time/@datetime')))
        if published and now()-timedelta(days=14)<=published<=now()+timedelta(minutes=10):
            scanned+=1;ads+=match(text,AD)
        post=msg.get("data-post") or ""
        permalink=first(msg.xpath('.//a[contains(@class,"tgme_widget_message_date")]/@href'))
        url=safe_url(permalink or ("https://t.me/"+post if post else ""))
        if not url or domain(url)!="t.me" or not re.search(r"/\d+$",urlsplit(url).path):continue
        style=first(msg.xpath('.//a[contains(@class,"photo_wrap") or contains(@class,"video_thumb")]/@style')) or ""
        m=re.search(r"url\(['\"]?([^)'\"]+)",style)
        # A Telegram timestamp is publication time, never an event date.
        extra={};start=None
        if topic=="afisha":
            if event_cancelled(text):
                # Only invalidate the cancellation post itself and a single, explicitly
                # labelled original announcement on the very same Telegram channel.
                invalid.add(canonical(url))
                channel=urlsplit(url).path.strip("/").split("/")[0].lower()
                linked=set()
                for a in txt.xpath(".//a[@href]"):
                    u=safe_url(a.get("href"));p=urlsplit(u).path.strip("/").split("/")
                    if domain(u)=="t.me" and len(p)==2 and p[0].lower()==channel and p[1].isdigit() and match(node_text(a),["анонс*","пост","мероприяти*","концерт*","спектакл*","выставк*"]):
                        linked.add(canonical(u))
                if len(linked)==1:invalid.update(linked)
                continue
            if s["kind"]=="primary" and is_ticket_notice(text):
                extra["ticket_notice"]=True
                extra["date_note"]="Объявление организатора о продаже / регистрации; наличие билетов не проверено"
                sale=telegram_sale_date(text,published)
                if sale:extra["ticket_sale_at"]=iso(sale)
            else:
                start=telegram_event_date(text,published)
                if start and not event_in_window(start,None):continue
            if start:extra["date_note"]="Дата и время указаны в публикации; проверьте оригинал"
            elif not extra.get("ticket_notice"):extra["date_note"]="Дата мероприятия не подтверждена; проверьте оригинал"
            ticket=ticket_link_from_text(txt)
            if ticket:extra["ticket_url"]=ticket
        item=make_checked(topic,s,shorten(text,125),url,text=text,published=published,image=m.group(1) if m else "",start=start,extra=extra,place=s.get("venue","") if topic=="afisha" else "")
        if item:
            out.append(item)
    if cancelled is not None:cancelled.update(invalid)
    if diagnostics is not None:diagnostics.update(scanned=scanned,ad_excluded=ads)
    return sorted((i for i in out if canonical(i["url"]) not in invalid),key=lambda x:x["published"] or "",reverse=True)[:12]

def rss_entries(raw):
    root=ET.fromstring(raw)
    def local(tag):return tag.rsplit("}",1)[-1].lower()
    for e in root.iter():
        if local(e.tag) not in {"item","entry"}:continue
        def value(*keys):
            for key in keys:
                for child in e:
                    if local(child.tag)==key:
                        v="".join(child.itertext()).strip()
                        if v:return v
            return ""
        link=value("link")
        if not link:
            link=next((x.get("href","") for x in e if local(x.tag)=="link" and x.get("rel","alternate")=="alternate"),"")
        image=next((x.get("url","") for x in e.iter() if local(x.tag) in {"thumbnail","content","enclosure"} and x.get("url") and (x.get("medium")=="image" or "image" in x.get("type","") or local(x.tag)=="thumbnail")),"")
        # An Atom <updated> field alone doesn't prove the original publication date.
        yield dict(title=plain(value("title")),url=link,text=plain(value("encoded","description","summary","content")),published=dt(value("pubdate","published","date")),updated=dt(value("updated")),image=image)

async def rss(c,s,topic):
    try:
        raw=await c.get(s["url"],s)
        entries=list(rss_entries(raw))
    except (SourceError,ET.ParseError,httpx.HTTPError,TimeoutError):
        if s.get("fallback"):return await site(c,s,topic,s["fallback"])
        raise
    entries=[e for e in entries if e["title"] and allowed_for(e["url"],s)]
    # enrich a few candidate articles if feed only has teaser; individual failures don't discard a dated item.
    dated=sorted((e for e in entries if fresh(topic,e["published"])),key=lambda e:e["published"],reverse=True)
    unknown=sorted((e for e in entries if not e["published"] and fresh(topic,e["updated"])),key=lambda e:e["updated"],reverse=True)
    async def enrich(e):
        e.pop("updated",None)
        if not s.get("feed_only") and (not e["published"] or len(e["text"])<350):
            try:
                doc=tree(await c.get(e["url"],s))
                d=extract_article(doc,e["url"])
                if len(d["text"])>len(e["text"]):e["text"]=d["text"]
                if not e["image"]:e["image"]=d["image"]
                if not e["published"]:e["published"]=d["published"]
            except Exception:pass
        return make_checked(topic,s,**e)
    return [i for i in await asyncio.gather(*(enrich(e) for e in dated[:12]+([] if s.get("feed_only") else unknown[:max(0,min(3,12-len(dated)))]))) if i]

def extract_article(doc,url):
    records=jsonld(doc)
    r=next((z for z in records if any(k in str(z.get("@type","")).lower() for k in ("article","event","restaurant"))),{})
    headings=doc.xpath("//h1")
    title=plain(r.get("headline") or r.get("name") or meta(doc,"og:title","twitter:title") or (node_text(headings[0]) if headings else ""))
    published=dt(r.get("datePublished") or meta(doc,"article:published_time","datePublished","date","date_published"))
    if not published:
        published=dt(first(doc.xpath('//time[@datetime and (@itemprop="datePublished" or @pubdate)]/@datetime')))
    body=r.get("articleBody") or ""
    if not body:
        ps=doc.xpath("//article//p | //main//p")
        body=" ".join(node_text(p) for p in ps[:30] if len(node_text(p))>30)
    text=plain(body or r.get("description") or meta(doc,"description","og:description"))
    place,address=place_of(r)
    ef=event_fields(r,url) if event_record(r) else dict(start=None,end=None,price="",extra={})
    if ef is None:ef=dict(start=None,end=None,price="",extra={});published=None
    return dict(title=title,url=url,text=text,image=safe_url(image_of(r) or meta(doc,"og:image","twitter:image"),url),published=published,place=place,address=address,**ef)

async def site(c,s,topic,url=None,cancelled=None,diagnostics=None):
    url=url or s["url"]
    raw=await c.get(url,s);doc=tree(raw);found=[]
    # Structured listing data first.
    for r in jsonld(doc):
        if not event_record(r):continue
        u=safe_url(r.get("url"),url)
        if not allowed_for(u,s):continue
        place,address=place_of(r)
        ef=event_fields(r,u)
        if ef is None:
            if cancelled is not None:cancelled.add(canonical(u))
            continue
        item=make_checked(topic,s,plain(r.get("name")),u,text=plain(r.get("description")),image=safe_url(image_of(r),url),published=dt(r.get("datePublished")),place=place,address=address,**ef)
        if item:found.append(item)
    # Fetch real article details, not generic navigation links. Prefer headline anchors.
    candidates=[];seen=set()
    for a in doc.xpath("//h1//a[@href]|//h2//a[@href]|//h3//a[@href]|//h4//a[@href]|//article//a[@href]|//main//a[@href]|//a[@href]"):
        u=safe_url(a.get("href"),url)
        if not allowed_for(u,s) or canonical(u)==canonical(url) or canonical(u) in seen:continue
        u_parts=urlsplit(u)
        if not re.search(s.get("pattern",r"/."),u_parts.path+("?"+u_parts.query if u_parts.query else "")):continue
        title=node_text(a) or a.get("title","")
        if len(title)<8 and not s.get("current_list"):continue
        seen.add(canonical(u))
        # Headline is a prefilter only for city topics, not a hard exclusion for primary AI.
        priority=2 if relevant(topic,title,moscow=s.get("moscow",False),primary=s["kind"]=="primary") else 0
        listed=None
        if s.get("list_date"):
            dates=set(re.findall(r"(?<!\d)20\d{2}-\d{2}-\d{2}(?!\d)",node_text(a)))
            dates.update(x for x in a.xpath(".//time/@datetime") if dt(x))
            if len(dates)==1:listed=dt(next(iter(dates)))
        candidates.append((priority,u,title,listed))
    candidates.sort(key=lambda a:a[0],reverse=True)
    detail_errors=0;detail_ok=0
    async def fetch(one):
        nonlocal detail_errors,detail_ok
        _,u,title,listed=one
        try:
            detail=tree(await c.get(u,s))
            detail_ok+=1
            if topic=="afisha" and any(event_record(r) and event_fields(r,u) is None for r in jsonld(detail)):
                if cancelled is not None:cancelled.add(canonical(u))
                return None
            d=extract_article(detail,u)
            d["title"]=d["title"] or title
            if listed and not d["published"]:d["published"]=listed
            # A curated new-place listing is explicitly current even without opening date.
            if s.get("current_list") and topic=="restaurants" and not d["published"]:
                d["text"]=d["text"] or title
                if not relevant(topic,d["title"]+" "+d["text"],moscow=True):
                    d["text"]="Ресторан / заведение из раздела новых мест. "+d["text"]
            return make_checked(topic,s,**d)
        except (SourceError,httpx.HTTPError,ValueError,TypeError,KeyError,TimeoutError):
            detail_errors+=1
            return None
    result=await asyncio.gather(*(fetch(x) for x in candidates[:s.get("detail_limit",7)]))
    found.extend(x for x in result if x)
    if diagnostics is not None:diagnostics["partial_errors"]=detail_errors
    if detail_errors and not detail_ok and not found:raise SourceError("All article details failed")
    if not candidates and not found:raise SourceError("No matching listing links; parser may need review")
    return found

async def kudago(c,s,topic,diagnostics=None):
    at=now();out=[]
    for page in (1,2):
        try:
            data=await c.json(s["url"],s,dict(fields="id,title,dates,place,site_url,images,description,price,is_free,categories,publication_date",location="msk",actual_since=int(at.timestamp()),actual_until=int((at+timedelta(days=7)).timestamp()),page_size=60,page=page,expand="place",text_format="plain"))
        except (SourceError,httpx.HTTPError,TimeoutError,ValueError):
            if not out:raise
            if diagnostics is not None:diagnostics["partial_errors"]=diagnostics.get("partial_errors",0)+1
            break
        for e in data.get("results",[]):
            dates=[(dt(d.get("start")),dt(d.get("end"))) for d in e.get("dates") or []]
            valid=[(a,b) for a,b in dates if event_in_window(a,b,at)]
            if not valid:continue
            start,end=min(valid,key=lambda z:max(z[0],at))
            p=e.get("place") or {}
            if not isinstance(p,dict):p={}
            title=plain(e.get("title"));text=plain(e.get("description"))
            ss=dict(s,moscow=True)
            img=(first(e.get("images") or []) or {}).get("image","")
            item=make_checked(topic,ss,title,e.get("site_url") or "",text=text,image=img,published=dt(e.get("publication_date")),start=start,end=end,place=p.get("title",""),address=p.get("address",""),price="Бесплатно" if e.get("is_free") else e.get("price",""),external_id="kudago:"+str(e.get("id")),extra={"sessions":[{"start":iso(a),"end":iso(b)} for a,b in sorted(valid,key=lambda z:z[0])[:80]]})
            if item:out.append(item)
        if not data.get("next"):break
    return out

async def timepad(c,s,topic):
    at=now();token=os.getenv("TIMEPAD_API_TOKEN","")
    data=await c.json(s["url"],s,dict(cities="Москва",limit=50,sort="+starts_at",fields="location,registration_data",starts_at_min=at.isoformat(),starts_at_max=(at+timedelta(days=7)).isoformat()),{"Authorization":"Bearer "+token})
    out=[]
    for e in data.get("values",[]):
        loc=e.get("location") or {};start=dt(e.get("starts_at"));end=dt(e.get("ends_at"))
        if not event_in_window(start,end,at):continue
        item=make_checked(topic,dict(s,moscow=True),plain(e.get("name")),e.get("url") or "",text=e.get("description_short") or e.get("description"),image=(e.get("poster_image") or {}).get("default_url",""),start=start,end=end,place=loc.get("name",""),address=loc.get("address",""),extra={"ticket_url":safe_url(e.get("url"))})
        if item:out.append(item)
    return out

async def tmdb(c,s,topic,diagnostics=None):
    key=os.getenv("TMDB_API_KEY","").strip();kind="movie" if topic=="movies" else "tv"
    at=now();start=(at-timedelta(days=183)).date().isoformat();end=at.date().isoformat()
    datekey="primary_release_date" if kind=="movie" else "first_air_date"
    out=[]
    for sort,page,min_votes in (("popularity.desc",1,30 if kind=="movie" else 10),("vote_average.desc",1,100 if kind=="movie" else 30),("popularity.desc",2,30 if kind=="movie" else 10)):
        try:
            data=await c.json(s["url"]+kind,s,{"api_key":key,"language":"ru-RU","sort_by":sort,datekey+".gte":start,datekey+".lte":end,"vote_count.gte":min_votes,"include_adult":"false","page":page})
        except (SourceError,httpx.HTTPError,TimeoutError,ValueError):
            if not out:raise
            if diagnostics is not None:diagnostics["partial_errors"]=diagnostics.get("partial_errors",0)+1
            continue
        for e in data.get("results",[]):
            d=dt(e.get("release_date") or e.get("first_air_date"));rating=e.get("vote_average") or 0
            if not fresh(topic,d) or rating<6.2:continue
            id=e.get("id")
            if not id:continue
            item=make_item(topic,s,e.get("title") or e.get("name") or "",f"https://www.themoviedb.org/{kind}/{id}",text=e.get("overview"),published=d,image="https://image.tmdb.org/t/p/w780"+e["poster_path"] if e.get("poster_path") else "",rating=rating,votes=e.get("vote_count"),external_id=f"tmdb:{kind}:{id}",extra={"availability":"Проверьте доступность в своём регионе","original_title":e.get("original_title") or e.get("original_name"),"tmdb_id":id})
            if item:out.append(item)
    return out

async def tvmaze(c,s,topic,diagnostics=None):
    at=now();date=at.astimezone(MSK).date()
    # Global streaming plus two broadcast schedules. Discover season premieres as well as brand-new shows.
    countries=[v.strip().upper() for v in os.getenv("TVMAZE_COUNTRIES","US,GB").split(",") if re.fullmatch(r"[A-Za-z]{2}",v.strip())][:3]
    requests=[c.json(s["url"],s,{"date":date.isoformat()}),c.json(s["url"],s,{"date":(date-timedelta(days=1)).isoformat()})]
    requests.extend(c.json("https://api.tvmaze.com/schedule",s,{"country":v,"date":date.isoformat()}) for v in countries)
    results=await asyncio.gather(*requests,return_exceptions=True)
    successes=[x for x in results if isinstance(x,list)]
    if not successes:raise SourceError("TVmaze schedules unavailable")
    if diagnostics is not None:diagnostics["partial_errors"]=len(results)-len(successes)
    data=[e for group in successes for e in group if isinstance(e,dict)]
    out=[];seen=set()
    for ep in data:
        show=(ep.get("_embedded") or {}).get("show") or ep.get("show") or {}
        id=show.get("id")
        season=ep.get("season") or 0
        returning=isinstance(season,int) and season>1 and ep.get("number")==1
        published=dt(ep.get("airdate")) if returning else dt(show.get("premiered"))
        if not id or not fresh(topic,published):continue
        identity=f"tvmaze:{id}:s{season}" if returning else f"tvmaze:{id}"
        if identity in seen:continue
        seen.add(identity)
        rating=(show.get("rating") or {}).get("average")
        if rating is not None and rating<6:continue
        name=show.get("name","")+(f" — сезон {season}" if returning else "")
        item=make_item(topic,s,name,ep.get("url") if returning and ep.get("url") else show.get("url",""),
                       text=show.get("summary"),published=published,
                       image=(show.get("image") or {}).get("original",""),rating=rating,
                       genres=show.get("genres") or [],external_id=identity,
                       extra={"availability":"Проверьте сервис просмотра","attribution":"TVmaze, CC BY-SA","release_label":"Старт нового сезона" if returning else "Дата выхода сериала"})
        if item:out.append(item)
    return out

async def github(c,s,topic):
    data=await c.json(s["url"],s,{"per_page":10},{"Accept":"application/vnd.github+json"})
    if not isinstance(data,list):raise SourceError("Unexpected GitHub releases response")
    out=[]
    for e in data:
        if not isinstance(e,dict) or e.get("draft") or e.get("prerelease"):continue
        d=dt(e.get("published_at"));url=safe_url(e.get("html_url"))
        if not fresh(topic,d) or domain(url)!="github.com":continue
        repo=s["url"].split("/repos/",1)[-1].removesuffix("/releases")
        if not urlsplit(url).path.lower().startswith("/"+repo.lower()+"/releases/tag/"):continue
        name=plain(e.get("name") or e.get("tag_name"))
        if not name:continue
        title=s["name"].split(" ·",1)[0]+" — релиз "+name
        body=plain(e.get("body"))
        # Preserve source wording; don't mistake prereleases or commit dates for releases.
        item=make_checked(topic,s,title,url,text=body,published=d,extra={"release_label":"Стабильный релиз"})
        if item:out.append(item)
    return out[:8]

async def papers(c,s,topic):
    data=await c.json(s["url"],s,{"limit":25,"sort":"trending"})
    if not isinstance(data,list):raise SourceError("Unexpected Daily Papers response")
    out=[]
    for row in data:
        if not isinstance(row,dict):continue
        paper=row.get("paper") or {}
        if not isinstance(paper,dict):continue
        id=str(paper.get("id",""))
        if not re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?",id):continue
        d=dt(paper.get("publishedAt"))
        title=plain(paper.get("title"));body=plain(paper.get("summary"))
        if not title or not match(title+" "+body,AI_INTEREST) or not match(title+" "+body,AI_TERMS):continue
        if not fresh(topic,d):continue
        item=make_item(topic,s,title,"https://huggingface.co/papers/"+id,text=body,published=d,extra={"research_paper":True},genres=["Исследования"])
        if item:out.append(item)
    return out[:8]

async def collect_one(c,s,topic):
    queued=time.monotonic()
    if s.get("optional") and not os.getenv(s["optional"],"").strip():
        return [],{"id":s["id"],"name":s["name"],"state":"optional","detail":"Не задан необязательный ключ","found":0,"ms":0}
    cancelled=set();diagnostics={}
    key=(s["id"],topic)
    memo=c.results.get(key)
    if memo and memo[0]>time.monotonic():
        items,st=copy.deepcopy(memo[1:])
        st["reused"]=True;st["queue_ms"]=0;st["ms"]=0
        items=[i for i in items if item_fresh(i)]
        st["found"]=len(items)
        return items,st
    async with c.topic_sems.setdefault(topic,asyncio.Semaphore(2)),c.source_sem:
        t=time.monotonic()
        try:
            adapter=s["adapter"]
            # Each individual HTTP request has a deadline AFTER its network slot is acquired.
            # Adapters have bounded numbers of requests; queued work is not discarded due to wait.
            if adapter=="telegram":items=telegram_items(await c.get(s["url"],s),s,topic,cancelled,diagnostics)
            elif adapter=="rss":items=await rss(c,s,topic)
            elif adapter=="site":items=await site(c,s,topic,cancelled=cancelled,diagnostics=diagnostics)
            elif adapter in ("kudago","tmdb","tvmaze"):items=await globals()[adapter](c,s,topic,diagnostics=diagnostics)
            else:items=await globals()[adapter](c,s,topic)
            status="ok" if items else "error" if diagnostics.get("partial_errors") else "empty"
            detail="Подходящие материалы" if items else "Нет подходящих материалов / требуется проверка парсера"
            if diagnostics.get("partial_errors"):detail+="; неполная загрузка: "+str(diagnostics["partial_errors"])+" ошибок"
        except Exception as e:
            items=[];status="error";detail=str(e)[:150] if isinstance(e,SourceError) else type(e).__name__
        st={"id":s["id"],"name":s["name"],"state":status,"detail":detail,"found":len(items),"ms":round((time.monotonic()-t)*1000),"queue_ms":round((t-queued)*1000),"cancelled_urls":sorted(cancelled),**diagnostics}
        delay=(min(s.get("interval",1800),1800) if status=="error" or diagnostics.get("partial_errors") else s.get("interval",0))
        if delay:c.results[key]=(time.monotonic()+delay,copy.deepcopy(items),copy.deepcopy(st))
        return items,st

async def enrich_tmdb(c,items,topic):
    s=next(x for x in SOURCES if x["id"]=="tmdb")
    key=os.getenv("TMDB_API_KEY","").strip()
    if not key:return
    region=os.getenv("WATCH_REGION","RU").upper()
    if not re.fullmatch(r"[A-Z]{2}",region):region="RU"
    kind="movie" if topic=="movies" else "tv"
    async def one(i):
        try:
            id=i["extra"]["tmdb_id"]
            data=await c.json("https://api.themoviedb.org/3/"+kind+"/"+str(id),s,{"api_key":key,"language":"ru-RU","append_to_response":"watch/providers"})
            i["tags"]=list(dict.fromkeys(i["tags"]+[g["name"] for g in data.get("genres",[]) if g.get("name")]))[:5]
            duration=data.get("runtime") or (first(data.get("episode_run_time",[])) or None)
            if duration:i["extra"]["duration"]=str(duration)+" мин"
            countries=data.get("production_countries") or []
            if countries:i["extra"]["country"]=", ".join(z.get("name","") for z in countries if z.get("name"))
            avail=(data.get("watch/providers") or {}).get("results",{}).get(region,{})
            names=list(dict.fromkeys(z.get("provider_name","") for k in ("flatrate","free","ads","rent","buy") for z in avail.get(k,[]) if z.get("provider_name")))
            if names:
                i["extra"]["availability"]=region+": "+", ".join(names[:5])+" (JustWatch; условия различаются)"
                i["extra"]["watch_url"]=safe_url(avail.get("link"))
            else:i["extra"]["availability"]="Нет данных о просмотре в "+region
        except Exception:pass
    await asyncio.gather(*(one(i) for i in items[:8] if i.get("extra",{}).get("tmdb_id")))

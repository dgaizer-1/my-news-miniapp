"""Pure functions for normalization, text analysis and deterministic ranking."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode, urljoin
from collections import Counter
import re, hashlib, math, html, unicodedata
from email.utils import parsedate_to_datetime
from lxml import html as lx

MSK = timezone(timedelta(hours=3))
UTC = timezone.utc
TOPICS = {
    "afisha": "Афиша", "restaurants": "Рестораны", "city_life": "Город",
    "movies": "Фильмы", "series": "Сериалы", "ai": "ИИ и технологии",
}
TTL = {"afisha":3600,"restaurants":21600,"city_life":7200,"movies":43200,"series":43200,"ai":1800}
AGE = {"afisha":7,"restaurants":30,"city_life":14,"ai":7,"movies":183,"series":183}
STOP = set("и в на с по для из а о от не это как что за к до у при же или об the a of in and for to new is are with from an".split())

def now(): return datetime.now(UTC)
def iso(dt): return dt.astimezone(UTC).isoformat() if dt else None
def parse_date(x):
    if x is None or x == "": return None
    if isinstance(x, (int,float)):
        try: return datetime.fromtimestamp(x, UTC)
        except (ValueError, OverflowError, OSError): return None
    try:
        s=str(x).strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}",s):
            d=datetime.fromisoformat(s).replace(tzinfo=MSK)
        else:
            d=datetime.fromisoformat(s.replace("Z","+00:00"))
        return d.replace(tzinfo=MSK) if not d.tzinfo else d.astimezone(UTC)
    except ValueError:
        try:
            d=parsedate_to_datetime(str(x))
            return d.replace(tzinfo=UTC) if not d.tzinfo else d.astimezone(UTC)
        except (ValueError,TypeError,OverflowError): pass
    return None

def plain(value):
    s=html.unescape(str(value or ""))
    if "<" in s:
        try: s=lx.fromstring("<div>"+s+"</div>").text_content()
        except (ValueError,TypeError): pass
    return re.sub(r"\s+"," ",s).strip()

def shorten(s,n=240):
    s=plain(s)
    if len(s)<=n:return s
    prefix=s[:n]; piece=prefix.rsplit(" ",1)[0] if " " in prefix else prefix
    return piece.rstrip(" ,;")[:n-1]+"…"

def safe_url(url,base=""):
    if not url or not str(url).strip():return ""
    try:
        u=urlsplit(urljoin(base,str(url or "")))
        if u.scheme not in {"https","http"} or not u.hostname or u.username or u.password:return ""
        return urlunsplit((u.scheme,u.netloc,u.path,u.query,""))
    except ValueError:return ""

def canonical(url):
    u=urlsplit(safe_url(url))
    pairs=[(k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if not (k.lower().startswith("utm_") or k.lower() in {"fbclid","gclid","yclid","ref","from"})]
    return urlunsplit((u.scheme.lower(),u.netloc.lower().removeprefix("www."),u.path.rstrip("/") or "/",urlencode(sorted(pairs)),""))

def words(t):
    return re.findall(r"[a-zа-яё0-9]+",unicodedata.normalize("NFKC",plain(t)).lower().replace("ё","е"))

def match(t,patterns):
    # Explicit roots marked with *. Never match short substrings inside a word.
    ws=words(t); whole=" "+" ".join(ws)+" "
    for p in patterns:
        p=p.lower().replace("ё","е")
        if p.endswith("*") and any(w.startswith(p[:-1]) for w in ws):return True
        if " "+p+" " in whole:return True
    return False

POLITICS=["сво","спецопераци*","минобороны","госдума","всу","обстрел*","боеприпас*","мобилизаци*"]
AD=["промокод","розыгрыш","ваканси*","ищем сотрудников","рекламный пост","реклама","партнерский материал","erid"]
AI_TERMS=["ai","llm","gpt*","claude","openai","anthropic","gemini","deepseek","qwen","llama","mistral","нейросет*","искусственный интеллект","ии","модел*","machine learning","model","models","agent*","агент*","inference","gpu","rag","hugging face","benchmark*","бенчмарк*","cuda","ollama","lm studio","vllm","kimi","llm serving","mlx","gguf","kv cache"]
AI_SIGNAL=["release*","introduc*","launch*","announc*","update*","new","research","benchmark*","open source","open weights","available","agent*","api","релиз*","анонс*","запуст*","представ*","выш*","обнов*","нов*","исследован*","доступ*","бенчмарк*"]
AI_INTEREST=["agent*","агент*","open source","open weights","открыт*","local","локальн*","inference","gpu","rag","fine tuning","fine-tun*","enterprise","корпоративн*","b2b","api","модел*","model*","benchmark*"]
Moscow=["москва","москве","москвы","московск*","мск","moscow","msk","патриарш*","хамовник*","арбат*","тверск*","вднх","зарядье","покровк*","пятницк*","останкин*","чистые пруды","китай город","даниловск*"]
OTHER_CITY=["санкт петербург","санкт петербурге","петербург","петербурге","петербурга","спб","казань","казани","сочи","екатеринбург","екатеринбурге","новосибирск","новосибирске","краснодар","краснодаре","нижний новгород","нижнем новгороде","калининград","калининграде","самара","самаре","ростов на дону","ростове на дону","уфа","уфе","пермь","перми","воронеж","воронеже","минск","минске"]
EVENT=["выстав*","концерт*","фестиваль*","спектак*","театр*","балет*","опера","экскурс*","лекци*","мастер класс","джаз","кинопоказ*","ярмарк*","маркет","стендап*","перформанс*","выходн*"]
RESTAURANT=["ресторан*","кафе","кофейн*","бар","бары","бистро","шеф*","бранч*","гастроном*","меню","кухня"]
CITY=["парк*","музе*","выстав*","набережн*","маршрут*","пространств*","городск*","каток","ярмарк*","сквер*","архитектур*","экскурс*","благоустройств*","площадк*","откры*","метро","трамва*","транспорт*","станци*","перекрыт*","движение","маршрут*"]

FILM_TERMS=["фильм*","кинопрокат*","кино","кинопремьер*","картина","картин*","кинолент*","полнометраж*","документальн*","фестивал*","кинематограф*","movie*","film*"]
SERIES_TERMS=["сериал*","сезон*","мини сериал","эпизод*","серии","серия","series","season*","episode*"]
FILM_NOISE=["мем*","слух*","личная жизнь","день рождения","кассовые сборы","кастинг","съёмки начались","съемки начались","папарацци","интервью","розыгрыш","скачать бесплатно","торрент*","утечка*","слив*","реакция фанатов","красная дорожка","красной дорожке","на красной дорожке","звезды на премьере","звезды на красной дорожке"]
FILM_REVIEW=["рецензи*","обзор*","разбор*","впечатлени*","понравил*","досмотрел*","посмотрел*","review*","критик*","советуемкино"]
FILM_REC=["что посмотреть","что смотреть","советуем*","рекоменду*","советую","подборк*","лучшие фильмы","лучшие сериалы","посмотрите","стоит посмотреть","what to watch","recommend*","чтопосмотреть","ктопосмотрел","кп чтопосмотреть"]
FILM_UPCOMING=["выйдет","выйдут","выходит","премьера состоится","предстоящ*","ожидаем*","скоро выйдет","в прокат выйдет","премьера в","премьеры месяца","премьеры недели","в прокат","coming soon","upcoming"]
FILM_RELEASE=["премьер*","вышел","вышла","вышли","уже доступен","уже доступна","уже доступны","новинк*","в кинотеатрах","на стримингах","на экранах","now streaming","release*","premiere*"]
FILM_KIND_LABEL={"recommendation":"Что посмотреть","review":"Рецензия","upcoming":"Анонс премьеры","release":"Новости премьеры"}
NEW_SEASON=["новый сезон","нового сезона","новом сезоне","новые сезоны","второй сезон","третьего сезона","финальный сезон","season premiere","new season"]
FILM_EDITORIAL_MAX_AGE=14

def film_noise(text):
    # Don't discard editorial recommendations explicitly labelled spoiler-free.
    body=re.sub(r"\bбез\s+спойлер\w*", "", " ".join(words(text)))
    return match(body,FILM_NOISE+AD+["спойлер*"])

def film_editorial_kind(topic,text,hint=None):
    if topic not in ("movies","series") or film_noise(text):return None
    film=match(text,FILM_TERMS);series=match(text,SERIES_TERMS)
    # "кино" alone is a weak signal when a series is explicitly discussed.
    if topic=="movies":
        if series and not match(text,["фильм*","кинолент*","полнометраж*","в прокат","в кинотеатрах","movie*","film*"]):return None
        if not film:return None
    elif not series:
        if hint!="series" or film:return None
    # Explicit future release is not a recommendation to watch it immediately.
    if match(text,["выйдет","выйдут","скоро выйдет","премьера состоится","предстоящ*","coming soon"]):return "upcoming"
    if match(text,FILM_REC):return "recommendation"
    if match(text,FILM_REVIEW):return "review"
    if match(text,["вышел","вышла","вышли","уже доступен","уже доступна","уже доступны","now streaming"]):return "release"
    if match(text,FILM_UPCOMING):return "upcoming"
    if match(text,FILM_RELEASE) and not match(text,["трейлер","тизер"]):return "release"
    return None

def editorial_fresh(published,at=None):
    at=at or now()
    return bool(published and at-timedelta(days=FILM_EDITORIAL_MAX_AGE)<=published<=at+timedelta(minutes=10))

TICKET_OPEN=["старт продаж","начало продаж","открывается продажа","открылась продажа","открываем продажу","открыли продажу","началась продажа","начинается продажа","продажа билетов начнется","продажа билетов открывается","продажа билетов откроется","билеты поступят в продажу","билеты поступили в продажу","поступили в продажу билеты","открытие регистрации","регистрация начнется","регистрация открыта","открыта регистрация","старт регистрации","график продаж","продолжается продажа билетов","билеты поступают в продажу","новая партия билетов"]
TICKET_CLOSED=["билеты распроданы","все билеты проданы","билетов нет","регистрация закрыта","sold out"]
TRANSPORT_CHANGE=["открытие станции","новая станция","новые станции","открыли станцию","станци*","маршрут*","перекрыт*","перекрыва*","движение","ограничен*","метро","трамва*","мцд","мцк","транспорт*"]

def is_ticket_notice(text):
    return match(text,TICKET_OPEN) and not match(text,TICKET_CLOSED) and not event_cancelled(text)

def ticket_notice_fresh(published,extra,at=None):
    at=at or now()
    if not published or published>at+timedelta(minutes=10):return False
    sale=parse_date(extra.get("ticket_sale_at"))
    if sale and at<=sale<=at+timedelta(days=60):
        return published>=at-timedelta(days=60)
    # Once an explicit sale start has passed, retain details for up to 3 days.
    if sale:return sale>=at-timedelta(days=3) and published>=at-timedelta(days=60)
    return published>=at-timedelta(days=7)

def event_cancelled(text):
    """Conservative explicit cancellation language, not an inferred ticket status."""
    t=" ".join(words(text))
    # Do not interpret 'не отменён' as cancellation.
    t=re.sub(r"\bне\s+(?:отмен[её]н\w*|отменил\w*|перенес[её]н\w*)\b","",t)
    return bool(re.search(r"\b(?:отменен\w*|отменяется|отменяются|отменил[аи]?\s+(?:концерт\w*|спектакл\w*|выставк\w*|мероприяти\w*)|отмена\s+(?:концерт\w*|спектакл\w*|выставк\w*|мероприяти\w*)|перенесен\w*|перенесли\s+(?:концерт\w*|спектакл\w*|выставк\w*|мероприяти\w*)|не состоится|не состоятся|cancelled|canceled|postponed)\b",t))

def relevant(topic,text,*,moscow=False,primary=False):
    if match(text,POLITICS) or match(text,AD):return False
    if topic in ("afisha","restaurants","city_life"):
        if match(text,OTHER_CITY) and not match(text,Moscow):return False
        if not (moscow or match(text,Moscow)):return False
    if topic=="afisha":return match(text,EVENT) and not event_cancelled(text)
    if topic=="restaurants":return match(text,RESTAURANT)
    if topic=="city_life":return match(text,CITY) and not match(text,["дтп","авари*","пожар*","ипотек*","ваканси*"])
    if topic=="ai":return (primary or match(text,AI_TERMS)) and match(text,AI_SIGNAL)
    return True

def event_in_window(start,end,at=None):
    at=at or now()
    if not start:return False
    # Active ongoing or upcoming in next seven days; don't show finished sessions.
    return (end or start)>=at and start<=at+timedelta(days=7)

def fresh(topic,published=None,start=None,end=None,at=None):
    at=at or now()
    if topic=="afisha" and start:return event_in_window(start,end,at)
    if not published:return False
    return at-timedelta(days=AGE[topic]) <= published <= at+timedelta(minutes=10)

def calendar_bounds(window,at=None):
    at=at or now()
    midnight=at.astimezone(MSK).replace(hour=0,minute=0,second=0,microsecond=0)
    if window=="today":return at,midnight+timedelta(days=1)
    if window=="next3":return midnight+timedelta(days=1),midnight+timedelta(days=4)
    if window=="week":return at,at+timedelta(days=7)
    return at,at+timedelta(days=7)

def sessions_of(item):
    result=[]
    for d in item.get("extra",{}).get("sessions",[]) or []:
        start=parse_date(d.get("start"));end=parse_date(d.get("end"))
        if start:result.append((start,end))
    if not result:
        start=parse_date(item.get("start"))
        if start:result.append((start,parse_date(item.get("end"))))
    return result

def choose_event_session(item,window="all",at=None):
    """Return copy with earliest valid session for selected period; None for no match."""
    at=at or now();sessions=sessions_of(item)
    notice=item.get("extra",{}).get("ticket_notice")
    if window=="sales":return dict(item,start=None,end=None) if notice and ticket_notice_fresh(parse_date(item.get("published")),item["extra"],at) else None
    if notice:return dict(item,start=None,end=None) if window=="all" and ticket_notice_fresh(parse_date(item.get("published")),item["extra"],at) else None
    if window=="announcements":return dict(item) if not sessions else None
    if not sessions:return dict(item) if window=="all" else None
    lo,hi=calendar_bounds(window,at)
    candidates=[]
    for start,end in sessions:
        if start>=hi:continue
        if end and end>start:
            if end<=lo:continue
        elif start<lo:continue
        candidates.append((start,end))
    if not candidates:return None
    start,end=min(candidates,key=lambda x:(max(x[0],lo),x[0]))
    result=dict(item,start=iso(start),end=iso(end))
    # For long-running exhibitions, the displayed group uses first visit day within selected range.
    result["display_day"]=max(start,lo).astimezone(MSK).date().isoformat()
    result["ongoing"]=bool(start<=at and end and end>at and not item.get("extra",{}).get("time_unknown"))
    return result

def item_fresh(item,at=None):
    at=at or now();topic=item["topic"]
    if topic=="afisha" and item.get("extra",{}).get("ticket_notice"):return ticket_notice_fresh(parse_date(item.get("published")),item["extra"],at)
    if topic=="afisha" and sessions_of(item):return choose_event_session(item,"week",at) is not None
    if topic in ("movies","series") and item.get("extra",{}).get("content_kind")=="editorial":
        return editorial_fresh(parse_date(item.get("published")),at)
    return fresh(topic,parse_date(item.get("published")),parse_date(item.get("start")),parse_date(item.get("end")),at)

def tags_for(topic,text):
    if topic=="ai":
        tests=[("Локальный ИИ",["local","локальн*","ollama","lm studio","gguf","mlx","on device"]),("Агенты",["agent*","агент*"]),("Открытые модели",["open weights","open source","открыт*","qwen","llama","deepseek"]),("Корпоративный ИИ",["enterprise","b2b","корпоративн*","внедрен*","production deployment"]),("GPU и инфраструктура",["gpu","cuda","inference","инференс*","vllm","data center","дата центр","kv cache","tensorrt"]),("Инструменты",["api","sdk","tool*","инструмент*"]),("Исследования",["research","исследован*","benchmark*","бенчмарк*"]),("Модели",["model*","модел*","gpt*","claude","gemini","kimi","qwen","deepseek","llama"])]
    elif topic=="afisha":
        tests=[("С детьми",["детск*","дети","детей","ребен*","ребят*","семейн*","для детей"]),("Выставки",["выстав*","музе*","экспозици*"]),("Музыка",["концерт*","джаз","музык*"]),("Театр",["театр*","спектак*","балет*"]),("Бесплатно",["бесплатн*","свободный вход"])]
    elif topic=="restaurants":
        tests=[("Новое открытие",["открыл*","новый ресторан","новое место"]),("Бары",["бар","бары","коктейл*"]),("Кофе",["кофейн*","кофе"]),("Меню",["меню","бранч*"]),("Гастрономия",RESTAURANT)]
    elif topic=="city_life":
        tests=[("Прогулки",["маршрут*","парк*","набережн*"]),("Культура",["музе*","выстав*","пространств*"]),("Для семьи",["детск*","дети","детей","ребен*","семейн*"])]
    else:return []
    return [label for label,pat in tests if match(text,pat)][:8 if topic=="ai" else 4]

def make_item(topic,source,title,url,*,text="",image="",published=None,start=None,end=None,place="",address="",price="",rating=None,votes=None,genres=None,external_id="",extra=None):
    title=shorten(title,230); url=safe_url(url)
    if not title or not url:return None
    text=plain(text)[:6500]
    tags=tags_for(topic,title+" "+text)
    if genres:tags=list(dict.fromkeys(tags+genres))[:8 if topic=="ai" else 5]
    extra=dict(extra or {})
    if topic=="afisha":
        ages={int(x) for x in re.findall(r"(?<![\d.])(0|[1-9]|1[0-8])\+(?![\d+])",title+" "+text) if x.isdigit()}
        if len(ages)==1:
            age=next(iter(ages));extra["age_rating"]=str(age)+"+"
            if age<=6 and "С детьми" not in tags:tags=["С детьми"]+tags
    if topic in ("movies","series"):
        extra.setdefault("content_kind","catalog")
        if extra["content_kind"]=="catalog":extra.setdefault("release_date",iso(published))
    identity=external_id or canonical(url)
    item={"id":hashlib.sha256((topic+"|"+identity).encode()).hexdigest()[:24],
          "topic":topic,"title":title,"url":url,"image":safe_url(image),
          "source":source["name"],"source_id":source["id"],"source_kind":source["kind"],
          "source_weight":source["weight"],"published":iso(published),"start":iso(start),"end":iso(end),
          "place":plain(place),"address":plain(address),"price":plain(price),"rating":rating,"votes":votes,
          "tags":tags,"text":text,"summary":shorten(text,270 if topic in ("movies","series") else 180) if text else "",
          "sources":[{"name":source["name"],"url":url,"kind":source["kind"]}],
          "extra":extra,"observed":iso(now())}
    return item

def score(item,at=None,preferences=None,quality=None):
    at=at or now(); topic=item["topic"]; text=item["title"]+" "+item.get("text","")
    d=parse_date(item.get("published")); s=parse_date(item.get("start"))
    # freshness 20, reliability 15, relevance 30, importance 25, uniqueness/completeness 10.
    if topic=="afisha" and s:
        rec=20-max(0,min(15,(s-at).total_seconds()/86400*1.7))
    else:
        age=FILM_EDITORIAL_MAX_AGE if item.get("extra",{}).get("content_kind")=="editorial" else AGE[topic]
        rec=20*(1-max(0,min(1,(at-d).total_seconds()/86400/age))) if d else 0
    rel=20+min(10,3*len(item["tags"]))
    if topic=="ai" and match(text,AI_INTEREST): rel=min(30,rel+5)
    imp=10
    if topic=="ai":
        imp+=7 if match(text,["release*","introduc*","релиз*","выш*","обнов*","benchmark*","бенчмарк*","model*","модел*"]) else 0
        imp+=5 if item["source_kind"]=="primary" else 0
    if topic=="afisha":
        imp+=8 if s and item.get("place") else 0
        if item.get("extra",{}).get("ticket_url"):imp+=3
        if item.get("extra",{}).get("ticket_notice"):imp+=8
        if item.get("extra",{}).get("ticket_status")=="sold_out":imp-=9
    if topic=="restaurants":imp+=8 if "Новое открытие" in item["tags"] else 0
    if topic in ("movies","series") and item.get("rating") is not None:
        count=item.get("votes") or 0
        # shrink low vote counts toward 6.5; for TVmaze without count use conservative score
        adjusted=(item["rating"]*count+6.5*100)/(count+100) if count else item["rating"]*.5+6.5*.5
        imp=min(25,adjusted*2.7)
    if topic in ("movies","series") and item.get("extra",{}).get("content_kind")=="editorial":
        imp+=8 if item["extra"].get("editorial_kind") in ("recommendation","review") else 5
    # A successful network request does not verify claims. Keep availability separate.
    reliability=15*item["source_weight"]
    completeness=min(10, 2+3*bool(item.get("text"))+2*bool(item.get("image"))+3*bool(item.get("start") or item.get("published")))
    bonus=0
    if preferences:
        bonus=sum(max(-4,min(4,preferences.get(t,0))) for t in item["tags"])
        bonus=max(-12,min(12,bonus))
    return round(max(0,min(100,rel+imp+rec+reliability+completeness+bonus-(5 if "seen" in item.get("actions",[]) else 0))),1)

def why(item):
    tags=item["tags"]
    reasons=[]
    if item["source_kind"]=="primary":reasons.append("Данные первоисточника")
    if item["topic"]=="ai" and tags: reasons.append("Тематика: "+", ".join(tags[:2]).lower())
    elif tags:reasons.append("Тематика: "+", ".join(tags[:2]).lower())
    if item.get("start"):reasons.append("Источник указал дату события")
    if item.get("extra",{}).get("platform_announcement"):reasons.append("Анонс самого сервиса, не независимая оценка")
    elif item.get("extra",{}).get("content_kind")=="editorial":reasons.append("Редакционная или авторская оценка, не рейтинг фильма")
    if item.get("extra",{}).get("research_paper"):reasons.append("Исследовательская публикация; выводы требуют проверки")
    if item.get("rating") is not None:reasons.append("Рейтинг "+str(round(item["rating"],1))+"/10")
    if len(item["sources"])>1:reasons.append(f"Найдено в {len(item['sources'])} публикациях")
    return " · ".join(reasons) or "Совпадает с тематикой раздела"

def next_step(item):
    if item["topic"]=="ai":
        tags=item.get("tags",[])
        if "Открытые модели" in tags:return "Проверить лицензию, требования к памяти и независимые бенчмарки."
        if "Агенты" in tags:return "Проверить интеграции, ограничения, устойчивость и практические сценарии."
        return "Сопоставить заявленные возможности с документацией и независимыми тестами."
    if item["topic"]=="afisha" and item.get("extra",{}).get("ticket_notice"):return "Проверьте время начала продаж и условия на странице организатора."
    if item["topic"]=="afisha" and not item.get("start"):return "Проверить дату и наличие билетов по оригинальной ссылке."
    if item["topic"]=="afisha" and item.get("extra",{}).get("ticket_status")=="sold_out":return "Источник указал, что билеты распроданы. Проверьте другой сеанс."
    if item["topic"]=="afisha":return "Проверьте наличие билетов и условия регистрации заранее."
    if item["topic"]=="restaurants" and not item.get("price"):return "Уточнить адрес, меню и цены перед визитом."
    return ""

def title_tokens(t):
    return {w for w in words(t) if w not in STOP and len(w)>2}

def venues_compatible(a,b):
    """Only merge events across different links when venue identity is supported."""
    p,q=title_tokens(a.get("place","")),title_tokens(b.get("place",""))
    addr1,addr2=words(a.get("address","")),words(b.get("address",""))
    if addr1 and addr2 and addr1==addr2:return True
    # Unqualified generic names are insufficient evidence.
    generic={"театр","музей","зал","центр","площадка","дворец","москва"}
    p-=generic;q-=generic
    if p and q and (p==q or (len(p&q)>=2 and len(p&q)/len(p|q)>=.7)):
        if addr1 and addr2 and addr1!=addr2:return False
        return True
    return False

def same_story(a,b,features=None):
    if a["topic"]!=b["topic"]:return False
    # Compute expensive normalized tokens/shingles only once per item per dedupe
    # pass. Local cache is discarded at the end; no retained global text index.
    features={} if features is None else features
    def signature(i):
        key=id(i)
        if key not in features:
            title=title_tokens(i["title"]);raw=words(i.get("text",""))[:160]
            grams={tuple(raw[j:j+3]) for j in range(len(raw)-2)} if len(raw)>=25 else set()
            features[key]=(canonical(i["url"]),title,grams)
        return features[key]
    au,x,aa=signature(a);bu,y,bb=signature(b)
    if au==bu:return True
    if a["topic"]=="afisha":
        if bool(a.get("extra",{}).get("ticket_notice"))!=bool(b.get("extra",{}).get("ticket_notice")):return False
        if not venues_compatible(a,b):return False
    if not x or not y:return False
    overlap=len(x&y)/len(x|y)
    if a["topic"] in ("movies","series"):
        k1=a.get("extra",{}).get("content_kind","catalog");k2=b.get("extra",{}).get("content_kind","catalog")
        if k1!=k2:return False
        if k1=="catalog":
            pa,pb=parse_date(a.get("published")),parse_date(b.get("published"))
            titles_a={tuple(words(a["title"])),tuple(words(a.get("extra",{}).get("original_title","")))}
            titles_b={tuple(words(b["title"])),tuple(words(b.get("extra",{}).get("original_title","")))}
            equal=bool((titles_a&titles_b)-{()})
            return a["id"]==b["id"] or bool(equal and pa and pb and abs((pa-pb).total_seconds())<=7*86400)

    if a["topic"]=="afisha":
        sa,sb=parse_date(a.get("start")),parse_date(b.get("start"))
        if sa and sb and abs((sa-sb).total_seconds())>8*3600:return False
    if (x==y and len(x)>=2) or (overlap>=.68 and len(x&y)>=3):return True
    # Near-copy text across different headlines (conservative, non-semantic).
    if aa and bb:
        overlap_grams=len(aa&bb)
        if overlap_grams>=18 and overlap_grams/max(1,len(aa|bb))>=.68:return True
    if a["topic"]=="restaurants" and a.get("address") and a["address"].lower()==b.get("address","").lower() and len(x&y)>=2:return True
    return False

def dedupe(items):
    output=[];features={}
    for item in sorted(items,key=lambda i:(i.get("score",0),i["source_weight"],len(i.get("text",""))),reverse=True):
        match_item=next((x for x in output if same_story(x,item,features)),None)
        if match_item:
            known={canonical(s["url"]) for s in match_item["sources"]}
            for s in item["sources"]:
                if canonical(s["url"]) not in known:match_item["sources"].append(s)
            if item["topic"]=="afisha":
                a=sessions_of(match_item);b=sessions_of(item)
                if a or b:
                    merged=sorted(set(a+b),key=lambda x:x[0])
                    match_item["extra"]=dict(match_item.get("extra",{}),sessions=[{"start":iso(x),"end":iso(y)} for x,y in merged])
                # Ticket URL/status are a pair; never mix different sellers.
                other=item.get("extra",{})
                if not match_item["extra"].get("ticket_url") and other.get("ticket_url"):
                    match_item["extra"]["ticket_url"]=other["ticket_url"]
                    if other.get("ticket_status"):match_item["extra"]["ticket_status"]=other["ticket_status"]
            continue
        copy=dict(item);copy["sources"]=list(item["sources"]);copy["extra"]=dict(item.get("extra",{}));output.append(copy)
    return output

def rank(items,limit=15,preferences=None,qualities=None,at=None):
    for it in items:
        it["score"]=score(it,at,preferences,(qualities or {}).get(it["source_id"]))
    all_items=dedupe(items); chosen=[]; counts=Counter()
    # Diverse sources; avoid making weak items fill a fixed quota.
    pool=[x for x in all_items if x["score"]>=46]
    while pool and len(chosen)<limit:
        pos=max(range(len(pool)),key=lambda j:(pool[j]["score"]-min(24,counts[pool[j]["source_id"]]*7),pool[j].get("published") or "",pool[j]["id"]))
        it=pool.pop(pos); counts[it["source_id"]]+=1;it["why"]=why(it);it["next_step"]=next_step(it);chosen.append(it)
    return chosen

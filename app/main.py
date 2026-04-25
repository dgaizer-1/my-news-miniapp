# main.py
from __future__ import annotations

import os
import time
import html
import random
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Callable
from urllib.parse import urlparse, urljoin, quote_plus

import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, Request, Query
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

# === чтобы TMDB_API_KEY подтянулся из .env ===
try:
    from dotenv import load_dotenv  # type: ignore
    load_dotenv()
except Exception:
    pass


# ----------------------- BASIC SETTINGS -----------------------

APP_TITLE = "Моя подборка"
MSK_TZ = timezone(timedelta(hours=3))
DEFAULT_TTL = 15 * 60  # 15 минут по умолчанию

TOPIC_TTL = {
    "afisha": 60 * 60,              # 1 час
    "restaurants": 6 * 60 * 60,    # 6 часов
    "city_life": 2 * 60 * 60,      # 2 часа
    "series": 12 * 60 * 60,        # 12 часов
    "movies": 12 * 60 * 60,        # 12 часов
    "ai": 30 * 60,                 # 30 минут
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0 Safari/537.36"
    ),
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}

TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()

TOPIC_IMAGES = {
    "afisha": "https://images.unsplash.com/photo-1501281668745-f7f57925c3b4?q=80&w=1200&auto=format&fit=crop",
    "restaurants": "https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?q=80&w=1200&auto=format&fit=crop",
    "city_life": "https://images.unsplash.com/photo-1519501025264-65ba15a82390?q=80&w=1200&auto=format&fit=crop",
    "series": "https://images.unsplash.com/photo-1522869635100-9f4c5e86aa37?q=80&w=1200&auto=format&fit=crop",
    "movies": "https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?q=80&w=1200&auto=format&fit=crop",
    "ai": "https://images.unsplash.com/photo-1677442136019-21780ecad995?q=80&w=1200&auto=format&fit=crop",
}

# Telegram-каналы без @ / t.me/
AFISHA_TELEGRAM = [
    "sysoevfm",
    "instafoodpassion",
]

RESTAURANTS_TELEGRAM = [
    "sysoevfm",
    "instafoodpassion",
    "tastyfoodmsk",
    "tvoya_moscow",
    "restinmsk",
    "barinmsk",
]

CITY_LIFE_TELEGRAM = [
    "tvoya_moscow",
]

CACHE: Dict[str, Dict[str, Any]] = {}

app = FastAPI(title=APP_TITLE)
app.mount("/static", StaticFiles(directory="static"), name="static")


# ----------------------- MIDDLEWARE / HEALTH -----------------------

@app.middleware("http")
async def add_skip_warning_header(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["ngrok-skip-browser-warning"] = "true"
    return resp


@app.get("/health", response_class=PlainTextResponse)
async def health() -> PlainTextResponse:
    return PlainTextResponse("ok")


# ----------------------- COMMON HELPERS -----------------------

def now_ts() -> int:
    return int(time.time())


def get_ttl(topic: str) -> int:
    return TOPIC_TTL.get(topic, DEFAULT_TTL)


def cache_get(topic: str) -> List[Dict[str, Any]] | None:
    rec = CACHE.get(topic)
    if not rec:
        return None

    ttl = rec.get("ttl") or get_ttl(topic)
    ts = rec.get("ts", 0)

    if now_ts() - ts > ttl:
        return None

    return rec.get("items") or None


def cache_set(topic: str, items: List[Dict[str, Any]]) -> None:
    CACHE[topic] = {
        "ts": now_ts(),
        "ttl": get_ttl(topic),
        "items": items,
    }


def short(txt: str, limit: int = 240) -> str:
    t = " ".join((txt or "").split())
    return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"


def _daily_seed(salt: str = "") -> str:
    return f"{datetime.now(MSK_TZ):%Y-%m-%d}-{salt}"


def shuffle_daily(items: List[Dict[str, Any]], salt: str) -> List[Dict[str, Any]]:
    random.Random(_daily_seed(salt)).shuffle(items)
    return items


def normalize_url(base_url: str, href: str) -> str:
    href = (href or "").strip()

    if href.startswith("/"):
        parsed = urlparse(base_url)
        return urljoin(f"{parsed.scheme}://{parsed.netloc}", href)

    return href


def _dedupe_by_url_title(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: List[Dict[str, Any]] = []

    for it in items:
        url = (it.get("url") or "").split("?")[0].rstrip("/").lower()
        title = (it.get("title") or "").strip().lower()
        key = (url, title)

        if key in seen:
            continue

        seen.add(key)
        out.append(it)

    return out


async def fetch_json(client: httpx.AsyncClient, url: str, **params) -> Dict[str, Any] | None:
    try:
        r = await client.get(url, params=params, headers=HEADERS, timeout=20)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass

    return None


async def fetch_html(client: httpx.AsyncClient, url: str) -> str | None:
    try:
        r = await client.get(url, headers=HEADERS, timeout=20)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass

    return None


# ----------------------- HARD FILTERS -----------------------

HARD_EXCLUDE_KEYWORDS = [
    # СВО / война / политика
    "сво", "спецоперац", "лбс", "фронт", "минобороны", "всу", "зсу",
    "мобилизац", "обстрел", "артиллер", "пво", "бпла", "дрон-камикадзе",
    "ракета", "танк", "боеприпас", "удар по", "путин", "зеленский",
    "депутат", "госдума", "выборы", "санкции",

    # Финансы / инвестиции / бизнес-шум
    "ipo", "дивиденды", "акции", "облигации", "биржа", "трейдинг",
    "капитализация", "ebitda", "m&a", "слияние", "поглощение",
    "венчурный раунд", "привлекла инвестиции", "привлек инвестиции",
    "оценка компании", "инвесторы", "стартап привлек",

    # Крипта
    "биткоин", "bitcoin", "криптовалюта", "крипта", "токен", "airdrop",
]


def is_hard_excluded(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in HARD_EXCLUDE_KEYWORDS)


# ----------------------- MOSCOW FILTERS -----------------------

MOSCOW_KEYWORDS = [
    "москва", "москве", "москвы", "московский", "московская", "московские",
    "мск", "msk", "moscow",

    # Центральные районы / зоны
    "садовое кольцо", "патриаршие", "патрики", "покровка", "чистые пруды",
    "хамовники", "арбат", "тверская", "никитская", "пятницкая",
    "остоженка", "пречистенка", "малая бронная", "большая бронная",
    "петровка", "кузнецкий мост", "лубянка", "сретенка", "бауманская",
    "китай-город", "цветной", "белорусская", "дмитровская",
    "трехгорка", "трёхгорка", "красный октябрь",

    # Городские точки
    "вднх", "парк горького", "зарядье", "депо", "флакон",
    "хлебозавод", "винзавод", "даниловский", "гум", "цум",
    "цдм", "дизайн-завод", "музей москвы", "аэропорт",
    "павелецкая", "курская", "таганская", "новослободская",
    "менделеевская", "маяковская", "пушкинская", "охотный ряд",
]

NON_MOSCOW_KEYWORDS = [
    "калуга", "калуге", "калуги", "калужский",

    "санкт-петербург", "петербург", "питере", "питер", "спб", "spb",
    "ленинградская область",

    "казань", "казани", "татарстан",
    "нижний новгород", "нижнем новгороде",
    "сочи", "адлер", "красная поляна",
    "екатеринбург", "новосибирск", "краснодар", "ростов", "самара",
    "воронеж", "ярославль", "тверь", "тула", "рязань", "владимир",
    "саратов", "пермь", "уфа", "челябинск", "омск", "красноярск",
    "владивосток", "калининград", "иркутск", "томск", "тюмень",
    "нальчик", "махачкала", "грозный", "псков", "великий новгород",
]


def has_non_moscow_city(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in NON_MOSCOW_KEYWORDS)


def has_moscow_context(text: str) -> bool:
    t = (text or "").lower()
    return any(k in t for k in MOSCOW_KEYWORDS)


def is_moscow_relevant(text: str, *, strict: bool = True) -> bool:
    """
    strict=True:
      - если явно указан другой город — отсекаем;
      - если нет московского контекста — отсекаем.

    strict=False:
      - если явно указан другой город — отсекаем;
      - если московского контекста нет, но источник потенциально московский — пропускаем.
    """
    t = (text or "").lower()

    if has_non_moscow_city(t):
        return False

    if has_moscow_context(t):
        return True

    moscow_url_markers = [
        "/msk/",
        "restoclub.ru/msk",
        "afisha.ru/msk",
        "kudago.com/msk",
    ]

    if any(marker in t for marker in moscow_url_markers):
        return True

    return not strict


# ----------------------- TELEGRAM PARSING -----------------------

def parse_tg_list(html_text: str, base_url: str) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    if not html_text:
        return out

    soup = BeautifulSoup(html_text, "html.parser")
    wraps = soup.select(".tgme_widget_message_wrap")

    for w in wraps:
        txt_tag = w.select_one(".tgme_widget_message_text")
        text = txt_tag.get_text(" ", strip=True) if txt_tag else ""

        if not text:
            continue

        ts = 0
        time_tag = w.select_one("time")
        if time_tag and time_tag.has_attr("datetime"):
            try:
                dt = datetime.fromisoformat(time_tag["datetime"].replace("Z", "+00:00"))
                ts = int(dt.timestamp())
            except Exception:
                ts = 0

        link = base_url
        a_tag = txt_tag.select_one("a[href]") if txt_tag else None
        if a_tag and a_tag["href"].startswith(("http://", "https://")):
            link = a_tag["href"]

        img = ""
        photo = w.select_one("a.tgme_widget_message_photo_wrap, a.tgme_widget_message_video_thumb")
        if photo and photo.has_attr("style"):
            style = photo["style"]
            if "url(" in style:
                start = style.find("url(") + 4
                end = style.find(")", start)
                candidate = style[start:end].strip("'\"")
                if candidate.startswith("http"):
                    img = candidate

        out.append({
            "title": short(text, 120),
            "summary": short(text, 320),
            "url": link,
            "image": img,
            "ts": ts,
        })

    return out


async def get_telegram_news(
    channels: List[str],
    limit_per_channel: int = 4,
    total_limit: int = 10,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
        for ch in channels:
            page = await fetch_html(client, f"https://t.me/s/{ch}")
            parsed = parse_tg_list(page or "", f"https://t.me/{ch}")
            items.extend(parsed[:limit_per_channel])

    items.sort(key=lambda x: x.get("ts", 0), reverse=True)

    for it in items:
        it.pop("ts", None)

    return items[:total_limit]


# ----------------------- SITE LINK COLLECTOR -----------------------

async def collect_links_from_sites(
    sites: List[str],
    keep_func: Callable[[str], bool],
    summary: str = "",
    max_links_per_site: int = 180,
) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
        for url in sites:
            html_text = await fetch_html(client, url)
            if not html_text:
                continue

            soup = BeautifulSoup(html_text, "html.parser")

            for a in soup.select("a[href]")[:max_links_per_site]:
                title = a.get_text(" ", strip=True)
                href = a.get("href") or ""

                if not title or len(title) < 12:
                    continue

                href = normalize_url(url, href)

                if not href.startswith(("http://", "https://")):
                    continue

                filter_text = f"{title} {href}"

                if not keep_func(filter_text):
                    continue

                items.append({
                    "title": short(title, 120),
                    "summary": summary,
                    "url": href,
                    "image": "",
                    "_src": "site",
                })

    return items


# ----------------------- AFISHA -----------------------

def _is_allowed_event(title: str, description: str = "", place: str = "") -> bool:
    t = f"{title} {description} {place}".lower()

    if is_hard_excluded(t):
        return False

    if not is_moscow_relevant(t, strict=False):
        return False

    deny = [
        "бизнес-завтрак", "форум", "конференция", "инвестиции",
        "недвижимость", "вебинар", "для предпринимателей",
        "карьерный", "вакансии", "маркетинг", "продажи",
        "курс по продажам", "тендер",
    ]

    if any(k in t for k in deny):
        return False

    allowed_any = [
        "выставка", "экспозиция", "вернисаж",
        "концерт", "фестиваль", "джаз", "рок", "оркестр", "симфонический",
        "спектакль", "театр", "перформанс", "опера", "балет",
        "ярмарка", "маркет", "экскурсия",
        "лекция", "мастер-класс", "воркшоп", "паблик-ток",
        "стендап", "stand-up", "open mic", "опен майк",
        "иммерсив", "вечеринка", "диджей-сет", "dj-сет",
        "кинопоказ", "премьера",
    ]

    if any(k in t for k in allowed_any):
        return True

    if ("кино" in t or "фильм" in t) and "премьера" in t:
        return True

    return False


async def get_afisha(limit: int = 10) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    # 1) KudaGo API — сразу Москва
    try:
        today = now_ts()
        month = int((datetime.now(MSK_TZ) + timedelta(days=30)).timestamp())

        async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
            data = await fetch_json(
                client,
                "https://kudago.com/public-api/v1.4/events/",
                fields="title,dates,place,site_url,images,description",
                location="msk",
                actual_since=today,
                actual_until=month,
                page_size=40,
                order_by="-publication_date",
                expand="place",
                text_format="plain",
            )

            for e in (data or {}).get("results", []):
                title = (e.get("title") or "").strip()
                description = (e.get("description") or "").strip()
                place = (e.get("place") or {}).get("title") or ""
                site_url = e.get("site_url") or ""

                if not title:
                    continue

                filter_text = f"{title} {description} {place} {site_url} москва"

                if not _is_allowed_event(filter_text):
                    continue

                date_str = ""
                dates = e.get("dates") or []
                if dates and dates[0].get("start"):
                    try:
                        start = datetime.fromtimestamp(dates[0]["start"], MSK_TZ)
                        date_str = start.strftime("%d.%m %H:%M")
                    except Exception:
                        pass

                summary_parts = [date_str, place]
                summary = " · ".join(x for x in summary_parts if x)
                if not summary:
                    summary = short(description, 220) or "Событие в Москве"

                img = e["images"][0].get("image") if e.get("images") else ""

                items.append({
                    "title": short(title, 120),
                    "summary": short(summary, 240),
                    "url": site_url,
                    "image": img,
                    "_src": "kudago",
                })
    except Exception:
        pass

    # 2) Afisha.ru — московский раздел
    try:
        site_items = await collect_links_from_sites(
            sites=["https://www.afisha.ru/msk/"],
            keep_func=lambda text: _is_allowed_event(text),
            summary="Событие / афиша Москвы",
        )
        items.extend(site_items)
    except Exception:
        pass

    # 3) Telegram
    try:
        tg = await get_telegram_news(AFISHA_TELEGRAM, limit_per_channel=4, total_limit=15)
        for it in tg:
            text = f"{it.get('title') or ''} {it.get('summary') or ''} {it.get('url') or ''}"

            if not is_moscow_relevant(text, strict=False):
                continue

            if not _is_allowed_event(text):
                continue

            items.append({
                "title": short(it.get("title") or "", 120),
                "summary": short(it.get("summary") or "", 240),
                "url": it.get("url") or "",
                "image": it.get("image") or "",
                "_src": "tg",
            })
    except Exception:
        pass

    items = _dedupe_by_url_title(items)
    shuffle_daily(items, "afisha")

    return items[:limit]


# ----------------------- RESTAURANTS -----------------------

def _restaurant_keep(text: str) -> bool:
    t = (text or "").lower()

    if is_hard_excluded(t):
        return False

    if not is_moscow_relevant(t, strict=True):
        return False

    allow = [
        "открылся", "открылась", "открылось", "открыли",
        "новый ресторан", "новое кафе", "новая кофейня",
        "новый бар", "новое бистро", "новое место",
        "запустили завтраки", "новое меню", "бранч",
        "гастрономический", "гастрономия", "шеф", "дегустация",
        "пиццерия", "винный бар", "коктейльный бар",
        "кофейня", "ресторан", "кафе", "бар", "бистро",
        "куда идти есть", "где есть", "ресторанная новость",
        "открытия месяца", "новые открытия", "новые места",
        "рестораны москвы", "кафе москвы", "бары москвы",
    ]

    deny = [
        "скидка", "промокод", "доставка", "франшиза",
        "вакансия", "ищем сотрудников", "розыгрыш",
        "кейтеринг", "корпоратив", "реклама", "партнерский материал",
        "бизнес-ланч от", "готовим дома", "рецепт",
    ]

    if any(k in t for k in deny):
        return False

    return any(k in t for k in allow)


async def get_restaurants(limit: int = 10) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    # Только московские разделы, чтобы не тянуть регионы.
    sites = [
        "https://www.restoclub.ru/msk/search/novye-restorany-kafe-i-bary-v-moskve",
        "https://www.afisha.ru/msk/restaurants/",
    ]

    try:
        site_items = await collect_links_from_sites(
            sites=sites,
            keep_func=_restaurant_keep,
            summary="Новое место / ресторанная новость Москвы",
            max_links_per_site=180,
        )
        items.extend(site_items)
    except Exception:
        pass

    try:
        tg = await get_telegram_news(
            RESTAURANTS_TELEGRAM,
            limit_per_channel=5,
            total_limit=30,
        )

        for it in tg:
            text = f"{it.get('title') or ''} {it.get('summary') or ''} {it.get('url') or ''}"

            if not _restaurant_keep(text):
                continue

            items.append({
                "title": short(it.get("title") or "", 120),
                "summary": short(it.get("summary") or "", 240),
                "url": it.get("url") or "",
                "image": it.get("image") or "",
                "_src": "tg",
            })
    except Exception:
        pass

    items = _dedupe_by_url_title(items)
    shuffle_daily(items, "restaurants")

    return items[:limit]


# ----------------------- CITY LIFE -----------------------

def _city_life_keep(text: str) -> bool:
    t = (text or "").lower()

    if is_hard_excluded(t):
        return False

    if not is_moscow_relevant(t, strict=True):
        return False

    allow = [
        "открылся парк", "открылась площадка", "открылось пространство",
        "новое пространство", "городской маршрут", "пешеходный маршрут",
        "смотровая площадка", "музей", "выставочное пространство",
        "набережная", "парк", "сквер", "сад", "благоустройство",
        "куда сходить", "выходные в москве", "московские выходные",
        "летний кинотеатр", "каток", "ярмарка", "маркет",
        "городской фестиваль", "фестиваль в москве",
        "новое место", "городское пространство",
        "москва открыла", "в москве открыли", "в москве появился",
        "в москве запустили",
    ]

    deny = [
        "дтп", "происшествие", "пожар", "полиция", "суд", "штраф",
        "задержали", "арестовали", "авария", "пробки",
        "коммунальная авария", "тариф", "депутат", "мэрия заявила",
        "жк", "новостройка", "ипотека", "аренда квартиры",
    ]

    if any(k in t for k in deny):
        return False

    return any(k in t for k in allow)


async def get_city_life(limit: int = 10) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    sites = [
        "https://www.mos.ru/news/",
        "https://www.afisha.ru/msk/",
    ]

    try:
        site_items = await collect_links_from_sites(
            sites=sites,
            keep_func=_city_life_keep,
            summary="Городская новость / новое место в Москве",
            max_links_per_site=160,
        )
        items.extend(site_items)
    except Exception:
        pass

    try:
        tg = await get_telegram_news(
            CITY_LIFE_TELEGRAM,
            limit_per_channel=5,
            total_limit=15,
        )

        for it in tg:
            text = f"{it.get('title') or ''} {it.get('summary') or ''} {it.get('url') or ''}"

            if not _city_life_keep(text):
                continue

            items.append({
                "title": short(it.get("title") or "", 120),
                "summary": short(it.get("summary") or "", 240),
                "url": it.get("url") or "",
                "image": it.get("image") or "",
                "_src": "tg",
            })
    except Exception:
        pass

    items = _dedupe_by_url_title(items)
    shuffle_daily(items, "city_life")

    return items[:limit]


# ----------------------- AI NEWS -----------------------

def _ai_keep(text: str) -> bool:
    t = (text or "").lower()

    if is_hard_excluded(t):
        return False

    core = [
        "искусственный интеллект", "нейросет", "нейронк",
        "gpt", "chatgpt", "openai", "claude", "anthropic",
        "gemini", "google ai", "deepseek", "qwen", "llama",
        "mistral", "yandexgpt", "gigachat",
        "llm", "генеративный ии", "ai-агент", "ai агент",
        "модель", "генерация видео", "генерация изображений",
        "распознавание речи", "голосовая модель",
    ]

    signal = [
        "запустил", "запустила", "представил", "представила",
        "обновил", "обновила", "релиз", "анонсировал",
        "научили", "тестирует", "доступна", "вышла",
        "исследование", "бенчмарк", "open source", "открытый исходный код",
        "новая версия", "добавил", "добавила",
    ]

    deny = [
        "меморандум", "подписали соглашение", "цифровая трансформация",
        "форум", "конференция", "стратегическая сессия",
        "внедрила решение", "импортозамещение",
        "для корпоративных клиентов", "b2b", "госсектор",
    ]

    if any(k in t for k in deny):
        return False

    return any(k in t for k in core) and (
        any(k in t for k in signal)
        or any(k in t for k in ["gpt", "claude", "gemini", "deepseek", "llama", "mistral"])
    )


async def get_ai_news(limit: int = 10) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []

    ru_sites = [
        "https://habr.com/ru/news/",
        "https://habr.com/ru/hubs/artificial_intelligence/articles/",
        "https://vc.ru/ai",
        "https://rb.ru/tag/iskusstvennyy-intellekt/",
        "https://www.computerra.ru/tag/iskusstvennyj-intellekt/",
        "https://www.cnews.ru/news",
    ]

    en_sites_backup = [
        "https://openai.com/blog/",
        "https://www.theverge.com/artificial-intelligence",
        "https://techcrunch.com/tag/artificial-intelligence/",
    ]

    try:
        ru_items = await collect_links_from_sites(
            sites=ru_sites,
            keep_func=_ai_keep,
            summary="Новость про ИИ",
            max_links_per_site=180,
        )
        items.extend(ru_items)
    except Exception:
        pass

    if len(items) < limit:
        try:
            en_items = await collect_links_from_sites(
                sites=en_sites_backup,
                keep_func=_ai_keep,
                summary="AI news / источник на английском",
                max_links_per_site=120,
            )
            items.extend(en_items)
        except Exception:
            pass

    items = _dedupe_by_url_title(items)
    shuffle_daily(items, "ai")

    return items[:limit]


# ----------------------- TMDB: MOVIES / SERIES -----------------------

def six_months_ago_str() -> str:
    return (datetime.now(MSK_TZ) - timedelta(days=182)).strftime("%Y-%m-%d")


async def tmdb_collect(
    client: httpx.AsyncClient,
    url: str,
    base_params: dict,
    pages: int = 3,
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []

    for page in range(1, pages + 1):
        params = dict(base_params)
        params["page"] = page

        data = await fetch_json(client, url, **params)
        results = (data or {}).get("results", []) or []

        if not results:
            break

        out.extend(results)

    return out


def kinopoisk_search_url(title: str) -> str:
    return f"https://www.kinopoisk.ru/index.php?kp_query={quote_plus(title)}"


async def get_movies(limit: int = 5) -> List[Dict[str, Any]]:
    if not TMDB_API_KEY:
        return [{
            "title": "Нет TMDB ключа",
            "summary": "Добавьте TMDB_API_KEY в .env и перезапустите.",
            "url": "",
            "image": "",
        }]

    url = "https://api.themoviedb.org/3/discover/movie"
    params = {
        "api_key": TMDB_API_KEY,
        "language": "ru-RU",
        "sort_by": "popularity.desc",
        "primary_release_date.gte": six_months_ago_str(),
        "vote_count.gte": 250,
        "include_adult": "false",
    }

    allowed_languages = {"en", "ru", "ko", "ja", "es", "fr", "de", "it"}
    out: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
        results = await tmdb_collect(client, url, params, pages=3)

        for mv in results:
            if mv.get("original_language") not in allowed_languages:
                continue

            vote = float(mv.get("vote_average") or 0.0)
            count = int(mv.get("vote_count") or 0)

            if vote < 6.5 or count < 250:
                continue

            title = mv.get("title") or mv.get("original_title") or "Фильм"
            overview = mv.get("overview") or "Описание отсутствует."
            poster = mv.get("poster_path") or ""
            img = f"https://image.tmdb.org/t/p/w780{poster}" if poster else ""

            out.append({
                "title": title,
                "summary": f"TMDB: {vote:.1f} ({count} оценок). {short(overview, 220)}",
                "url": kinopoisk_search_url(title),
                "image": img,
            })

    out = _dedupe_by_url_title(out)
    shuffle_daily(out, "movies")

    return out[:limit]


async def get_series(limit: int = 5) -> List[Dict[str, Any]]:
    if not TMDB_API_KEY:
        return [{
            "title": "Нет TMDB ключа",
            "summary": "Добавьте TMDB_API_KEY в .env и перезапустите.",
            "url": "",
            "image": "",
        }]

    url = "https://api.themoviedb.org/3/discover/tv"
    params = {
        "api_key": TMDB_API_KEY,
        "language": "ru-RU",
        "sort_by": "popularity.desc",
        "first_air_date.gte": six_months_ago_str(),
        "vote_count.gte": 80,
        "include_adult": "false",
    }

    allowed_languages = {"en", "ru", "ko", "ja", "es", "fr", "de", "it"}
    out: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(follow_redirects=True, timeout=20) as client:
        results = await tmdb_collect(client, url, params, pages=3)

        for tv in results:
            if tv.get("original_language") not in allowed_languages:
                continue

            vote = float(tv.get("vote_average") or 0.0)
            count = int(tv.get("vote_count") or 0)

            if vote < 6.8 or count < 80:
                continue

            title = tv.get("name") or tv.get("original_name") or "Сериал"
            overview = tv.get("overview") or "Описание отсутствует."
            poster = tv.get("poster_path") or ""
            img = f"https://image.tmdb.org/t/p/w780{poster}" if poster else ""

            out.append({
                "title": title,
                "summary": f"TMDB: {vote:.1f} ({count} оценок). {short(overview, 220)}",
                "url": kinopoisk_search_url(title),
                "image": img,
            })

    out = _dedupe_by_url_title(out)
    shuffle_daily(out, "series")

    return out[:limit]


# ----------------------- HTML UI -----------------------

INDEX_HTML = f"""
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{html.escape(APP_TITLE)}</title>

  <meta name="theme-color" content="#0f1115">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="Моя подборка">
  <link rel="manifest" href="/static/manifest.webmanifest">

  <link rel="apple-touch-icon" sizes="180x180" href="/static/icons/apple-touch-icon.png">
  <link rel="icon" type="image/png" sizes="192x192" href="/static/icons/android-chrome-192x192.png">
  <link rel="icon" type="image/png" sizes="512x512" href="/static/icons/android-chrome-512x512.png">
  <link rel="icon" type="image/png" sizes="32x32" href="/static/icons/favicon-32x32.png">
  <link rel="icon" type="image/png" sizes="16x16" href="/static/icons/favicon-16x16.png">

  <style>
    :root {{
      --bg:#0f1115;
      --fg:#e9eef5;
      --muted:#97a1b3;
      --card:#171a21;
      --brand:#4ea3ff;
      --radius:18px;
    }}

    * {{
      box-sizing: border-box;
    }}

    body {{
      margin:0;
      background:var(--bg);
      color:var(--fg);
      font:16px/1.5 -apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Inter,Arial;
      padding:24px 16px 40px;
    }}

    h1 {{
      margin:0 0 18px;
      font-size:36px;
      font-weight:800;
    }}

    .grid {{
      display:grid;
      gap:16px;
      grid-template-columns:repeat(auto-fill,minmax(280px,1fr));
    }}

    .card {{
      background:var(--card);
      border-radius:var(--radius);
      overflow:hidden;
      cursor:pointer;
      border:1px solid #202533;
      transition:.2s transform, .2s border-color;
    }}

    .card:hover {{
      transform:translateY(-2px);
      border-color:#2d3a52;
    }}

    .thumb {{
      width:100%;
      height:150px;
      object-fit:cover;
      display:block;
    }}

    .title {{
      padding:14px 16px 18px;
      font-size:22px;
      font-weight:800;
    }}

    #panel {{
      margin-top:22px;
    }}

    .hidden {{
      display:none;
    }}

    .item {{
      background:var(--card);
      border:1px solid #202533;
      border-radius:var(--radius);
      overflow:hidden;
      margin:14px 0;
    }}

    .item .cover {{
      width:100%;
      height:220px;
      object-fit:cover;
      display:block;
    }}

    .item .body {{
      padding:14px 16px 16px;
    }}

    .item .name {{
      font-size:22px;
      font-weight:800;
      margin:0 0 8px;
    }}

    .item .desc {{
      color:var(--muted);
      margin:0 0 12px;
    }}

    .btn {{
      display:inline-flex;
      align-items:center;
      gap:8px;
      background:#1f2937;
      color:#fff;
      text-decoration:none;
      border:1px solid #2a3446;
      padding:10px 14px;
      border-radius:11px;
      font-weight:600;
    }}

    .install-btn {{
      position: fixed;
      right: 16px;
      top: 16px;
      z-index: 1000;
      background:#1f2937;
      color:#fff;
      border:1px solid #2a3446;
      padding:10px 14px;
      border-radius:11px;
      font-weight:600;
      display:none;
      cursor:pointer;
    }}

    .install-hint {{
      position: fixed;
      right: 16px;
      top: 60px;
      z-index: 1000;
      background:#111827;
      color:#e5e7eb;
      border:1px solid #374151;
      padding:10px 12px;
      border-radius:10px;
      font-size:14px;
      display:none;
    }}
  </style>
</head>

<body>
  <h1>{datetime.now(MSK_TZ).strftime("%d.%m.%Y")}</h1>

  <button id="installBtn" class="install-btn">📲 Установить</button>
  <div id="installHint" class="install-hint">Нажмите «Установить», чтобы добавить на экран</div>

  <div class="grid">
    <div class="card" onclick="openTopic('afisha')">
      <img class="thumb" src="{TOPIC_IMAGES['afisha']}" alt="">
      <div class="title">Афиша Москвы</div>
    </div>

    <div class="card" onclick="openTopic('restaurants')">
      <img class="thumb" src="{TOPIC_IMAGES['restaurants']}" alt="">
      <div class="title">Кафе и рестораны Москвы</div>
    </div>

    <div class="card" onclick="openTopic('city_life')">
      <img class="thumb" src="{TOPIC_IMAGES['city_life']}" alt="">
      <div class="title">City life Москвы</div>
    </div>

    <div class="card" onclick="openTopic('series')">
      <img class="thumb" src="{TOPIC_IMAGES['series']}" alt="">
      <div class="title">Сериалы</div>
    </div>

    <div class="card" onclick="openTopic('movies')">
      <img class="thumb" src="{TOPIC_IMAGES['movies']}" alt="">
      <div class="title">Фильмы</div>
    </div>

    <div class="card" onclick="openTopic('ai')">
      <img class="thumb" src="{TOPIC_IMAGES['ai']}" alt="">
      <div class="title">Новости ИИ</div>
    </div>
  </div>

  <div id="panel" class="hidden">
    <div id="output"></div>
  </div>

  <script>
    function esc(s) {{
      return String(s || '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
    }}

    function safeUrl(s) {{
      const u = String(s || '');
      if (u.startsWith('http://') || u.startsWith('https://')) return u;
      return '';
    }}

    async function openTopic(key) {{
      const panel = document.getElementById('panel');
      const output = document.getElementById('output');

      panel.classList.remove('hidden');
      output.innerHTML = '<div class="item"><div class="body"><div class="name">Загрузка…</div><p class="desc">Получаю данные для: ' + esc(key) + '</p></div></div>';

      try {{
        const r = await fetch('/data?topic=' + encodeURIComponent(key) + '&force=1&_=' + Date.now(), {{
          headers: {{
            'ngrok-skip-browser-warning': 'true',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache'
          }},
          cache: 'no-store'
        }});

        const js = await r.json();

        if (!Array.isArray(js) || js.length === 0) {{
          output.innerHTML = '<div class="item"><div class="body"><div class="name">Пусто</div><p class="desc">Нет данных. Попробуйте позже.</p></div></div>';
          return;
        }}

        let html = '';

        js.forEach(function(it) {{
          const image = safeUrl(it.image);
          const url = safeUrl(it.url);

          html += '<div class="item">';

          if (image) {{
            html += '<img class="cover" src="' + esc(image) + '" alt="">';
          }}

          html += '<div class="body">';
          html += '<div class="name">' + esc(it.title) + '</div>';
          html += '<p class="desc">' + esc(it.summary) + '</p>';

          if (url) {{
            html += '<a class="btn" target="_blank" rel="noopener" href="' + esc(url) + '">Подробнее →</a>';
          }}

          html += '</div></div>';
        }});

        output.innerHTML = html;
      }} catch (e) {{
        output.innerHTML = '<div class="item"><div class="body"><div class="name">Ошибка</div><p class="desc">Не удалось загрузить.</p></div></div>';
      }}

      window.scrollTo({{ top: panel.offsetTop - 8, behavior: 'smooth' }});
    }}
  </script>

  <script>
    let deferredPrompt = null;
    const installBtn = document.getElementById('installBtn');
    const installHint = document.getElementById('installHint');

    window.addEventListener('beforeinstallprompt', (e) => {{
      e.preventDefault();
      deferredPrompt = e;
      installBtn.style.display = 'block';
      installHint.style.display = 'block';
    }});

    installBtn.addEventListener('click', async () => {{
      if (!deferredPrompt) return;

      deferredPrompt.prompt();
      const {{ outcome }} = await deferredPrompt.userChoice;

      installBtn.style.display = 'none';
      installHint.style.display = 'none';
      deferredPrompt = null;

      console.log(outcome === 'accepted' ? 'Установлено ✅' : 'Отменено ❌');
    }});

    if ('serviceWorker' in navigator) {{
      window.addEventListener('load', () => {{
        navigator.serviceWorker.register('/static/sw.js')
          .then(reg => console.log('✅ Service Worker зарегистрирован:', reg))
          .catch(err => console.log('❌ Ошибка регистрации Service Worker:', err));
      }});
    }}
  </script>
</body>
</html>
"""


# ----------------------- ROUTES -----------------------

@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse(INDEX_HTML)


@app.get("/data", response_class=JSONResponse)
async def data(topic: str = Query(...), force: int = Query(0)) -> JSONResponse:
    topic = (topic or "").lower().strip()

    if not force:
        cached = cache_get(topic)
        if cached is not None:
            return JSONResponse(
                cached,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                    "Pragma": "no-cache",
                },
            )

    items: List[Dict[str, Any]] = []

    try:
        if topic == "afisha":
            items = await get_afisha(limit=10)
        elif topic == "restaurants":
            items = await get_restaurants(limit=10)
        elif topic == "city_life":
            items = await get_city_life(limit=10)
        elif topic == "series":
            items = await get_series(limit=5)
        elif topic == "movies":
            items = await get_movies(limit=5)
        elif topic == "ai":
            items = await get_ai_news(limit=10)
        else:
            items = []
    except Exception:
        items = []

    cache_set(topic, items)

    return JSONResponse(
        items,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        },
    )
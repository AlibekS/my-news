"""Режим чтения: извлечение чистого текста статьи и построение TL;DR.

Текст вытаскивает trafilatura (вырезает рекламу, меню, верстку). TL;DR строится
экстрактивно — выбираются 3–5 самых «весомых» предложений, без внешних API.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from collections import Counter

import httpx
import trafilatura

from . import collector, db, net

log = logging.getLogger("mynews.reader")

MAX_CONTENT_CHARS = 12_000
NON_ARTICLE_HOSTS = ("v.redd.it", "i.redd.it", "youtube.com", "youtu.be", "x.com", "twitter.com")

STOP = collector.STOPWORDS | set(
    """also but if so do does did would could should may might there here then them
    which while when where all any some such only very much many one two its it's
    и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по
    только ее мне было вот от меня еще нет о из ему теперь когда даже ну ли если уже
    или ни быть был него до вас нибудь опять уж вам ведь там потом себя ничего ей
    может они тут где есть надо ней для мы тебя их чем была сам чтоб без будто чего
    раз тоже себе под будет ж тогда кто этот того потому этого какой совсем ним здесь
    этом один почти мой тем чтобы нее сейчас были куда зачем всех никогда можно при""".split()
)
WORD_RX = re.compile(r"[\w'-]+", re.U)
SENT_SPLIT_RX = re.compile(r"(?<=[.!?…])[\"”»)]?\s+(?=[\"“«(]?[A-ZА-ЯЁ0-9])")


# Картинки внутри текста статьи хранятся отдельной строкой в виде «![подпись](https://…)».
IMG_LINE_RX = re.compile(r"^!\[([^\]\n]{0,300})\]\((https?://[^\s)]+)\)$")
# Счётчики, пиксели, логотипы, аватарки, иконки соцсетей — это не иллюстрации статьи.
JUNK_IMG_RX = re.compile(
    r"\.svg(?:$|\?)|(?:pixel|spacer|blank|1x1)\.(?:gif|png)|(?<![a-z])(?:logo|avatar|userpic|icon|favicon|emoji|"
    r"sprite)s?(?![a-z])|gravatar\.com|doubleclick\.net|mc\.yandex|counter\.yadro|top-fwz|facebook\.com/tr",
    re.I,
)
MAX_IMAGES = 12


def is_image_line(line: str) -> bool:
    return bool(IMG_LINE_RX.match(line.strip()))


def text_only(content: str) -> str:
    """Текст статьи без строк-картинок — для краткого содержания и подсчёта длины."""
    return "\n".join(line for line in content.split("\n") if not is_image_line(line))


def clean_content(raw: str, hero: str | None = None, limit: int = MAX_CONTENT_CHARS) -> str:
    """Приводит вывод trafilatura к виду «абзацы + строки-картинки».

    Оставляет только http(s)-картинки, убирает мусор (пиксели, логотипы), повторы и
    картинку, совпадающую с обложкой (она и так показана сверху). Лимит длины
    считается по тексту — картинки его не съедают.
    """
    out: list[str] = []
    seen: set[str] = {hero.split("?")[0]} if hero else set()
    images = chars = 0
    for line in raw.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("!["):
            m = IMG_LINE_RX.match(line)
            if not m:
                continue  # битая/неполная разметка картинки — пропускаем
            alt, src = m.group(1).strip(), m.group(2)
            key = src.split("?")[0]
            if key in seen or JUNK_IMG_RX.search(src) or images >= MAX_IMAGES:
                continue
            seen.add(key)
            images += 1
            out.append(f"![{alt}]({src})")
            continue
        if chars >= limit:
            break
        line = line[: limit - chars]
        chars += len(line)
        out.append(line)
    while out and is_image_line(out[-1]) and chars >= limit:
        out.pop()  # картинки после обрезанного текста не нужны
    return "\n".join(out)


def split_sentences(text: str) -> list[str]:
    sentences = []
    for para in re.split(r"\n+", text):
        para = para.strip()
        if para and not is_image_line(para):
            sentences += [s.strip() for s in SENT_SPLIT_RX.split(para) if s.strip()]
    return sentences


# Предложения, которые без предыдущего непонятны: «По его словам…», «Он отметил…», «Это…».
ANAPHORA_RX = re.compile(
    r"^[\"«(]*(?:по\s+(?:его|её|ее|их)\s+(?:словам|мнению|данным|оценке)|"
    r"он|она|оно|они|его|её|ее|их|ему|ей|им|это|эти|этот|эта|этого|этой|этим|такой|такая|такие|таким|"
    r"также|тоже|при\s+этом|кроме\s+того|помимо\s+этого|однако|но|а|и|поэтому|тем\s+не\s+менее|"
    r"в\s+свою\s+очередь|впрочем|из\s+(?:этой|этого|этих|них)|в\s+том\s+числе|then|he|she|it|they|this|these|that|those|however|also|but|and|so)\b",
    re.I,
)


def needs_context(sentence: str) -> bool:
    return bool(ANAPHORA_RX.match(sentence.strip()))


def summarize(text: str, title: str = "", n: int = 4) -> list[str]:
    """Экстрактивное краткое содержание: до n ключевых предложений в исходном порядке.

    - предложение со ссылкой на предыдущее («По его словам…») берётся только вместе
      с предыдущим, иначе пропускается — чтобы не было «чьим словам?»;
    - почти повторяющие друг друга предложения не берутся дважды.
    """
    sentences = split_sentences(text)
    ok = [40 <= len(s) <= 400 and not s.endswith(":") and not s.lower().startswith(("image", "photo", "credit", "фото"))
          for s in sentences]
    candidates = [(i, s) for i, s in enumerate(sentences) if ok[i]]
    if not candidates:
        return sentences[:n]

    def words(s: str) -> list[str]:
        # грубый стемминг (первые 6 букв), чтобы «видеокарта/видеокарту» считались одним словом
        return [w.lower().replace("ё", "е")[:6] for w in WORD_RX.findall(s) if w.lower() not in STOP and len(w) > 2]

    freq = Counter(w for _, s in candidates for w in words(s))
    top = max(freq.values()) if freq else 1
    title_words = set(words(title))
    total = len(sentences)

    scores: dict[int, float] = {}
    for i, s in candidates:
        ws = words(s)
        if not ws:
            continue
        score = sum(freq[w] / top for w in ws) / math.sqrt(len(ws))
        score += 0.3 * len(title_words & set(ws))
        score *= 1.25 if i < max(3, total * 0.15) else 1.0  # лид статьи важнее
        if needs_context(s):
            score *= 0.6
        scores[i] = score

    chosen: list[int] = []
    chosen_words: list[set] = []

    def similar(ws: set) -> bool:
        return any(len(ws & c) / max(1, len(ws | c)) > 0.5 for c in chosen_words)

    def add(i: int) -> bool:
        ws = set(words(sentences[i]))
        if i in chosen or similar(ws):
            return False
        chosen.append(i)
        chosen_words.append(ws)
        return True

    for i in sorted(scores, key=lambda k: -scores[k]):
        if len(chosen) >= n:
            break
        if i in chosen:
            continue
        if needs_context(sentences[i]) and (i - 1) not in chosen:
            prev = i - 1
            # берём вместе с предыдущим предложением, если оно нормальное и есть место
            if prev >= 0 and ok[prev] and not needs_context(sentences[prev]) and len(chosen) + 2 <= n \
                    and not similar(set(words(sentences[prev]))):
                add(prev)
                add(i)
            continue
        add(i)
    return [sentences[i] for i in sorted(chosen)]


def extract_text(html_text, url: str) -> str:
    """Чистый текст статьи с картинками (строки «![подпись](url)»).

    Сначала «точный» режим trafilatura (меньше мусора). Но на части сайтов он теряет
    абзацы и оставляет один лид — тогда берём «полный» режим, если он заметно длиннее.
    """
    opts = dict(url=url, include_comments=False, include_tables=False, include_images=True)
    precise = trafilatura.extract(html_text, favor_precision=True, **opts) or ""
    full = trafilatura.extract(html_text, favor_recall=True, **opts) or ""
    if len(text_only(full)) > 1.3 * len(text_only(precise)) + 200:
        return full
    return precise


def _extract(html_text, url: str) -> tuple[str, str | None]:
    text = extract_text(html_text, url)
    image = None
    try:
        meta = trafilatura.extract_metadata(html_text, default_url=url)
        image = getattr(meta, "image", None) if meta else None
    except Exception:  # noqa: BLE001
        pass
    return text, image


def clean_summary(text: str) -> str:
    """Анонс из RSS без markdown-разметки (Reddit и т. п.), но без порчи обычного текста.

    Убираются только явные конструкции: [текст](ссылка), **жирный**, `код`, «# заголовок»
    и «> цитата» в начале строки. «C# 14», «массив_данных», «> 100» остаются как есть.
    """
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text or "")
    text = re.sub(r"\*\*|__(?=\S)|(?<=\S)__|~~|`+", "", text)
    text = re.sub(r"(?m)^[ \t]{0,3}(?:#{1,6}[ \t]+|>+[ \t]?)", "", text)
    return re.sub(r"&amp;#x200B;|\u200b", "", text).strip()


def _norm(s: str | None) -> str:
    return re.sub(r"[\W_]+", "", (s or "").lower())


def is_teaser(content: str, summary: str | None) -> bool:
    """Кэш содержит лишь RSS-анонс (так сохраняли раньше при сбое загрузки)."""
    c, s = _norm(text_only(content)), _norm(summary)
    return bool(c and s) and len(c) <= len(s) + 20 and s.startswith(c[:200])


RETRY_STATUSES = {429, 500, 502, 503, 504}
RETRY_AFTER = 3 * 3600   # после неудачи не пытаемся скачать статью снова в течение 3 часов


async def fetch_page(url: str, timeout: float = 12) -> tuple[str | bytes, str] | None:
    """HTML статьи (с одной повторной попыткой при временном сбое) или None."""
    async with net.browser_client(timeout) as client:
        for attempt in range(2):
            try:
                r = await net.safe_get(client, url)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt:
                    raise
                await asyncio.sleep(1.5)
                continue
            if r.status_code in RETRY_STATUSES and not attempt:
                await asyncio.sleep(1.5)
                continue
            break
    if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
        log.info("Статья %s: HTTP %s %s", url, r.status_code, r.headers.get("content-type", ""))
        return None
    # Без charset в заголовке кодировку (например, windows-1251) определит trafilatura.
    return (r.text if r.charset_encoding else r.content), str(r.url)


def _response(news_id: int, item: dict, content: str, image: str | None, partial: bool = False) -> dict:
    return {"id": news_id, "title": item["title"], "source_url": item.get("source_url"), "tldr": summarize(text_only(content), item["title"]) if content else [],
            "content": content, "image_url": item.get("image_url") or image, "partial": partial}


async def get_article(news_id: int) -> dict | None:
    """Текст новости для окна чтения.

    Полный текст кэшируется в БД. Если сайт не ответил, показываем анонс из RSS с
    пометкой partial — но не кэшируем его: в следующий раз (не раньше RETRY_AFTER)
    статья будет скачана заново.
    """
    item = await asyncio.to_thread(db.get, news_id)
    if not item:
        return None
    if item.get("content") and not is_teaser(item["content"], item.get("summary")):
        # Краткое содержание пересчитываем (это быстро) — улучшения алгоритма видны и на старых новостях.
        return _response(news_id, item, item["content"], None)

    url = item.get("source_url") or ""
    text, image, tried = "", None, False
    is_thread = url == item.get("discussion_url")
    recently_failed = (item.get("failed_at") or 0) > time.time() - RETRY_AFTER
    if url and not is_thread and not any(h in url for h in NON_ARTICLE_HOSTS) and not recently_failed:
        tried = True
        try:
            page = await fetch_page(url)
            if page:
                text, image = await asyncio.to_thread(_extract, page[0], page[1])
        except Exception as e:  # noqa: BLE001
            log.info("Не удалось загрузить %s: %s", url, e)

    hero = item.get("image_url") or image
    text = clean_content(text, hero)
    summary = clean_summary(item.get("summary") or "")[:MAX_CONTENT_CHARS]
    if len(text_only(text)) >= 200 and len(text_only(text)) >= 0.8 * len(summary):
        await asyncio.to_thread(db.save_article, news_id, text, summarize(text_only(text), item["title"]), image)
        return _response(news_id, item, text, image)
    # Полный текст получить не удалось — анонс из RSS (для тредов Reddit/HN это и есть весь текст).
    if tried:
        await asyncio.to_thread(db.mark_failed, news_id)
    return _response(news_id, item, summary, image, partial=tried or recently_failed)

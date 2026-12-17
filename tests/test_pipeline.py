import time

import pytest

from mynews import collector, config, db, reader

NOW = int(time.time())


def item(url, title, topics=("ai",), lang=None, age_h=1, **kw):
    d = {
        "external_id": collector.canonical_url(url), "topics": list(topics), "title": title,
        "summary": None, "image_url": None, "source_url": url, "discussion_url": None,
        "source": kw.pop("source", collector.canonical_url(url).split("/")[0]),
        "lang": lang or collector.detect_lang(title), "region": kw.pop("region", "ru"), "comments_count": 0, "score": 0, "weight": 0.0,
        "also": [], "created_at": NOW - int(age_h * 3600),
    }
    d.update(kw)
    return d


@pytest.mark.parametrize("title,expected", [
    ("OpenAI представила новую нейросеть для генерации видео", "ai"),
    ("В России запустили ИИ-ассистента для врачей", "ai"),
    ("Nvidia анонсировала GeForce RTX 5090 Super", "hardware"),
    ("Вышел первый трейлер новой игры от CD Projekt", "games"),
    ("Valve's Steam hits record concurrent users", "games"),
    ("SpaceX провела очередной запуск Starship", "space"),
])
def test_classify(title, expected):
    assert expected in collector.classify(title)


def test_classify_no_false_positives():
    assert collector.classify("Business intelligence report for retail") == []
    assert collector.classify("На линии метро открыли новые станции") == []


def test_primary_topic_by_match_strength():
    t = collector.classify("«Битва моторов» собрала миллиард рублей в российском прокате", "",
                           {"topic": "games", "mode": "fallback"})
    assert t[0] == "movies"
    t = collector.classify("Обычный смартфон смог переключиться с наземной вышки на спутник", "",
                           {"topic": "hardware", "mode": "bound"})
    # «смартфон» и «спутник» весят одинаково; главное — тема ленты («Железо») уже не первая
    assert t[0] in ("gadgets", "space") and t[-1] == "hardware"


def test_sections_use_best_topic_not_page_order():
    pool = [dict(item("https://a.ru/1", "Фильм собрал рекорд", topics=["movies", "economy"]), id=1)]
    secs = collector.build_sections(pool, ["economy", "movies"], [], None)
    assert {s["topic"]: [i["id"] for i in s["items"]] for s in secs} == {"economy": [], "movies": [1]}


def test_feed_modes():
    bound = {"topic": "games", "mode": "bound"}
    fallback = {"topic": "games", "mode": "fallback"}
    assert collector.classify("Обзор недели", feed=bound) == ["games"]
    assert collector.classify("Обзор недели", feed=fallback) == ["games"]
    assert collector.classify("Netflix продлил сериал на второй сезон", feed=fallback) == ["movies"]


RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>T</title>
<item><title>AMD &amp; Intel: \xd0\xbd\xd0\xbe\xd0\xb2\xd1\x8b\xd0\xb5 \xd0\xbf\xd1\x80\xd0\xbe\xd1\x86\xd0\xb5\xd1\x81\xd1\x81\xd0\xbe\xd1\x80\xd1\x8b</title>
<link>https://www.example.ru/news/1/?utm_source=rss</link>
<description>&lt;p&gt;&lt;img src="https://img.example.ru/1.jpg"&gt;Text here&lt;/p&gt;</description>
<pubDate>Tue, 04 Nov 2026 10:00:00 GMT</pubDate></item>
<item><title></title><link>https://example.ru/2</link></item>
</channel></rss>"""


def test_parse_feed():
    out = collector.parse_feed(RSS, {"name": "Пример", "topic": "hardware", "mode": "bound"})
    assert len(out) == 1
    it = out[0]
    assert it["external_id"] == "example.ru/news/1"
    assert it["image_url"] == "https://img.example.ru/1.jpg"
    assert it["lang"] == "ru" and it["topics"][0] == "hardware"
    assert it["summary"] == "Text here"


def test_dedup_prefers_russian_and_collects_sources():
    en = item("https://videocardz.com/a", "Nvidia GeForce RTX 5090 Super launches with 32GB memory",
              topics=["hardware"], comments_count=400, discussion_url="https://news.ycombinator.com/item?id=1",
              source="Hacker News")
    ru1 = item("https://3dnews.ru/1", "Nvidia представила GeForce RTX 5090 Super с 32 ГБ памяти",
               topics=["hardware"], image_url="https://3dnews.ru/i.jpg", source="3DNews")
    ru2 = item("https://ixbt.com/2", "Nvidia представила видеокарту GeForce RTX 5090 Super с 32 ГБ",
               topics=["hardware"], source="iXBT")
    same_url = item("https://www.3dnews.ru/1/", "Совсем другой заголовок про это же", topics=["hardware"], source="3DNews RSS")
    other = item("https://x.ru/3", "Intel снизила цены на процессоры Core Ultra", topics=["hardware"])
    out = collector.deduplicate([en, ru1, ru2, same_url, other])
    assert len(out) == 2
    win = next(o for o in out if "RTX" in o["title"])
    assert win["lang"] == "ru" and win["source"] == "3DNews"
    assert {a["source"] for a in win["also"]} == {"iXBT", "Hacker News"}
    # обсуждение и счётчик комментариев берутся у англоязычного дубля с HN
    assert win["discussion_url"].startswith("https://news.ycombinator.com") and win["comments_count"] == 400

@pytest.mark.parametrize("a,b,dup", [
    ("OpenAI представила GPT-5.5 с режимом долгих рассуждений",
     "OpenAI представила GPT-5.5: модель научилась долгим рассуждениям", True),
    ("Nvidia представила GeForce RTX 5090", "Nvidia представила GeForce RTX 5080", False),
    ("Steam установил новый рекорд по одновременному онлайну",
     "Steam побил рекорд одновременного онлайна пользователей", True),
    ("Apple выпустила iOS 26.1 с исправлениями", "Apple выпустила новые MacBook Pro", False),
    ("Intel снизила цены на процессоры Core Ultra", "AMD снизила цены на процессоры Ryzen", False),
])
def test_is_duplicate(a, b, dup):
    assert collector.is_duplicate(item("https://x.ru/1", a), item("https://y.ru/2", b)) is dup


def test_dedup_is_order_independent():
    x = item("https://ixbt.com/1", "OpenAI выпустила GPT-5.5 с новым режимом рассуждений", age_h=4)
    b = item("https://3dnews.ru/1", "OpenAI представила GPT-5.5: модель научилась долгим рассуждениям", age_h=3)
    a = item("https://habr.com/1", "OpenAI представила GPT-5.5 с режимом долгих рассуждений", age_h=2)
    out = collector.deduplicate([x, b, a])
    assert len(out) == 1 and len(out[0]["also"]) == 2


def test_hotness_prefers_coverage_and_freshness():
    a = item("https://a.ru/1", "Один", age_h=1)
    b = item("https://b.ru/1", "Два", age_h=1, also=[{"source": "x", "url": "u"}, {"source": "y", "url": "v"}])
    c = item("https://c.ru/1", "Три", age_h=30)
    assert collector.hotness(b) > collector.hotness(a) > collector.hotness(c)


def test_build_sections():
    pool = [
        dict(item("https://a.ru/1", "Нейросеть рисует видеокарты", topics=["ai", "hardware"]), id=1),
        dict(item("https://a.ru/2", "Новая видеокарта Radeon", topics=["hardware"]), id=2),
        dict(item("https://a.com/3", "New GPU from AMD", topics=["hardware"], region="en"), id=3),
        dict(item("https://a.ru/4", "Apple показала новый iPhone", topics=["gadgets"]), id=4),
    ]
    secs = collector.build_sections(pool, ["ai", "hardware", "c-1"], [{"id": "c-1", "keywords": "iphone, макбук"}], None)
    ids = {s["topic"]: [i["id"] for i in s["items"]] for s in secs}
    assert ids["ai"] == [1]
    assert 1 not in ids["hardware"] and set(ids["hardware"]) == {2, 3}
    assert ids["c-1"] == [4]
    ru = collector.build_sections(pool, ["hardware"], [], "ru")
    assert {i["id"] for i in ru[0]["items"]} == {1, 2}
    en = collector.build_sections(pool, ["hardware"], [], "en")
    assert [i["id"] for i in en[0]["items"]] == [3]


def test_kz_region_only_russian_language():
    pool = [
        dict(item("https://tengrinews.kz/1", "Нацбанк Казахстана сохранил базовую ставку", topics=["economy"], region="kz"), id=1),
        dict(item("https://kapital.kz/2", "Tenge exchange rate falls", topics=["economy"], region="kz"), id=2),
        dict(item("https://rbc.ru/3", "ЦБ России снизил ключевую ставку", topics=["economy"]), id=3),
    ]
    kz = collector.build_sections(pool, ["economy"], [], "kz")
    assert [i["id"] for i in kz[0]["items"]] == [1]


def test_merge_pool_dedups_within_region_only():
    ru = item("https://rbc.ru/1", "Токаев подписал закон о цифровом тенге и криптовалютах", topics=["economy"])
    kz = item("https://tengrinews.kz/1", "Токаев подписал закон о цифровом тенге и криптовалютах", topics=["economy"], region="kz")
    out = collector.merge_pool([ru, kz], [])
    assert {o["region"] for o in out} == {"ru", "kz"}


def test_summarize_russian():
    text = (
        "Компания Nvidia представила видеокарту GeForce RTX 5090 Super на выставке CES. "
        "Новая видеокарта получила 32 ГБ памяти GDDR7 и обновлённую архитектуру. "
        "Погода в Лас-Вегасе во время выставки была солнечной и тёплой. "
        "Стоимость видеокарты Nvidia составит 1999 долларов в США. "
        "Продажи видеокарты начнутся в конце января во всех регионах. "
        "Посетители выставки также отметили вкусную еду на фудкортах."
    )
    out = reader.summarize(text, "Nvidia представила GeForce RTX 5090 Super", n=3)
    assert len(out) == 3 and not any("Погода" in s for s in out)


def test_db_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "news.db")
    db.init()
    a = item("https://a.ru/1", "Нейросеть", image_url="https://i/1.jpg")
    db.replace_pool([a])
    row = db.pool(0)[0]
    db.save_article(row["id"], "text", ["point"], None)
    # повторный прогон: картинки в ленте нет — сохраняется найденная ранее; кэш TL;DR цел
    b = dict(a, image_url=None, title="Нейросеть v2")
    db.replace_pool([b, item("https://a.ru/2", "Другая")])
    got = db.get(row["id"])
    assert got["title"] == "Нейросеть v2" and got["image_url"] == "https://i/1.jpg" and got["tldr"] == '["point"]'
    db.replace_pool([item("https://a.ru/2", "Другая")])
    assert db.get(row["id"]) is None


def test_merge_pool_keeps_items_from_failed_feeds(tmp_path, monkeypatch):
    old = item("https://a.ru/old", "Старая новость из упавшей ленты про нейросети")
    stale = item("https://a.ru/stale", "Совсем старая", age_h=100)
    fresh = item("https://b.ru/new", "Свежая новость про видеокарты", topics=["hardware"])
    out = collector.merge_pool([fresh], [old, stale])
    assert {o["external_id"] for o in out} == {"a.ru/old", "b.ru/new"}


def test_discover_feed_url():
    page = '''<html><head>
      <link rel="alternate" type="application/rss+xml" title="Комментарии" href="/comments/feed/">
      <link rel="alternate" type="application/rss+xml" title="Новости" href="/feed/">
    </head></html>'''
    assert collector.discover_feed_url(page, "https://example.kz/") == "https://example.kz/feed/"


def test_fetch_feed_tries_alternatives_and_discovers(monkeypatch):
    import asyncio

    import httpx

    def handler(request: httpx.Request):
        url = str(request.url)
        if url == "https://site.kz/rss":
            return httpx.Response(404)
        if url == "https://site.kz/":
            return httpx.Response(200, text='<!doctype html><html><head><link rel="alternate" '
                                  'type="application/rss+xml" href="https://site.kz/news.xml"></head></html>',
                                  headers={"content-type": "text/html"})
        if url == "https://site.kz/news.xml":
            return httpx.Response(200, content=RSS, headers={"content-type": "application/rss+xml"})
        return httpx.Response(500)

    feed = {"name": "Site", "urls": ["https://site.kz/rss", "https://site.kz/"], "mode": "classify",
            "region": "kz", "topic": None, "weight": 0}

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collector.fetch_feed(client, feed, asyncio.Semaphore(1))

    items, status = asyncio.run(run())
    assert status["ok"] and status["url"] == "https://site.kz/news.xml"
    assert items and items[0]["region"] == "kz"


def test_hidden_sources_fall_back_to_other_outlet():
    a = dict(item("https://dtf.ru/1", "Новость про игры", topics=["games"], source="DTF",
                  also=[{"source": "StopGame", "url": "https://stopgame.ru/1"}]), id=1)
    b = dict(item("https://dtf.ru/2", "Другая новость", topics=["games"], source="DTF"), id=2)
    c = dict(item("https://pg.ru/3", "Третья", topics=["games"], source="PlayGround",
                  also=[{"source": "DTF", "url": "https://dtf.ru/3"}]), id=3)
    secs = collector.build_sections([a, b, c], ["games"], [], None, hidden_sources={"DTF"})
    got = {i["id"]: i for i in secs[0]["items"]}
    assert set(got) == {1, 3}
    assert got[1]["source"] == "StopGame" and got[1]["source_url"] == "https://stopgame.ru/1"
    assert got[3]["also"] == []


def test_summary_keeps_context_for_anaphora():
    text = (
        "Министр финансов Мади Такиев выступил в мажилисе с докладом о бюджете. "
        "По его словам, на внешнем рынке Казахстан планирует привлечь 3,5 млрд долларов и 1,6 трлн тенге. "
        "Дефицит бюджета Казахстана на 2026 год составляет 4,6 трлн тенге по данным министерства. "
        "Дефицит бюджета Казахстана на следующий год составит около 4,6 трлн тенге. "
        "Погода в Астане в этот день была солнечной и безветренной для ноября. "
        "Часть средств планируют привлечь у международных финансовых организаций."
    )
    out = reader.summarize(text, "Как Казахстан планирует покрыть дефицит бюджета в 4,6 трлн тенге", n=4)
    for i, s in enumerate(out):
        if s.startswith("По его словам"):
            assert i > 0 and "Такиев" in out[i - 1]   # есть, о ком речь
    assert sum("Дефицит бюджета" in s for s in out) <= 1  # без повторов


DDG_HTML = """
<div class="result results_links results_links_deep result--ad"><h2 class="result__title">
<a class="result__a" href="https://ad.example/">Реклама</a></h2></div>
<div class="result results_links results_links_deep web-result "><div class="links_main">
<h2 class="result__title"><a rel="nofollow" class="result__a"
 href="//duckduckgo.com/l/?uddg=https%3A%2F%2Frozetked.me%2Farticles%2F123-obzor-iphone&amp;rut=abc">Обзор <b>iPhone 18 Pro</b> — Rozetked</a></h2>
<a class="result__snippet" href="x">Подробный <b>обзор</b> нового смартфона.</a></div></div>
<div class="result results_links web-result "><h2 class="result__title">
<a class="result__a" href="https://www.ixbt.com/mobile/iphone-18-pro-review.html">iPhone 18 Pro: тест</a></h2>
<a class="result__snippet" href="y">Тестируем камеру.</a></div>
"""


def test_parse_ddg():
    from mynews import search
    out = search.parse_ddg(DDG_HTML)
    assert [r["url"] for r in out] == ["https://rozetked.me/articles/123-obzor-iphone",
                                       "https://www.ixbt.com/mobile/iphone-18-pro-review.html"]
    assert out[0]["title"] == "Обзор iPhone 18 Pro — Rozetked" and out[0]["snippet"] == "Подробный обзор нового смартфона."


def test_parse_bing_and_rank():
    from mynews import search
    rss = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Bing</title>
    <item><title>iPhone 18 Pro review</title><link>https://www.theverge.com/iphone-18</link><description>English</description></item>
    <item><title>\xd0\x9e\xd0\xb1\xd0\xb7\xd0\xbe\xd1\x80 iPhone 18 Pro</title><link>https://rozetked.me/articles/123-obzor-iphone/</link><description>x</description></item>
    </channel></rss>"""
    bing = search.parse_bing_rss(rss)
    merged = search.rank(search.parse_ddg(DDG_HTML) + bing)
    urls = [r["url"] for r in merged]
    assert urls.count("https://rozetked.me/articles/123-obzor-iphone") == 1     # дубль убран
    assert merged[-1]["lang"] == "en" and merged[0]["source"] == "rozetked.me"  # русские выше


def test_read_url_blocks_local_addresses():
    import pytest as _p
    from mynews import search
    for bad in ["http://127.0.0.1:8000/", "file:///etc/passwd", "http://192.168.1.1/admin", "ftp://x"]:
        with _p.raises(search.BadURL):
            search.check_url(bad)


def test_article_images_kept_and_cleaned():
    raw = "\n".join([
        "Первый абзац обзора видеокарты.",
        "![Видеокарта сбоку](https://cdn.example.com/gpu.jpg?w=800)",
        "![](https://cdn.example.com/gpu.jpg?w=1200)",          # повтор той же картинки
        "![](https://example.com/static/logo.png)",             # логотип
        "![](https://mc.yandex.ru/watch/123)",                  # счётчик
        "![обложка](https://cdn.example.com/hero.jpg)",         # совпадает с обложкой
        "![битая](https://cdn.exa",                             # обрезанная разметка
        "Второй абзац с тестами в играх.",
    ])
    out = reader.clean_content(raw, hero="https://cdn.example.com/hero.jpg")
    assert out.split("\n") == [
        "Первый абзац обзора видеокарты.",
        "![Видеокарта сбоку](https://cdn.example.com/gpu.jpg?w=800)",
        "Второй абзац с тестами в играх.",
    ]
    # картинки не попадают в краткое содержание и не считаются текстом
    assert reader.text_only(out) == "Первый абзац обзора видеокарты.\nВторой абзац с тестами в играх."
    assert all("![" not in s for s in reader.split_sentences(out))


def test_article_text_limit_ignores_images():
    raw = "\n".join(["а" * 50, "![x](https://cdn.example.com/1.jpg)", "б" * 50, "![y](https://cdn.example.com/2.jpg)"])
    out = reader.clean_content(raw, limit=80)
    assert out.split("\n") == ["а" * 50, "![x](https://cdn.example.com/1.jpg)", "б" * 30]


def test_extract_text_includes_images():
    para = "Абзац о новой видеокарте и её производительности в современных играх. " * 6
    html = (f"<html><body><article><h1>Обзор</h1><p>{para}</p>"
            f"<figure><img src='/img/gpu.jpg' alt='Плата'></figure><p>{para}</p></article></body></html>")
    out = reader.clean_content(reader.extract_text(html, "https://example.com/news/1"))
    assert "![Плата](https://example.com/img/gpu.jpg)" in out.split("\n")


# --------------------------------------------------------------------------- #
# Статическая версия (GitHub Pages)
# --------------------------------------------------------------------------- #
def test_static_site_export(tmp_path):
    import json

    from mynews import static_site

    pool = [
        dict(item("https://a.ru/1", "Нейросеть рисует видеокарты", topics=["ai"], summary="х" * 2000), id=1),
        dict(item("https://a.com/2", "New GPU from AMD", topics=["hardware"], region="en"), id=2),
        dict(item("https://a.kz/3", "Новости Астаны", topics=["kz"], region="kz", lang="ru"), id=3),
        dict(item("https://a.kz/4", "Астана жаңалықтары", topics=["kz"], region="kz", lang="kk"), id=4),
    ]
    articles = {1: {"id": 1, "tldr": ["a", "b"], "content": "Текст статьи", "image_url": None}}
    out = tmp_path / "site"
    res = static_site.write_site(out, pool, articles, NOW, {"checked_at": NOW, "feeds": []})
    assert res == {"items": 3, "articles": 1, "ru": 1, "en": 1, "kz": 1}

    html = (out / "index.html").read_text(encoding="utf-8")
    assert html.index(static_site.STATIC_FLAG) < html.index("const STATIC")  # флаг — до основного скрипта
    assert (out / ".nojekyll").exists()
    ru = json.loads((out / "data" / "news-ru.json").read_text(encoding="utf-8"))
    assert ru["updated_at"] == NOW and len(ru["items"][0]["summary"]) == static_site.SUMMARY_CHARS
    kz = json.loads((out / "data" / "news-kz.json").read_text(encoding="utf-8"))
    assert [i["id"] for i in kz["items"]] == [3]  # KZ — только материалы на русском
    topics = json.loads((out / "data" / "topics.json").read_text(encoding="utf-8"))
    assert "ai" in topics["defaults"] and topics["max"]
    assert json.loads((out / "data" / "a" / "1.json").read_text(encoding="utf-8"))["content"] == "Текст статьи"


def test_static_article_ids_cover_each_topic_and_region():
    from mynews import static_site

    pool = [dict(item(f"https://a.ru/{i}", f"Нейросеть номер {i}", topics=["ai"], age_h=i), id=i) for i in range(1, 6)]
    pool.append(dict(item("https://a.com/9", "Steam record", topics=["games"], region="en"), id=9))
    ids = static_site.article_ids(pool, per_topic=3, limit=10)
    assert set(ids) == {1, 2, 3, 9}
    assert static_site.article_ids(pool, per_topic=3, limit=2) == ids[:2]


# --------------------------------------------------------------------------- #
# «Саморазвитие» — тема с подтемами
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("title,sub", [
    ("SK hynix распродала HBM4 на весь следующий год: дефицит памяти растёт", "chips"),
    ("ASML начала поставки EUV-сканеров High-NA для 2-нм техпроцесса", "chips"),
    ("Google показала TPU Ironwood — ответ на Blackwell от Nvidia", "accel"),
    ("Meta переводит ИИ на собственные ASIC вместо GPU", "accel"),
    ("Цена токена упала вдвое: экономика инференса меняется", "infer"),
    ("Как запустить локальную нейросеть через Ollama на ноутбуке", "infer"),
    ("Nvidia и Broadcom продвигают co-packaged optics и кремниевую фотонику", "net"),
    ("Microsoft строит ЦОД на 2 гигаватта с жидкостным охлаждением", "dc"),
    ("Claude Code и Codex: как ИИ-агенты меняют роль программиста", "agents"),
    ("Cloudflare включила постквантовое шифрование ML-KEM по умолчанию", "idsec"),
    ("Okta: атаки на учётные записи сотрудников и переход к Zero Trust", "idsec"),
    ("Figure AI показала гуманоидного робота для склада", "robots"),
])
def test_selfdev_subtopics(title, sub):
    assert "selfdev" in collector.classify(title)
    assert collector.subtopic_of({"title": title}, "selfdev") == sub


def test_selfdev_no_false_positives():
    for title in ("Агентство сообщило о росте цен", "Туристы заблудились в джунглях",
                  "Грут вернётся в новых «Стражах галактики»", "На линии метро открыли новые станции",
                  "Anker представила наушники, робот-пылесос и зарядку",
                  "Глава Nvidia Дженсен Хуанг рассказал о личной жизни",
                  "Google ограничила поиск без учётной записи"):
        assert "selfdev" not in collector.classify(title), title


def test_selfdev_exclude_beats_bound_feed():
    feed = {"topic": "selfdev", "mode": "bound"}
    assert collector.classify("Обзор робота-пылесоса Roborock", feed=feed) == []
    assert collector.classify("Гуманоидный робот Atlas научился бегать", feed=feed)[0] == "selfdev"


def test_selfdev_feed_default_subtopic():
    it = {"title": "Обзор недели", "source": "The Robot Report"}
    assert collector.subtopic_of(it, "selfdev") == "robots"
    it = {"title": "Обзор недели", "source": "Кто-то", "also": [{"source": "DatacenterDynamics"}]}
    assert collector.subtopic_of(it, "selfdev") == "dc"
    assert collector.subtopic_of({"title": "Обзор недели"}, "selfdev") is None
    assert collector.subtopic_of({"title": "Робот"}, "ai") is None   # у «ИИ» подтем нет


def test_selfdev_sections_limit_per_subtopic():
    robots = [dict(item(f"https://a.ru/r{i}", f"Новый робот номер {i}", topics=["selfdev"], age_h=i), id=i)
              for i in range(1, 15)]
    chips = [dict(item("https://a.ru/c1", "Дефицит памяти HBM", topics=collector.classify("Дефицит памяти HBM")), id=100),
             dict(item("https://a.ru/c2", "Новая видеокарта Radeon", topics=collector.classify("Новая видеокарта Radeon")), id=101)]
    secs = collector.build_sections(robots + chips, ["selfdev"], [], "ru", limit=9)
    got = secs[0]["items"]
    by_sub = {}
    for p in got:
        by_sub.setdefault(p["sub"], []).append(p["id"])
    assert len(by_sub["robots"]) == collector.sub_limit(9) == 6
    assert by_sub["robots"] == [1, 2, 3, 4, 5, 6]     # самые свежие
    assert by_sub["chips"] == [100]                    # роботы не вытеснили другие направления
    assert 101 not in [p["id"] for p in got]           # обычная видеокарта — не roadmap
    # Обе темы включены: каждая новость — туда, где совпадение сильнее
    secs = collector.build_sections(robots + chips, ["hardware", "selfdev"], [], "ru")
    assert [p["id"] for p in secs[0]["items"]] == [101]
    assert 100 in [p["id"] for p in secs[1]["items"]]


def test_selfdev_in_catalog_and_static_export(tmp_path):
    import json

    from mynews import static_site, topics

    cat = {t["id"]: t for t in topics.catalog()}
    assert [s["id"] for s in cat["selfdev"]["subtopics"]] == [
        "chips", "accel", "infer", "net", "dc", "agents", "idsec", "robots"]
    assert not cat["selfdev"]["default"] and "subtopics" not in cat["ai"]
    pool = [dict(item("https://a.ru/1", "Гуманоидный робот научился готовить", topics=["selfdev"]), id=1),
            dict(item("https://a.ru/2", "Нейросеть рисует", topics=["ai"]), id=2)]
    static_site.write_site(tmp_path / "s", pool, {}, NOW, {"checked_at": NOW, "feeds": []})
    ru = json.loads((tmp_path / "s" / "data" / "news-ru.json").read_text(encoding="utf-8"))
    by_id = {i["id"]: i for i in ru["items"]}
    assert by_id[1]["subs"] == {"selfdev": "robots"} and "subs" not in by_id[2]


def test_longreads_feed_kind():
    from mynews.topics import feed
    assert feed("Х", "https://habr.com/ru/rss/hubs/robot/articles/?fl=ru")["kind"] == "read"
    assert feed("Х", "https://habr.com/ru/rss/news/?fl=ru")["kind"] == "news"
    assert feed("S", "https://x.substack.com/feed", kind="read")["kind"] == "read"
    xml = b"""<rss><channel><item><title>Robots</title><link>https://r.com/1</link></item></channel></rss>"""
    assert collector.parse_feed(xml, {"name": "R", "kind": "read"})[0]["kind"] == "read"


def test_selfdev_reads_block_and_long_window():
    day = 24
    pool = [
        dict(item("https://n.ru/1", "Новый робот на складе", topics=["selfdev"], age_h=2), id=1),
        dict(item("https://n.ru/2", "Старая новость про робота", topics=["selfdev"], age_h=3 * day), id=2),
        dict(item("https://r.ru/1", "Как устроен HBM: большой разбор", topics=["selfdev", "hardware"],
                  age_h=5 * day, kind="read"), id=10),
        dict(item("https://r.ru/2", "Гуманоидные роботы изнутри", topics=["selfdev"], age_h=1, kind="read"), id=11),
    ] + [dict(item(f"https://r.ru/c{i}", f"Разбор памяти DRAM номер {i}", topics=["selfdev"], age_h=i,
                   kind="read"), id=20 + i) for i in range(5)]
    got = collector.build_sections([dict(p) for p in pool], ["selfdev"], [], "ru", limit=9)[0]["items"]
    ids = [p["id"] for p in got]
    assert ids[0] == 1 and 2 not in ids                 # старые новости не показываем, первой — новость
    reads = [p for p in got if p.get("kind") == "read"]
    assert 10 not in ids    # пятидневный разбор уступил свежим по той же подтеме (лимит 3 на подтему)
    assert sum(p["sub"] == "chips" for p in reads) == collector.READ_PER_SUB   # разнообразие по подтемам
    assert 11 in ids
    # В обычной теме пятидневная статья не появляется
    hw = collector.build_sections([dict(p) for p in pool], ["hardware"], [], "ru")[0]["items"]
    assert hw == []


def test_merge_pool_keeps_selfdev_reads_longer():
    old_read = item("https://r.ru/1", "Разбор чиплетов", topics=["selfdev"], age_h=7 * 24, kind="read")
    old_ai_read = item("https://r.ru/2", "Статья про нейросети", topics=["ai"], age_h=7 * 24, kind="read")
    old_news = item("https://n.ru/1", "Новость про чиплеты", topics=["selfdev"], age_h=7 * 24)
    out = collector.merge_pool([], [old_read, old_ai_read, old_news])
    assert [i["external_id"] for i in out] == ["r.ru/1"]
    too_old = item("https://r.ru/3", "Разбор", topics=["selfdev"], age_h=config.READ_WINDOW_HOURS + 1, kind="read")
    assert collector.merge_pool([], [too_old]) == []


def test_db_adds_kind_column_to_old_schema(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "news.db")
    db.init()
    with sqlite3.connect(tmp_path / "news.db") as conn:   # имитируем базу до появления kind
        conn.execute("ALTER TABLE articles DROP COLUMN kind")
        conn.execute("INSERT INTO articles (external_id, topics, title, created_at, fetched_at) "
                     "VALUES ('a.ru/1', ',ai,', 'T', ?, ?)", (NOW, NOW))
    db.init()
    rows = db.pool(0)
    assert [(r["title"], r["kind"]) for r in rows] == [("T", "news")]


# --------------------------------------------------------------------------- #
# Исправления по аудиту
# --------------------------------------------------------------------------- #
def test_canonical_url_keeps_meaningful_query():
    cu = collector.canonical_url
    assert cu("https://www.youtube.com/watch?v=AAA") != cu("https://youtube.com/watch?v=BBB")
    assert cu("https://site.kz/news.php?id=1") != cu("https://site.kz/news.php?id=2")
    # служебные метки не делают из одной новости две
    assert cu("https://a.ru/n/1/?utm_source=rss&from=rss") == cu("https://www.a.ru/n/1") == "a.ru/n/1"
    assert cu("https://a.ru/p?b=2&a=1") == cu("https://a.ru/p?a=1&b=2")
    assert cu("https://news.ycombinator.com/item?id=42") == "news.ycombinator.com/item?id=42"


def test_feed_images_with_apostrophe_and_relative_paths():
    xml = """<rss><channel>
      <item><title>Обзор видеокарты</title><link>https://www.tomshardware.com/news/gpu-1</link>
        <description><![CDATA[<p><img src="https://cdn.tomshardware.com/tom's-gpu.jpg"> текст</p>]]></description></item>
      <item><title>Новость про нейросеть</title><link>https://site.kz/news/2</link>
        <description><![CDATA[<img alt='x' src='/uploads/1.jpg'>]]></description></item>
    </channel></rss>""".encode()
    items = collector.parse_feed(xml, {"name": "T"})
    assert items[0]["image_url"] == "https://cdn.tomshardware.com/tom's-gpu.jpg"
    assert items[1]["image_url"] == "https://site.kz/uploads/1.jpg"
    page = """<head><meta content="https://cdn.x.com/tom's.jpg" property="og:image"></head>"""
    assert collector.extract_og_image(page) == "https://cdn.x.com/tom's.jpg"
    assert collector.extract_og_image("<meta property='og:image' content='/i/1.png'>") == "/i/1.png"


def test_clean_summary_keeps_symbols():
    assert reader.clean_summary("Релиз C# 14 и F# 9: массив_данных > 100") == "Релиз C# 14 и F# 9: массив_данных > 100"
    assert reader.clean_summary("## Заголовок\n> цитата **жирно** [ссылка](https://x.com/a) `код`") == \
        "Заголовок\nцитата жирно ссылка код"


def _article_db(tmp_path, monkeypatch, **kw):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "news.db")
    db.init()
    summary = kw.pop("summary", "Старые смартфоны становятся источником памяти для новых: производители всё "
                                "активнее используют восстановленные чипы DRAM и NAND.")
    db.replace_pool([item("https://3dnews.ru/1/", "Смартфоны получат бывшую память", topics=["hardware"],
                          summary=summary, **kw)])
    return db.pool(0)[0]["id"], summary


def test_article_fetch_failure_is_not_cached(tmp_path, monkeypatch):
    import asyncio
    nid, summary = _article_db(tmp_path, monkeypatch)
    calls = []

    async def fail(url, timeout=12):
        calls.append(url)
        return None

    monkeypatch.setattr(reader, "fetch_page", fail)
    data = asyncio.run(reader.get_article(nid))
    assert data["partial"] and data["content"].startswith("Старые смартфоны") and data["title"]
    row = db.get(nid)
    assert row["content"] is None and row["failed_at"]          # анонс не выдаётся за полный текст
    asyncio.run(reader.get_article(nid))
    assert len(calls) == 1                                       # сразу не долбим сайт повторно

    # прошло время — статья скачивается заново и кэшируется полностью
    with db.connection() as conn:
        conn.execute("UPDATE articles SET failed_at = 1")
    para = "В первой половине 2026 года некоторые производители смартфонов стали использовать память. " * 8
    html = f"<html><body><article><h1>Т</h1><p>{summary}</p><p>{para}</p><p>{para}</p></article></body></html>"

    async def ok(url, timeout=12):
        return html, url

    monkeypatch.setattr(reader, "fetch_page", ok)
    data = asyncio.run(reader.get_article(nid))
    assert not data["partial"] and "В первой половине 2026" in data["content"]
    assert db.get(nid)["content"] == data["content"] and db.get(nid)["failed_at"] is None


def test_legacy_teaser_cache_is_refetched(tmp_path, monkeypatch):
    import asyncio
    nid, summary = _article_db(tmp_path, monkeypatch)
    db.save_article(nid, summary, [], None)          # так раньше кэшировался анонс при сбое
    assert reader.is_teaser(db.get(nid)["content"], summary)
    para = "Чипы извлекают из материнских плат бывших в употреблении смартфонов и продают. " * 10

    async def ok(url, timeout=12):
        return f"<html><body><article><p>{summary}</p><p>{para}</p></article></body></html>", url

    monkeypatch.setattr(reader, "fetch_page", ok)
    data = asyncio.run(reader.get_article(nid))
    assert "Чипы извлекают" in data["content"] and not data["partial"]


def test_extract_text_falls_back_to_recall_when_precision_loses_text(monkeypatch):
    lead = "Лид статьи. " * 10
    body = "Основной текст статьи с подробностями. " * 60

    def fake(html, favor_precision=False, favor_recall=False, **kw):
        return lead if favor_precision else lead + "\n" + body

    monkeypatch.setattr(reader.trafilatura, "extract", fake)
    assert "Основной текст" in reader.extract_text("<html></html>", "https://a.ru/1")


def test_safe_get_checks_redirects_and_size(monkeypatch):
    import asyncio

    import httpx

    from mynews import net

    real = net.check_url
    monkeypatch.setattr(net, "check_url", lambda u: u if "site.test" in u else real(u))

    def handler(request: httpx.Request):
        if request.url.path == "/go-local":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:8000/api/news"})
        if request.url.path == "/go-ok":
            return httpx.Response(301, headers={"location": "/final"})
        if request.url.path == "/huge":
            return httpx.Response(200, content=b"x" * 50_000, headers={"content-type": "text/html"})
        return httpx.Response(200, text="<html>ok</html>", headers={"content-type": "text/html"})

    async def run(path, **kw):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False) as c:
            return await net.safe_get(c, "https://site.test" + path, **kw)

    with pytest.raises(net.BadURL):
        asyncio.run(run("/go-local"))
    r = asyncio.run(run("/go-ok"))
    assert r.status_code == 200 and str(r.url) == "https://site.test/final" and r.text == "<html>ok</html>"
    assert len(asyncio.run(run("/huge", max_bytes=1000)).content) == 1000

    async def feed():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await net.get_limited(c, "https://site.test/huge", 1000, truncate=False)

    with pytest.raises(net.TooLarge):
        asyncio.run(feed())


def test_hidden_source_marks_alt():
    a = dict(item("https://dtf.ru/1", "Новость про игры", topics=["games"], source="DTF",
                  also=[{"source": "StopGame", "url": "https://stopgame.ru/1"}]), id=1)
    got = collector.build_sections([a], ["games"], [], None, hidden_sources={"DTF"})[0]["items"][0]
    assert got["alt"] is True and got["source_url"] == "https://stopgame.ru/1"
    plain = collector.build_sections([dict(a)], ["games"], [], None)[0]["items"][0]
    assert "alt" not in plain


def test_old_read_goes_to_selfdev_even_if_first_topic_is_regular():
    read = dict(item("https://r.ru/1", "Большой разбор ускорителей для ИИ", topics=["ai", "selfdev"],
                     age_h=5 * 24, kind="read"), id=1)
    for topics in (["ai", "selfdev"], ["selfdev"]):
        secs = {s["topic"]: [p["id"] for p in s["items"]] for s in
                collector.build_sections([dict(read)], topics, [], "ru")}
        assert secs["selfdev"] == [1], topics
    assert collector.build_sections([dict(read)], ["ai"], [], "ru")[0]["items"] == []


def test_static_article_ids_include_old_reads_for_selfdev():
    from mynews import static_site
    pool = [dict(item("https://r.ru/1", "Большой разбор ускорителей для ИИ", topics=["ai", "selfdev"],
                      age_h=5 * 24, kind="read"), id=7)]
    assert static_site.article_ids(pool) == [7]


def test_dedup_winner_is_sticky():
    a = item("https://a.ru/1", "Nvidia показала видеокарту RTX 5090 Super на выставке", topics=["hardware"],
             source="A", weight=0.0)
    b = item("https://b.ru/1", "Nvidia показала видеокарту RTX 5090 Super на выставке CES", topics=["hardware"],
             source="B", weight=1.0)
    first = collector.merge_pool([a], [])
    assert [i["external_id"] for i in first] == ["a.ru/1"]
    # Следующий прогон: появилась более «весомая» B, но карточка остаётся за A — id и кэш не теряются.
    second = collector.merge_pool([dict(a), dict(b)], [dict(x) for x in first])
    assert [i["external_id"] for i in second] == ["a.ru/1"] and second[0]["also"][0]["source"] == "B"
    assert "_prev_winner" not in second[0]


def test_search_local_window_models_and_hidden(tmp_path, monkeypatch):
    from mynews import search
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "news.db")
    db.init()
    db.replace_pool([
        item("https://a.ru/1", "Обзор RTX-5060 для игр", topics=["hardware"]),
        item("https://a.ru/2", "Тест RTX-5090 в играх", topics=["hardware"], source="DTF",
             also=[{"source": "iXBT", "url": "https://ixbt.ru/2"}]),
        item("https://r.ru/1", "Разбор чиплетов и упаковки", topics=["selfdev"], age_h=5 * 24, kind="read"),
    ])
    assert [p["title"] for p in search.search_local("rtx-5090")] == ["Тест RTX-5090 в играх"]
    assert [p["title"] for p in search.search_local("чиплеты")] == ["Разбор чиплетов и упаковки"]
    hidden = search.search_local("rtx-5090", hidden={"DTF"})
    assert hidden[0]["source"] == "iXBT" and hidden[0]["alt"]
    assert search.search_local("rtx-5090", hidden={"DTF", "iXBT"}) == []


def test_refresh_coalesces_and_rate_limits(monkeypatch):
    import asyncio
    runs = []

    async def fake():
        runs.append(1)
        await asyncio.sleep(0.05)
        return {"ok": True, "items": len(runs)}

    monkeypatch.setattr(collector, "_refresh", fake)
    monkeypatch.setitem(collector._last, "stats", None)

    async def main():
        a, b = await asyncio.gather(collector.refresh(), collector.refresh(min_interval=60))
        c = await collector.refresh(min_interval=60)
        return a, b, c

    a, b, c = asyncio.run(main())
    assert len(runs) == 1 and b.get("joined") and c.get("skipped")


def test_check_url_behind_proxy_without_dns(monkeypatch):
    import socket

    from mynews import net

    def no_dns(*a, **k):
        raise socket.gaierror("no dns")

    monkeypatch.setattr(net.socket, "getaddrinfo", no_dns)
    monkeypatch.setattr(net, "_uses_proxy", lambda url: True)
    assert net.check_url("https://3dnews.ru/1152704") == "https://3dnews.ru/1152704"
    monkeypatch.setattr(net, "_uses_proxy", lambda url: False)
    with pytest.raises(net.BadURL):
        net.check_url("https://3dnews.ru/1152704")
    with pytest.raises(net.BadURL):     # IP в ссылке проверяется всегда
        net.check_url("http://127.0.0.1:8000/")


def test_same_link_from_two_feeds_keeps_longest_summary():
    short = item("https://3dnews.ru/1152704", "Смартфоны получат бывшую память", topics=["hardware"],
                 source="3DNews · Железо", summary="Лид.")
    long = dict(short, source="3DNews", summary="Лид. Подробности в трёх абзацах. " * 10)
    for order in ([long, short], [short, long]):
        out = collector.merge_pool([dict(x) for x in order], [])
        assert len(out) == 1 and out[0]["summary"] == long["summary"]


def test_dedup_takes_longer_summary_from_same_site_only():
    hw = item("https://3dnews.ru/1152704/bolee-50-mln", "Более 50 млн новых смартфонов получат бывшую память в 2027 году",
              topics=["hardware"], source="3DNews · Железо", summary="Лид.", weight=1.0)
    main = item("https://3dnews.ru/1152704", "Более 50 млн новых смартфонов получат бывшую память в 2027 году",
                topics=["hardware"], source="3DNews", summary="Лид. И ещё два абзаца подробностей. " * 8)
    other = item("https://shazoo.ru/x", "Более 50 млн новых смартфонов получат бывшую память в 2027 году",
                 topics=["hardware"], source="Shazoo", summary="Совсем другой, очень длинный текст Shazoo. " * 20)
    out = collector.deduplicate([hw, main, other])
    assert len(out) == 1 and out[0]["source"] == "3DNews · Железо"
    assert out[0]["summary"] == main["summary"]      # не текст другого издания

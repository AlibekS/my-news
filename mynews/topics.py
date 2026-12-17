"""Каталог тем и источников.

Темы
----
Каждая тема: название, эмодзи, цвет, ключевые слова и собственные RSS-ленты.
Ключевые слова — начала слов (стемы), регистр не важен: "нейросет" найдёт
«нейросеть», «нейросетевой». Слово с «$» на конце ищется целиком: "intel$" не
совпадёт с «intelligence». acronyms — аббревиатуры, ищутся целиком и С учётом
регистра ("ИИ", "AI").

Ленты
-----
feed(название, адрес или список адресов, mode=..., region=...)

  region: "ru" — русскоязычные СМИ, "en" — англоязычные, "kz" — СМИ Казахстана.
          На сайте это кнопки RU / EN / KZ.
  mode:   "bound"    — всё из ленты относится к теме (+ к другим по ключевым словам);
          "fallback" — тема по ключевым словам, а если ни одна не подошла — эта тема;
          "classify" — только по ключевым словам (для общих лент, GENERAL_FEEDS).

  kind:   "news" — новости, "read" — статьи и разборы («чтиво»). По умолчанию ленты
          статей Хабра (…/articles/…) — "read", остальные — "news".
  sub:    для тем с подтемами (например, «Саморазвитие») — подтема по умолчанию для
          новостей ленты, в которых не нашлось ключевых слов ни одной подтемы.

Подтемы
-------
У темы может быть список "subtopics": тогда её ключевые слова — объединение ключевых
слов подтем ("exclude" — слова, при которых заголовок в тему не попадает), а внутри секции новости разложены по подтемам (каждой — свой лимит,
чтобы одно направление не вытесняло остальные), а статьи (kind="read") собраны в блок
«Чтиво» и живут в ленте READ_WINDOW_HOURS (14 дней), а не сутки-полтора.

Можно указать несколько адресов — используется первый, который ответил. Можно дать
просто адрес главной страницы сайта: RSS-лента найдётся автоматически
(по тегу <link rel="alternate" type="application/rss+xml">).
"""


def feed(name: str, urls, mode: str = "bound", region: str = "ru", weight: float = 0.0,
         sub: str | None = None, kind: str | None = None) -> dict:
    urls = [urls] if isinstance(urls, str) else list(urls)
    if kind is None:
        kind = "read" if any("habr.com" in u and "/articles/" in u for u in urls) else "news"
    out = {"name": name, "urls": urls, "mode": mode, "region": region, "weight": weight, "kind": kind}
    if sub:
        out["sub"] = sub
    return out


def subtopic(sid: str, name: str, short: str, emoji: str, keywords: list[str],
             acronyms: list[str] | None = None) -> dict:
    return {"id": sid, "name": name, "short": short, "emoji": emoji,
            "keywords": keywords, "acronyms": acronyms or []}


REGIONS = {"ru": "RU", "en": "EN", "kz": "KZ"}

# --------------------------------------------------------------------------- #
# «Саморазвитие» — личный roadmap: одна тема из 8 направлений. Включается вместо
# обычных тем, когда хочется сосредоточиться (пересекается с «ИИ» и «Железом»:
# если включены обе, новость уходит туда, где совпадение сильнее).
# --------------------------------------------------------------------------- #
SELFDEV_SUBTOPICS = [
    subtopic("chips", "Узкие горлышки полупроводников и памяти", "Чипы и память", "🧬", [
        "полупроводник", "техпроцесс", "литограф", "фотолитограф", "asml", "euv$", "high-na",
        "tsmc", "samsung foundry", "intel foundry", "rapidus", "smic", "foundry", "фаундри",
        "кремниев пластин", "wafer", "чиплет", "chiplet", "advanced packaging", "cowos",
        "корпусирован", "hbm", "hbm3", "hbm3e", "hbm4", "dram", "nand", "sk hynix", "hynix",
        "micron$", "ymtc", "cxmt", "дефицит чип", "дефицит памят", "нехватк чип", "нехватк памят",
        "цены на память", "memory shortage", "memory prices", "chip shortage", "chipmaker",
        "semiconductor", "экспортн контрол", "export control", "chips act", "2-нм", "2 нм$",
        "2nm", "3nm", "18a$", "14a$", "backside power", "gaa$",
    ], ["HBM", "DRAM", "NAND", "EUV", "ASML", "TSMC", "SMIC", "CoWoS", "GAA"]),
    subtopic("accel", "ИИ-ускорители: GPU vs кастомные ASIC", "GPU vs ASIC", "⚡", [
        "ии-ускорител", "ускорител ии", "ускорител для ии", "ускорителей ии", "ai accelerator",
        "ai chip", "ai chips", "ии-чип", "чип для ии", "чипы для ии", "чипов для ии",
        "blackwell", "nvidia rubin", "rubin gpu", "rubin cpx", "h100", "h200", "h20$", "b200", "b300",
        "gb200", "gb300", "nvl72", "amd instinct", "mi300", "mi325", "mi350", "mi355", "mi400", "mi450",
        "tpu$", "tpus$", "trillium", "ironwood", "trainium", "inferentia", "maia$", "mtia$",
        "cerebras", "groq$", "sambanova", "tenstorrent", "etched$", "graphcore", "cuda$", "rocm$",
        "asic$", "asics$", "custom silicon", "собственн чип", "собственн ии-чип", "кастомн чип",
        "broadcom", "marvell",
    ], ["TPU", "ASIC", "ASICs", "CUDA", "ROCm"]),
    subtopic("infer", "Экономика инференса и локальный ИИ", "Инференс и локальный ИИ", "💸", [
        "инференс", "inference", "стоимост токен", "цен токен", "цена токен", "price per token",
        "per million tokens", "tokens per second", "токенов в секунду", "local llm", "local ai",
        "локальн нейросет", "локальн модел", "локальн llm", "локальн ии",
        "on-device", "on device ai", "ollama", "llama.cpp", "lm studio", "vllm", "sglang",
        "tensorrt", "квантизац", "квантован модел", "quantiz", "gguf", "дистилляц", "distill",
        "open-weight", "open weights", "открыт вес", "открытыми весами", "small language model",
        "mixture of experts", "mixture-of-experts", "speculative decoding", "kv cache", "kv-кэш",
        "ai pc", "copilot+ pc", "нейропроцессор", "стоимост ии", "cost of ai", "ai pricing",
        "unit economics", "юнит-экономик",
    ], ["NPU", "NPUs", "SLM", "SLMs", "MoE", "GGUF", "vLLM", "TCO"]),
    subtopic("net", "Сети для ИИ-кластеров и оптика", "Сети и оптика", "🔗", [
        "infiniband", "nvlink", "nvswitch", "ultra ethernet", "spectrum-x", "co-packaged",
        "copackaged", "silicon photonic", "кремниев фотоник", "фотоник", "photonic",
        "оптическ трансивер", "трансивер", "transceiver", "оптическ интерконнект",
        "интерконнект", "interconnect", "800g", "1.6t", "1,6 тбит", "оптоволок", "оптическ волок",
        "optical", "оптическ связ", "arista", "ciena", "lumentum", "coherent corp", "infinera",
        "tomahawk", "jericho", "rdma", "roce$", "ualink", "cxl$", "scale-out", "scale-up",
        "ai cluster", "ии-кластер", "кластер для ии", "кластеров для ии",
    ], ["RDMA", "RoCE", "CPO", "UALink", "CXL", "NVLink"]),
    subtopic("dc", "Охлаждение, стойки и энергетика ЦОД", "ЦОД: охлаждение и энергия", "🔌", [
        "цод", "дата-центр", "датацентр", "центр обработки данных", "центров обработки данных",
        "data center", "data centre", "datacenter", "hyperscal", "гиперскейл", "жидкостн охлажд",
        "иммерсионн", "liquid cooling", "immersion cooling", "direct-to-chip", "охлаждени сервер",
        "серверн стойк", "стоек$", "на стойку", "rack$", "racks$", "rack-scale", "гигаватт",
        "gigawatt", "энергопотреблен ии", "энергопотреблен дата", "энергопотреблен цод",
        "ai power demand", "малые модульн реактор", "малых модульных реактор", "small modular reactor",
        "stargate", "colossus", "vertiv", "schneider electric",
        "equinix", "digital realty", "coreweave", "nebius", "crusoe",
    ], ["ЦОД", "ЦОДа", "ЦОДы", "ЦОДов", "PUE", "SMR", "SMRs", "HPC", "CDU"]),
    subtopic("agents", "Инженерия ИИ-агентов и сдвиг ролей в разработке", "ИИ-агенты и разработка", "🧑‍💻", [
        "ии-агент", "ai-агент", "ai agent", "ai agents", "агентн", "agentic", "мультиагент",
        "multi-agent", "claude code", "codex$", "cursor$", "windsurf", "github copilot",
        "copilot agent", "devin ai", "cognition ai", "replit", "vibe coding",
        "вайб-кодинг", "вайбкодинг", "вайб кодинг", "model context protocol", "mcp$", "a2a$",
        "langchain", "langgraph", "crewai", "autogen", "agent sdk", "agents sdk", "computer use",
        "prompt engineer", "промпт-инженер", "промпт инженер", "context engineering",
        "контекстн инженер", "ai coding", "coding agent", "coding assistant", "ии-ассистент для",
        "ии для программист", "ии в разработк", "генерац код", "code generation", "swe-bench",
        "джун$", "джуны$", "джунов$", "junior developer", "entry-level", "software engineers", "профессия программист",
        "будущее программист", "рынок труда в it", "it-специалист",
    ], ["MCP", "A2A", "SWE"]),
    subtopic("idsec", "Постквантовая криптография, Zero Trust и защита идентификаций",
             "PQC, Zero Trust, идентичность", "🔐", [
        "постквантов", "post-quantum", "postquantum", "квантовоустойчив", "quantum-safe",
        "quantum-resistant", "q-day", "harvest now", "ml-kem", "kyber", "dilithium", "ml-dsa",
        "sphincs", "криптограф", "cryptograph", "шифрован", "encryption", "zero trust",
        "zero-trust", "нулев довери", "identity", "идентификац", "аутентификац", "authentication",
        "многофакторн", "двухфакторн", "passkey", "пасскей", "ключи доступа", "fido", "webauthn",
        "single sign-on", "okta", "entra id", "active directory", "privileged access",
        "взлом учётн", "взлом учетн", "захват учётн", "захват учетн", "захват аккаунт",
        "account takeover", "учётных данных", "учетных данных", "credential", "биометри",
        "без паролей", "беспарольн", "passwordless", "password manager", "менеджер паролей",
    ], ["PQC", "MFA", "2FA", "SSO", "IAM", "PAM", "FIDO2", "ZTNA", "ЭЦП"]),
    subtopic("robots", "Physical AI и робототехника", "Physical AI и роботы", "🦾", [
        "робот", "robot", "гуманоид", "humanoid", "physical ai", "физическ ии", "физического ии",
        "embodied", "воплощённ", "воплощенн", "tesla optimus", "optimus robot", "робот optimus", "figure ai", "boston dynamics", "unitree",
        "agility robotics", "apptronik", "1x technologies", "nvidia isaac", "gr00t",
        "world model", "world models", "модел мира", "vision-language-action", "манипулятор",
        "экзоскелет", "автономн машин",
    ], ["VLA"]),
]

TOPICS: dict[str, dict] = {
    # ---------------------------------------------------------- темы на главной
    "ai": {
        "name": "ИИ", "emoji": "🤖", "color": "#0EA5E9", "default": True,
        "description": "Нейросети, LLM, релизы моделей",
        "keywords": [
            "нейросет", "нейронн", "искусственн интеллект", "искусственного интеллекта",
            "машинн обучен", "машинного обучения", "языков модел", "chatgpt", "openai",
            "anthropic", "claude$", "gemini", "deepseek", "qwen", "llama", "mistral",
            "midjourney", "stable diffusion", "гигачат", "gigachat", "yandexgpt", "алиса ai",
            "machine learning", "deep learning", "neural", "language model", "чат-бот",
            "chatbot", "генеративн", "hugging face", "copilot", "агентн", "ии-агент",
            "ии-модел", "ии-ассистент", "ai-агент", "artificial intelligence",
        ],
        "acronyms": ["ИИ", "AI", "LLM", "LLMs", "GPT", "AGI", "ML", "RAG", "GPT-5", "GPT-4o"],
        "feeds": [
            feed("Хабр · ИИ", "https://habr.com/ru/rss/hubs/artificial_intelligence/articles/?fl=ru"),
            feed("Хабр · ML", "https://habr.com/ru/rss/hubs/machine_learning/articles/?fl=ru"),
            feed("The Verge · AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", region="en"),
            feed("MIT Tech Review · AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed", region="en"),
            feed("Hugging Face Blog", "https://huggingface.co/blog/feed.xml", region="en", kind="read"),
        ],
    },
    "games": {
        "name": "Игры", "emoji": "🎮", "color": "#8B5CF6", "default": True,
        "description": "Релизы, анонсы, индустрия",
        "keywords": [
            "игр", "игров", "геймер", "геймпле", "геймдев", "видеоигр", "steam$", "valve",
            "nintendo", "playstation", "xbox", "ps5", "ps6", "switch 2", "трейлер игры",
            "dlc$", "ремастер", "ремейк", "remake", "early access", "ранний доступ", "киберспорт",
            "esports", "unreal engine", "game", "gaming", "gamer", "epic games", "gta",
            "the witcher", "ведьмак", "cyberpunk", "киберпанк", "bethesda", "ubisoft", "blizzard",
        ],
        "acronyms": ["RPG", "MMO", "MMORPG", "FPS", "AAA", "PS5", "PS6"],
        "feeds": [
            feed("StopGame", "https://rss.stopgame.ru/rss_news.xml"),
            feed("DTF", "https://dtf.ru/rss/all", mode="fallback"),
            feed("PlayGround", "https://www.playground.ru/rss/news.xml"),
            feed("Игромания", ["https://www.igromania.ru/rss/news.xml", "https://www.igromania.ru/"]),
            feed("3DNews · Игры", "https://3dnews.ru/games/rss/"),
            feed("Shazoo", ["https://shazoo.ru/feed/rss", "https://shazoo.ru/"]),
            feed("VGTimes", ["https://vgtimes.ru/rss/", "https://vgtimes.ru/"]),
            feed("GameMAG", ["https://gamemag.ru/rss/feed", "https://gamemag.ru/"]),
            feed("Cybersport.ru", ["https://www.cybersport.ru/rss/materials", "https://www.cybersport.ru/"]),
            feed("iXBT Games", ["https://www.ixbt.com/export/games.rss", "https://ixbt.games/"]),
            feed("Rock Paper Shotgun", "https://www.rockpapershotgun.com/feed", region="en"),
            feed("PC Gamer", "https://www.pcgamer.com/rss/", region="en"),
            feed("Eurogamer", "https://www.eurogamer.net/feed", region="en"),
        ],
    },
    "hardware": {
        "name": "Железо", "emoji": "🖥️", "color": "#F97316", "default": True,
        "description": "Процессоры, видеокарты, ПК",
        "keywords": [
            "процессор", "видеокарт", "видеоускорител", "материнск плат", "материнской плат",
            "оперативн памят", "твердотельн", "накопител", "чипсет", "полупроводник", "техпроцесс",
            "микросхем", "nvidia", "geforce", "rtx", "radeon", "ryzen", "threadripper", "epyc",
            "intel$", "intel core", "core ultra", "xeon", "amd$", "tsmc", "qualcomm", "snapdragon",
            "ddr5", "ddr6", "gddr", "hbm", "nvme", "ssd$", "pcie", "монитор",
            "cpu$", "gpu$", "gpus$", "chip$", "chips$", "semiconductor", "motherboard",
            "graphics card", "processor", "оверклок", "разгон", "сборк пк", "игровой пк",
            "ноутбук", "apple m4", "apple m5", "байкал", "эльбрус", "дата-центр", "суперкомпьютер",
        ],
        "acronyms": ["CPU", "GPU", "SSD", "AMD", "RTX", "ПК", "ЦП", "DDR5", "TSMC"],
        "feeds": [
            feed("3DNews · Железо", "https://3dnews.ru/hardware-news/rss/"),
            feed("Хабр · Железо", "https://habr.com/ru/rss/hubs/hardware/articles/?fl=ru"),
            feed("Overclockers", ["https://overclockers.ru/rss/all.rss", "https://overclockers.ru/"]),
            feed("Ferra.ru", ["https://www.ferra.ru/exports/rss.xml", "https://www.ferra.ru/"]),
            feed("iXBT Live", ["https://www.ixbt.com/live/rss/", "https://www.ixbt.com/live/"]),
            feed("Tom's Hardware", "https://www.tomshardware.com/feeds/all", region="en"),
            feed("Wccftech", "https://wccftech.com/feed/", region="en"),
            feed("TechPowerUp", "https://www.techpowerup.com/rss/news", region="en"),
        ],
    },
    "economy": {
        "name": "Экономика", "emoji": "📈", "color": "#10B981", "default": True,
        "description": "Рынки, курсы, бизнес",
        "keywords": [
            "экономик", "экономическ", "инфляц", "тенге", "курс доллар", "курс рубл", "курс валют",
            "нацбанк", "национальный банк", "центробанк", "ключев ставк", "базов ставк",
            "бюджет", "налог", "инвестиц", "инвестор", "бирж", "фондов рынок", "ipo$", "нефт",
            "brent", "опек", "рынок труда", "зарплат", "ипотек", "кредит", "банков", "импорт",
            "экспорт", "пошлин", "тариф", "выручк", "прибыл", "капитализац", "дефолт", "рецесси",
            "госдолг", "стартап", "economy", "economic", "inflation",
            "interest rate", "stock market", "stocks", "earnings", "recession", "tariff", "gdp",
            "federal reserve", "wall street", "oil price",
        ],
        "acronyms": ["ВВП", "ФРС", "ЦБ", "НБК", "ОПЕК", "IPO", "GDP", "ЕАЭС", "S&P", "KASE"],
        "feeds": [
            feed("Коммерсантъ · Экономика", "https://www.kommersant.ru/RSS/section-economics.xml"),
            feed("BBC · Business", "https://feeds.bbci.co.uk/news/business/rss.xml", region="en"),
            feed("The Guardian · Business", "https://www.theguardian.com/business/rss", region="en"),
        ],
    },
    "politics": {
        "name": "Политика", "emoji": "🏛️", "color": "#64748B", "default": True,
        "description": "Власть, выборы, мир",
        "keywords": [
            "президент", "правительств", "парламент", "мажилис", "сенат", "госдум", "выборы$",
            "выборов$", "выборах$", "предвыборн",
            "министр", "депутат", "законопроект", "санкци", "переговор", "дипломат", "посол",
            "кремл", "белый дом", "токаев", "путин", "трамп", "зеленск", "евросоюз", "премьер-министр",
            "аким", "референдум", "оппозици", "протест", "войн", "перемири", "саммит", "генсек",
            "president", "government", "election", "parliament", "senate", "congress", "minister",
            "sanctions", "white house", "kremlin", "trump", "ceasefire", "summit", "diplomat",
        ],
        "acronyms": ["НАТО", "ООН", "ЕС", "ОДКБ", "ШОС", "СНГ", "NATO", "UN", "EU", "МИД"],
        "feeds": [
            feed("Коммерсантъ · Политика", "https://www.kommersant.ru/RSS/section-politics.xml"),
            feed("BBC · World", "https://feeds.bbci.co.uk/news/world/rss.xml", mode="fallback", region="en"),
            feed("The Guardian · Politics", "https://www.theguardian.com/politics/rss", region="en"),
        ],
    },
    "space": {
        "name": "Космос", "emoji": "🚀", "color": "#6366F1", "default": True,
        "description": "Запуски, Байконур, телескопы",
        "keywords": [
            "космос", "космическ", "космонавт", "астронавт", "ракет", "spacex", "starship", "falcon",
            "роскосмос", "байконур", "nasa", "мкс$", "орбит", "спутник", "телескоп", "james webb",
            "уэбб", "марс", "луна$", "луну$", "лунн", "астроном", "галактик", "экзопланет",
            "астероид", "комет", "blue origin", "rocket", "spacecraft", "satellite", "telescope",
        ],
        "acronyms": ["NASA", "МКС", "ESA", "ISS"],
        "feeds": [
            feed("Хабр · Космонавтика", "https://habr.com/ru/rss/hubs/space/articles/?fl=ru"),
            feed("Хабр · Астрономия", "https://habr.com/ru/rss/hubs/astronomy/articles/?fl=ru"),
            feed("Space.com", "https://www.space.com/feeds/all", region="en"),
        ],
    },
    "movies": {
        "name": "Кино и сериалы", "short": "Кино", "emoji": "🎬", "color": "#EC4899", "default": True,
        "description": "Премьеры, трейлеры, стриминг",
        "keywords": [
            "фильм", "сериал", "кино", "трейлер фильм", "трейлер сериал", "режиссёр", "режиссер",
            "актёр", "актер", "актрис", "netflix", "hbo", "кинопоиск", "marvel", "дисней", "disney",
            "оскар", "кассов", "прокат", "кинопрокат", "сборы фильм", "экранизаци", "мультфильм", "аниме", "movie", "film", "box office",
            "streaming", "season finale",
        ],
        "acronyms": [],
        "feeds": [
            feed("Film.ru", ["https://www.film.ru/rss.xml", "https://www.film.ru/"]),
            feed("Кинопоиск", ["https://www.kinopoisk.ru/media/rss/", "https://www.kinopoisk.ru/media/"]),
            feed("Variety", "https://variety.com/feed/", region="en"),
        ],
    },
    # ------------------------------------------------- дополнительные темы (+)
    "science": {
        "name": "Наука", "emoji": "🔬", "color": "#14B8A6",
        "description": "Открытия и исследования",
        "keywords": [
            "учёные", "ученые", "исследовател", "физик", "биолог", "генетик", "квантов",
            "эксперимент", "nature$", "science$", "медицин", "мозг", "эволюци", "палеонтолог",
            "scientists", "researchers", "study finds",
        ],
        "acronyms": ["ДНК", "РНК", "DNA"],
        "feeds": [
            feed("N + 1", "https://nplus1.ru/rss"),
            feed("Naked Science", "https://naked-science.ru/feed"),
            feed("ScienceDaily", "https://www.sciencedaily.com/rss/all.xml", region="en"),
        ],
    },
    "gadgets": {
        "name": "Смартфоны и гаджеты", "short": "Гаджеты", "emoji": "📱", "color": "#22C55E",
        "description": "Телефоны, носимая электроника",
        "keywords": [
            "смартфон", "iphone", "android", "galaxy", "xiaomi", "redmi", "pixel", "oneplus",
            "huawei", "honor", "планшет", "ipad", "умные часы", "смарт-часы", "apple watch",
            "наушник", "airpods", "гаджет", "ios$", "складн", "smartphone",
        ],
        "acronyms": [],
        "feeds": [
            feed("4PDA", "https://4pda.to/feed/"),
            feed("Wylsacom", ["https://wylsa.com/feed/", "https://wylsa.com/"]),
            feed("Rozetked", ["https://rozetked.me/rss", "https://rozetked.me/rss.xml", "https://rozetked.me/feed",
                              "https://rozetked.me/news/rss", "https://rozetked.me/"], mode="fallback"),
            feed("GSMArena", "https://www.gsmarena.com/rss-news-reviews.php3", region="en"),
        ],
    },
    "dev": {
        "name": "Программирование", "short": "Разработка", "emoji": "💻", "color": "#3B82F6",
        "description": "Языки, фреймворки, open source",
        "keywords": [
            "программист", "python", "javascript", "typescript", "rust$", "golang", "kotlin",
            "java$", "c++", "linux", "github", "open source", "опенсорс", "фреймворк",
            "компилятор", "api$", "devops", "kubernetes", "programming", "developer",
        ],
        "acronyms": ["IDE", "SQL"],
        "feeds": [
            feed("Хабр · Разработка", "https://habr.com/ru/rss/flows/develop/articles/?fl=ru"),
        ],
    },
    "security": {
        "name": "Кибербезопасность", "short": "Инфобез", "emoji": "🛡️", "color": "#EF4444",
        "description": "Уязвимости, утечки, взломы",
        "keywords": [
            "уязвимост", "хакер", "взлом", "утечк", "кибератак", "вымогател", "ransomware",
            "малвар", "вредонос", "фишинг", "эксплойт", "exploit", "zero-day", "ботнет",
            "кибербезопасност", "информационн безопасност", "vulnerability", "breach", "hackers",
        ],
        "acronyms": ["CVE", "DDoS", "ИБ"],
        "feeds": [
            feed("Хабр · ИБ", "https://habr.com/ru/rss/hubs/infosecurity/articles/?fl=ru"),
            feed("SecurityLab", ["https://www.securitylab.ru/rss/allnews/", "https://www.securitylab.ru/"]),
            feed("BleepingComputer", "https://www.bleepingcomputer.com/feed/", region="en"),
        ],
    },
    "crypto": {
        "name": "Криптовалюты", "short": "Крипта", "emoji": "🪙", "color": "#EAB308",
        "description": "Биткоин, блокчейн, рынок",
        "keywords": [
            "биткоин", "bitcoin", "криптовалют", "крипторын", "криптобирж", "ethereum", "эфириум",
            "блокчейн", "blockchain", "стейблкоин", "майнинг", "binance", "solana", "toncoin", "crypto",
        ],
        "acronyms": ["BTC", "ETH", "TON", "NFT"],
        "feeds": [
            feed("ForkLog", "https://forklog.com/feed"),
            feed("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss/", region="en"),
        ],
    },
    "auto": {
        "name": "Авто и электрокары", "short": "Авто", "emoji": "🚗", "color": "#0891B2",
        "description": "Электромобили, автопилоты",
        "keywords": [
            "электромобил", "электрокар", "автомобил", "автопилот", "беспилотн", "tesla",
            "byd$", "zeekr", "lixiang", "зарядн станци", "робомобил", "роботакси",
            "electric vehicle", "robotaxi",
        ],
        "acronyms": ["EV", "EVs"],
        "feeds": [
            feed("Electrek", "https://electrek.co/feed/", region="en"),
        ],
    },
    # Последней: при равном совпадении новость остаётся в обычной теме (ИИ, Железо…).
    "selfdev": {
        "name": "Саморазвитие", "emoji": "🎯", "color": "#D946EF",
        "description": "Мой roadmap: чипы, ускорители, инференс, сети, ЦОД, ИИ-агенты, PQC, роботы",
        "subtopics": SELFDEV_SUBTOPICS,
        # Заголовки с этими словами в тему не попадают (бытовые роботы и прочий шум).
        "exclude": ["пылесос", "robot vacuum", "robovac", "робот-игрушк", "игрушечн", "toy robot",
                    "мойщик окон", "газонокосил", "lawn mower"],
        "keywords": [k for s in SELFDEV_SUBTOPICS for k in s["keywords"]],
        "acronyms": [a for s in SELFDEV_SUBTOPICS for a in s["acronyms"]],
        "feeds": [
            # Новости по направлениям
            # classify: из широких лент — только то, что совпало по ключевым словам
            feed("DatacenterDynamics", ["https://www.datacenterdynamics.com/en/rss/",
                                        "https://www.datacenterdynamics.com/"], mode="classify", region="en", sub="dc"),
            feed("The Robot Report", "https://www.therobotreport.com/feed/", region="en", sub="robots"),
            # Чтиво: разборы и статьи, чтобы копнуть глубже
            feed("Хабр · Электроника", "https://habr.com/ru/rss/hubs/electronics/articles/?fl=ru", sub="chips"),
            feed("Хабр · Робототехника", "https://habr.com/ru/rss/hubs/robot/articles/?fl=ru", sub="robots"),
            feed("Хабр · Криптография", "https://habr.com/ru/rss/hubs/crypto/articles/?fl=ru", sub="idsec"),
            feed("Хабр · Сетевые технологии", "https://habr.com/ru/rss/hubs/network_technologies/articles/?fl=ru",
                 mode="classify", sub="net"),
            feed("SemiAnalysis", ["https://newsletter.semianalysis.com/feed", "https://semianalysis.com/feed/"],
                 region="en", sub="chips", kind="read"),
            feed("Fabricated Knowledge", "https://www.fabricatedknowledge.com/feed", region="en", sub="chips", kind="read"),
            feed("The Chip Letter", "https://thechipletter.substack.com/feed", region="en", sub="chips", kind="read"),
            feed("Chips and Cheese", "https://chipsandcheese.com/feed/", region="en", sub="accel", kind="read"),
            feed("The Next Platform", "https://www.nextplatform.com/feed/", region="en", sub="accel", kind="read"),
            feed("Interconnects", "https://www.interconnects.ai/feed", region="en", sub="infer", kind="read"),
            feed("ServeTheHome", "https://www.servethehome.com/feed/", mode="classify", region="en", sub="dc",
                 kind="read"),
            feed("Uptime Institute Journal", "https://journal.uptimeinstitute.com/feed/", region="en", sub="dc",
                 kind="read"),
            feed("Simon Willison", "https://simonwillison.net/atom/everything/", region="en", sub="agents", kind="read"),
            feed("Latent Space", "https://www.latent.space/feed", region="en", sub="agents", kind="read"),
            feed("The Pragmatic Engineer", "https://newsletter.pragmaticengineer.com/feed", region="en",
                 mode="fallback", sub="agents", kind="read"),
            feed("Martin Fowler", "https://martinfowler.com/feed.atom", region="en", mode="fallback", sub="agents",
                 kind="read"),
            feed("Cloudflare Blog", "https://blog.cloudflare.com/rss/", region="en", mode="classify", sub="idsec",
                 kind="read"),
            feed("Google Security Blog", "https://security.googleblog.com/feeds/posts/default", region="en",
                 sub="idsec", kind="read"),
            feed("Trail of Bits", "https://blog.trailofbits.com/feed/", region="en", mode="fallback", sub="idsec",
                 kind="read"),
            feed("IEEE Spectrum · Robotics", "https://spectrum.ieee.org/feeds/topic/robotics.rss",
                 region="en", sub="robots", kind="read"),
        ],
    },
}

GENERAL_FEEDS = [
    # Русскоязычные СМИ
    feed("3DNews", "https://3dnews.ru/news/rss/", mode="classify"),
    feed("iXBT", "https://www.ixbt.com/export/news.rss", mode="classify"),
    feed("Хабр · Новости", "https://habr.com/ru/rss/news/?fl=ru", mode="classify"),
    feed("Хабр · Лучшее за сутки", "https://habr.com/ru/rss/articles/top/daily/?fl=ru", mode="classify", weight=1.5,
         kind="read"),
    feed("CNews", "https://www.cnews.ru/inc/rss/news.xml", mode="classify"),
    feed("РБК", "https://rssexport.rbc.ru/rbcnews/news/30/full.rss", mode="classify"),
    feed("Интерфакс", "https://www.interfax.ru/rss.asp", mode="classify"),
    feed("Коммерсантъ", "https://www.kommersant.ru/RSS/news.xml", mode="classify"),
    feed("Хайтек+", ["https://hightech.plus/feed.rss", "https://hightech.plus/"], mode="classify"),
    feed("TechInsider", ["https://www.techinsider.ru/rss/", "https://www.techinsider.ru/"], mode="classify"),
    feed("Ведомости", ["https://www.vedomosti.ru/rss/news", "https://www.vedomosti.ru/"], mode="classify"),
    feed("BBC News Русская служба", "https://feeds.bbci.co.uk/russian/rss.xml", mode="classify"),
    # Англоязычные
    feed("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index", mode="classify", region="en"),
    feed("The Verge", "https://www.theverge.com/rss/index.xml", mode="classify", region="en"),
    # Казахстан (на русском)
    feed("Tengrinews", ["https://tengrinews.kz/news.rss", "https://tengrinews.kz/"], mode="classify", region="kz"),
    feed("Kapital.kz", ["https://kapital.kz/rss", "https://kapital.kz/feed", "https://kapital.kz/"],
         mode="fallback", region="kz"),
    feed("Курсив", ["https://kz.kursiv.media/feed/", "https://kursiv.kz/feed/", "https://kz.kursiv.media/"],
         mode="fallback", region="kz"),
    feed("Казинформ", ["https://www.inform.kz/ru/rss", "https://www.inform.kz/rss/ru.xml", "https://www.inform.kz/"],
         mode="classify", region="kz"),
    feed("Vlast.kz", ["https://vlast.kz/rss", "https://vlast.kz/feed", "https://vlast.kz/"],
         mode="fallback", region="kz"),
    feed("Orda.kz", ["https://orda.kz/feed/", "https://orda.kz/"], mode="classify", region="kz"),
    feed("Inbusiness.kz", ["https://inbusiness.kz/ru/rss", "https://inbusiness.kz/ru"], mode="fallback", region="kz"),
    feed("Liter.kz", ["https://liter.kz/feed/", "https://liter.kz/"], mode="classify", region="kz"),
    feed("Exclusive.kz", ["https://exclusive.kz/feed/", "https://exclusive.kz/"], mode="classify", region="kz"),
    feed("Informburo", ["https://informburo.kz/rss", "https://informburo.kz/"], mode="classify", region="kz"),
    feed("Nur.kz", ["https://www.nur.kz/rss/all.rss", "https://www.nur.kz/"], mode="classify", region="kz"),
    feed("Profit.kz", ["https://profit.kz/rss/", "https://profit.kz/"], mode="classify", region="kz"),
    feed("Digital Business", ["https://digitalbusiness.kz/feed/", "https://digitalbusiness.kz/"],
         mode="classify", region="kz"),
]

# Тема по умолчанию для общих лент в режиме fallback.
FALLBACK_TOPIC = {"Kapital.kz": "economy", "Курсив": "economy", "Inbusiness.kz": "economy",
                  "Vlast.kz": "politics"}

DEFAULT_TOPICS = [k for k, t in TOPICS.items() if t.get("default")]
MAX_TOPICS = 12


def all_feeds() -> list[dict]:
    """Все ленты с привязкой к теме (topic=None для общих)."""
    out = []
    for key, topic in TOPICS.items():
        for f in topic["feeds"]:
            out.append({**f, "topic": key})
    for f in GENERAL_FEEDS:
        out.append({**f, "topic": FALLBACK_TOPIC.get(f["name"])})
    return out


def catalog() -> list[dict]:
    out = []
    for k, t in TOPICS.items():
        info = {"id": k, "name": t["name"], "short": t.get("short", t["name"]), "emoji": t["emoji"],
                "color": t["color"], "default": bool(t.get("default")), "description": t.get("description", "")}
        if t.get("subtopics"):
            info["subtopics"] = [{"id": s["id"], "name": s["name"], "short": s["short"], "emoji": s["emoji"]}
                                 for s in t["subtopics"]]
        out.append(info)
    return out


# Подтема по умолчанию для новостей лент с sub=... ({тема: {источник: подтема}}).
FEED_SUBTOPIC = {key: {f["name"]: f["sub"] for f in t["feeds"] if f.get("sub")}
                 for key, t in TOPICS.items() if t.get("subtopics")}

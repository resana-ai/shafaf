"""The bilingual role taxonomy, locations, industries and bands that Shafaf starts from.

In production the roles come from the Core ``skills`` taxonomy (ESCO/ISCO mapped) and are cached
in ``RoleRef``; this seed is what the product ships with (milestone M0: the high-demand roles) and
what the cache falls back to when Core has no taxonomy. Shafaf never creates a role by itself:
an unknown title becomes a suggestion for the taxonomy queue.
"""

from dataclasses import dataclass

from shafaf_common.persian import compact_key, finglish_keys, search_key

TAXONOMY_VERSION = "2026.4"


@dataclass(frozen=True, slots=True)
class Role:
    slug: str
    title_fa: str
    title_en: str
    family: str
    isco: str
    aliases: tuple[str, ...] = ()


FAMILIES: dict[str, tuple[str, str]] = {
    "software": ("مهندسی نرم‌افزار", "Software engineering"),
    "data": ("داده و هوش مصنوعی", "Data and AI"),
    "design": ("طراحی", "Design"),
    "product": ("محصول و پروژه", "Product and project"),
    "marketing": ("بازاریابی و محتوا", "Marketing and content"),
    "sales": ("فروش و پشتیبانی مشتری", "Sales and customer care"),
    "finance": ("مالی و حسابداری", "Finance and accounting"),
    "hr": ("منابع انسانی", "Human resources"),
    "operations": ("عملیات و زنجیره‌ی تأمین", "Operations and supply chain"),
    "engineering": ("مهندسی صنعتی و فنی", "Industrial and technical engineering"),
    "admin": ("اداری و دفتری", "Administration"),
}

# slug, title_fa, title_en, family, isco, aliases (Persian, English and Finglish spellings)
_ROLES: tuple[tuple[str, str, str, str, str, tuple[str, ...]], ...] = (
    (
        "frontend-developer",
        "توسعه‌دهنده‌ی فرانت‌اند",
        "Frontend Developer",
        "software",
        "2512",
        (
            "برنامه نویس فرانت",
            "frontend",
            "front end developer",
            "barnamenevis front",
            "react developer",
        ),
    ),
    (
        "backend-developer",
        "توسعه‌دهنده‌ی بک‌اند",
        "Backend Developer",
        "software",
        "2512",
        (
            "برنامه نویس بک اند",
            "backend",
            "back end developer",
            "برنامه‌نویس سمت سرور",
            "barnamenevis backend",
        ),
    ),
    (
        "fullstack-developer",
        "توسعه‌دهنده‌ی فول‌استک",
        "Full-stack Developer",
        "software",
        "2512",
        ("فول استک", "fullstack", "full stack developer"),
    ),
    (
        "software-engineer",
        "مهندس نرم‌افزار",
        "Software Engineer",
        "software",
        "2512",
        (
            "برنامه‌نویس",
            "برنامه نویس",
            "programmer",
            "developer",
            "barname nevis",
            "mohandes narmafzar",
        ),
    ),
    (
        "mobile-developer",
        "توسعه‌دهنده‌ی موبایل",
        "Mobile Developer",
        "software",
        "2514",
        (
            "برنامه نویس اندروید",
            "ios developer",
            "android developer",
            "flutter developer",
            "react native",
        ),
    ),
    (
        "devops-engineer",
        "مهندس دواپس",
        "DevOps Engineer",
        "software",
        "2523",
        ("devops", "دواپس", "sre", "مهندس زیرساخت"),
    ),
    (
        "qa-engineer",
        "مهندس تضمین کیفیت",
        "QA Engineer",
        "software",
        "2519",
        ("تستر نرم افزار", "tester", "qa", "کنترل کیفیت نرم‌افزار", "test engineer"),
    ),
    (
        "security-engineer",
        "مهندس امنیت",
        "Security Engineer",
        "software",
        "2529",
        ("امنیت اطلاعات", "cyber security", "security analyst"),
    ),
    (
        "engineering-manager",
        "مدیر مهندسی",
        "Engineering Manager",
        "software",
        "1330",
        ("مدیر فنی", "cto", "tech lead", "تیم لید"),
    ),
    (
        "embedded-engineer",
        "مهندس سیستم‌های نهفته",
        "Embedded Engineer",
        "engineering",
        "2152",
        ("embedded", "firmware engineer"),
    ),
    (
        "game-developer",
        "توسعه‌دهنده‌ی بازی",
        "Game Developer",
        "software",
        "2513",
        ("بازی ساز", "unity developer", "game programmer"),
    ),
    (
        "data-analyst",
        "تحلیلگر داده",
        "Data Analyst",
        "data",
        "2511",
        ("تحلیل داده", "analyst", "bi analyst", "tahlilgar dade"),
    ),
    (
        "data-scientist",
        "دانشمند داده",
        "Data Scientist",
        "data",
        "2120",
        ("علم داده", "data science", "داده کاو", "datascientist"),
    ),
    (
        "data-engineer",
        "مهندس داده",
        "Data Engineer",
        "data",
        "2521",
        ("etl developer", "big data engineer"),
    ),
    (
        "ml-engineer",
        "مهندس یادگیری ماشین",
        "Machine Learning Engineer",
        "data",
        "2519",
        ("هوش مصنوعی", "ai engineer", "ml engineer", "یادگیری ماشین"),
    ),
    (
        "product-manager",
        "مدیر محصول",
        "Product Manager",
        "product",
        "1349",
        ("پی ام", "pm", "product owner", "مالک محصول", "modir mahsool"),
    ),
    (
        "project-manager",
        "مدیر پروژه",
        "Project Manager",
        "product",
        "1219",
        ("مدیریت پروژه", "pmo", "scrum master", "اسکرام مستر"),
    ),
    (
        "business-analyst",
        "تحلیلگر کسب‌وکار",
        "Business Analyst",
        "product",
        "2421",
        ("تحلیلگر بیزینس", "ba", "تحلیل گر سیستم", "system analyst"),
    ),
    (
        "ux-designer",
        "طراح تجربه‌ی کاربری",
        "UX Designer",
        "design",
        "2166",
        ("طراح یو ایکس", "ux", "ux researcher", "طراح تجربه کاربری"),
    ),
    (
        "ui-designer",
        "طراح رابط کاربری",
        "UI Designer",
        "design",
        "2166",
        ("طراح یو آی", "ui", "ui designer", "طراح رابط کاربر"),
    ),
    (
        "graphic-designer",
        "طراح گرافیک",
        "Graphic Designer",
        "design",
        "2166",
        ("گرافیست", "graphist", "گرافیک", "graphic"),
    ),
    (
        "motion-designer",
        "طراح موشن گرافیک",
        "Motion Designer",
        "design",
        "2166",
        ("موشن گرافیست", "motion graphic"),
    ),
    (
        "content-writer",
        "تولیدکننده‌ی محتوا",
        "Content Writer",
        "marketing",
        "2641",
        ("نویسنده محتوا", "تولید محتوا", "copywriter", "کپی رایتر", "content creator"),
    ),
    (
        "seo-specialist",
        "کارشناس سئو",
        "SEO Specialist",
        "marketing",
        "2431",
        ("سئو", "seo", "متخصص سئو"),
    ),
    (
        "digital-marketer",
        "کارشناس دیجیتال مارکتینگ",
        "Digital Marketing Specialist",
        "marketing",
        "2431",
        ("بازاریاب دیجیتال", "دیجیتال مارکتینگ", "digital marketing", "marketer"),
    ),
    (
        "social-media-manager",
        "مدیر شبکه‌های اجتماعی",
        "Social Media Manager",
        "marketing",
        "2431",
        ("سوشال مدیا", "مدیر صفحات اجتماعی", "social media"),
    ),
    (
        "marketing-manager",
        "مدیر بازاریابی",
        "Marketing Manager",
        "marketing",
        "1221",
        ("مدیر مارکتینگ", "cmo", "برند منیجر", "brand manager"),
    ),
    (
        "sales-representative",
        "کارشناس فروش",
        "Sales Representative",
        "sales",
        "3322",
        ("فروشنده", "بازاریاب فروش", "sales", "کارشناس فروش"),
    ),
    (
        "sales-manager",
        "مدیر فروش",
        "Sales Manager",
        "sales",
        "1221",
        ("سرپرست فروش", "مدیر بازرگانی", "head of sales"),
    ),
    (
        "account-manager",
        "مدیر حساب مشتری",
        "Account Manager",
        "sales",
        "3339",
        ("اکانت منیجر", "key account", "مدیر حساب"),
    ),
    (
        "customer-support",
        "کارشناس پشتیبانی مشتری",
        "Customer Support Specialist",
        "sales",
        "4222",
        ("پشتیبانی مشتریان", "کارشناس پشتیبانی", "support", "call center", "مرکز تماس"),
    ),
    (
        "customer-success",
        "مدیر موفقیت مشتری",
        "Customer Success Manager",
        "sales",
        "3339",
        ("موفقیت مشتری", "csm"),
    ),
    (
        "accountant",
        "حسابدار",
        "Accountant",
        "finance",
        "2411",
        ("کارشناس حسابداری", "حسابدار ارشد", "hesabdar", "accounting"),
    ),
    (
        "financial-analyst",
        "تحلیلگر مالی",
        "Financial Analyst",
        "finance",
        "2413",
        ("کارشناس مالی", "financial", "تحلیل مالی"),
    ),
    (
        "finance-manager",
        "مدیر مالی",
        "Finance Manager",
        "finance",
        "1211",
        ("مدیر مالی و اداری", "cfo", "سرپرست مالی"),
    ),
    ("auditor", "حسابرس", "Auditor", "finance", "2411", ("حسابرسی", "internal auditor", "audit")),
    (
        "hr-specialist",
        "کارشناس منابع انسانی",
        "HR Specialist",
        "hr",
        "2423",
        ("کارشناس hr", "hr", "منابع انسانی"),
    ),
    (
        "recruiter",
        "جذب‌کننده‌ی نیرو",
        "Recruiter",
        "hr",
        "2423",
        ("کارشناس جذب", "recruitment", "talent acquisition", "جذب و استخدام"),
    ),
    (
        "hr-manager",
        "مدیر منابع انسانی",
        "HR Manager",
        "hr",
        "1212",
        ("مدیر hr", "head of people", "مدیر سرمایه انسانی"),
    ),
    (
        "operations-manager",
        "مدیر عملیات",
        "Operations Manager",
        "operations",
        "1223",
        ("مدیر عملیات", "coo", "operations"),
    ),
    (
        "supply-chain-specialist",
        "کارشناس زنجیره‌ی تأمین",
        "Supply Chain Specialist",
        "operations",
        "3323",
        ("کارشناس تدارکات", "procurement", "خرید", "کارشناس خرید", "buyer"),
    ),
    (
        "logistics-coordinator",
        "هماهنگ‌کننده‌ی لجستیک",
        "Logistics Coordinator",
        "operations",
        "4323",
        ("لجستیک", "کارشناس لجستیک", "انبارداری", "warehouse"),
    ),
    (
        "industrial-engineer",
        "مهندس صنایع",
        "Industrial Engineer",
        "engineering",
        "2141",
        ("مهندس صنایع", "industrial"),
    ),
    (
        "mechanical-engineer",
        "مهندس مکانیک",
        "Mechanical Engineer",
        "engineering",
        "2144",
        ("مهندس مکانیک", "mechanical"),
    ),
    (
        "electrical-engineer",
        "مهندس برق",
        "Electrical Engineer",
        "engineering",
        "2151",
        ("مهندس برق", "electrical", "مهندس الکترونیک"),
    ),
    (
        "civil-engineer",
        "مهندس عمران",
        "Civil Engineer",
        "engineering",
        "2142",
        ("مهندس عمران", "civil"),
    ),
    (
        "chemical-engineer",
        "مهندس شیمی",
        "Chemical Engineer",
        "engineering",
        "2145",
        ("مهندس شیمی", "chemical"),
    ),
    (
        "network-administrator",
        "مدیر شبکه",
        "Network Administrator",
        "software",
        "2523",
        ("کارشناس شبکه", "network engineer", "مهندس شبکه", "sysadmin", "system administrator"),
    ),
    (
        "it-support",
        "کارشناس پشتیبانی فناوری اطلاعات",
        "IT Support Specialist",
        "software",
        "3512",
        ("helpdesk", "پشتیبان it", "کارشناس it", "کارشناس فناوری اطلاعات"),
    ),
    (
        "office-manager",
        "مدیر دفتر",
        "Office Manager",
        "admin",
        "3343",
        ("مدیر دفتر", "منشی", "secretary", "کارمند اداری", "مسئول دفتر"),
    ),
    (
        "administrative-assistant",
        "کارمند اداری",
        "Administrative Assistant",
        "admin",
        "4110",
        ("دستیار اداری", "اداری", "کارمند دفتری"),
    ),
    (
        "legal-counsel",
        "کارشناس حقوقی",
        "Legal Counsel",
        "admin",
        "2611",
        ("وکیل", "کارشناس حقوقی", "lawyer", "مشاور حقوقی"),
    ),
    ("translator", "مترجم", "Translator", "admin", "2643", ("ترجمه", "translator")),
    ("teacher", "مدرس", "Instructor", "admin", "2330", ("مدرس", "معلم", "teacher", "استاد")),
    ("pharmacist", "داروساز", "Pharmacist", "admin", "2262", ("داروساز", "pharmacist")),
)

ROLES: tuple[Role, ...] = tuple(
    Role(slug, fa, en, family, isco, aliases) for slug, fa, en, family, isco, aliases in _ROLES
)
ROLE_BY_SLUG: dict[str, Role] = {role.slug: role for role in ROLES}


def role_keys(role: Role) -> frozenset[str]:
    """Every search key of a role: compact Persian/English titles, aliases and Finglish skeletons."""
    keys: set[str] = set()
    for text in (role.title_fa, role.title_en, role.slug.replace("-", " "), *role.aliases):
        keys.add(compact_key(text))
        keys.update(finglish_keys(text))
    return frozenset(key for key in keys if key)


_ROLE_KEYS = {role.slug: role_keys(role) for role in ROLES}


def _scored(
    query: str, roles: tuple[Role, ...] | list[Role] | None
) -> list[tuple[int, int, int, str, Role]]:
    """Autocomplete: exact key, prefix of a key, then containing; best matches first.

    «برنامه نویس», «برنامه‌نویس», «برنامه‌نويس» and "barname nevis" reach the same roles.
    ``roles`` defaults to the seed taxonomy; pass the cached ``RoleRef`` rows for Core's taxonomy.
    """
    if len(search_key(query)) < 2:
        return []
    needles = {compact_key(query), *finglish_keys(query)}
    needles.discard("")
    scored: list[tuple[int, int, int, str, Role]] = []
    for role in roles if roles is not None else ROLES:
        keys = _ROLE_KEYS.get(role.slug) or role_keys(role)
        best, matched = 99, 0
        for needle in needles:
            if needle in keys:
                rank, length = 0, len(needle)
            elif any(key.startswith(needle) for key in keys):
                rank, length = 1, len(needle)
            elif len(needle) >= 3 and any(needle in key for key in keys):
                rank, length = 2, len(needle)
            else:
                # a longer title that contains a whole role name: "senior backend developer"
                inside = [len(key) for key in keys if len(key) >= 6 and key in needle]
                rank, length = (3, max(inside)) if inside else (99, 0)
            if (rank, -length) < (best, -matched):
                best, matched = rank, length
        if best < 99:
            scored.append((best, -matched, len(role.slug), role.slug, role))
    scored.sort()
    return scored


def search_roles(
    query: str, limit: int = 8, roles: tuple[Role, ...] | list[Role] | None = None
) -> list[Role]:
    return [item[4] for item in _scored(query, roles)[:limit]]


def best_role(query: str, roles: tuple[Role, ...] | list[Role] | None = None) -> Role | None:
    """The one role a free-text title means, or ``None`` when two fit about equally (the caller asks the person).

    A clearly better match wins: an exact key over a prefix, a longer matched name over a shorter
    («برنامه‌نویس فرانت‌اند» is the frontend role, not the generic programmer)."""
    scored = _scored(query, roles)
    if not scored:
        return None
    if len(scored) == 1:
        return scored[0][4]
    first, second = scored[0], scored[1]
    if first[0] < second[0] or (first[0] == second[0] and -first[1] - -second[1] >= 3):
        return first[4]
    return None


# --- locations ------------------------------------------------------------------------------------

REMOTE_LOCATIONS = {
    "remote_domestic": ("دورکاری برای کارفرمای داخلی", "Remote, Iranian employer"),
    "remote_international": ("دورکاری برای کارفرمای خارجی", "Remote, international employer"),
}

# province slug -> (fa, en); city slug -> (fa, en, province slug)
PROVINCES: dict[str, tuple[str, str]] = {
    "tehran": ("تهران", "Tehran"),
    "alborz": ("البرز", "Alborz"),
    "isfahan": ("اصفهان", "Isfahan"),
    "fars": ("فارس", "Fars"),
    "khorasan-razavi": ("خراسان رضوی", "Razavi Khorasan"),
    "east-azerbaijan": ("آذربایجان شرقی", "East Azerbaijan"),
    "west-azerbaijan": ("آذربایجان غربی", "West Azerbaijan"),
    "khuzestan": ("خوزستان", "Khuzestan"),
    "gilan": ("گیلان", "Gilan"),
    "mazandaran": ("مازندران", "Mazandaran"),
    "kerman": ("کرمان", "Kerman"),
    "qom": ("قم", "Qom"),
    "yazd": ("یزد", "Yazd"),
    "hormozgan": ("هرمزگان", "Hormozgan"),
    "markazi": ("مرکزی", "Markazi"),
    "kermanshah": ("کرمانشاه", "Kermanshah"),
    "hamadan": ("همدان", "Hamadan"),
    "zanjan": ("زنجان", "Zanjan"),
    "qazvin": ("قزوین", "Qazvin"),
    "semnan": ("سمنان", "Semnan"),
    "golestan": ("گلستان", "Golestan"),
    "lorestan": ("لرستان", "Lorestan"),
    "kurdistan": ("کردستان", "Kurdistan"),
    "ardabil": ("اردبیل", "Ardabil"),
    "bushehr": ("بوشهر", "Bushehr"),
    "sistan-baluchestan": ("سیستان و بلوچستان", "Sistan and Baluchestan"),
    "chaharmahal-bakhtiari": ("چهارمحال و بختیاری", "Chaharmahal and Bakhtiari"),
    "kohgiluyeh-boyerahmad": ("کهگیلویه و بویراحمد", "Kohgiluyeh and Boyer-Ahmad"),
    "ilam": ("ایلام", "Ilam"),
    "north-khorasan": ("خراسان شمالی", "North Khorasan"),
    "south-khorasan": ("خراسان جنوبی", "South Khorasan"),
}
CITIES: dict[str, tuple[str, str, str]] = {
    "tehran": ("تهران", "Tehran", "tehran"),
    "karaj": ("کرج", "Karaj", "alborz"),
    "isfahan": ("اصفهان", "Isfahan", "isfahan"),
    "shiraz": ("شیراز", "Shiraz", "fars"),
    "mashhad": ("مشهد", "Mashhad", "khorasan-razavi"),
    "tabriz": ("تبریز", "Tabriz", "east-azerbaijan"),
    "urmia": ("ارومیه", "Urmia", "west-azerbaijan"),
    "ahvaz": ("اهواز", "Ahvaz", "khuzestan"),
    "rasht": ("رشت", "Rasht", "gilan"),
    "sari": ("ساری", "Sari", "mazandaran"),
    "kerman": ("کرمان", "Kerman", "kerman"),
    "qom": ("قم", "Qom", "qom"),
    "yazd": ("یزد", "Yazd", "yazd"),
    "bandar-abbas": ("بندرعباس", "Bandar Abbas", "hormozgan"),
    "arak": ("اراک", "Arak", "markazi"),
    "kermanshah": ("کرمانشاه", "Kermanshah", "kermanshah"),
    "hamadan": ("همدان", "Hamadan", "hamadan"),
    "zanjan": ("زنجان", "Zanjan", "zanjan"),
    "qazvin": ("قزوین", "Qazvin", "qazvin"),
    "semnan": ("سمنان", "Semnan", "semnan"),
    "gorgan": ("گرگان", "Gorgan", "golestan"),
    "khorramabad": ("خرم‌آباد", "Khorramabad", "lorestan"),
    "sanandaj": ("سنندج", "Sanandaj", "kurdistan"),
    "ardabil": ("اردبیل", "Ardabil", "ardabil"),
    "bushehr": ("بوشهر", "Bushehr", "bushehr"),
    "zahedan": ("زاهدان", "Zahedan", "sistan-baluchestan"),
    "shahrekord": ("شهرکرد", "Shahrekord", "chaharmahal-bakhtiari"),
    "yasuj": ("یاسوج", "Yasuj", "kohgiluyeh-boyerahmad"),
    "ilam": ("ایلام", "Ilam", "ilam"),
    "bojnord": ("بجنورد", "Bojnord", "north-khorasan"),
    "birjand": ("بیرجند", "Birjand", "south-khorasan"),
    "rafsanjan": ("رفسنجان", "Rafsanjan", "kerman"),
    "isfahan-najafabad": ("نجف‌آباد", "Najafabad", "isfahan"),
}

INDUSTRIES: dict[str, tuple[str, str]] = {
    "software": ("نرم‌افزار و فناوری اطلاعات", "Software and IT"),
    "ecommerce": ("تجارت الکترونیک", "E-commerce"),
    "fintech": ("فناوری مالی", "Fintech"),
    "banking": ("بانک و بیمه", "Banking and insurance"),
    "retail": ("خرده‌فروشی و پخش", "Retail and distribution"),
    "manufacturing": ("صنعت و تولید", "Manufacturing"),
    "telecom": ("مخابرات", "Telecom"),
    "health": ("سلامت و دارو", "Health and pharma"),
    "education": ("آموزش", "Education"),
    "media": ("رسانه و تبلیغات", "Media and advertising"),
    "logistics": ("حمل‌ونقل و لجستیک", "Transport and logistics"),
    "energy": ("انرژی و پتروشیمی", "Energy and petrochemicals"),
    "construction": ("ساخت‌وساز و املاک", "Construction and real estate"),
    "consulting": ("مشاوره و خدمات", "Consulting and services"),
    "other": ("سایر", "Other"),
}


def location_exists(location: str) -> bool:
    kind, _, key = location.partition(":")
    if location in REMOTE_LOCATIONS or location == "country:ir":
        return True
    return (kind == "city" and key in CITIES) or (kind == "province" and key in PROVINCES)


def province_of(location: str) -> str | None:
    kind, _, key = location.partition(":")
    if kind == "city" and key in CITIES:
        return f"province:{CITIES[key][2]}"
    if kind == "province" and key in PROVINCES:
        return location
    return None


def location_parent(location: str) -> str | None:
    """The next coarser level: city, province, country, nothing."""
    kind = location.partition(":")[0]
    if kind == "city":
        return province_of(location)
    if kind == "province":
        return "country:ir"
    return None


def location_names(location: str) -> tuple[str, str]:
    kind, _, key = location.partition(":")
    if location in REMOTE_LOCATIONS:
        return REMOTE_LOCATIONS[location]
    if location == "country:ir":
        return ("سراسر ایران", "All of Iran")
    if kind == "city" and key in CITIES:
        return CITIES[key][0], CITIES[key][1]
    if kind == "province" and key in PROVINCES:
        return PROVINCES[key]
    return (location, location)


def search_locations(query: str, limit: int | None = 10) -> list[dict[str, str]]:
    needle = compact_key(query)
    needles = {needle, *finglish_keys(query)}
    found: list[dict[str, str]] = []
    entries: list[tuple[str, str, str]] = [
        (loc, *REMOTE_LOCATIONS[loc]) for loc in REMOTE_LOCATIONS
    ]
    entries += [(f"city:{slug}", fa, en) for slug, (fa, en, _) in CITIES.items()]
    entries += [(f"province:{slug}", fa, en) for slug, (fa, en) in PROVINCES.items()]
    for loc, fa, en in entries:
        keys = {compact_key(fa), compact_key(en), *finglish_keys(fa), *finglish_keys(en)}
        if not needle or any(k.startswith(n) for k in keys for n in needles if n):
            found.append({"id": loc, "name_fa": fa, "name_en": en})
    return found[:limit]


def location_path(location: str) -> str:
    """The URL segment of a location: ``tehran``, ``fars-province``, ``remote``, ``remote-international``."""
    kind, _, key = location.partition(":")
    if location == "remote_domestic":
        return "remote"
    if location == "remote_international":
        return "remote-international"
    if kind == "city":
        return key
    if kind == "province":
        return f"{key}-province"
    return ""


def location_from_path(segment: str) -> str | None:
    """The inverse of :func:`location_path` (``None`` for a segment that names no location)."""
    if segment in {"", "iran"}:
        return "country:ir"
    if segment == "remote":
        return "remote_domestic"
    if segment == "remote-international":
        return "remote_international"
    if segment.endswith("-province") and segment.removesuffix("-province") in PROVINCES:
        return f"province:{segment.removesuffix('-province')}"
    return f"city:{segment}" if segment in CITIES else None

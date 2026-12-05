#!/usr/bin/env python3
import concurrent.futures
import datetime
import html
import json
import os
import re
import socket
import threading
import tkinter as tk
from tkinter import ttk
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

# Giới hạn thời gian chờ mạng để không bị treo nếu 1 nguồn phản hồi chậm
socket.setdefaulttimeout(12)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) GlobalNewsDigest/2.0"
}

# Các domain hay trả về tin Việt Nam hoặc tin tổng hợp lệch quốc gia khi tìm bằng tiếng Anh
NOISY_GLOBAL_DOMAINS = (
    "vietnam.vn",
    "laodong.vn",
    "dongqiudi.com",
    "boxofficemojo.com",
    "nfhsnetwork.com",
    "maxpreps.com",
)

# 14 nhóm chủ đề toàn cầu (truy vấn siết chặt + loại trừ nhiễu)
TOPICS = [
    (
        "1. CHÍNH TRỊ & NGOẠI GIAO",
        [
            '(politics OR election OR parliament OR "prime minister" OR diplomacy OR sanction) -NFL -NBA -NHL',
            '("foreign policy" OR summit OR "foreign minister" OR ambassador OR treaty OR coalition)',
        ],
    ),
    (
        "2. KINH TẾ VĨ MÔ",
        [
            '(economy OR inflation OR GDP OR recession OR tariff OR "trade deficit" OR "economic growth") -NHL -NBA -NFL -MLB -roster -player',
            '(unemployment OR "jobs report" OR "supply chain" OR exports OR "industrial output" OR IMF) -sports -football',
        ],
    ),
    (
        "3. THỜI SỰ THẾ GIỚI",
        [
            '("world news" OR "international news" OR "United Nations" OR "global summit" OR ceasefire OR diplomacy) -handball -football -soccer',
            '(geopolitics OR "foreign ministry" OR "security council" OR "international crisis" OR sanctions)',
        ],
    ),
    (
        "4. KHOA HỌC & VŨ TRỤ",
        [
            '(NASA OR "space exploration" OR astrophysics OR "scientific discovery" OR exoplanet OR satellite) -crypto -token',
            '(science OR astronomy OR spacecraft OR orbit OR telescope OR "quantum physics")',
        ],
    ),
    (
        "5. SỨC KHỎE & Y TẾ",
        [
            '("public health" OR "clinical trial" OR WHO OR hospital OR "medical research" OR vaccine)',
            '(healthcare OR disease OR oncology OR therapy OR "health ministry" OR epidemic)',
        ],
    ),
    (
        "6. CÔNG NGHỆ & AI",
        [
            '("artificial intelligence" OR cybersecurity OR semiconductor OR "generative AI" OR "data center" OR "tech giant")',
            '(OpenAI OR Nvidia OR microchip OR "AI model" OR software OR quantum)',
        ],
    ),
    (
        "7. THỊ TRƯỜNG TÀI CHÍNH",
        [
            '("financial markets" OR "Wall Street" OR "oil prices" OR "gold prices" OR commodities OR "futures market")',
            '("global markets" OR "crude oil" OR "gold futures" OR "market rally" OR "market selloff")',
        ],
    ),
    (
        "8. CỔ PHIẾU & CHỨNG KHOÁN",
        [
            '("stock market" OR "S&P 500" OR Nasdaq OR "Dow Jones" OR equities OR IPO)',
            '(stocks OR shares OR "Wall Street" OR "stock index" OR "quarterly earnings")',
        ],
    ),
    (
        "9. TRÁI PHIẾU & LỢI SUẤT",
        [
            '("bond market" OR "treasury yield" OR "government bonds" OR "sovereign debt" OR "yield curve") -pothole -football',
            '("10-year Treasury" OR "corporate bonds" OR "junk bonds" OR "fixed income" OR "bond yields")',
        ],
    ),
    (
        "10. BITCOIN & TIỀN MÃ HÓA",
        [
            '(Bitcoin OR cryptocurrency OR Ethereum OR blockchain OR "crypto market" OR stablecoin) -ski -football',
            '(BTC OR ETH OR "digital assets" OR "crypto exchange" OR "spot Bitcoin")',
        ],
    ),
    (
        "11. TIỀN TỆ & TỶ GIÁ",
        [
            '("exchange rate" OR forex OR "US dollar" OR "Japanese yen" OR eurozone OR "currency market")',
            '("foreign exchange" OR "currency intervention" OR yuan OR rupee OR rupiah OR peso)',
        ],
    ),
    (
        "12. LÃI SUẤT & NGÂN HÀNG TRUNG ƯƠNG",
        [
            '("interest rate" OR "Federal Reserve" OR "European Central Bank" OR "central bank" OR "monetary policy") -football -handball',
            '("rate hike" OR "rate cut" OR "Bank of Japan" OR "Bank of England" OR "benchmark rate")',
        ],
    ),
    (
        "13. THỜI TIẾT & KHÍ HẬU",
        [
            '("climate change" OR heatwave OR "El Nino" OR "extreme weather" OR blizzard OR drought)',
            '(meteorological OR storm OR snowfall OR "global warming" OR monsoon OR forecast)',
        ],
    ),
    (
        "14. THIÊN TAI, DỊCH BỆNH & CHIẾN TRANH",
        [
            '(earthquake OR wildfire OR hurricane OR outbreak OR epidemic OR airstrike OR ceasefire)',
            '("military conflict" OR "natural disaster" OR "flash flood" OR cholera OR missile)',
        ],
    ),
]

# Từ khóa bắt buộc (ít nhất 1 từ khớp trong tiêu đề) để lọc bài lạc đề ở các mục hay nhiễu
TOPIC_REQUIRED_KEYWORDS = {
    "2. KINH TẾ VĨ MÔ": (
        "econom", "inflation", "gdp", "recession", "tariff", "trade", "job", "unemploy",
        "export", "import", "imf", "fiscal", "growth", "manufacturing", "supply chain", "labor", "payroll"
    ),
    "3. THỜI SỰ THẾ GIỚI": (
        "world", "un", "united nations", "summit", "diplom", "minister", "president",
        "prime minister", "war", "ceasefire", "sanction", "global", "treaty", "crisis", "ambassador", "border"
    ),
    "4. KHOA HỌC & VŨ TRỤ": (
        "science", "scientist", "space", "nasa", "physics", "orbit", "satellite",
        "planet", "exoplanet", "lunar", "moon", "mars", "telescope", "research", "discovery", "cell"
    ),
    "6. CÔNG NGHỆ & AI": (
        "ai", "artificial intelligence", "tech", "cyber", "semiconductor", "chip",
        "nvidia", "openai", "software", "quantum", "robot", "cloud", "data", "algorithm"
    ),
    "9. TRÁI PHIẾU & LỢI SUẤT": (
        "bond", "yield", "treasury", "debt", "fixed income", "sovereign", "gilt", "bund", "coupon", "credit"
    ),
    "10. BITCOIN & TIỀN MÃ HÓA": (
        "bitcoin", "btc", "crypto", "ethereum", "eth", "blockchain", "token", "stablecoin", "defi", "coinbase", "binance"
    ),
    "12. LÃI SUẤT & NGÂN HÀNG TRUNG ƯƠNG": (
        "interest rate", "rate", "fed", "federal reserve", "ecb", "central bank",
        "monetary", "inflation", "bank of", "boj", "boe", "rba", "snb", "benchmark"
    ),
}

# Danh sách 205 quốc gia & vùng lãnh thổ (mã ISO + tên hiển thị)
COUNTRIES = [
    ("AF", "Afghanistan"), ("AL", "Albania"), ("DZ", "Algeria"), ("AD", "Andorra"),
    ("AO", "Angola"), ("AG", "Antigua và Barbuda"), ("AR", "Argentina"), ("AM", "Armenia"),
    ("AU", "Úc (Australia)"), ("AT", "Áo (Austria)"), ("AZ", "Azerbaijan"), ("BS", "Bahamas"),
    ("BH", "Bahrain"), ("BD", "Bangladesh"), ("BB", "Barbados"), ("BY", "Belarus"),
    ("BE", "Bỉ (Belgium)"), ("BZ", "Belize"), ("BJ", "Benin"), ("BT", "Bhutan"),
    ("BO", "Bolivia"), ("BA", "Bosnia và Herzegovina"), ("BW", "Botswana"), ("BR", "Brazil"),
    ("BN", "Brunei"), ("BG", "Bulgaria"), ("BF", "Burkina Faso"), ("BI", "Burundi"),
    ("CV", "Cabo Verde"), ("KH", "Campuchia"), ("CM", "Cameroon"), ("CA", "Canada"),
    ("CF", "Cộng hòa Trung Phi"), ("TD", "Chad"), ("CL", "Chile"), ("CN", "Trung Quốc"),
    ("CO", "Colombia"), ("KM", "Comoros"), ("CG", "Congo"), ("CD", "CHDC Congo"),
    ("CR", "Costa Rica"), ("CI", "Bờ Biển Ngà"), ("HR", "Croatia"), ("CU", "Cuba"),
    ("CY", "Síp (Cyprus)"), ("CZ", "Séc (Czechia)"), ("DK", "Đan Mạch"), ("DJ", "Djibouti"),
    ("DM", "Dominica"), ("DO", "Cộng hòa Dominica"), ("EC", "Ecuador"), ("EG", "Ai Cập"),
    ("SV", "El Salvador"), ("GQ", "Guinea Xích Đạo"), ("ER", "Eritrea"), ("EE", "Estonia"),
    ("SZ", "Eswatini"), ("ET", "Ethiopia"), ("FJ", "Fiji"), ("FI", "Phần Lan"),
    ("FR", "Pháp"), ("GA", "Gabon"), ("GM", "Gambia"), ("GE", "Gruzia (Georgia)"),
    ("DE", "Đức (Germany)"), ("GH", "Ghana"), ("GR", "Hy Lạp"), ("GD", "Grenada"),
    ("GT", "Guatemala"), ("GN", "Guinea"), ("GW", "Guinea-Bissau"), ("GY", "Guyana"),
    ("HT", "Haiti"), ("HN", "Honduras"), ("HU", "Hungary"), ("IS", "Iceland"),
    ("IN", "Ấn Độ"), ("ID", "Indonesia"), ("IR", "Iran"), ("IQ", "Iraq"),
    ("IE", "Ireland"), ("IL", "Israel"), ("IT", "Ý (Italy)"), ("JM", "Jamaica"),
    ("JP", "Nhật Bản"), ("JO", "Jordan"), ("KZ", "Kazakhstan"), ("KE", "Kenya"),
    ("KI", "Kiribati"), ("KP", "Triều Tiên"), ("KR", "Hàn Quốc"), ("KW", "Kuwait"),
    ("KG", "Kyrgyzstan"), ("LA", "Lào"), ("LV", "Latvia"), ("LB", "Lebanon"),
    ("LS", "Lesotho"), ("LR", "Liberia"), ("LY", "Libya"), ("LI", "Liechtenstein"),
    ("LT", "Lithuania"), ("LU", "Luxembourg"), ("MG", "Madagascar"), ("MW", "Malawi"),
    ("MY", "Malaysia"), ("MV", "Maldives"), ("ML", "Mali"), ("MT", "Malta"),
    ("MH", "Quần đảo Marshall"), ("MR", "Mauritania"), ("MU", "Mauritius"), ("MX", "Mexico"),
    ("FM", "Micronesia"), ("MD", "Moldova"), ("MC", "Monaco"), ("MN", "Mông Cổ"),
    ("ME", "Montenegro"), ("MA", "Morocco"), ("MZ", "Mozambique"), ("MM", "Myanmar"),
    ("NA", "Namibia"), ("NR", "Nauru"), ("NP", "Nepal"), ("NL", "Hà Lan"),
    ("NZ", "New Zealand"), ("NI", "Nicaragua"), ("NE", "Niger"), ("NG", "Nigeria"),
    ("MK", "Bắc Macedonia"), ("NO", "Na Uy"), ("OM", "Oman"), ("PK", "Pakistan"),
    ("PW", "Palau"), ("PS", "Palestine"), ("PA", "Panama"), ("PG", "Papua New Guinea"),
    ("PY", "Paraguay"), ("PE", "Peru"), ("PH", "Philippines"), ("PL", "Ba Lan"),
    ("PT", "Bồ Đào Nha"), ("QA", "Qatar"), ("RO", "Romania"), ("RU", "Nga"),
    ("RW", "Rwanda"), ("KN", "Saint Kitts và Nevis"), ("LC", "Saint Lucia"),
    ("VC", "Saint Vincent và Grenadines"), ("WS", "Samoa"), ("SM", "San Marino"),
    ("ST", "Sao Tome và Principe"), ("SA", "Ả Rập Xê Út"), ("SN", "Senegal"),
    ("RS", "Serbia"), ("SC", "Seychelles"), ("SL", "Sierra Leone"), ("SG", "Singapore"),
    ("SK", "Slovakia"), ("SI", "Slovenia"), ("SB", "Quần đảo Solomon"), ("SO", "Somalia"),
    ("ZA", "Nam Phi"), ("SS", "Nam Sudan"), ("ES", "Tây Ban Nha"), ("LK", "Sri Lanka"),
    ("SD", "Sudan"), ("SR", "Suriname"), ("SE", "Thụy Điển"), ("CH", "Thụy Sĩ"),
    ("SY", "Syria"), ("TW", "Đài Loan"), ("TJ", "Tajikistan"), ("TZ", "Tanzania"),
    ("TH", "Thái Lan"), ("TL", "Timor-Leste"), ("TG", "Togo"), ("TO", "Tonga"),
    ("TT", "Trinidad và Tobago"), ("TN", "Tunisia"), ("TR", "Thổ Nhĩ Kỳ"), ("TM", "Turkmenistan"),
    ("TV", "Tuvalu"), ("UG", "Uganda"), ("UA", "Ukraine"), ("AE", "UAE"),
    ("GB", "Vương quốc Anh"), ("US", "Hoa Kỳ"), ("UY", "Uruguay"), ("UZ", "Uzbekistan"),
    ("VU", "Vanuatu"), ("VA", "Vatican"), ("VE", "Venezuela"), ("VN", "Việt Nam"),
    ("YE", "Yemen"), ("ZM", "Zambia"), ("ZW", "Zimbabwe"), ("HK", "Hồng Kông"),
    ("MO", "Ma Cao"), ("PR", "Puerto Rico"), ("GL", "Greenland"), ("XK", "Kosovo"),
    ("NC", "New Caledonia"),
]

# Tên tiếng Anh chuẩn cho từng quốc gia/vùng lãnh thổ
COUNTRY_SEARCH_TERMS = {
    "AG": "Antigua and Barbuda",
    "BA": "Bosnia and Herzegovina",
    "CF": "Central African Republic",
    "CG": "Republic of the Congo",
    "CD": "Democratic Republic of the Congo",
    "CH": "Switzerland",
    "CI": "Ivory Coast",
    "CN": "China",
    "CZ": "Czechia",
    "DK": "Denmark",
    "DO": "Dominican Republic",
    "EG": "Egypt",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "United Kingdom",
    "GR": "Greece",
    "HK": "Hong Kong",
    "IN": "India",
    "JP": "Japan",
    "KH": "Cambodia",
    "KN": "Saint Kitts and Nevis",
    "KP": "North Korea",
    "KR": "South Korea",
    "LA": "Laos",
    "MK": "North Macedonia",
    "MN": "Mongolia",
    "MO": "Macau",
    "NL": "Netherlands",
    "NO": "Norway",
    "PL": "Poland",
    "PS": "Palestine",
    "PT": "Portugal",
    "RU": "Russia",
    "SA": "Saudi Arabia",
    "SB": "Solomon Islands",
    "SE": "Sweden",
    "ST": "Sao Tome and Principe",
    "TH": "Thailand",
    "TR": "Turkey",
    "TT": "Trinidad and Tobago",
    "TW": "Taiwan",
    "AE": "United Arab Emirates",
    "US": "United States",
    "VA": "Vatican",
    "VC": "Saint Vincent and the Grenadines",
    "VN": "Vietnam",
    "XK": "Kosovo",
    "ZA": "South Africa",
}

# Truy vấn chuyên biệt cho các nước hay trùng tên người, bang Mỹ hoặc thiếu tin
COUNTRY_CUSTOM_QUERIES = {
    "JO": [
        '"Jordan" (Amman OR King Abdullah OR Jordanian OR Middle East OR parliament OR ministry) -Addison -Cam -"Air Jordan" -NFL -NBA',
        '"Kingdom of Jordan" OR "Jordanian government" OR "Amman"',
    ],
    "GE": [
        '"Georgia" (Tbilisi OR Georgian OR Caucasus OR parliament OR EU OR Russia) -Atlanta -SEC -Bulldogs -NCAA -U.S. -county',
        '"Republic of Georgia" OR "Tbilisi"',
    ],
    "TD": [
        '"Chad" (NDjamena OR Chadian OR Sahel OR Mahamat Deby OR Africa OR government) -Tracy -Richards -Bianco -sheriff -trial -NFL',
        '"Republic of Chad" OR "NDjamena"',
    ],
    "CY": [
        '"Cyprus" (Nicosia OR Cypriot OR Mediterranean OR EU OR Christodoulides OR Turkey) -High -Varsity -Basketball -Wrestling -Ogden',
        '"Republic of Cyprus" OR "Nicosia"',
    ],
    "PS": [
        '"Palestine" (Gaza OR West Bank OR Palestinian OR Ramallah OR UN OR Israel) -Varsity -Basketball -Lawrenceville -"New Palestine"',
        '"Palestinian Authority" OR "West Bank" OR "Gaza"',
    ],
    "SM": [
        '"San Marino" (republic OR government OR Europe OR Grand Prix OR parliament) -"Temple City" -Varsity -Soccer -Basketball -"San Marino Police"',
        '"Republic of San Marino"',
    ],
    "GN": [
        '"Guinea" (Conakry OR Guinean OR Doumbouya OR West Africa OR bauxite) -"Equatorial Guinea" -"Guinea-Bissau" -"Papua New Guinea" -"guinea pig"',
        '"Republic of Guinea" OR "Conakry"',
    ],
    "CG": [
        '"Republic of the Congo" OR "Congo-Brazzaville" OR ("Brazzaville" government)',
        '"Congo" (Brazzaville OR Sassou Nguesso OR oil) -"DR Congo" -"Democratic Republic"',
    ],
    "CD": [
        '"DR Congo" OR "Democratic Republic of the Congo" OR "Kinshasa"',
        '"Congo" (Kinshasa OR Tshisekedi OR Kivu OR M23)',
    ],
    "CF": [
        '"Central African Republic" OR "Bangui"',
        '"Central African" (Bangui OR Touadera OR UN OR peacekeepers)',
    ],
    "VC": [
        '"Saint Vincent and the Grenadines" OR "St. Vincent and the Grenadines" OR "Kingstown"',
        '"Saint Vincent" (Caribbean OR prime minister OR parliament OR Grenadines)',
    ],
    "SB": [
        '"Solomon Islands" OR "Honiara"',
        '"Solomon Islands" (Pacific OR Manele OR China OR Australia OR parliament)',
    ],
    "DO": [
        '"Dominican Republic" OR "Santo Domingo"',
        '"Dominican Republic" (Abinader OR economy OR tourism OR government)',
    ],
    "MN": [
        '"Mongolia" OR "Ulaanbaatar"',
        '"Mongolia" (mining OR China OR Russia OR government OR economy)',
    ],
    "PA": [
        '"Panama" ("Panama Canal" OR "Panama City" OR Mulino OR government OR economy) -"Panama City Beach" -Florida',
        '"Republic of Panama" OR "Panama Canal"',
    ],
    "LB": [
        '"Lebanon" (Beirut OR Lebanese OR Hezbollah OR parliament OR government) -Pennsylvania -Missouri -Tennessee -Oregon',
        '"Beirut" OR "Lebanese government"',
    ],
}

# Bộ lọc loại trừ các tiêu đề bị nhầm sang tên người / đội thể thao Mỹ
COUNTRY_BLOCK_PATTERNS = {
    "JO": re.compile(r"\b(air jordan|jordan brand|jordan addison|cam jordan|michael jordan|nfl|nba|quarterback|touchdown)\b", re.I),
    "GE": re.compile(r"\b(georgia tech|uga|sec championship|bulldogs|atlanta|savannah|gwinnett|fulton county|early action|football)\b", re.I),
    "TD": re.compile(r"\b(chad tracy|chad richards|chad bianco|whitewater|riverside county|sheriff|sophomore|nfl|mlb)\b", re.I),
    "CY": re.compile(r"\b(varsity|junior varsity|basketball|wrestling|ogden|nfhs)\b", re.I),
    "PS": re.compile(r"\b(varsity|junior varsity|basketball|lawrenceville|new palestine|nfhs)\b", re.I),
    "SM": re.compile(r"\b(temple city|st\.?\s*genevieve|varsity|junior varsity|nfhs|outlook newspapers)\b", re.I),
    "GN": re.compile(r"\b(guinea pig|guinea pigs|equatorial guinea|guinea-bissau|papua new guinea)\b", re.I),
    "CG": re.compile(r"\b(dr congo|democratic republic of the congo|kinshasa|kivu|m23)\b", re.I),
    "LB": re.compile(r"\b(lebanon county|lebanon, pa|lebanon, tn|lebanon, mo|lebanon, or)\b", re.I),
    "PA": re.compile(r"\b(panama city beach|bay county|florida)\b", re.I),
}


def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_title_key(title: str) -> str:
    """Chuẩn hóa tiêu đề để phát hiện tin trùng giữa các mục/quốc gia."""
    no_src = re.sub(r"\s+-\s+[^-]+$", "", title).strip().lower()
    no_punct = re.sub(r"[^a-z0-9\s]", "", no_src)
    return re.sub(r"\s+", " ", no_punct).strip()


def format_date_only(raw_date: str) -> str:
    """Chuẩn hóa về ngày tháng năm gọn gàng (không lấy link)."""
    s = clean_text(raw_date)
    if not s:
        return datetime.datetime.now().strftime("%Y-%m-%d")

    m_en = re.search(r"(\d{1,2}\s+[A-Za-z]{3}\s+\d{4})", s)
    if m_en:
        return m_en.group(1)

    m_iso = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m_iso:
        return m_iso.group(1)

    m_compact = re.search(r"\b(\d{4})(\d{2})(\d{2})", s)
    if m_compact:
        return f"{m_compact.group(1)}-{m_compact.group(2)}-{m_compact.group(3)}"

    return s


def fetch_url(url: str, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def is_ascii_readable(text: str) -> bool:
    """Ưu tiên tiêu đề Latin/tiếng Anh/tiếng Việt đọc được trực tiếp, tránh tràn chữ Ả Rập/Nga/Trung lạ."""
    if not text:
        return False
    latin_chars = sum(1 for ch in text if ("a" <= ch.lower() <= "z") or ("\u00c0" <= ch <= "\u1ef9"))
    return latin_chars >= max(8, len(text) // 4)


def query_gdelt(query: str, timespan: str, label: str, limit: int = 12):
    full_q = f"{query} sourcelang:english"
    encoded_q = urllib.parse.quote(full_q, safe="")
    gdelt_url = (
        f"https://api.gdeltproject.org/api/v2/doc/doc?query={encoded_q}"
        f"&mode=artlist&maxrecords={limit}&format=json&sort=datedesc&timespan={timespan}"
    )
    articles = []
    try:
        raw = fetch_url(gdelt_url, timeout=11)
        data = json.loads(raw.decode("utf-8", errors="ignore"))
        for art in data.get("articles", [])[:limit]:
            title = clean_text(art.get("title", ""))
            domain = art.get("domain", "").strip()
            country = art.get("sourcecountry", "").strip()
            seendate = art.get("seendate", "").strip()
            if title and is_ascii_readable(title):
                sub_parts = [p for p in [label, domain, country] if p]
                subtitle = " • ".join(sub_parts)
                date_str = format_date_only(seendate)
                articles.append((title, subtitle, date_str))
    except Exception:
        pass
    return articles


def parse_google_rss_search(query: str, when_param: str, label: str, limit: int = 12, hl="en-US", gl="US", ceid="US:en"):
    q_full = f"{query} when:{when_param}".strip() if when_param else query
    encoded_q = urllib.parse.quote(q_full, safe="")
    rss_url = f"https://news.google.com/rss/search?q={encoded_q}&hl={hl}&gl={gl}&ceid={ceid}"
    xml_data = fetch_url(rss_url, timeout=11)
    root = ET.fromstring(xml_data)
    results = []
    for item in root.findall(".//item")[:limit]:
        title = clean_text(item.findtext("title", default=""))
        source = clean_text(item.findtext("source", default=""))
        pub = clean_text(item.findtext("pubDate", default=""))
        if title:
            subtitle = f"{label} • {source}" if source else label
            date_str = format_date_only(pub)
            results.append((title, subtitle, date_str))
    return results


def is_topic_relevant(label: str, title: str) -> bool:
    req_words = TOPIC_REQUIRED_KEYWORDS.get(label)
    if not req_words:
        return True
    t_lower = title.lower()
    return any(w in t_lower for w in req_words)


def fetch_topic(topic_tuple):
    label, queries = topic_tuple
    articles = []
    seen = set()

    def add_candidates(cand_list):
        for title, subtitle, date_str in cand_list:
            if not is_topic_relevant(label, title):
                continue
            key = normalize_title_key(title)
            if key and key not in seen:
                seen.add(key)
                articles.append((title, subtitle, date_str))
                if len(articles) >= 10:
                    return True
        return False

    # Ưu tiên Google News RSS tiếng Anh chuẩn trước (ổn định & đúng chủ đề hơn)
    for when_p in ["1d", "3d", "7d"]:
        for q in queries:
            try:
                if add_candidates(parse_google_rss_search(q, when_p, label, limit=14)):
                    return label, articles[:10]
            except Exception:
                continue

    # Bổ sung từ GDELT tiếng Anh nếu chưa đủ 10 tin
    for ts in ["24h", "72h", "7d"]:
        for q in queries:
            if add_candidates(query_gdelt(q, ts, label, limit=12)):
                return label, articles[:10]

    return label, articles[:10]


def get_country_search_term(code: str, name: str) -> str:
    if code in COUNTRY_SEARCH_TERMS:
        return COUNTRY_SEARCH_TERMS[code]
    m = re.search(r"\((.*?)\)", name)
    if m:
        return m.group(1).strip()
    return name.strip()


def is_valid_country_article(code: str, title: str, subtitle: str) -> bool:
    combined = f"{title} {subtitle}".lower()
    if code != "VN" and any(dom in combined for dom in NOISY_GLOBAL_DOMAINS):
        return False
    block_rx = COUNTRY_BLOCK_PATTERNS.get(code)
    if block_rx and block_rx.search(combined):
        return False
    return True


def fetch_country(country_tuple, shared_seen_keys=None, seen_lock=None):
    code, name = country_tuple
    country_label = f"[{code}] {name}"
    search_term = get_country_search_term(code, name)
    search_lower = search_term.lower()

    unique_articles = []
    fallback_articles = []
    local_seen = set()

    def is_globally_seen(key: str) -> bool:
        if not shared_seen_keys:
            return False
        if seen_lock:
            with seen_lock:
                return key in shared_seen_keys
        return key in shared_seen_keys

    def mark_globally_seen(keys):
        if not shared_seen_keys:
            return
        if seen_lock:
            with seen_lock:
                shared_seen_keys.update(keys)
        else:
            shared_seen_keys.update(keys)

    search_steps = []
    if code == "VN":
        search_steps.extend([
            ('"Việt Nam"', "2d", "vi", "VN", "VN:vi"),
            ('"Vietnam"', "3d", "en-US", "US", "US:en"),
        ])
    elif code in COUNTRY_CUSTOM_QUERIES:
        for custom_q in COUNTRY_CUSTOM_QUERIES[code]:
            search_steps.append((custom_q, "3d", "en-US", "US", "US:en"))
        for custom_q in COUNTRY_CUSTOM_QUERIES[code]:
            search_steps.append((custom_q, "14d", "en-US", "US", "US:en"))
        search_steps.append((f'"{search_term}"', "30d", "en-US", "US", "US:en"))
    else:
        search_steps.extend([
            (f'"{search_term}"', "2d", "en-US", "US", "US:en"),
            (f'"{search_term}"', "7d", "en-US", "US", "US:en"),
            (f'"{search_term}"', "21d", "en-US", "US", "US:en"),
            (search_term, "30d", "en-US", "US", "US:en"),
        ])

    for q_term, when_p, hl, gl, ceid in search_steps:
        try:
            raw_items = parse_google_rss_search(
                q_term, when_p, country_label, limit=14, hl=hl, gl=gl, ceid=ceid
            )
        except Exception:
            raw_items = []

        for title, subtitle, date_str in raw_items:
            if not is_valid_country_article(code, title, subtitle):
                continue

            key = normalize_title_key(title)
            if not key or key in local_seen:
                continue
            local_seen.add(key)

            haystack = f"{title} {subtitle}".lower()
            mentions_target = (search_lower in haystack) or (name.lower() in haystack)

            if not is_globally_seen(key) and mentions_target:
                unique_articles.append((title, subtitle, date_str))
            elif not is_globally_seen(key):
                fallback_articles.append((title, subtitle, date_str))
            else:
                fallback_articles.append((title, subtitle, date_str))

        if len(unique_articles) >= 5:
            break

    final_articles = unique_articles[:5]
    if len(final_articles) < 5:
        existing_keys = {normalize_title_key(t) for t, _, _ in final_articles}
        for art in fallback_articles:
            k = normalize_title_key(art[0])
            if k not in existing_keys:
                existing_keys.add(k)
                final_articles.append(art)
                if len(final_articles) >= 5:
                    break

    mark_globally_seen(normalize_title_key(t) for t, _, _ in final_articles if normalize_title_key(t))
    return code, name, final_articles[:5]


def run_global_digest(progress_cb=None):
    """Chạy toàn bộ logic gom 14 chuyên mục + 205 quốc gia, xuất TXT (không link) và trả về danh sách hiển thị."""
    start_time = datetime.datetime.now()
    timestamp_str = start_time.strftime("%Y-%m-%d_%H-%M-%S")
    readable_time = start_time.strftime("%d/%m/%Y %H:%M:%S")

    if progress_cb:
        progress_cb("Scanning 14 topics...")

    topic_results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
        future_map = {executor.submit(fetch_topic, t): t[0] for t in TOPICS}
        for future in concurrent.futures.as_completed(future_map):
            label, arts = future.result()
            topic_results[label] = arts

    if progress_cb:
        progress_cb("Scanning 205 countries...")

    country_results = {}
    shared_seen_keys = set()
    seen_lock = threading.Lock()

    batch_size = 10
    for idx_start in range(0, len(COUNTRIES), batch_size):
        batch = COUNTRIES[idx_start : idx_start + batch_size]
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            future_map = {
                executor.submit(fetch_country, c, shared_seen_keys, seen_lock): c[0]
                for c in batch
            }
            for future in concurrent.futures.as_completed(future_map):
                code, name, arts = future.result()
                country_results[code] = (name, arts)

    desktop_dir = os.path.expanduser("~/Desktop")
    os.makedirs(desktop_dir, exist_ok=True)
    output_file = os.path.join(desktop_dir, f"BanTin_ToanCau_{timestamp_str}.txt")

    total_articles = 0
    lines = []
    ui_items = []

    lines.append("=" * 80)
    lines.append("HONG TIN GLOBAL - 205 COUNTRIES & 14 TOPICS")
    lines.append(f"Compiled: {readable_time}")
    lines.append("=" * 80)
    lines.append("")

    for label, _ in TOPICS:
        arts = topic_results.get(label, [])
        total_articles += len(arts)
        lines.append(f"=== {label} ({len(arts)} tin) ===")
        for idx, (title, subtitle, date_str) in enumerate(arts, 1):
            lines.append(f"  {idx}. {title}")
            lines.append(f"     Subtitle: {subtitle}")
            lines.append(f"     Date: {date_str}")
            ui_items.append({
                "section": label,
                "title": title,
                "subtitle": subtitle,
                "date": date_str
            })
        lines.append("")

    for code, name in COUNTRIES:
        c_name, arts = country_results.get(code, (name, []))
        sec_title = f"[{code}] {c_name}"
        total_articles += len(arts)
        lines.append(f"--- {sec_title} ({len(arts)} tin) ---")
        for idx, (title, subtitle, date_str) in enumerate(arts, 1):
            lines.append(f"  {idx}. {title}")
            lines.append(f"     Subtitle: {subtitle}")
            lines.append(f"     Date: {date_str}")
            ui_items.append({
                "section": sec_title,
                "title": title,
                "subtitle": subtitle,
                "date": date_str
            })
        lines.append("")

    elapsed = (datetime.datetime.now() - start_time).total_seconds()
    lines.append(f"TOTAL: {total_articles} items | Elapsed: {elapsed:.1f}s")

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return ui_items, total_articles, elapsed


# =========================================================
# GIAO DIỆN NÚT TRÒN MÀU XANH LÁ SIÊU NHỎ: HONG TIN GLOBAL
# =========================================================
GREEN_MAIN = "#136f43"
GREEN_DARK = "#072617"
GREEN_BTN = "#22c55e"
GREEN_RING = "#86efac"
WHITE = "#ffffff"
MINT = "#bbf7d0"
TRANS_KEY = "#010101"


class HongTinGlobalCircleApp:
    def __init__(self, root):
        self.root = root
        self.size = 184
        self.root.title("Hong Tin Global")
        self.root.geometry(f"{self.size}x{self.size}+80+80")
        self.root.resizable(False, False)
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg=TRANS_KEY)

        try:
            self.root.wm_attributes("-transparentcolor", TRANS_KEY)
        except tk.TclError:
            self.root.config(bg=GREEN_DARK)

        self.canvas = tk.Canvas(
            self.root, width=self.size, height=self.size,
            bg=TRANS_KEY, highlightthickness=0
        )
        self.canvas.pack(fill="both", expand=True)

        # Vòng tròn xanh lá (kéo thả bằng vùng 'drag')
        self.canvas.create_oval(
            6, 6, self.size - 6, self.size - 6,
            fill=GREEN_MAIN, outline=GREEN_RING, width=4, tags="drag"
        )
        self.canvas.tag_bind("drag", "<ButtonPress-1>", self.start_drag)
        self.canvas.tag_bind("drag", "<B1-Motion>", self.on_drag)

        self.canvas.create_text(
            self.size // 2, 42,
            text="HONG TIN\nGLOBAL",
            fill=WHITE, font=("Segoe UI", 11, "bold"),
            justify="center", tags="drag"
        )

        # Nút bấm chạy ngay code gom tin
        self.run_btn = tk.Button(
            self.root,
            text="▶ V2F RUN: Desktop TXT",
            command=self.on_run_clicked,
            bg=GREEN_BTN, fg=GREEN_DARK,
            activebackground=GREEN_RING, activeforeground=GREEN_DARK,
            font=("Segoe UI", 8, "bold"),
            relief="flat", cursor="hand2", padx=8, pady=3,
            wraplength=132, justify="center"
        )
        self.canvas.create_window(self.size // 2, 94, window=self.run_btn)

        self.status_id = self.canvas.create_text(
            self.size // 2, 132,
            text="Ready", fill=MINT, font=("Segoe UI", 7), tags="drag"
        )

        self.close_btn = tk.Button(
            self.root, text="✕", command=self.root.destroy,
            bg=GREEN_DARK, fg=MINT, relief="flat",
            font=("Segoe UI", 7, "bold"), padx=5, pady=1, cursor="hand2"
        )
        self.canvas.create_window(self.size // 2, 154, window=self.close_btn)

        self.board_win = None

    def start_drag(self, event):
        self._dx = event.x
        self._dy = event.y

    def on_drag(self, event):
        x = self.root.winfo_x() + (event.x - self._dx)
        y = self.root.winfo_y() + (event.y - self._dy)
        self.root.geometry(f"+{x}+{y}")

    def set_status(self, msg):
        self.canvas.itemconfigure(self.status_id, text=msg[:26])

    def on_run_clicked(self):
        self.run_btn.config(state="disabled", text="RUN: Desktop TXT Loading...")
        self.set_status("Starting...")

        def worker():
            try:
                items, total, elapsed = run_global_digest(
                    progress_cb=lambda s: self.root.after(0, self.set_status, s)
                )
                self.root.after(0, self.finish_run, items, total, elapsed)
            except Exception as exc:
                self.root.after(0, self.fail_run, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def finish_run(self, items, total, elapsed):
        self.run_btn.config(state="normal", text="▶ RUN: Desktop TXT")
        self.set_status(f"{total} news ({elapsed:.1f}s)")
        self.open_board(items)

    def fail_run(self, err):
        self.run_btn.config(state="normal", text="▶ RUN: Desktop TXT")
        self.set_status("Error")
        self.open_board([{
            "section": "Notice",
            "title": f"Fetch error: {err}",
            "subtitle": "Hong Tin Global",
            "date": datetime.datetime.now().strftime("%Y-%m-%d")
        }])

    def open_board(self, items):
        if self.board_win and self.board_win.winfo_exists():
            self.board_win.destroy()

        w_size = 430
        win = tk.Toplevel(self.root)
        self.board_win = win
        win.title("Hong Tin Global")
        win.geometry(f"{w_size}x{w_size}+280+80")
        win.resizable(False, False)
        win.overrideredirect(True)
        win.config(bg=TRANS_KEY)

        try:
            win.wm_attributes("-transparentcolor", TRANS_KEY)
        except tk.TclError:
            win.config(bg=GREEN_DARK)

        c = tk.Canvas(win, width=w_size, height=w_size, bg=TRANS_KEY, highlightthickness=0)
        c.pack(fill="both", expand=True)

        c.create_oval(
            6, 6, w_size - 6, w_size - 6,
            fill=GREEN_MAIN, outline=GREEN_RING, width=4, tags="bdrag"
        )
        c.create_oval(
            20, 20, w_size - 20, w_size - 20,
            fill=GREEN_DARK, outline=GREEN_BTN, width=2, tags="bdrag"
        )
        c.tag_bind("bdrag", "<ButtonPress-1>", lambda e: setattr(win, "_d", (e.x, e.y)))
        c.tag_bind(
            "bdrag", "<B1-Motion>",
            lambda e: win.geometry(f"+{win.winfo_x() + e.x - win._d[0]}+{win.winfo_y() + e.y - win._d[1]}")
        )

        holder = tk.Frame(c, bg=GREEN_DARK)
        c.create_window(w_size // 2, w_size // 2, window=holder, width=300, height=310)

        top = tk.Frame(holder, bg=GREEN_DARK)
        top.pack(fill="x", pady=(0, 6))

        tk.Label(
            top, text="HONG TIN GLOBAL",
            bg=GREEN_DARK, fg=WHITE, font=("Segoe UI", 12, "bold")
        ).pack(side="left")

        tk.Button(
            top, text="✕", command=win.destroy,
            bg=GREEN_MAIN, fg=WHITE, relief="flat",
            font=("Segoe UI", 8, "bold"), padx=6, cursor="hand2"
        ).pack(side="right")

        # Lọc nhanh theo chuyên mục / quốc gia
        sections = ["All"] + list(dict.fromkeys(x["section"] for x in items))
        sec_var = tk.StringVar(value="All")
        combo = ttk.Combobox(holder, textvariable=sec_var, values=sections, state="readonly", font=("Segoe UI", 8))
        combo.pack(fill="x", pady=(0, 6))

        feed_canvas = tk.Canvas(holder, bg=GREEN_DARK, highlightthickness=0)
        sb = tk.Scrollbar(holder, orient="vertical", command=feed_canvas.yview)
        cards = tk.Frame(feed_canvas, bg=GREEN_DARK)

        cards.bind("<Configure>", lambda e: feed_canvas.configure(scrollregion=feed_canvas.bbox("all")))
        feed_canvas.create_window((0, 0), window=cards, anchor="nw", width=276)
        feed_canvas.configure(yscrollcommand=sb.set)

        feed_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        def rebuild(*_):
            for w in cards.winfo_children():
                w.destroy()
            chosen = sec_var.get()
            shown = [x for x in items if chosen == "All" or x["section"] == chosen][:80]
            for item in shown:
                card = tk.Frame(
                    cards, bg=GREEN_MAIN,
                    highlightbackground=GREEN_RING, highlightthickness=1,
                    padx=8, pady=5
                )
                card.pack(fill="x", pady=3)

                # 1. Tiêu đề gốc
                tk.Label(
                    card, text=item["title"],
                    bg=GREEN_MAIN, fg=WHITE, font=("Segoe UI", 9, "bold"),
                    wraplength=256, justify="left", anchor="w"
                ).pack(fill="x")

                # 2. Tiêu đề nhỏ
                tk.Label(
                    card, text=item["subtitle"],
                    bg=GREEN_MAIN, fg=MINT, font=("Segoe UI", 8),
                    wraplength=256, justify="left", anchor="w"
                ).pack(fill="x")

                # 3. Ngày tháng năm
                tk.Label(
                    card, text=item["date"],
                    bg=GREEN_MAIN, fg=GREEN_RING, font=("Segoe UI", 7, "italic"),
                    anchor="w"
                ).pack(fill="x")

        combo.bind("<<ComboboxSelected>>", rebuild)
        rebuild()


def main():
    root = tk.Tk()
    HongTinGlobalCircleApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

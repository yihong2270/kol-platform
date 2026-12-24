"""What an old brief or a few notes say, read without Claude.

Most briefs have labels: "Must:", "Bajet: RM 12,000", "平台：小红书". What stands behind one we know goes to its own place in the form. Everything else is the description, the way it was
typed. Creators read that one after their yes, so what the brand pays and how to reach somebody never stay in it.
"""
import re
from datetime import date, timedelta

from . import words

FIELDS = {
    "product": "product|products|product name|product s|brand and product|item|produk|nama produk|产品|产品名称|产品名|商品|商品名称|品名",
    "title": "campaign|campaign name|campaign title|campaign brief|project|project name|brief|title|kempen|nama kempen|活动|活动名称|项目|项目名称",
    "brand": "brand|brand name|client|client name|jenama|klien|pelanggan|品牌|品牌名|品牌名称|客户",
    "about": "about|about the product|about us|product description|description|background|what|what it is|what is it|overview|summary|tentang|tentang produk|penerangan|latar belakang|介绍|产品介绍|简介|背景|描述",
    "must_do": "must|musts|must do|must dos|must do s|must have|must haves|must include|must mention|must say|must show|mandatory|mandatories|do|dos|do s|please do|to include|include|please include|requirements|"
               "wajib|mesti|perlu|perlu ada|mesti ada|必须|必做|一定要|要求|注意事项|必提",
    "tags": "hashtag|hashtags|hashtag s|tag|tags|tagging|mention|mentions|tanda pagar|tanda|标签|话题|话题标签|艾特",
    "must_not": "don t|dont|don ts|donts|don t s|do not|do nots|must not|avoid|please avoid|never|not allowed|leave out|restrictions|jangan|elakkan|dilarang|tidak boleh|larangan|不要|不可|不能|不可以|避免|禁止|禁忌",
    "budget": "budget|total budget|campaign budget|our budget|budget rm|bajet|jumlah bajet|belanjawan|预算|总预算|活动预算",
    "fee": "fee|fees|kol fee|creator fee|payment|payments|payment terms|rate|rates|remuneration|budget per kol|budget per creator|bayaran|upah|费用|报酬|稿费|酬劳|付款",
    "platforms": "platform|platforms|platform s|channel|channels|social media|social platforms|saluran|media sosial|平台|渠道|发布平台",
    "made": "deliverable|deliverables|deliverable s|format|formats|content|content type|content format|scope|scope of work|kandungan|jenis kandungan|形式|内容形式|交付内容",
    "languages": "language|languages|language s|bahasa|语言|语种",
    "dates": "date|dates|when|timeline|period|campaign period|campaign date|campaign dates|posting|posting date|posting dates|posting period|post date|go live|go live date|live date|launch date|schedule|"
             "tarikh|tempoh|tempoh kempen|bila|日期|时间|活动时间|上线时间|发布时间|发布日期|档期",
    "avoid": "competitor|competitors|competitors to avoid|competitor brands|competing brands|pesaing|jenama pesaing|竞品|竞争对手|竞争品牌",
    "goal": "objective|objectives|objective s|goal|goals|campaign objective|campaign objectives|campaign goal|aim|matlamat|objektif|目标|目的|活动目的|活动目标",
    "link": "link|links|url|website|web site|product link|product page|shop|shop link|buy at|laman web|pautan|链接|网址|购买链接|产品链接|商品链接",
    "contact": "contact|contacts|contact person|contact no|contact number|contact us|pic|person in charge|phone|phone number|tel|telephone|mobile|hp|email|e mail|whatsapp|wechat|telegram|hubungi|no telefon|emel|"
               "联系|联系人|联系方式|电话|手机|微信|邮箱|电邮",
}
KNOWN = {name: field for field, names in FIELDS.items() for name in names.split("|")}
ONE = ("product", "title", "brand", "budget", "fee", "platforms", "languages", "dates", "avoid", "goal", "link", "contact")  # an answer, not a list that goes on
PLATFORMS = {"tiktok": r"tik\s?tok", "instagram": r"instagram|\binsta\b|\big\b|\breels?\b", "youtube": r"you\s?tube|\byt\b", "facebook": r"facebook|\bfb\b",
             "xhs": r"\bxhs\b|xiao\s?hong\s?shu|red\s?note|小红书|小紅書"}
LANGUAGES = {"English": r"english|\beng\b|\bbi\b|inggeris|英文|英语", "Malay": r"\bmalay\b|melayu|\bbm\b|bahasa malaysia|^\W*bahasa\W*$|马来", "Chinese": r"chinese|mandarin|\bcina\b|cantonese|中文|华语|华文|普通话|国语|粤语"}
GOALS = (("traffic", r"\bsales?\b|\bsell|traffic|website|click|\bvisits?\b|footfall|conver|download|sign.?ups?|jualan|kunjungan|beli|购买|销售|销量|转化|引流|到店|下载"),
         ("engagement", r"engag|\btalk|buzz|comment|\bsaves?\b|\bshares?\b|conversation|interaksi|互动|讨论|种草|口碑"), ("awareness", r"aware|\breach|\bviews?\b|\bseen\b|visib|exposure|kesedaran|dikenali|曝光|知名度|认知"))
MONTHS = {name: n for n, names in enumerate(("jan january januari", "feb february februari", "mar march mac", "apr april", "may mei", "jun june", "jul july julai", "aug august ogos ogo", "sep sept september",
                                             "oct october okt oktober", "nov november", "dec december dis disember"), 1) for name in names.split()}
_MONTH = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b\.?"
_NTH, _TO = r"(?:st|nd|rd|th|hb)?", r"\s*(?:-|–|—|~|to|till|until|hingga|sampai|至|到)\s*"
_DATES = re.compile("|".join((
    rf"(?P<a1>\d{{1,2}}){_NTH}{_TO}(?P<a2>\d{{1,2}}){_NTH}\s*(?P<am>{_MONTH})(?:,?\s*(?P<ay>20\d\d))?", rf"(?P<bm>{_MONTH})\s*(?P<b1>\d{{1,2}}){_NTH}{_TO}(?P<b2>\d{{1,2}}){_NTH}(?!\d|\s*(?:{'|'.join(MONTHS)})\b)(?:,?\s*(?P<by>20\d\d))?",
    r"(?P<cy>20\d\d)[-/.](?P<cm>\d{1,2})[-/.](?P<cd>\d{1,2})", r"(?P<dd>\d{1,2})[-/.](?P<dm>\d{1,2})(?:[-/.](?P<dy>20\d\d|\d\d))?(?![\d-])",
    rf"(?P<ed>\d{{1,2}}){_NTH}\s*(?:of\s+)?(?P<em>{_MONTH})(?:,?\s*(?P<ey>20\d\d))?", rf"(?P<fm>{_MONTH})\s*(?P<fd>\d{{1,2}}){_NTH}(?!\d)(?:,?\s*(?P<fy>20\d\d))?",
    r"(?:(?P<gy>20\d\d)年)?(?P<gm>\d{1,2})月(?P<gd>\d{1,2})[日号]?(?:(?:-|–|—|~|至|到)(?P<g2>\d{1,2})[日号])?")), re.I)
_SUM = re.compile(r"(?:\b(RM|MYR)\s*)?(\d{1,3}(?:[, ]\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d+)?)\s*(k\b|ribu\b|thousand\b|mil(?:lion)?\b|juta\b|万|千)?(\s*(?:ringgit|令吉|马币))?", re.I)
_EACH = re.compile(r"^\W{0,3}(?:per|each|/|a creator|a kol|every|setiap|seorang|每)|^\W{0,3}(?:creators?|kols?|influencers?|posts?|videos?|orang|位|个|条|篇)", re.I)
_BUDGET = re.compile(r"\b(?:budget|bajet|belanjawan)\b|预算", re.I)
_MARK = re.compile(r"^(?:[^\w@#＃'\"“‘(（《]+|\(?\d{1,2}[.)、]\s*)+")  # a bullet, a number or a picture in front of a line
_LABEL = re.compile(r"^([^:：\n]{1,40}?)\s*[:：]\s*(?!//)(.*)$")
_DASH = re.compile(r"^([^\t\n]{1,40}?)(?:\s+[-–—]\s+|\t+)(.*)$")  # "Budget - RM 10k", or two cells of a table
_END = re.compile(r"(?<=[.!?;|])\s+|(?<=[。！？；])")
_HELLO = re.compile(r"^(?:hi|hello|hey|dear|hai|salam|assalam\w*|good (?:morning|afternoon|evening)|你好|您好|大家好)\b[^\n]{0,60}$", re.I)
_LINK = re.compile(r"https?://[^\s<>\"'，。）]+|(?<![@\w.-])(?:[a-z0-9-]+\.)+(?:com|my|net|org|co|shop|store|asia|io|me|sg)(?:/[^\s<>\"'，。）]*)?(?![\w@])", re.I)


def _plain(label):
    return re.sub(r"[\W_]+", " ", label.lower()).strip()


def _named(words_):
    """(the field its label stands for, the label, the words behind it). A label nobody knows has no field."""
    found = _LABEL.match(words_)
    if not found:
        found = _DASH.match(words_)
        found = found if found and _plain(found[1]) in KNOWN else None
    return (KNOWN.get(_plain(found[1])), found[1].strip(), found[2].strip(" |\t")) if found else (None, "", words_)


def _pieces(row):
    """A line, cut where the next label we know begins: "Platform: TikTok. Language: Malay" is two."""
    out, begin = [], 0
    for gap in _END.finditer(row):
        if _named(_MARK.sub("", row[gap.end():]))[0]:
            out.append(row[begin:gap.start()])
            begin = gap.end()
    return [piece.strip() for piece in (*out, row[begin:]) if piece.strip()]


def _big(line):
    """It begins with a capital, but a tag, a name or a link stays as it is."""
    return line if re.match(r"[a-z]*[A-Z0-9_./]", line) else line[:1].upper() + line[1:]


def _sentences(row):
    """[a sentence with the space after it]"""
    ends = [gap.end() for gap in _END.finditer(row)]
    return [row[a:b] for a, b in zip([0, *ends], [*ends, len(row)]) if row[a:b].strip()]


def budget(text):
    """The money for all of it, or 0. "RM 500 per creator" isn't that."""
    for found in _SUM.finditer(text or ""):
        sign, digits, times, after = found.groups()
        value = float(re.sub(r"[, ]", "", digits)) * {"k": 1e3, "ribu": 1e3, "thousand": 1e3, "千": 1e3, "万": 1e4, "mil": 1e6, "million": 1e6, "juta": 1e6}.get((times or "").lower(), 1)
        if value >= 500 and not _EACH.match(text[found.end():]) and (sign or after or times or value >= 1000):
            return value
    return 0.0


def dates(text, today):
    """(first, last) of the days in it, or (None, None). Without a year it's the next time that day comes."""
    seen = []
    for found in _DATES.finditer(text or ""):
        g = found.groupdict()
        kind = next(k for k in "abcdefg" if any(g.get(k + x) for x in "12dmy"))
        month = g[kind + "m"]
        month, year = MONTHS.get((month or "").strip(". ").lower()) or int(month), g[kind + "y"]
        for day in ([g[kind + "1"], g[kind + "2"]] if kind in "ab" else [g[kind + "d"], g.get("g2")] if kind == "g" else [g[kind + "d"]]):
            if day:
                seen.append((int(year) + (2000 if len(year) == 2 else 0) if year else None, month, int(day)))
    said = next((y for y, _m, _d in seen if y), None)
    out = []
    for year, month, day in seen[:2]:
        try:
            when = date(year or said or today.year, month, day)
            if not year and when < (out[0] if out else today):
                when = date(when.year + 1, month, day)
        except ValueError:
            continue
        out.append(when)
    first, last = out[0] if out else None, out[1] if len(out) > 1 else None
    return (first, last) if first and today + timedelta(days=3) <= first <= today + timedelta(days=400) and (not last or first <= last) else (None, None)


def clean(text):
    """A description without the sentences creators aren't meant to read: what the brand pays, and how to reach somebody."""
    rows = []
    for row in (text or "").split("\n"):
        left = "".join(s for s in _sentences(row) if not (_BUDGET.search(s) and re.search(r"\d", s)) and not words.contact(s)).strip()
        if left or not row.strip():
            rows.append(left)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(rows)).strip()


def link(text):
    """The first address in it: with https in front or without, never the end of an email."""
    found = _LINK.search(text or "")
    return found[0].rstrip(".,;:!?)") if found else ""


def sort(text, today):
    """Whatever the notes say of: product, brand, description, must_do, must_not, avoid, budget, platforms (codes), languages (names), objective, start_date, end_date."""
    got = {field: [] for field in (*FIELDS, "rest")}
    now, goes_on, like = "rest", False, ""  # what the lines belong to, whether its label stood alone, and what stood in front of it
    for row in re.sub(r"\*\*|__", "", (text or "").replace("\r", "")).split("\n"):
        row = re.sub(r"^\s*#+\s+", "", row).strip()
        if not row:
            if now == "rest" or got[now]:
                now, goes_on = "rest", False
                got["rest"].append("")
            continue
        mark = (_MARK.match(row) or [""])[0]
        bare, mark = row[len(mark):], "1" if re.search(r"\d", mark) else mark.strip()[:1]
        alone = KNOWN.get(_plain(bare)) if len(bare) <= 30 and not _LABEL.match(bare) else None
        if alone and alone != now:  # a heading, and what belongs to it stands below
            now, goes_on, like = alone, True, mark
            continue
        for piece in _pieces(bare):
            field, label, said = _named(piece)
            child = now != "rest" and (goes_on if now in ONE else goes_on or mark and mark != like) and (not label or bool(mark))
            if field and not (child and field == now):
                now, goes_on, like = field, not said, mark
                if said:
                    got[field].append(f"{label}: {said}" if field in ("tags", "made") else said)
            elif child:
                got[now].append(piece)
                goes_on = goes_on and now not in ONE
            else:
                now, goes_on = "rest", False
                piece = re.sub(r"\t+", ": ", piece, count=1).replace("\t", " ")
                got["rest"].append(f"{mark} {piece}" if mark and mark != "1" and piece == bare else piece)
    rest = got["rest"]
    while rest and (not rest[0] or _HELLO.match(rest[0])):
        rest.pop(0)
    rest += [said for said in got["link"] if not _LINK.fullmatch(said)]
    if got["title"] and got["product"]:
        rest.insert(0, got["title"][0])
    name = (got["product"] or got["title"] or [""])[0]
    others = [r for r in rest[1:] if r] or [w for k in ("about", "must_do", "made", "tags") for w in got[k]]
    if not name and rest and len(rest[0]) <= 60 and others and not re.search(r"[.!?。！？]$", rest[0]) and not words.contact(rest[0]) and not _LINK.fullmatch(rest[0]):
        name = _MARK.sub("", rest.pop(0))
    name = re.sub(r"\s*[,(（，-]?\s*\b(?:RM|MYR)\s?\d[\d,.]*\)?", "", name).strip(" .,;:：-*'\"")
    where = "\n".join(got["platforms"]) or _LINK.sub(" ", re.sub(r"@[\w.]+", " ", text or ""))
    money = budget("\n".join(got["budget"])) or next(filter(None, (budget(s[_BUDGET.search(s).start():]) for row in (text or "").split("\n") for s in _sentences(row) if _BUDGET.search(s))), 0.0)
    first, last = dates("\n".join(got["dates"]), today)
    goal = next((key for key, said in GOALS if re.search(said, " ".join(got["goal"]), re.I)), "")
    found = {
        "product": name[:120], "brand": (got["brand"] or [""])[0].strip(" .。")[:60], "description": clean("\n".join([*got["about"], *rest, *got["made"], *([] if goal else got["goal"])]))[:4000],
        "must_do": "\n".join(map(_big, got["must_do"] + got["tags"]))[:1500], "must_not": "\n".join(map(_big, got["must_not"]))[:1000], "avoid": ", ".join(got["avoid"]).strip(" .")[:200],
        "budget": money, "objective": goal, "start_date": first and first.isoformat(), "end_date": last and last.isoformat(),
        "platforms": [code for code, said in PLATFORMS.items() if re.search(said, where, re.I)], "languages": [n for n, said in LANGUAGES.items() if re.search(said, "\n".join(got["languages"]), re.I | re.M)]}
    return {key: value for key, value in found.items() if value}

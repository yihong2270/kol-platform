"""What a brief is about, by the words in it. Only used when Claude isn't connected or can't answer, so a coffee doesn't get beauty creators."""
import re

NICHES = {
    "Automotive": "car cars motorcycle motorbike tyre tyres tire engine petrol workshop ev suv sedan dashcam windscreen kereta motosikal tayar bengkel minyak 汽车 轮胎 摩托 电动车",
    "Beauty": "beauty skincare skin serum makeup cosmetic cosmetics lipstick lip lips lipbalm balm lotion cream sunscreen spf moisturiser moisturizer cleanser toner mascara foundation concealer blusher "
              "eyeliner eyeshadow perfume fragrance shampoo conditioner haircare hair bodywash soap deodorant nail nails facial acne aloe collagen vaseline spa "
              "kecantikan kulit solekan gincu bibir rambut losyen sabun pewangi jerawat 护肤 美妆 彩妆 口红 唇膏 精华 面膜 防晒 香水 美容 洗发 护发 沐浴 身体乳 洗面奶",
    "Fashion": "fashion clothes clothing dress skirt blouse shirt jeans shoes sneakers sandals heels handbag bag backpack jewellery jewelry sunglasses spectacles lingerie sportswear hijab tudung telekung "
               "baju kurung kebaya abaya kasut beg pakaian fesyen 时尚 服装 衣服 裙 鞋 包包 首饰 眼镜",
    "Finance": "bank banking insurance takaful loan investment invest savings credit creditcard mortgage trading ewallet kewangan insurans pinjaman pelaburan simpanan 银行 保险 投资 理财 贷款 信用卡",
    "Fitness": "fitness gym workout protein whey creatine supplement supplements vitamins yoga pilates running marathon badminton futsal cycling hiking sports exercise senaman sukan kecergasan suplemen "
               "健身 运动 瑜伽 蛋白 保健品 跑步",
    "Food": "food drink drinks beverage restaurant cafe café coffee kopi tea teh snack snacks biscuit biscuits cookies cake chocolate sauce sambal noodles rice juice bakery recipe recipes "
            "jelly agar pudding dessert desserts candy candies sweets gummies chips crisps nuts cereal oats granola bread bun buns pastry pastries icecream yoghurt yogurt milk cheese honey jam seasoning spice spices "
            "rendang satay chicken seafood frozen instant flavour flavours flavor flavors taste tasty meal meals boba soda "
            "makanan minuman restoran kek masakan kuih jeli puding gula-gula kerepek roti aiskrim susu keju madu rempah perisa lauk bihun mee ayam ikan "
            "美食 餐厅 咖啡 奶茶 零食 饮料 茶 蛋糕 火锅 果冻 布丁 甜品 糖果 薯片 坚果 面包 冰淇淋 酸奶 牛奶 蜂蜜 果酱 口味 调味 即食 好吃",
    "Gaming": "game games gaming gamer esports console playstation nintendo permainan 游戏 电竞",
    "Home and living": "home furniture mattress sofa pillow pillows bedsheet bedsheets curtain curtains lamp lamps kitchen cookware fryer airfryer blender fridge aircond appliance appliances vacuum mop laundry cleaning "
                       "detergent decor rumah perabot tilam bantal tuala lampu langsir dapur pencuci hiasan 家居 家具 床垫 枕头 窗帘 厨房 家电 空气炸锅 清洁",
    "Lifestyle": "lifestyle gift gifts candle stationery pet pets cat dog hadiah kucing haiwan 生活 礼物 礼盒 宠物",
    "Parenting": "baby babies newborn infant infants mum mums mom moms mother mothers kids children toddler toddlers diaper diapers stroller breastfeeding toy toys pregnancy parents parenting "
                 "bayi ibu anak kanak lampin mainan 宝宝 妈妈 孩子 儿童 亲子 尿布 玩具 婴儿",
    "Tech": "app software phone smartphone tablet laptop gadget gadgets earbuds headphones speaker speakers camera smartwatch charger powerbank bluetooth usb wifi router broadband drone projector printer "
            "telefon peranti aplikasi komputer 手机 电脑 科技 软件 数码 耳机 充电宝 充电器",
    "Travel": "travel hotel hotels resort flight flights airline cruise airport luggage tour tours trip holiday vacation homestay percutian pelancongan hotel penginapan bagasi 旅游 旅行 酒店 机票 度假 民宿 行李",
}

# Two words that mean something else than each of them: a power bank isn't a bank, and ice cream isn't for the face.
TOGETHER = {"power bank": "powerbank", "power banks": "powerbank", "ice cream": "icecream", "ais krim": "aiskrim", "cream cheese": "cheese", "credit card": "creditcard", "body wash": "bodywash", "body lotion": "lotion",
            "air fryer": "fryer", "air conditioner": "aircond", "petroleum jelly": "vaseline", "royal jelly": "supplement", "phone case": "phone", "home workout": "workout", "pet food": "pet", "cat food": "cat", "dog food": "dog",
            "baby food": "baby", "hair clip": "jewellery", "car seat": "car", "nail polish": "nails"}


def niches(product, text, names):
    """The one or two niches (from `names`) that this product and its description talk about most."""
    said, head = ((re.sub(r"\s+", " ", t or "")).lower() for t in (text, product))
    for pair, one in TOGETHER.items():
        said, head = (re.sub(rf"\b{pair}\b", one, t) for t in (said, head))
    points = {}
    for name in names:
        for word in dict.fromkeys(NICHES.get(name, "").split()):
            find = re.compile(rf"\b{re.escape(word)}\b" if word.isascii() or word == "café" else re.escape(word))
            points[name] = points.get(name, 0) + 2 * bool(find.search(head)) + bool(find.search(said))
    best = sorted((n for n in points if points[n]), key=lambda n: -points[n])[:2]
    return [n for n in best if points[n] * 2 >= points[best[0]] and (n == best[0] or points[n] > 1)]


# The drawing that stands for a campaign in lists (static/img/art/post-1 to post-12, made by design/art), by words in the product's name. The first one wins a tie.
PICTURES = {
    11: "lip lips lipstick makeup mascara blush eyeliner foundation gincu solekan 口红 彩妆 唇",
    2: "serum sunscreen skincare skin cream lotion oil balm toner cleanser cleansing moisturiser moisturizer perfume shampoo soap spa pelembap sabun 精华 防晒 面霜 护肤 香水 洗发",
    12: "shoe shoes sneaker sneakers running gym fitness yoga sport sports kasut sukan 鞋 运动 健身",
    3: "hijab tudung dress shirt jeans sunglasses glasses fashion clothes bag handbag baju kurung pakaian 衣服 时尚 眼镜 包包",
    5: "kuih cake cakes cookie cookies biscuit biscuits chocolate bakery bread pastry dessert candy kek roti 蛋糕 饼干 巧克力 面包 甜品 糖果",
    8: "durian fruit fruits mango musang jelly buah 榴莲 水果 果冻",
    6: "boba juice drink drinks smoothie soda milk minuman 奶茶 饮料 果汁",
    1: "coffee kopi tea teh latte milo 咖啡 茶",
    9: "noodle noodles ramen mee rice sambal sauce snack snacks restaurant cafe food makanan 面 火锅 美食 餐厅 零食",
    10: "earbuds headphones speaker music app phone smartphone laptop gadget camera game games gaming telefon 耳机 手机 游戏 软件",
    4: "box gift gifts hamper parcel subscription hadiah 礼盒 礼物",
    7: "flower flowers raya deepavali festive travel hotel resort holiday trip homestay garden bunga cuti 花 旅游 酒店 旅行",
}
TOPICS = {"Beauty": 2, "Fashion": 3, "Fitness": 12, "Food": 9, "Travel": 7, "Tech": 10, "Gaming": 10}


def picture(product, topics=()):
    """Which drawing stands for a product. A parcel when nothing says."""
    said = (product or "").lower()
    points = {n: sum(bool(re.search(rf"\b{re.escape(w)}\b" if w.isascii() else re.escape(w), said)) for w in words.split()) for n, words in PICTURES.items()}
    best = max(points, key=lambda n: points[n])
    return best if points[best] else next((TOPICS[t] for t in topics if t in TOPICS), 4)


# Drawings that go together, for a pile of a campaign's posts.
SETS = ((1, 6, 9, 5, 8, 10, 4, 7), (2, 11, 3, 10, 7, 4), (12, 3, 10, 4, 7, 11), (10, 4, 3, 7, 12))


def pile(first, count):
    """`count` drawings for a campaign's posts, its own picture first and nothing out of place: no durian for a serum."""
    kin = next((s for s in SETS if first in s), SETS[-1])
    row = [first] + [n for n in kin if n != first]
    return [row[i % len(row)] for i in range(count)]


# ------------------------------------------------------------ what a creator has to know before saying yes, and what they don't read until then

TOUCHY = {
    "alcohol": "alcohol alcoholic beer beers wine wines whisky whiskey vodka gin soju sake champagne cocktail cocktails liquor brewery arak bir wain 酒 啤酒 红酒 威士忌 烧酒 清酒",
    "nothalal": "pork bacon ham lard babi non-halal nonhalal 'not halal' 'tidak halal' 'bak kut teh' 'char siu' 'siew yoke' 猪肉 非清真 烧肉 叉烧 肉骨茶",
    "slimming": "slimming 'weight loss' 'lose weight' 'fat burner' 'fat burning' 'diet pill' 'diet pills' detox supplement supplements kurus pelangsing suplemen 'turun berat' 减肥 瘦身 保健品 排毒",
    "medicine": "medicine medicines medication clinic clinics botox filler fillers aesthetics dental dentist vaccine surgery treatment treatments ubat klinik suntikan pembedahan 药 诊所 医美 疫苗 手术 牙科",
    "money": "loan loans financing crypto bitcoin forex cfd stocks investing investment investments trading 'buy now pay later' bnpl pinjaman pelaburan saham 贷款 投资 加密货币 外汇 股票",
    "belief": "church mosque temple religious religion prayer election elections 'political party' politics politician pilihanraya 'pilihan raya' politik agama 宗教 政治 选举 教会",
}


_WITHOUT = re.compile(r"\b(?:no|without|zero|free of|free from|0\s?%|contains no|tanpa|bebas|tiada)[\s-]+(?!halal)[\w-]+(?:\s+(?:or|and|atau|dan)\s+(?:no\s+)?[\w-]+)?|\b[\w-]+[\s-]free\b|(?:不含|无)[\u4e00-\u9fff]{1,4}")


def _listed(words):
    """Words and 'groups of words' from one line."""
    return [a or b for a, b in re.findall(r"'([^']+)'|(\S+)", words)]


def touchy(text):
    """What a brief says that not every creator promotes: ['alcohol', ...]. 'No alcohol' and 'alcohol-free' don't count."""
    said = _WITHOUT.sub(" ", (text or "").lower())
    return [code for code, words in TOUCHY.items() if any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])" if w.isascii() else re.escape(w), said) for w in _listed(words))]


GAP = "•••"
# Ways to reach somebody outside InstaKOL.
CONTACT = [re.compile(found, re.I) for found in (
    r"[\w.+-]+(?:@|\s@\s|\s?(?:\(at\)|\[at\])\s?)[\w-]+(?:(?:\.|\s\.\s|\s?(?:\(dot\)|\[dot\])\s?)[a-z]{2,})+",  # but "tag @lumi.my" is no email
    r"(?:https?://)?(?:www\.)?(?:wa\.me|(?:api|chat|web)\.whatsapp\.com|t\.me|telegram\.me|line\.me|m\.me|ig\.me|signal\.me|u\.wechat\.com)(?:/\S*)?",
    r"(?<!\d)(?:\+?6\s?)?0\s?1\d[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)",       # 012-345 6789, +6012 345 6789
    r"(?<!\d)(?:\+?6\s?)?0[3-9][\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)",            # 03-1234 5678
    r"\+\d{1,3}(?:[\s().-]{0,2}\d){7,12}(?!\d)", r"(?<!\d)\+?60\s?1\d[\s.-]?\d{3,4}[\s.-]?\d{3,4}(?!\d)",
    r"(?<!\d)0(?:[\s.,-]\d){8,10}(?!\d)",                                      # 0 1 2 3 ...
)]


def contact(text, known=""):
    """The first way to reach somebody in it, or nothing. One that stands in `known` too (what a brand wants in every post) doesn't count."""
    return next((found[0] for pattern in CONTACT for found in pattern.finditer(text or "") if not _stands_in(found[0], known)), "")


def _stands_in(found, known):
    if not known:
        return False
    digits = re.sub(r"\D", "", found)
    return re.sub(r"\W", "", digits[-8:] if len(digits) >= 9 else found.lower()) in re.sub(r"\D" if len(digits) >= 9 else r"\W", "", known.lower())


def no_contact(text, known=""):
    """The words without ways to reach somebody outside."""
    for pattern in CONTACT:
        text = pattern.sub(lambda found: found[0] if _stands_in(found[0], known) else GAP, text)
    return text


_FIRM = re.compile(r"\b(?:sdn|bhd|berhad|enterprises?|trading|plt|holdings?|group|malaysia|co|ltd|inc|asia|global)\b\.?|\(\s*m\s*\)", re.I)
_PLAIN = set("""the new and for with your our pack size set free all day one two best mini max pro plus kit box bottle original natural organic premium special edition limited night morning cream lotion
    toner mask masks oil gel foam wash cleanser soap shampoo conditioner balm spray powder lipstick mascara perfume sunscreen sun lip eye face body hair hand foot skin tea coffee milk drink drinks juice water snack
    snacks bread cake cookies rice noodles sauce chocolate ice bar bars meal meals burger pizza chicken bag bags shoes shirt dress jacket watch phone case cable charger speaker fan lamp chair table bed pillow towel
    app course class service plan card hotel room trip tour ticket car tyre bike cold brew sheet""".split())
_SIZE = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:ml|l|g|gm|kg|mg|oz|cm|mm|inch|pcs|packs?|pieces|sachets|tablets|capsules|x|%)(?!\w)", re.I)
_NAMES = {"milo", "nintendo", "playstation"}  # in the lists above, but somebody's name all the same


def nameless(text, names, product="", tags=()):
    """A brand's own words without its name, its product's, links, handles and hashtags. What the product is stays: a serum is still a serum.
    `tags`: the handles it wants in its posts. Somebody who tags @lumi.my is Lumi."""
    out = re.sub(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|my|net|co|shop|store)(?:\.my)?(?:/\S*)?\b|[@#][\w.]+", GAP, text or "", flags=re.I)
    usual = _PLAIN | {w for line in [*NICHES.values(), *PICTURES.values()] for w in line.split()} - _NAMES
    said = [product or "", re.sub(r"\S*\d\S*", " ", product or "")]  # 'Glow Serum 30ml', and 'Glow Serum'
    bare = [_SIZE.sub(" ", name) for name in said]  # 'Night cream 50ml' says what it is, not whose. 'Phone 17' does
    said = [name for name, left in zip(said, bare) if re.search(r"\d", left) or any(w.lower() not in usual for w in re.findall(r"[^\W\d_]+", left))]
    whole = {" ".join(n.split()) for name in [*names, *said] for n in (name or "", _FIRM.sub(" ", name or "")) if len(n.strip()) > 2}
    for name in sorted(whole, key=len, reverse=True):
        plain = all(w.lower() in usual for w in re.findall(r"[^\W\d_]+", name))  # a company called Skin: 'Skin' goes, 'dull skin' stays
        out = re.sub(re.escape(name).replace(r"\ ", r"\s+"), GAP, out, flags=0 if plain else re.I)
    for word in {w for name in whole for w in re.findall(r"[^\W\d_]{3,}", name)}:
        if word.lower() not in usual:  # only written like a name: 'Glow' goes, 'makes your skin glow' stays
            out = re.sub(rf"\b{re.escape(word)}\b", GAP, out)
    for word in {w.lower() for tag in tags for w in re.findall(r"[^\W\d_]{3,}", tag.lstrip("@").split(".")[0])} - usual:
        out = re.sub(rf"\b(?:{re.escape(word.capitalize())}|{re.escape(word.upper())})\b", GAP, out)
    return re.sub(rf"{GAP}(?:[\s'’s]*{GAP})+", GAP, out).strip()


# What people here are called. A Chinese name begins with the family's name, and some Malay ones with a word nobody is called by alone.
FAMILY = set("""ang beh boey chai chan chang cheah chee chen cheng cheong chew chia chiam chiew chin ching choi chong choo chow choy chu chua chuah eng fong foo gan goh gooi hee heng hew ho hong hoo hooi hor
    huang hui kam kang kee khaw kho khong khoo khor koay koh kok kong koo kuan kuek kwan kwok kwong lai lam lau law lee leong leow lew li liang liew lim lin ling liow liu lo loh loi loke loo looi low lu lui
    lum lye mah mak mok moo moy neo ng ngu ong ooi oon pang pau phang phoon phua poh pong poon pua quah quek saw seah see seow sia siah siew sim sin siow siu soh song soo soon soong su tai tam tan tang tay
    tee teh teng teo teoh tham thong tiew ting tiong toh tong tung voon wang wee wong woo woon wu xu yang yap yau yee yeo yeoh yew yin yip yong yow yu zhang zhao zheng zhou zhu""".split())
PAIRED = set("""muhammad muhamad mohammad mohamad mohammed mohamed mohd muhd md nur nurul noor nor siti ahmad abdul abd abu wan nik syed sharifah syarifah tengku megat raja che ku sri dr dato datuk datin puan cik encik
    mr mrs ms""".split())


def first_name(name):
    """How to greet somebody: Mei Yi for Lim Mei Yi, Siti Nabila for Siti Nabila Yusof, Chloe for Chloe Tan."""
    parts = (name or "").split("|")[0].replace(",", " ").split()
    while len(parts) > 1 and len(parts[0].rstrip(".")) == 1:  # S. Kumar
        parts = parts[1:]
    if len(parts) < 2:
        return parts[0] if parts else ""
    first, second = (word.lower().strip(".'’") for word in parts[:2])
    if first in PAIRED:
        return " ".join(parts[:2])
    if first in FAMILY and (len(parts) > 2 or second not in FAMILY or first not in ("lee", "lin", "ling")):  # Lee Tan is a Lee
        return " ".join(parts[1:3])
    return parts[0]

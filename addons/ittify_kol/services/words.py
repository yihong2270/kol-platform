"""What a brief is about, by the words in it. Only used when Claude isn't connected or can't answer, so a coffee doesn't get beauty creators."""
import re

NICHES = {
    "Automotive": "car cars motorcycle motorbike tyre tyres tire engine petrol workshop ev kereta motosikal tayar bengkel minyak 汽车 轮胎 摩托 电动车",
    "Beauty": "beauty skincare skin serum makeup cosmetic cosmetics lipstick sunscreen moisturiser moisturizer cleanser toner mascara perfume fragrance shampoo facial acne spa "
              "kecantikan kulit solekan gincu rambut pewangi jerawat 护肤 美妆 彩妆 口红 精华 面膜 防晒 香水 美容 洗发",
    "Fashion": "fashion clothes clothing dress shirt jeans shoes sneakers handbag bag jewellery jewelry hijab tudung baju kurung kasut beg pakaian fesyen 时尚 服装 衣服 鞋 包包 首饰",
    "Finance": "bank banking insurance takaful loan investment invest savings credit trading ewallet kewangan insurans pinjaman pelaburan simpanan 银行 保险 投资 理财 贷款",
    "Fitness": "fitness gym workout protein supplement supplements yoga pilates running sports exercise senaman sukan kecergasan suplemen 健身 运动 瑜伽 蛋白 保健品",
    "Food": "food drink drinks beverage restaurant cafe café coffee kopi tea teh snack snacks biscuit biscuits cookies cake chocolate sauce sambal noodles rice juice bakery recipe "
            "makanan minuman restoran kek masakan kuih 美食 餐厅 咖啡 奶茶 零食 饮料 茶 蛋糕 火锅",
    "Gaming": "game games gaming gamer esports console playstation nintendo permainan 游戏 电竞",
    "Home and living": "home furniture mattress sofa kitchen cookware appliance appliances vacuum cleaning detergent decor rumah perabot tilam dapur pencuci hiasan 家居 家具 床垫 厨房 家电 清洁",
    "Lifestyle": "lifestyle gift gifts candle stationery pet pets cat dog hadiah kucing haiwan 生活 礼物 礼盒 宠物",
    "Parenting": "baby babies newborn mum mums mom moms mother mothers kids children toddler diaper diapers pregnancy parents parenting bayi ibu anak kanak lampin 宝宝 妈妈 孩子 儿童 亲子 尿布",
    "Tech": "app software phone smartphone laptop gadget gadgets earbuds headphones camera smartwatch charger telefon peranti aplikasi komputer 手机 电脑 科技 软件 数码 耳机",
    "Travel": "travel hotel hotels resort flight flights airline tour tours trip holiday vacation homestay percutian pelancongan hotel penginapan 旅游 旅行 酒店 机票 度假 民宿",
}


def niches(product, text, names):
    """The one or two niches (from `names`) that this product and its description talk about most."""
    said, head = (text or "").lower(), (product or "").lower()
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
    5: "kuih cake cakes cookie cookies biscuit biscuits chocolate bakery kek 蛋糕 饼干 巧克力",
    8: "durian fruit fruits mango musang buah 榴莲 水果",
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

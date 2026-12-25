#!/usr/bin/env python3
"""Does an old brief end up in the right places of the form, without Claude? No Odoo, no key and no network needed:

    python3 scripts/brief_test.py

Creators read the description after their yes, so what the brand pays and how to reach somebody may never stay in it.
"""
import importlib.util
import os
import re
import sys
import types
from datetime import date

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addons", "ittify_kol", "services")
package = types.ModuleType("services")
package.__path__ = [HERE]
sys.modules["services"] = package
for name in ("words", "pasted", "links", "roster_csv"):
    spec = importlib.util.spec_from_file_location(f"services.{name}", os.path.join(HERE, f"{name}.py"))
    sys.modules[f"services.{name}"] = module = importlib.util.module_from_spec(spec)
    setattr(package, name, module)
    spec.loader.exec_module(module)
words, pasted, amounts = (sys.modules[f"services.{name}"] for name in ("words", "pasted", "roster_csv"))
TODAY, bad = date(2026, 12, 24), []


def check(what, good, seen=""):
    print(("  ok  " if good else "  BAD ") + what + ("" if good else f": {seen}"))
    if not good:
        bad.append(what)


def reads(what, text, **wanted):
    """Every field in `wanted` is exactly that ("" is: not found). A field that ends in _has only needs those words."""
    got = pasted.sort(text, TODAY)
    wrong = {k: got.get(k.removesuffix("_has"), "") for k, v in wanted.items() if (v not in got.get(k.removesuffix("_has"), "") if k.endswith("_has") else (got.get(k) or "") != v)}
    check(what, not wrong, wrong)
    said = got.get("description", "")
    check("  nothing creators shouldn't read", not words.contact(said) and not re.search(r"budget|bajet|belanjawan|预算", said, re.I), said)
    return got


print("Labels")
reads("several on one line", """Campaign brief: Lumi Vitamin C Glow Serum, 30 ml, RM 69.
Launching 18 January in Watsons and Guardian, and on shopee.com.my/lumi
Who: women 20 to 35 in Klang Valley with dull skin after Raya.
Must: show the dropper and the texture, tag @lumi.my and #GlowWithLumi, say it's for morning use.
Don't: no before and after pictures, no medical claims.
Platforms: TikTok and Instagram. Language: Malay and English. Budget RM 12,000.""",
      product="Lumi Vitamin C Glow Serum, 30 ml", budget=12000.0, platforms=["tiktok", "instagram"], languages=["English", "Malay"], start_date="", must_do_has="tag @lumi.my and #GlowWithLumi",
      must_not="No before and after pictures, no medical claims.", description="Launching 18 January in Watsons and Guardian, and on shopee.com.my/lumi\nWho: women 20 to 35 in Klang Valley with dull skin after Raya.")
reads("headings with a list below", """**CAMPAIGN BRIEF**

**Client:** Zelora
**Product:** Zelora Barrier Cream 50g
**Objective:** Drive sales on Shopee

**About**
A ceramide cream for dry, sensitive skin. Fragrance free.

**DO'S**
- Show the texture on the back of your hand
- CTA: link in bio
- Use #ZeloraRepair and @zelora.my

**DON'TS**
- Don't compare with other brands
- No filters

**Deliverables:** 1 x TikTok video (30-60s), 2 IG Stories
**Timeline:** 15 - 31 January 2027
**Budget:** RM15k (RM 500 per creator)
**Competitors:** Cetaphil, CeraVe
**Contact:** Farah, 012-345 6789, farah@zelora.my""",
      product="Zelora Barrier Cream 50g", brand="Zelora", objective="traffic", budget=15000.0, start_date="2027-01-15", end_date="2027-01-31", avoid="Cetaphil, CeraVe", platforms=["tiktok", "instagram"],
      must_do="Show the texture on the back of your hand\nCTA: link in bio\nUse #ZeloraRepair and @zelora.my", must_not="Don't compare with other brands\nNo filters", description_has="ceramide cream")
reads("Malay", """Produk: Kopi Gula Apong
Jenama: Kopi Kita
Kopi sejuk dengan gula apong Sarawak, untuk orang yang minum kopi setiap hari.
Wajib:
- sebut RM 5.90 sebotol
- tag @kopikita.my
Jangan: jangan tunjuk jenama kopi lain
Platform: TikTok, FB
Bahasa: BM
Tarikh: 10 Januari hingga 24 Januari
Bajet: RM 8 ribu
Hubungi: 03-7788 9900""",
      product="Kopi Gula Apong", brand="Kopi Kita", budget=8000.0, start_date="2027-01-10", end_date="2027-01-24", platforms=["tiktok", "facebook"], languages=["Malay"],
      must_do="Sebut RM 5.90 sebotol\nTag @kopikita.my", must_not="Jangan tunjuk jenama kopi lain", description="Kopi sejuk dengan gula apong Sarawak, untuk orang yang minum kopi setiap hari.")
reads("Chinese", """品牌：好茶
产品：桂花乌龙冷泡茶
介绍：无糖冷泡茶，适合上班族，7-11有卖。
必须：拍开瓶的声音，带话题 #好茶时间
不要：不要出现其他饮料
平台：小红书、TikTok
语言：中文
时间：1月18日至1月31日
预算：1.2万
联系人：阿明 +60 12-345 6789""",
      product="桂花乌龙冷泡茶", brand="好茶", budget=12000.0, start_date="2027-01-18", end_date="2027-01-31", platforms=["tiktok", "xhs"], languages=["Chinese"], must_do="拍开瓶的声音，带话题 #好茶时间",
      must_not="不要出现其他饮料", description="无糖冷泡茶，适合上班族，7-11有卖。")
reads("numbered", """1. Product: Sejuk Aircond Service
2. Target: homeowners in JB
3. Must mention: call 07-123 4567 to book
4. Avoid: showing prices
5. Go live: 5/1/2027 - 20/1/2027
6. Budget: RM 5,000.00
7. Goal: bookings and website visits""",
      product="Sejuk Aircond Service", description="Target: homeowners in JB", must_do="Call 07-123 4567 to book", must_not="Showing prices", start_date="2027-01-05", end_date="2027-01-20", budget=5000.0, objective="traffic")
reads("one bullet each", "- Product: Lumi Lip Oil\n- Must: show six shades\n- Avoid: filters\n- Key message: shine without stickiness\n- Budget - RM 9k",
      product="Lumi Lip Oil", must_do="Show six shades", must_not="Filters", description="- Key message: shine without stickiness", budget=9000.0)
reads("out of slides, where the bullets got lost", """Campaign Name
Raya Glow 2027
Product
Lumi Raya Set
Campaign Period
1 Feb - 14 Feb 2027
Must include
Mention free shipping
Show the box being opened
Must not
Mention other skincare brands

Budget
RM 30,000
Key message: a gift you can also keep""",
      product="Lumi Raya Set", start_date="2027-02-01", end_date="2027-02-14", must_do="Mention free shipping\nShow the box being opened", must_not="Mention other skincare brands", budget=30000.0, description_has="a gift you can also keep")
reads("cells of a table", "Product\tLumi Lip Oil\nTarget\tteens in KL who like gloss\nBudget\tRM 7,500\nPlatform\tXHS / IG\nPosting date\t3 Feb to 9 Feb\nMust have\t#LumiLips",
      product="Lumi Lip Oil", description="Target: teens in KL who like gloss", budget=7500.0, platforms=["instagram", "xhs"], start_date="2027-02-03", end_date="2027-02-09", must_do="#LumiLips")

print("Without labels")
reads("a chat message", """Hi team, need help with this one
Lumi Lip Oil launching soon, 6 shades, RM39 each at Watsons.
Want girls 18-25 who do makeup. budget around 10k. Prefer TikTok, can also IG.
WhatsApp me 0123456789 if need samples""",
      product="", budget=10000.0, platforms=["tiktok", "instagram"], description="Lumi Lip Oil launching soon, 6 shades, RM39 each at Watsons.\nWant girls 18-25 who do makeup. Prefer TikTok, can also IG.")
reads("a short first line is the product", "Kopi Gula Apong\nCold brew with Sarawak palm sugar, for people who buy coffee every day.", product="Kopi Gula Apong", description="Cold brew with Sarawak palm sugar, for people who buy coffee every day.")
reads("Chinese without spaces", "新品上市！我们的桂花茶无糖。预算RM15000。想找小红书博主。联系电话012-3456789。", budget=15000.0, platforms=["xhs"], description="新品上市！我们的桂花茶无糖。想找小红书博主。")
check("nothing is nothing", pasted.sort("", TODAY) == {} and pasted.sort("\n \n", TODAY) == {})

print("Money, dates and links")
for text, money in (("RM 12,000", 12000), ("12k", 12000), ("RM10,000 - RM15,000", 10000), ("RM 10 - 15k", 15000), ("5 creators, RM 10,000 in all", 10000), ("RM 500 per creator", 0), ("RM 800/video", 0), ("1.2万", 12000), ("8 ribu", 8000), ("to be confirmed", 0), ("RM 1 juta", 1_000_000)):
    check(f"{text} is {money}", pasted.budget(text) == money, pasted.budget(text))
for text, days in (("18 Jan", ("2027-01-18", None)), ("Jan 18 - 31", ("2027-01-18", "2027-01-31")), ("28th December to 3rd January", ("2026-12-28", "2027-01-03")), ("2027-02-01 until 2027-02-14", ("2027-02-01", "2027-02-14")),
                   ("3/2 - 9/2", ("2027-02-03", "2027-02-09")), ("20hb Mac 2027", ("2027-03-20", None)), ("25 December", (None, None)), ("31 February", (None, None)), ("2019-01-01", (None, None)), ("2月1日-14日", ("2027-02-01", "2027-02-14")), ("next month", (None, None))):
    got = tuple(d and d.isoformat() for d in pasted.dates(text, TODAY))
    check(f"{text} is {days}", got == days, got)
for text, link in (("See www.apong.my", "www.apong.my"), ("on shopee.com.my/lumi.", "shopee.com.my/lumi"), ("https://lumi.my/serum?x=1, now", "https://lumi.my/serum?x=1"), ("write to farah@lumi.my or tag @lumi.my", ""), ("RM 5.90 a bottle", "")):
    check(f"{text!r} has {link or 'no link'}", pasted.link(text) == link, pasted.link(text))
check("a very long one takes no time", pasted.sort("a-" * 6000 + "\n" + "1. " * 4000, TODAY) is not None)

print("Ways to reach somebody")
for text in ("012-345 6789", "+60 12 345 6789", "farah@lumi.my", "farah @ lumi . my", "farah(at)lumi(dot)com(dot)my", "farah.lee+kol@mail.lumi.com.my", "wa.me/60123456789", "03-7788 9900"):
    check(f"{text} is one", words.contact(f"Call {text} now") and words.GAP in words.no_contact(f"Call {text} now"), words.contact(text))
check("one the brand wants in every post stays", not words.contact("add 012-3456789 to the caption", "Say: order at +6012-345 6789") and words.no_contact("add 012-3456789, or 019-8765432", "order at 012 345 6789") == f"add 012-3456789, or {words.GAP}",
      words.no_contact("add 012-3456789, or 019-8765432", "order at 012 345 6789"))
for text in ("tag @lumi.my", "tag @lumi.my, @zelora.my and #ad", "We are @ home. Then we go", "RM 12,000", "18-01-2027 at 10:30", "50450 Kuala Lumpur", "1,000,000 views"):
    check(f"{text} isn't", not words.contact(text), words.contact(text))

print("Numbers the way people type them")
for text, meant in (("RM 1,500", 1500), ("rm1500.50", 1500.5), ("1 200", 1200), ("RM 1\u00a0200.50", 1200.5), ("12.5k", 12500), ("1.2M", 1_200_000), ("1.2万", 12000), ("3.4w", 34000), ("15 ribu", 15000), ("2 juta", 2_000_000), ("800 ringgit", 800), ("800令吉", 800),
                    ("10k+", 10000), ("4.2%", 4.2), ("0", 0), ("-5", -5), ("", None), ("abc", None), ("2,45O", None), ("800-1000", None), ("nan", None), ("inf", None), ("9" * 400, None)):
    check(f"{text[:20]!r} is {meant}", amounts.typed(text) == meant and amounts.number(text) == (meant or 0), amounts.typed(text))
check("a form hears which one it couldn't read", amounts.unread({"fee_1": "1,200", "fee_2": " 12OO ", "note": "abc"}, "fee_") == "12OO" and not amounts.unread({"fee_1": "", "fee_2": "0", "note": "abc"}, "fee_") and amounts.unread({"fee_1": "-5"}, "fee_"))

print("\nAll good." if not bad else f"\n{len(bad)} failed: " + "; ".join(bad))
sys.exit(bool(bad))

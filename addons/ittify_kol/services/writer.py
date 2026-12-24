"""Scripts creators can start from, in English, Malay and Chinese: what to show first, what comes next and how it ends, for whatever is made and however long it is.

No Claude and no database here. With a key, `ai.write_script` writes real ones; this is what stands there without, and what everything falls back on. A script is plain text people can
change: paragraphs with an empty line between them, each with its moment ("0 to 3 s") on the first line.
"""
import re

LANGS = ("en_US", "ms_MY", "zh_CN")
SHORT, PHOTOS = ("tiktok", "reel", "short", "any", "facebook"), ("p1", "p3", "p6")

# Every line in this order: English, Malay, Chinese. {p} is the product
WHEN = {
    "s15": (("0 to 3 s", "3 to 20 s", "20 to 30 s"), ("Saat 0 hingga 3", "Saat 3 hingga 20", "Saat 20 hingga 30"), ("0 到 3 秒", "3 到 20 秒", "20 到 30 秒")),
    "s30": (("0 to 3 s", "3 to 15 s", "15 to 45 s", "45 to 60 s"), ("Saat 0 hingga 3", "Saat 3 hingga 15", "Saat 15 hingga 45", "Saat 45 hingga 60"), ("0 到 3 秒", "3 到 15 秒", "15 到 45 秒", "45 到 60 秒")),
    "s60": (("0 to 5 s", "5 to 30 s", "30 s to 2 min", "Last 20 s"), ("Saat 0 hingga 5", "Saat 5 hingga 30", "Saat 30 hingga minit 2", "20 saat terakhir"), ("0 到 5 秒", "5 到 30 秒", "30 秒到 2 分钟", "最后 20 秒")),
    "story": (("Story 1", "Story 2", "Story 3"),) * 3,
    "p1": (("The photo", "The words"), ("Gambarnya", "Kata-katanya"), ("照片", "文字")),
    "p3": (("Photo 1", "The next ones", "Last photo"), ("Gambar 1", "Gambar seterusnya", "Gambar terakhir"), ("第一张", "中间几张", "最后一张")),
    "note": (("Cover", "Title", "Text", "Last line"), ("Muka depan", "Tajuk", "Teks", "Baris terakhir"), ("封面", "标题", "正文", "最后一句")),
    "live": (("Before", "First 10 min", "Every 15 min", "In between", "Last 10 min"), ("Sebelum mula", "10 minit pertama", "Setiap 15 minit", "Di antaranya", "10 minit terakhir"), ("开播前", "前 10 分钟", "每隔 15 分钟", "中间", "最后 10 分钟")),
    "long": (("First 15 s", "First minute", "The middle", "To be fair", "Last 30 s"), ("15 saat pertama", "Minit pertama", "Bahagian tengah", "Sejujurnya", "30 saat terakhir"), ("前 15 秒", "第一分钟", "中段", "说句公道话", "最后 30 秒")),
}
HOOKS = {
    "": (("Say the problem in one line, to the camera, before anything else.", "Show the end result first, for one second. Then go back to the start.", "Ask what people always ask you about this, and answer it."),
         ("Sebut masalahnya dalam satu ayat, pandang kamera, sebelum apa-apa lagi.", "Tunjuk hasil akhir dulu, satu saat sahaja. Kemudian kembali ke permulaan.", "Tanya soalan yang orang selalu tanya anda tentang ini, dan jawab."),
         ("一开口就对着镜头，用一句话说出问题。", "先给一秒最后的效果，再回到开头。", "问一个大家最常问你的问题，然后回答它。")),
    "Beauty": (("Your bare skin, close up, in daylight. No filter.", "Hold it next to what you used before, and say which one is staying."), ("Kulit anda tanpa mekap, dekat, dalam cahaya siang. Tanpa penapis.", "Letak di sebelah produk lama anda, dan beritahu yang mana akan kekal."),
               ("素颜近镜头，自然光，不开滤镜。", "把它和你以前用的放在一起，说说你会留下哪一个。")),
    "Food": (("The first bite or sip, before any words. Keep the sound on.", "Say what it tastes like in three words, then show why."), ("Gigitan atau teguk pertama, sebelum apa-apa kata. Kekalkan bunyinya.", "Sebut rasanya dalam tiga perkataan, kemudian tunjuk sebabnya."),
             ("先来第一口，什么都不说，保留原声。", "用三个词说出味道，再让大家看为什么。")),
    "Fashion": (("Walk into the frame already wearing it.", "The same piece on three different days, one second each."), ("Masuk ke dalam bingkai dengan sudah memakainya.", "Pakaian yang sama pada tiga hari berbeza, satu saat setiap satu."), ("穿好了直接走进镜头。", "同一件穿三天，每天一秒。")),
    "Parenting": (("The moment every parent knows: the mess, the crying, the clock at three in the morning.", "Say the one thing you wish someone had told you before the baby came."),
                  ("Detik yang setiap ibu bapa kenal: sepah, tangisan, jam tiga pagi.", "Sebut satu perkara yang anda harap ada orang beritahu sebelum bayi lahir."), ("每个爸妈都懂的那一刻：一地狼藉、哭声、凌晨三点。", "说一件你希望生宝宝前就有人告诉你的事。")),
    "Tech": (("The thing it does, happening. No unboxing yet.", "Say what you got tired of doing by hand."), ("Tunjuk terus apa yang ia boleh buat. Jangan buka kotak dulu.", "Sebut kerja yang anda sudah penat buat sendiri."), ("直接让大家看它能做什么，先别开箱。", "说说你懒得再自己动手的那件事。")),
    "Travel": (("The view, or the door opening, with the real sound.", "Say how long it took you to get there."), ("Pemandangan, atau pintu yang dibuka, dengan bunyi sebenar.", "Sebut berapa lama anda ambil untuk sampai ke sana."), ("先给风景，或推开门的那一刻，保留现场声。", "说说从出门到抵达用了多久。")),
    "Home and living": (("The corner before, for one second. Don't tidy up first.", "The dirtiest, loudest or most annoying part of your day at home."), ("Sudut itu sebelum diubah, satu saat. Jangan kemas dulu.", "Bahagian paling kotor, bising atau leceh dalam hari anda di rumah."),
                        ("先给一秒改变前的样子，别先收拾。", "家里最脏、最吵或最烦的那一刻。")),
    "Fitness": (("Halfway through a set, out of breath.", "Say what you couldn't do a month ago, and do it."), ("Di tengah-tengah senaman, masih tercungap.", "Sebut apa yang anda tak boleh buat sebulan lalu, dan buat sekarang."), ("动作做到一半，还在喘气。", "说说一个月前做不到的事，现在做给大家看。")),
    "Finance": (("A bill or a payslip on the table, with the numbers covered.", "Say the money question you were too shy to ask."), ("Sekeping bil atau slip gaji di atas meja, dengan nombornya ditutup.", "Sebut soalan tentang duit yang anda malu nak tanya."), ("桌上一张账单或工资单，把数字遮住。", "说出你一直不好意思问的理财问题。")),
    "Automotive": (("The sound first: the door, the engine, or how quiet it is.", "The drive you do every day, from where you sit."), ("Mula dengan bunyi: pintu, enjin, atau betapa senyapnya.", "Perjalanan harian anda, dari tempat duduk anda."), ("先听声音：关门声、引擎声，或有多安静。", "你每天走的那段路，从你的座位看出去。")),
    "Gaming": (("The best three seconds of play, with the sound up.", "The moment you lost. Then why you went back in."), ("Tiga saat terbaik permainan, dengan bunyi dikuatkan.", "Saat anda kalah. Kemudian kenapa anda main semula."), ("最精彩的三秒操作，声音开大。", "你输掉的那一刻，再说为什么又回去了。")),
    "Lifestyle": (("Your day at its busiest, for one second.", "The thing on your table that people always ask about."), ("Detik paling sibuk dalam hari anda, satu saat.", "Barang di atas meja anda yang orang selalu tanya."), ("一天里最忙的那一秒。", "你桌上大家总会问的那样东西。")),
}
BEFORE = ("What you did before, and what bothered you about it. One or two sentences.", "Apa yang anda buat sebelum ini, dan apa yang mengganggu anda. Satu dua ayat.", "以前你怎么做，哪里让你不满意。一两句就够。")
USE = {
    "": ("Use {p} the way you really would, in one take if you can. Say what it is in your own words.", "Guna {p} seperti biasa anda guna, dalam satu rakaman kalau boleh. Terangkan dengan kata-kata anda sendiri.", "照你平时的习惯用 {p}，最好一镜到底。用自己的话说它是什么。"),
    "Beauty": ("Put {p} on without a cut, so people see the texture. Say how it feels.", "Sapu {p} tanpa potong rakaman, supaya teksturnya nampak. Beritahu rasanya.", "涂上 {p}，中间不剪，让大家看清质地。说说感觉。"),
    "Food": ("Make it or open it, then eat or drink it. Say who you'd share {p} with.", "Sediakan atau buka, kemudian makan atau minum. Sebut dengan siapa anda nak kongsi {p}.", "做好或打开，然后吃喝给大家看。说说你想和谁分享 {p}。"),
    "Fashion": ("Wear {p} with what you already own, two or three ways. Show the fit from the back too.", "Gayakan {p} dengan apa yang anda sudah ada, dua tiga cara. Tunjuk dari belakang juga.", "用 {p} 搭配你已有的，两三种穿法，背面也给大家看看。"),
    "Parenting": ("A normal day with {p}. Nothing staged, and only show your child's face if you usually do.", "Hari biasa dengan {p}. Jangan berlakon, dan tunjuk muka anak hanya kalau anda memang biasa.", "平常的一天，用上 {p}。不用摆拍，平时不露孩子的脸就别露。"),
    "Tech": ("Do one real task with {p}, from start to end. Show the screen.", "Buat satu tugasan sebenar dengan {p}, dari mula sampai habis. Tunjuk skrinnya.", "用 {p} 完成一件真实的事，从头到尾，让大家看到屏幕。"),
    "Travel": ("Three things you did there, in order. Say which one you'd go back for.", "Tiga perkara yang anda buat di sana, ikut turutan. Sebut yang mana buat anda nak datang lagi.", "在那里做的三件事，按顺序来。说说哪一件让你想再去。"),
    "Home and living": ("Use {p} on the real thing, then show the same corner after.", "Guna {p} pada keadaan sebenar, kemudian tunjuk sudut yang sama selepas itu.", "用 {p} 对付真实的情况，再拍同一个角落之后的样子。"),
    "Fitness": ("Where {p} fits in your training: before, during or after. Say only what you feel yourself.", "Di mana {p} dalam latihan anda: sebelum, semasa atau selepas. Sebut hanya apa yang anda sendiri rasa.", "{p} 在你训练的哪个环节：之前、当中还是之后。只说你自己的感受。"),
    "Finance": ("How {p} works, in three steps, on your own phone. Cover your numbers, and promise nobody a result.", "Cara {p} berfungsi dalam tiga langkah, di telefon anda sendiri. Tutup nombor anda, dan jangan janjikan hasil.", "用自己的手机，三步说明 {p} 怎么用。遮住你的数字，也别向任何人保证结果。"),
    "Automotive": ("{p} on a road you know. Film while you're parked, or let someone else hold the camera.", "{p} di jalan yang anda biasa. Rakam semasa berhenti, atau minta orang lain pegang kamera.", "在你熟悉的路上试 {p}。停好车再拍，或让别人拿镜头。"),
    "Gaming": ("Play {p} and talk through one decision you made.", "Main {p} dan ceritakan satu keputusan yang anda buat.", "玩 {p}，讲讲你当时做的一个决定。"),
}
CLOSE = {
    "awareness": ("Say who it's for in one sentence, and name {p} once more.", "Sebut ia sesuai untuk siapa dalam satu ayat, dan sebut {p} sekali lagi.", "用一句话说它适合谁，再提一次 {p}。"),
    "engagement": ("End with a question people can answer in a word or two.", "Akhiri dengan soalan yang orang boleh jawab dengan satu dua perkataan.", "结尾问一个一两个字就能回答的问题。"),
    "traffic": ("Say where to get it, and point to where the link is.", "Sebut di mana nak dapatkannya, dan tunjuk di mana pautannya.", "说在哪里买，并指出链接的位置。"),
}
POLL = ("Add a poll or a question sticker.", "Tambah pelekat tinjauan atau soalan.", "加一个投票或提问贴纸。")
STICKER = ("Add the link sticker.", "Tambah pelekat pautan.", "加上链接贴纸。")
COVER = ("The one picture that makes someone stop: you and {p}, in natural light, nothing else in the way.", "Satu gambar yang buat orang berhenti: anda dan {p}, cahaya semula jadi, tanpa benda lain.", "让人停下来的一张：你和 {p}，自然光，画面干净。")
EACH = ("One thing per picture: how you use it, a close-up, what changed.", "Satu perkara setiap gambar: cara guna, gambar dekat, apa yang berubah.", "一张只讲一件事：怎么用、近景、有什么不同。")
LAST = ("The answer to what people will ask: the size, the shade, or where to get it.", "Jawapan kepada apa yang orang akan tanya: saiz, warna, atau di mana nak beli.", "回答大家会问的：尺寸、颜色，或在哪里买。")
NOTE = (("A clear picture with three to six words on it.", "Under 20 characters. Say who it's for, or what changed.", "Three short points from your own use of {p}. One of them is something you'd change."),
        ("Gambar jelas dengan tiga hingga enam perkataan di atasnya.", "Bawah 20 aksara. Sebut untuk siapa, atau apa yang berubah.", "Tiga isi pendek daripada pengalaman anda dengan {p}. Satu daripadanya perkara yang anda nak ubah."),
        ("清晰的封面图，加三到六个字的大字。", "20 字以内，写清楚适合谁，或有什么改变。", "用自己的体验写三点，其中一点说说 {p} 还能改进的地方。"))
WHO = ("Who you are, why you tried {p}, and what people will know by the end.", "Siapa anda, kenapa anda cuba {p}, dan apa yang penonton akan tahu pada akhirnya.", "你是谁、为什么试 {p}、看完能知道什么。")
FAIR = ("What you liked, and one thing you didn't. That's what makes people believe the rest.", "Apa yang anda suka, dan satu yang anda tak suka. Itu yang buat orang percaya yang lain.", "喜欢的地方，再说一个不喜欢的。这样其他的话才可信。")
LIVE = (("Post a short video that says when you go live. Keep {p}, its price and the link within reach.", "Greet people by name as they come in. Say what you'll show, and until when.",
         "Somebody has always just joined: say again what {p} is, show it, and say how to get it.", "Answer what people ask, by name. Use {p} while you talk.", "Say what is left and until when. Thank them, and say when you go live again."),
        ("Siarkan video pendek yang beritahu bila anda akan LIVE. Letak {p}, harganya dan pautannya berdekatan.", "Sapa penonton dengan nama semasa mereka masuk. Beritahu apa yang anda akan tunjuk, dan sampai pukul berapa.",
         "Sentiasa ada orang yang baru masuk: terangkan semula apa itu {p}, tunjuk, dan beritahu cara mendapatkannya.", "Jawab soalan penonton dan sebut nama mereka. Guna {p} sambil bercakap.",
         "Beritahu apa yang masih ada dan sampai bila. Ucapkan terima kasih, dan beritahu bila LIVE seterusnya."),
        ("先发一条短视频预告开播时间。把 {p}、价格和链接放在手边。", "大家进来时叫名字打招呼。说清楚今天展示什么、播到几点。", "总有人刚进来：再说一次 {p} 是什么，展示一遍，再说怎么买。", "点名回答大家的问题，一边聊一边用 {p}。",
         "说还剩多少、到什么时候为止。道谢，再预告下一次直播。"))
BELOW = ("Put the link in the first line of the description.", "Letak pautan pada baris pertama penerangan.", "把链接放在简介的第一行。")
CAPTION = (("Caption", "A week with {p}. What do you want to know?", "Honest answer: would I buy {p} again?", "Save this for when you need it. {p}, from my own use."),
           ("Kapsyen", "Seminggu dengan {p}. Apa yang anda nak tahu?", "Jawapan jujur: akan saya beli {p} lagi?", "Simpan untuk bila perlu. {p}, daripada pengalaman saya sendiri."),
           ("文案", "用了一周 {p}，你想知道什么？", "说实话：我会不会再买 {p}？", "先收藏，用得上的时候再看。{p}，我的真实体验。"))
MUST = ("Don't forget", "Jangan lupa", "别忘了")
AVOID = ("Leave out", "Elakkan", "不要提")


def shape(make, length):
    """Which of the shapes above fits what is made."""
    if make in ("story", "live"):
        return make
    if make == "youtube":
        return "long"
    if make == "note":
        return length if length in WHEN and length.startswith("s") else "note"
    if make == "photo" or length in PHOTOS:
        return "p1" if length == "p1" else "p3"
    return length if length in ("s15", "s30", "s60") else "s30"


def outline(make, length, lang, product, niche="", goal="awareness", must="", avoid="", turn=0, qty=3, idea=""):
    """A script to start from, as text. Every `turn` opens another way. `qty`: how many Stories there are. `idea`: where or when it happens, in somebody's own words."""
    n = LANGS.index(lang) if lang in LANGS else 0
    kind, name = shape(make, length), (product or "").strip()

    def say(line):
        if re.match(r"[一-鿿]", name):  # Chinese words stand next to each other without a space, a name in letters doesn't
            line = re.sub(r" ?\{p\} ?", "{p}", line)
        return line.format(p=name)
    hooks = [*HOOKS.get(niche, ((), (), ()))[n], *HOOKS[""][n]]
    hook, use, close = hooks[turn % len(hooks)], say(USE.get(niche, USE[""])[n]), say(CLOSE.get(goal, CLOSE["awareness"])[n])
    if (idea or "").strip():
        hook = f"{idea.strip().rstrip('.。')}{'。' if n == 2 else '. '}{hook}"
    beats = {
        "s15": [hook, use, close], "s30": [hook, BEFORE[n], use, close], "s60": [hook, BEFORE[n], use, close],
        "story": [f"{hook} {use} {STICKER[n]}"] if qty < 2 else [f"{hook} {POLL[n]}", f"{use} {STICKER[n]}"] if qty == 2 else [f"{hook} {POLL[n]}", use, f"{close} {STICKER[n]}"], "p1": [say(COVER[n]), f"{hook} {close}"], "p3": [say(COVER[n]), EACH[n], LAST[n]],
        "live": [say(line) for line in LIVE[n]],
        "note": [NOTE[n][0], NOTE[n][1], say(NOTE[n][2]), close], "long": [hook, say(WHO[n]), use, FAIR[n], f"{close} {BELOW[n]}"],
    }[kind]
    parts = [f"{when}\n{what}" for when, what in zip(WHEN[kind][n], beats)]
    tags = " ".join(dict.fromkeys(re.findall(r"[@#][\w.]*\w", must or "")))
    if kind not in ("story", "live"):
        parts.append("\n".join(filter(None, [CAPTION[n][0], say(CAPTION[n][1 + turn % 3]), tags])))
    if (must or "").strip():
        parts.append(f"{MUST[n]}\n{' '.join(must.split())[:400]}")
    if (avoid or "").strip():
        parts.append(f"{AVOID[n]}\n{' '.join(avoid.split())[:300]}")
    return "\n\n".join(parts)


def from_claude(said, lang):
    """What Claude wrote, in the same plain text."""
    n = LANGS.index(lang) if lang in LANGS else 0
    parts = []
    for beat in (said.get("beats") if isinstance(said.get("beats"), list) else [])[:12]:
        if isinstance(beat, dict):
            show, words = " ".join(str(beat.get("show") or "").split())[:500], " ".join(str(beat.get("say") or "").split())[:600]
            if show or words:
                parts.append("\n".join(filter(None, [" ".join(str(beat.get("when") or "").split())[:40], show, f"“{words.strip('“”')}”" if words else ""])))
    caption = str(said.get("caption") or "").strip()[:600]
    if caption and parts:
        parts.append(f"{CAPTION[n][0]}\n{caption}")
    return {"title": " ".join(str(said.get("title") or "").split())[:80], "text": "\n\n".join(parts)}


def parts(text):
    """[(its moment, what happens)] for a page. A paragraph without a short first line has no moment."""
    found = []
    for block in re.split(r"\n\s*\n", (text or "").replace("\r", "").strip()):
        first, _sep, rest = block.strip().partition("\n")
        if rest.strip() and len(first) <= 40:
            found.append((first.strip().rstrip(":："), rest.strip()))
        elif block.strip():
            found.append(("", block.strip()))
    return found

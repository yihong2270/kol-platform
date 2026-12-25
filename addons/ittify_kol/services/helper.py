"""What a question on a job is about, in English, Malay or Chinese. models/helper.py answers it from the record, straight away; what isn't in the record goes to a person."""
import re

LANGS = ("en_US", "ms_MY", "zh_CN")
ASKS = re.compile(r"[?？]|^\s*(?:when|what|which|how|where|who|why|can|could|may|do|does|did|is|are|will|should|any)\b|\b(?:bila|apa|macam ?mana|bagaimana|siapa|boleh|berapa|mana|adakah|perlu ke)\b|"
                  r"什么|怎么|几时|多少|多久|哪|能不能|可不可以|可以吗|要不要|需要吗|吗|呢|是不是|谁", re.I)

# (topic, English, Malay, Chinese). More than two topics in one question is a question for a person.
CREATOR = [
    ("paid_when", r"(?:when|what day|how (?:long|soon|fast)|which day)\b.{0,40}\b(?:paid|pay|payment|money|transfer)|pay ?day|payment (?:date|terms?)", r"(?:bila|berapa lama|hari apa).{0,40}(?:bayar|duit|wang|gaji|payment)|tarikh (?:bayar|pembayaran)",
     r"(?:什么时候|几时|多久|哪天|何时).{0,12}(?:付|钱|款|结算|到账|酬)|付款日|(?:付款|收款|到账).{0,6}(?:什么时候|几时|多久|哪天)"),
    ("paid_how", r"how (?:do|will|would|does|can|are|is)\b.{0,30}\b(?:pay|paid|payment)|bank (?:account|details|transfer)|touch ?.?n.? ?go|\btng\b|\bcash\b|e-?wallet", r"(?:macam ?mana|bagaimana|cara).{0,20}(?:bayar|bayaran)|akaun bank|tunai", r"(?:怎么|如何).{0,6}付|银行|转账|现金|电子钱包"),
    ("paid_much", r"how much|what(?:'s| is) (?:the|my) (?:fee|pay|price|rate|budget)", r"berapa (?:banyak |yang |saya )?(?:bayar|dapat|harga|upah|duit|bayaran)|bayaran berapa", r"多少钱|酬劳多少|(?:费用|价格|报酬)是?多少"),
    ("dates", r"(?:when|what day|which day|what date)\b.{0,40}\b(?:post|upload|publish|go up|go live)|deadline|last day|due date|by when", r"(?:bila|hari apa|tarikh).{0,30}(?:post|pos\b|siar|upload|muat ?naik)|tarikh (?:akhir|tutup)", r"(?:什么时候|几时|哪天|何时).{0,8}(?:发|上传|po\b|post)|截止|最后一天"),
    ("make", r"what (?:do|should|must|would) i (?:make|film|post|create|do)|how many (?:videos?|posts?|reels?|stor(?:y|ies)|photos?)|how long (?:should|must|is|does) .{0,20}(?:video|reel|be)", r"(?:apa|berapa).{0,20}(?:perlu|kena|nak) (?:buat|post|rakam)|berapa (?:video|gambar|saat|minit|reel)", r"(?:拍|做|发)什么|几(?:条|个|支|张)|(?:视频|影片).{0,6}多(?:长|久)|多少秒"),
    ("draft", r"\bdrafts?\b|before (?:i|it) (?:post|goes?)|(?:see|check|approve) it first", r"\bdraf\w*|semak dulu|tengok dulu|luluskan", r"草稿|初稿|先(?:给|让|审|看)|审核"),
    ("who", r"(?:who|which|what)(?:'s| is| are)? .{0,12}(?:brand|company|client|it for|this for)", r"jenama (?:apa|mana)|(?:siapa|apa).{0,12}(?:jenama|syarikat|client|klien)", r"(?:什么|哪个|哪家|谁的?).{0,4}(?:品牌|牌子|公司|客户)"),
    ("results", r"insights?|screenshots?|analytics|(?:my|the) (?:results|numbers|stats)", r"tangkap(?:an)? ?(?:skrin|layar)|screenshot|statistik|insight", r"截图|数据|后台"),
    ("ads", r"\bads?\b|\bboost(?:ed|ing)?\b|spark|whitelist\w*|partnership ad", r"\biklan\b|boost", r"广告|投放|投流|加热"),
    ("quiet", r"competitors?|other brands?|exclusiv\w+|same (?:kind|type) of (?:brand|product)", r"pesaing|jenama lain|eksklusif", r"竞品|竞争|其他(?:品牌|牌子)|独家|排他"),
    ("stay", r"(?:how long|when can i).{0,40}(?:stay|keep|delete|remove|take (?:it )?down|archive|leave)|(?:delete|remove|archive) (?:it|the post|my post)", r"(?:berapa lama|bila boleh).{0,30}(?:kekal|simpan|padam|buang)|boleh padam", r"(?:多久|几时|什么时候|可以).{0,8}(?:删|隐藏|下架)|保留多久"),
    ("product", r"\bproducts?\b.{0,40}\b(?:send|sent|get|arrive|come|receive|free|keep|when|where)|(?:when|where|how|who).{0,30}\b(?:product|parcel|sample|item)s?\b|courier|tracking (?:number|no)|parcel|shipp?(?:ing|ed)?\b", r"(?:bila|mana|macam ?mana).{0,25}(?:produk|barang|sampel|parcel)|penghantaran|kurier|pos laju", r"(?:产品|样品|货|包裹|快递).{0,10}(?:寄|到|收|几时|什么时候|哪|怎么)|(?:寄|收)(?:产品|样品|货)|快递|单号"),
    ("cancel", r"\bcancel|\bwithdraw|hand (?:it )?back|(?:can't|cannot|can not) (?:do|make) (?:it|this)|back out|say no (?:after|later)", r"\bbatal\w*|tarik diri|tak (?:jadi|dapat buat)", r"取消|退出|不(?:做|接)了|反悔"),
    ("link", r"(?:where|how).{0,30}(?:link|submit|url)|send (?:you )?the link", r"(?:mana|macam ?mana).{0,25}(?:link|pautan|hantar)", r"链接.{0,8}(?:放|交|贴|发|哪)|(?:怎么|哪里).{0,6}(?:提交|交链接|放链接)"),
    ("say", r"what (?:do|should|must) i (?:say|mention|write|tag)|hash ?tags?|\bcaption\b|which (?:tag|account)|talking points?|who (?:do|should) i tag", r"apa.{0,15}(?:cakap|sebut|tulis)|kapsyen|hashtag|tag siapa", r"说什么|写什么|文案|标签|(?:标|@)谁|提到"),
    ("who_you_are", r"\b(?:why|is|what|how|do|does|who|can|where|must|should)\b.{0,60}\b(?:ic|mykad|passport|identity (?:card|check)|face (?:scan|check))\b", r"\b(?:kenapa|mengapa|perlu|selamat|siapa|apa|boleh|kena|macam ?mana)\b.{0,60}\b(?:ic|mykad|kad pengenalan|pasport|imbas(?:an)? (?:muka|wajah))\b",
     r"身份证|登记证|护照|人脸识别|刷脸|[一-鿿].{0,12}(?<![A-Za-z])IC(?![A-Za-z])|(?<![A-Za-z])IC(?![A-Za-z]).{0,12}[一-鿿]"),
    ("views", r"(?:how many|minimum|guarantee\w*|promis\w*|target).{0,20}views?", r"(?:berapa|minimum|jamin\w*).{0,20}(?:tontonan|views?)", r"(?:多少|最低|保证).{0,6}(?:播放|观看|浏览)"),
]
BRAND = [
    ("their_dates", r"when.{0,40}\b(?:post|upload|publish|go up|go live)|(?:posted|post) (?:it )?(?:yet|already)|is it (?:up|live)", r"bila.{0,30}(?:post|siar|upload|muat ?naik)|sudah post|dah post", r"(?:什么时候|几时|哪天).{0,8}(?:发|上传|post)|发了(?:吗|没)"),
    ("their_link", r"(?:what|where|send|share|have).{0,20}\blinks?\b", r"(?:mana|hantar|bagi).{0,15}(?:link|pautan)", r"链接"),
    ("their_results", r"(?:when|where|how).{0,40}\b(?:results?|insights?|numbers|views|report)\b", r"(?:bila|mana|berapa).{0,30}(?:keputusan|laporan|insight|tontonan)", r"(?:什么时候|几时|哪里|多少).{0,8}(?:数据|结果|报告|播放)"),
    ("their_draft", r"\bdrafts?\b", r"\bdraf\w*", r"草稿|初稿"),
    ("their_parcel", r"(?:got|get|receive|received|arrived?).{0,25}(?:product|parcel|it|item|package)|(?:product|parcel|package).{0,20}(?:arriv|receiv|there)", r"(?:dah|sudah|belum).{0,15}(?:terima|sampai)", r"(?:收到|到).{0,4}(?:了吗|没|产品|包裹|货)"),
]


def topics(side, text):
    """([what it is about], the language it was asked in), or ([], "") when it isn't a question we know."""
    words = " ".join((text or "").split())
    if not words or len(words) > 300 or not ASKS.search(words):
        return [], ""
    found, lang = [], ""
    for topic, *patterns in (CREATOR if side == "creator" else BRAND):
        for code, pattern in zip(LANGS, patterns):
            if re.search(pattern, words, re.I):
                found.append(topic)
                lang = lang or code
                break
    if "paid_when" in found and "dates" in found and not re.search(r"\bpost|upload|publish|siar|muat|发|上传", words, re.I):
        found.remove("dates")
    if "paid_when" in found and "paid_how" in found and not re.search(r"\bbank|cash|tunai|银行|现金|how (?:do|will|are|is) ", words, re.I):
        found.remove("paid_how")
    if re.search(r"[一-鿿]", words):
        lang = "zh_CN"
    return (found, lang) if 0 < len(found) <= 2 else ([], lang)

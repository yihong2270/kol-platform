"""WhatsApp (Meta's Cloud API), next to the emails creators get. Email goes through Odoo's own mail server (Brevo).

WhatsApp only lets a business start a conversation with a text it has approved before. MOMENTS holds those texts, in the three languages creators read.
Each is entered once in WhatsApp Manager under its name, as a Utility message (Settings, Connections, WhatsApp shows them ready to copy).
"""
import logging
import re

import requests

from . import config

_logger = logging.getLogger(__name__)
LANGS = {"en_US": "en", "ms_MY": "ms", "zh_CN": "zh_CN"}
MOMENTS = {
    "offer": ("instakol_offer", "A new offer", {
        "en": "Hi {{1}}, {{2}} would like you for a job: {{3}}, for RM {{4}}. Say yes or no by {{5}} on your InstaKOL page.",
        "ms": "Hai {{1}}, {{2}} mahu anda untuk satu kerja: {{3}}, RM {{4}}. Jawab ya atau tidak sebelum {{5}} di halaman InstaKOL anda.",
        "zh_CN": "你好 {{1}}，{{2}} 想请你接一份工作：{{3}}，RM {{4}}。请在 {{5}} 前到你的 InstaKOL 页面回复。"}),
    "draft": ("instakol_draft", "Time for a draft", {
        "en": "Hi {{1}}, {{2}} would like to see your draft before it goes up. Send it by {{3}} on your InstaKOL page.",
        "ms": "Hai {{1}}, {{2}} mahu melihat draf anda sebelum ia disiarkan. Hantar sebelum {{3}} di halaman InstaKOL anda.",
        "zh_CN": "你好 {{1}}，{{2}} 想在发布前先看你的草稿。请在 {{3}} 前到你的 InstaKOL 页面发送。"}),
    "post": ("instakol_post", "Time to post", {
        "en": "Hi {{1}}, it's time to post for {{2}}. Post it by {{3}}, then paste the link on your InstaKOL page.",
        "ms": "Hai {{1}}, sudah tiba masa untuk siarkan kerja {{2}}. Siarkan sebelum {{3}}, kemudian tampal pautannya di halaman InstaKOL anda.",
        "zh_CN": "你好 {{1}}，可以为 {{2}} 发布帖子了。请在 {{3}} 前发布，然后把链接贴到你的 InstaKOL 页面。"}),
    "insights": ("instakol_insights", "Insights are due", {
        "en": "Hi {{1}}, we need the insights of your post for {{2}} by {{3}}. Upload the screenshots on your InstaKOL page.",
        "ms": "Hai {{1}}, kami perlukan insights siaran anda untuk {{2}} sebelum {{3}}. Muat naik tangkapan skrin di halaman InstaKOL anda.",
        "zh_CN": "你好 {{1}}，{{2}} 的帖子数据截图请在 {{3}} 前上传到你的 InstaKOL 页面。"}),
    "message": ("instakol_message", "Someone wrote to them", {
        "en": "Hi {{1}}, {{2}} wrote to you about {{3}}. Read it and answer on your InstaKOL page.",
        "ms": "Hai {{1}}, {{2}} menulis kepada anda tentang {{3}}. Baca dan jawab di halaman InstaKOL anda.",
        "zh_CN": "你好 {{1}}，{{2}} 就 {{3}} 给你发了消息。请到你的 InstaKOL 页面查看并回复。"}),
    "paid": ("instakol_paid", "Paid", {
        "en": "Hi {{1}}, we've sent your payment of RM {{2}} for {{3}}. It can take a working day to arrive.",
        "ms": "Hai {{1}}, kami telah menghantar bayaran RM {{2}} anda untuk {{3}}. Ia mungkin mengambil masa satu hari bekerja untuk sampai.",
        "zh_CN": "你好 {{1}}，我们已汇出你的酬劳 RM {{2}}（{{3}}），可能需要一个工作日到账。"}),
}


def normalise_phone(phone):
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("0"):  # Malaysian local format 012-3456789
        digits = "60" + digits[1:]
    return digits or None


def on(env):
    return bool(config.get(env, "whatsapp_token") and config.get(env, "whatsapp_phone_number_id"))


def send(env, moment, phone, params, lang="en_US"):
    """Send one of MOMENTS. (whether it went out, what WhatsApp said)"""
    to, name, code = normalise_phone(phone), MOMENTS[moment][0], LANGS.get(lang, "en")
    if not on(env) or not to:
        return False, "No WhatsApp number."
    said = ""
    for language in dict.fromkeys((code, "en")):  # a language that was never approved falls back to English
        body = {"messaging_product": "whatsapp", "to": to, "type": "template", "template": {
            "name": name, "language": {"code": language}, "components": [{"type": "body", "parameters": [{"type": "text", "text": " ".join(str(p).split())[:300]} for p in params]}]}}
        try:
            resp = requests.post(f"{config.get(env, 'whatsapp_api')}/{config.get(env, 'whatsapp_graph_version')}/{config.get(env, 'whatsapp_phone_number_id')}/messages",
                                 headers={"Authorization": f"Bearer {config.get(env, 'whatsapp_token')}"}, json=body, timeout=30)
        except requests.RequestException as exc:
            _logger.warning("WhatsApp could not be reached: %s", type(exc).__name__)
            return False, f"WhatsApp could not be reached ({type(exc).__name__})."
        if resp.status_code == 200:
            return True, ""
        try:
            wrong = resp.json().get("error") or {}
        except ValueError:
            wrong = {}
        said = wrong.get("error_user_msg") or (wrong.get("error_data") or {}).get("details") or wrong.get("message") or f"Answer {resp.status_code}"
        _logger.warning("WhatsApp turned %s down: %s %s", name, resp.status_code, said[:300])
        if wrong.get("code") != 132001:  # no such text in this language
            break
    return False, said[:300]

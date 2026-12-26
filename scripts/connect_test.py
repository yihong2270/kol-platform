"""Creators connect their accounts: signing in with TikTok, Instagram and YouTube, what is kept of it, numbers that come in by themselves, and joining without
typing them. Run it in an Odoo shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/connect_test.py

The three platforms are played by a stand-in here, in the layout of their own guides (December 2026). What else it plays with is in scripts/test_kit.py. It says
"All good" at the end.
"""
import os
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821

from odoo.addons.ittify_kol.controllers import join  # noqa: E402
from odoo.addons.ittify_kol.controllers.portal import KolPortal  # noqa: E402
from odoo.addons.ittify_kol.services import connect, platforms, vault  # noqa: E402
from odoo.http import _request_stack  # noqa: E402

os.environ.setdefault("DATA_KEY", "a key for tests")
KEYS = {"tiktok_client_key": "ttkey", "tiktok_client_secret": "ttsecret", "meta_app_id": "metaapp", "meta_app_secret": "metasecret", "instagram_config_id": "form77", "google_client_id": "goog",
        "google_client_secret": "googsecret", "tikhub_api_key": "", "youtube_api_key": "", "meta_access_token": "", "meta_ig_user_id": "",
        **dict.fromkeys(("tiktok_authorize_url", "tiktok_api", "instagram_authorize_url", "instagram_api", "google_authorize_url", "google_token_url", "youtube_api_base"), "")}  # their real addresses
kept = {k: params.get_param(f"ittify_kol.{k}") for k in KEYS}
for key, value in KEYS.items():
    params.set_param(f"ittify_kol.{key}", value or False)
Account, BACK = env["kol.account"].sudo().with_context(active_test=False), "https://instakol.example/my/kol/connect/%s/back"
now = fields.Datetime.now


class World:
    """What the platforms know. Changed as the test goes along."""
    tiktok, tiktok_name, tiktok_works = "open-1", f"mei.{stamp}", True
    shared, names = ["178414"], {"178414": f"mei.ig.{stamp}", "178415": f"mei.food.{stamp}"}
    meta_wants_address, meta_seconds, meta_works, stories = True, None, True, []
    calls = []


def number_of(name):
    return 1000 + sum(map(ord, name)) % 500 * 100


def answer(method, url, timeout=0, params=None, data=None, json=None, headers=None):
    """(status, body) as each platform would say it."""
    params, data, where, who = params or {}, data or {}, urlparse(url), (headers or {}).get("Authorization", "")
    World.calls.append((where.path, {**params, **data}))
    if where.netloc == "open.tiktokapis.com":
        if where.path == "/v2/oauth/token/":
            good = data["client_secret"] == "ttsecret" and (data.get("code") == "good" and data["redirect_uri"] == BACK % "tiktok" if data["grant_type"] == "authorization_code" else data.get("refresh_token") == "tt-refresh")
            return (200, {"access_token": f"tt-access-{len(World.calls)}", "refresh_token": "tt-refresh", "expires_in": 86400, "open_id": World.tiktok}) if good and World.tiktok_works else (400, {"error": "invalid_grant", "error_description": "no"})
        if not who.startswith("Bearer tt-access") or not World.tiktok_works:
            return 401, {"data": {}, "error": {"code": "access_token_invalid", "message": "no"}}
        if where.path == "/v2/user/info/":
            return 200, {"data": {"user": {"open_id": World.tiktok, "username": World.tiktok_name, "display_name": "Mei", "follower_count": 55_555, "likes_count": 900_000, "video_count": 80}}, "error": {"code": "ok"}}
        return 200, {"data": {"videos": [{"id": str(73 * 10 ** 17 + i), "title": "T", "create_time": int(time.time()) - 86400 * i - 60, "share_url": f"https://www.tiktok.com/@{World.tiktok_name}/video/{73 * 10 ** 17 + i}?utm=1",
                                          "view_count": 20_000 + i, "like_count": 900, "comment_count": 40, "share_count": 9} for i in range(20)]}, "error": {"code": "ok"}}
    if where.netloc == "graph.facebook.com":
        path = where.path.removeprefix("/v27.0")
        if path == "/oauth/access_token":
            ends = {"expires_in": World.meta_seconds} if World.meta_seconds else {}
            if params.get("grant_type") == "fb_exchange_token":
                return (200, {"access_token": "meta-access-2", "token_type": "bearer", **ends}) if params["client_secret"] == "metasecret" and params["fb_exchange_token"].startswith("meta-access") else (400, {"error": {"code": 190}})
            good = params["client_id"] == "metaapp" and params["client_secret"] == "metasecret" and params["code"] == "good" and ("redirect_uri" in params) == World.meta_wants_address
            return (200, {"access_token": "meta-access-1", "token_type": "bearer", **ends}) if good else (400, {"error": {"message": "Error validating verification code", "type": "OAuthException", "code": 100}})
        if not str(params.get("access_token")).startswith("meta-access") or not World.meta_works:
            return 400, {"error": {"message": "Error validating access token", "type": "OAuthException", "code": 190}}
        if path == "/me/assigned_instagram_accounts":
            return 200, {"data": [{"id": i, "username": World.names[i]} for i in World.shared], "paging": {"cursors": {"before": "a", "after": "b"}}}
        first, _sep, rest = path.strip("/").partition("/")
        if rest == "media":
            return 200, {"data": [{"id": f"90{i}", "caption": f"IG {i}", "permalink": f"https://www.instagram.com/reel/{'ABCdef12345' if i == 0 else f'Zz{i}'}/", "timestamp": "2026-12-20T08:00:00+0000",
                                   "media_type": "VIDEO", "like_count": 800 + i, "comments_count": 20} for i in range(12)]}
        if rest == "stories":
            return 200, {"data": World.stories}
        if rest == "insights":
            if "saved" in params["metric"] and first.startswith("st"):
                return 400, {"error": {"code": 100, "message": "saved is not a story metric"}}
            return 200, {"data": [{"name": "views", "values": [{"value": 41_000}]}, {"name": "reach", "values": [{"value": 30_500}]}, {"name": "saved", "values": [{"value": 320}]}, {"name": "shares", "total_value": {"value": 77}}]}
        return 200, {"username": World.names[first], "followers_count": 70_123, "media_count": 222, "id": first}
    if where.netloc == "oauth2.googleapis.com":
        return (200, {"access_token": "ya29", "expires_in": 3600}) if data.get("code") == "good" and data["client_secret"] == "googsecret" else (400, {"error": "invalid_grant"})
    return 200, {"items": [{"id": "UCmei", "snippet": {"customUrl": f"@mei.yt.{stamp}"}, "statistics": {"subscriberCount": "12000"}}]} if who == "Bearer ya29" else {}


def asked(method, url, **more):
    status, body = answer(method, url, **more)
    return SimpleNamespace(status_code=status, json=lambda: body)


def public(env_, account):
    """What anybody sees on a profile (TikHub, YouTube's key)."""
    if account.handle.startswith("private"):
        raise platforms.PlatformError(f"TikTok: @{account.handle} wasn't found.")
    if account.platform == "xhs":
        return {"followers": number_of(account.handle), "posts": [{"external_id": str(i), "url": f"https://www.xiaohongshu.com/explore/{i:024x}", "caption": "你好", "posted_at": None, **platforms._metrics(None, 300, 20, 4, 90)} for i in range(5)]}
    return {"followers": number_of(account.handle), "external_id": account.external_id if account.platform == "youtube" else "public-77", "posts": [{"external_id": str(i), "url": f"https://www.tiktok.com/@x/video/{73 * 10 ** 17 + 500 + i}", "caption": "Hi", "posted_at": None,
                                                                                           **platforms._metrics(9_000 + i, 300, 20, 4)} for i in range(5)]}


def said_no(what, func, *args):
    try:
        with env.cr.savepoint():
            func(*args)
        check(what, False, "it went through")
    except (connect.ConnectError, UserError) as exc:
        check(what, bool(str(exc.args[0])))
        return str(exc.args[0])


def sign_in(who, platform, code="good"):
    return Account.browse([Account._linked(who, platform, me).id for me in connect.finish(env, platform, code, BACK % platform)])


real, connect.requests = connect.requests, SimpleNamespace(request=asked, RequestException=connect.requests.RequestException)
real_public, platforms.fetch_account = platforms.fetch_account, public
mei = creator("Mei")

print("Where the button leads")
check("all three are offered once their keys are in", connect.ready(env) == ["tiktok", "instagram", "youtube"], connect.ready(env))
address = {p: (urlparse(u).netloc + urlparse(u).path, {k: v[0] for k, v in parse_qs(urlparse(u).query).items()}) for p, u in ((p, connect.start_url(env, p, BACK % p, "st4te")) for p in connect.KEYS)}
check("TikTok's own page, with what we ask for", address["tiktok"] == ("www.tiktok.com/v2/auth/authorize/", {
    "client_key": "ttkey", "scope": "user.info.basic,user.info.profile,user.info.stats,video.list", "response_type": "code", "redirect_uri": BACK % "tiktok", "state": "st4te"}), address["tiktok"])
check("Meta's own page, with our configuration", address["instagram"] == ("www.facebook.com/dialog/oauth", {
    "client_id": "metaapp", "config_id": "form77", "redirect_uri": BACK % "instagram", "response_type": "code", "state": "st4te", "prompt": "login"}), address["instagram"])
check("Google's own page, to read only", address["youtube"][1]["scope"].endswith("/youtube.readonly") and address["youtube"][1]["state"] == "st4te", address["youtube"])
check("no secret is in any address", not any("secret" in str(a) for a in address.values()))
params.set_param("ittify_kol.instagram_config_id", False)
check("Instagram waits for all three of its values", connect.ready(env) == ["tiktok", "youtube"], connect.ready(env))
params.set_param("ittify_kol.instagram_config_id", "form77")

print("TikTok")
said_no("a code that isn't ours", sign_in, mei, "tiktok", "stolen")
tt = sign_in(mei, "tiktok")
check("followers and usual views come in by themselves", tt.handle == World.tiktok_name and tt.followers == 55_555 and tt.median_views == 20_009, (tt.handle, tt.followers, tt.median_views))
check("and it's verified", tt.verified_by == "login" and tt.partner_id == mei and mei._kol_verified())
check("the key is written encrypted", "tt-access" not in (tt.link_access or "x") and vault.unlock(tt.link_access).startswith("tt-access") and vault.unlock(tt.link_refresh) == "tt-refresh")
World.tiktok_name = f"mei.new.{stamp}"
again = sign_in(mei, "tiktok")
check("another name later: still the same account, and nothing leads to the old name any more", again == tt and tt.handle == World.tiktok_name and tt.profile_url == f"https://www.tiktok.com/@{World.tiktok_name}", (again, tt, tt.handle, tt.profile_url))
World.tiktok_name = f"mei.third.{stamp}"
tt._track()
check("a name they changed meanwhile comes with the next read", tt.handle == World.tiktok_name and tt._live() == f"https://www.tiktok.com/@{World.tiktok_name}", (tt.handle, tt.profile_url))
somebody = Account.create({"partner_id": creator("Has The Name").id, "platform": "tiktok", "handle": f"@Mei.Fourth.{stamp}", "followers": 5})
World.tiktok_name, was = f"mei.fourth.{stamp}", tt.handle
tt._track()
check("unless we know somebody else by it", tt.handle == was and not tt.last_error and tt.followers == 55_555, (tt.handle, tt.last_error))
somebody.unlink()
tt._track()
check("then it waits until that is cleared up", tt.handle == World.tiktok_name, tt.handle)
tt.link_until = now() + timedelta(minutes=5)
World.calls.clear()
tt._track()
check("a key that is about to run out is renewed first", any(c[1].get("grant_type") == "refresh_token" for c in World.calls) and tt.link_until > now() + timedelta(hours=20) and tt.followers == 55_555, (World.calls[:2], tt.link_until))
World.tiktok_works, tt.link_until = False, now() - timedelta(minutes=5)
tt._track()
check("they took it back at TikTok: the public numbers go on", not tt.link_access and tt.link_error and tt.followers == number_of(tt.handle) and tt.median_views == 9_002, (tt.link_error, tt.followers, tt.median_views))
World.tiktok_works = True

print("Instagram")
ig = sign_in(mei, "instagram")
check("followers come in by themselves", len(ig) == 1 and ig.handle == World.names["178414"] and ig.followers == 70_123 and ig.verified_by == "login", (ig, ig.mapped("followers")))
check("views too, from what only the owner sees", ig.median_views == 41_000, ig.median_views)
check("a key that never runs out has no end", not ig.link_until and vault.unlock(ig.link_access) == "meta-access-1", ig.link_until)
check("it has no price yet, so they are asked for one", {"usual_instagram", "story", "photo"} <= {m["key"] for m in KolPortal._more_prices(mei)} and "usual_tiktok" in {m["key"] for m in KolPortal._more_prices(mei)}, KolPortal._more_prices(mei))
ig.external_id = "public-pk"  # another service has numbers of its own for the same people
World.names["178414"] = f"mei.other.{stamp}"
check("another name later: still the same account", sign_in(mei, "instagram") == ig and ig.handle == World.names["178414"])
World.meta_wants_address = False
check("whether Meta wants our address again or not", sign_in(mei, "instagram") == ig)
World.meta_wants_address = True
said_no("neither with a wrong code", sign_in, mei, "instagram", "stolen")
World.shared = []
check("they shared no account: it says what to do", "Creator or Business" in (said_no("nothing is connected", sign_in, mei, "instagram") or ""))
World.shared = ["178414", "178415"]
both = sign_in(mei, "instagram")
check("two accounts at a time", len(both) == 2 and set(both.mapped("handle")) == set(World.names.values()) and all(both.mapped("link_access")), both.mapped("handle"))
World.shared, World.meta_seconds = ["178414"], 5_184_000
sign_in(mei, "instagram")
check("a configuration whose keys do run out", ig.link_until > now() + timedelta(days=59), ig.link_until)
ig.link_until = now() + timedelta(days=5)
Account._cron_renew()
check("they are renewed in time", vault.unlock(ig.link_access) == "meta-access-2" and ig.link_until > now() + timedelta(days=59), ig.link_until)
c = draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "reel", 1, 5, 8)], budget=5_000)
env["kol.rate"].create({"partner_id": mei.id, "platform": "instagram", "content_format": "Reel", "price": 500})
c._plan_now()
job = c.booking_ids.filtered(lambda b: b.partner_id == mei)[:1]
check("and brands' plans find them, with nothing typed", bool(job) and job.account_id in both, c.booking_ids.mapped("partner_id.name"))
post = env["kol.post"].create({"booking_id": job.id, "account_id": ig.id, "platform": "instagram", "url": "https://www.instagram.com/reel/ABCdef12345/", "content_format": "reel"})
post._track()
check("a post's reach comes from Instagram: no screenshot", post.official and (post.views, post.reach, post.saves, post.shares) == (41_000, 30_500, 320, 77), (post.official, post.views, post.reach, post.saves, post.last_error))
up = fields.Datetime.now() - timedelta(hours=23, minutes=20)
World.stories = [{"id": "st1", "permalink": f"https://www.instagram.com/stories/{ig.handle}/3543210987654321098/", "timestamp": up.strftime("%Y-%m-%dT%H:%M:%S+0000")}]
story = env["kol.post"].create({"booking_id": job.id, "account_id": ig.id, "platform": "instagram", "url": World.stories[0]["permalink"], "content_format": "story", "external_id": "3543210987654321098"})
story._track()
check("a Story's too, in its last hour", story.official and story.reach == 30_500 and story.story_views == 41_000, (story.official, story.reach, story.last_error))
World.meta_works = False
ig._track()
check("they took it back at Meta: the public numbers go on", ig.link_error and ig.followers == number_of(ig.handle), (ig.link_error, ig.followers))
World.meta_works = True

print("YouTube")
yt = sign_in(mei, "youtube")
check("it proves the channel, and no key is kept", yt.verified_by == "login" and yt.external_id == "UCmei" and not yt.link_access and not yt.link_until)

print("Whose account it is")
ben, claimed = creator("Ben"), World.tiktok_name
said_no("connected to one login, it doesn't move to another", sign_in, ben, "tiktok")
World.tiktok, World.tiktok_name = "open-2", f"ben.{stamp}"
liar = creator("Liar")
env["res.users"].with_context(no_reset_password=True).create({"name": "Liar", "login": f"liar.{stamp}@example.com", "partner_id": liar.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
typed_in = Account.create({"partner_id": liar.id, "platform": "tiktok", "handle": f"ben.{stamp}", "followers": 5})
check("typed by somebody else, it goes to who can sign in with it", sign_in(ben, "tiktok") == typed_in and typed_in.partner_id == ben and typed_in.followers == 55_555, typed_in.partner_id.name)

World.names["178500"], World.shared = f"dee.{stamp}", ["178500"]
dee = creator("Dee")
env["res.users"].with_context(no_reset_password=True).create({"name": "Dee", "login": f"dee.{stamp}@example.com", "partner_id": dee.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)]})
hers = Account.create({"partner_id": dee.id, "platform": "instagram", "handle": f"dee.{stamp}", "followers": 5, "verified_by": "bio"})
said_no("on Instagram somebody who only looks after an account can't take it from who proved it", sign_in, ben, "instagram")
check("it's still hers, and she can connect it herself", hers.partner_id == dee and sign_in(dee, "instagram") == hers and hers.verified_by == "login")

print("Stopping")
tt = sign_in(ben, "tiktok")
tt._unlink_login()
check("disconnected: nothing of the sign-in is left", not (tt.link_access or tt.link_refresh or tt.link_until or tt.link_id) and tt.verified_by == "login")
ben._leave()
check("and somebody who leaves takes the account along", not tt.exists() or not tt.link_id and tt.handle == f"closed-{tt.id}")

print("Joining without typing numbers")
_request_stack.push(SimpleNamespace(env=env(context={**env.context, "lang": "en_US"})))  # a form comes in with a request


def add(link, followers="", views="", price="800"):
    form = {"link_1": link, "followers_1": followers, "views_1": views, "price_1": price}
    found, wrong = join.read_accounts(form)
    return found, wrong[0] if wrong else "", bool(form.get("own_1"))


check("without keys everybody fills in both", platforms.by_itself(env) is None and add(f"tiktok.com/@a.{stamp}")[0] == [] and add(f"tiktok.com/@a.{stamp}")[2] and len(add(f"tiktok.com/@a.{stamp}", "12k", "5k")[0]) == 1)
params.set_param("ittify_kol.tikhub_api_key", "test")
where, red = platforms.by_itself(env), "xiaohongshu.com/user/profile/5e09e1a3000000000100abcd"
check("with TikHub's, a link and a price are enough", all(len(add(link)[0]) == 1 for link in (f"tiktok.com/@a.{stamp}", f"instagram.com/a.{stamp}", red)) and add(f"tiktok.com/@a.{stamp}")[0][0][1:] == (0.0, 0.0, 800.0), add(red))
check("Facebook, and YouTube without its key, still need them", all(h in where for h in ("facebook.com", "youtube.com")) and "tiktok.com" not in where and "xiaohongshu.com" not in where and add(f"facebook.com/a.{stamp}")[2], where)
check("and nobody reads a long number", add(red, price="")[1] == "Fill in your price for XiaoHongShu.", add(red, price=""))
check("no price: only that is asked for", add(f"tiktok.com/@a.{stamp}", price="")[1] == f"Fill in your price for @a.{stamp}." and not add(f"tiktok.com/@a.{stamp}", price="")[2], add(f"tiktok.com/@a.{stamp}", price=""))
check("something unreadable isn't taken for empty", add(f"tiktok.com/@a.{stamp}", followers="many")[0] == [])
new = Partner.create({"name": f"New {stamp}", "is_kol": True, "kol_stage": "prospect", "kol_application": "new"})
first, second = (new._kol_add_account(add(link)[0][0][0], 0, 0, 800) for link in (f"tiktok.com/@fresh.{stamp}", f"tiktok.com/@private.{stamp}"))
check("their numbers are there a moment later", first.followers == number_of(first.handle) and first.median_views == 9_002, (first.followers, first.median_views))
note = new._kol_add_account(add(red, views="3k")[0][0][0], 0, 3_000, 800)
check("XiaoHongShu's views, which only they can see, stay as they typed them", note.followers == number_of(note.handle) and note.median_views == 3_000, (note.followers, note.median_views))
check("a profile nobody can read says so", not second.followers and second.last_error, second.last_error)
new._kol_add_account(add(f"tiktok.com/@private.{stamp}", "12k", "5k")[0][0][0], 12_000, 5_000, 800)
check("and takes the ones they type then", (second.followers, second.median_views) == (12_000, 5_000), (second.followers, second.median_views))

_request_stack.pop()
form = {known: str(env["ir.qweb"]._render("ittify_kol.join_account", {"i": 1, "must": True, "form": {}, "reads": known, "symbol": "RM"})) for known in (where, None)}
check("the form asks for a link and a price, and keeps the rest folded", form[where].index('name="price_1"') < form[where].index("<details") < form[where].index('name="followers_1"') and "open=" not in form[where])
check("without keys it asks for all of it", "<details" not in form[None] and all(f'name="{name}_1"' in form[None] for name in ("followers", "views", "price")))
connect.requests, platforms.fetch_account = real, real_public
for key, value in kept.items():
    params.set_param(f"ittify_kol.{key}", value or False)
done()

"""The front page for creators, /creator, and signing up at /join: their accounts, what they usually get, and what they charge.

They get a login straight away. Brands can't see or book them until staff say yes (models/join.py).
"""
import math
import re
from datetime import timedelta
from urllib.parse import quote

from odoo import _, fields, http
from odoo.http import request

from ..models.guard import address
from ..services import config, dates, links, notes, platforms, turnstile
from ..services.roster_csv import amount
from . import steps
from .brand import EMAIL, ints
from .portal import LANGUAGES, KolPortal

ROWS = 3
PRICES = 100.0, 10_000.0  # where the slider on the front page starts and ends


def read_accounts(post):
    """The account rows of a form: ([(found, followers, views, price)], [what is wrong]). Followers and views left empty are 0 when we can read them ourselves.
    `own_1` in the form says that the first account's have to be filled in after all."""
    accounts, errors, seen = [], [], set()
    Account = request.env["kol.account"].sudo().with_context(active_test=False)
    typed = [(i, (post.get(f"link_{i}") or "").strip()) for i in range(1, ROWS + 1)]
    read = dict(links.profiles([link for _i, link in typed]))
    for i, link in typed:
        if not link:
            continue
        found = read.get(link)
        if not found:
            errors.append(_("%s isn't a link to a profile. Open your profile in the app, tap Share profile, then Copy link.", link[:60]))
            continue
        key = (found[0], found[1].lower())
        if key in seen:
            continue
        seen.add(key)
        held = Account.search([("platform", "=", found[0]), ("handle", "=ilike", found[1])], limit=1)
        if held and not held.partner_id._kol_claimable():
            errors.append(_("This account is already with us: %s. Sign in, or ask us for your invite link.", links.called(found[0], found[1])))
            continue
        followers, views, price = (amount(post.get(f"{name}_{i}")) for name in ("followers", "views", "price"))
        ours = platforms.can_read(request.env, found[0])
        known = all(0 < typed <= 500_000_000 or ours and not (post.get(f"{name}_{i}") or "").strip() for name, typed in (("followers", followers), ("views", views)))
        if not (known and 0 < price <= 1_000_000):
            post[f"own_{i}"], who = not known, links.called(found[0], found[1])
            errors.append(_("Fill in your price for %s.", who) if known else _("Fill in followers, usual views and your price for %s.", who))
            continue
        accounts.append((found, followers, views, price))
    return accounts, errors


def in_language(lang):
    """Show this page in one of the creators' languages: (all of them, this one). What somebody chooses is kept for the pages after it; until then it's the language of their phone
    (`_kol_lang` in models/guard.py)."""
    installed = {code for code, _name in request.env["res.lang"].sudo().get_installed()}
    active = {code: label for code, label in LANGUAGES if code in installed}
    if lang in active:
        if request.env.user._is_public() and lang != request.env.lang:
            request.session["kol_lang"] = lang
    else:
        lang = request.env.lang if request.env.lang in active else "en_US"
        request.future_response.headers["Vary"] = "Accept-Language"
    request.update_context(lang=lang)
    return active, lang


def on_days(days, lang):
    """The fixed pay days of a month, said out loud: "14th or the 28th"."""
    if lang == "zh_CN":
        return "或 ".join(f"{day} 日" for day in days)
    if lang == "ms_MY":
        return " atau ".join(map(str, days))
    return " or the ".join(f"{day}{'th' if 10 < day % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')}" for day in days)


class CreatorJoin(http.Controller):

    @http.route("/creator", type="http", auth="public", methods=["GET"], sitemap=True)
    def front(self, lang=None, handle="", price="", **kw):
        """The front page for creators. Like the brands' it starts with a sentence to finish. What is typed there goes along to /join."""
        env = request.env
        if not env.user._is_public() and env.user._kol_door() == "creator":
            return request.redirect("/my/kol")
        active, lang = in_language(lang)
        env, (low, high) = request.env, PRICES
        ask, today, pay_days = max(low, min(high, amount(price) or 800.0)), fields.Date.context_today(env.user), dates.month_days(config.get(env, "pay_days"))
        hours, first = int(config.get(env, "offer_hours") or 48), today + timedelta(days=10)

        def day(date):
            return KolPortal._day(env.user.partner_id, date)
        return request.render("ittify_kol.creator_landing", {
            "languages": active.items(), "current_lang": lang, "symbol": env.company.currency_id.symbol, "handle": handle.strip()[:80], "price": ask, "low": int(low), "high": int(high),
            "at": round(math.log(ask / low) / math.log(high / low), 4), "hours": hours, "pay_days": on_days(pay_days, lang), "last_day": pay_days[-1] if pay_days else 30,
            # an offer as it would come in today: a week for results, three days to send them, and the pay day that follows from that
            "first": day(first), "last": day(first + timedelta(days=5)), "answer": day(today + timedelta(hours=hours)), "paid": day(dates.pay_day(first + timedelta(days=15), 30, pay_days))})

    @staticmethod
    def _from_front(handle, price):
        """What was typed on the front page, as the first account of the form. A name without a link is looked for on TikTok first: people see it and can change it."""
        found, name, charge = links.find(handle), re.sub(r"[^\w.\-]", "", handle)[:40], amount(price)
        return {"link_1": found or (f"tiktok.com/@{name}" if name else ""), "price_1": f"{charge:,.0f}" if charge > 0 else ""}

    @staticmethod
    def _from_us(person):
        """What their public profiles say, already filled in for somebody we wrote to. Not their address or number: a link can be passed on."""
        form = {"name": "" if person.name == (person.kol_account_ids[:1].handle or "") else person.name, "location": person.kol_location or ""}
        for i, account in enumerate(person.kol_account_ids.sorted("followers", reverse=True)[:ROWS], 1):
            form.update({f"link_{i}": account.profile_url or links.page_of(account.platform, account.handle), f"followers_{i}": f"{account.followers:,}" if account.followers else "",
                         f"views_{i}": f"{account.median_views:,}" if account.median_views else ""})
        return {"form": form, "niches": person.kol_niche_ids.ids, "talk": person.kol_language_ids.ids}

    @http.route("/join", type="http", auth="public", methods=["GET", "POST"], sitemap=True)
    def join(self, lang=None, **post):
        if not request.env.user._is_public():
            return request.redirect("/")
        active, lang = in_language(lang)
        env = request.env
        errors, accounts = [], []
        person, known = env["res.partner"].sudo()._reach_person(post.get("for")), {}
        if person and request.httprequest.method == "GET":
            known = self._from_us(person)
            post.update(known["form"])
        if request.httprequest.method == "GET" and (post.get("handle") or post.get("price")):
            post.update(self._from_front((post.get("handle") or "").strip()[:200], post.get("price")))
        if request.httprequest.method == "POST":
            env["kol.security.event"].sudo()._limit("sign-up", 15, 3600)
        if request.httprequest.method == "POST" and not post.get("website"):  # "website" is hidden: only bots fill it
            name, email = (post.get("name") or "").strip()[:80], (post.get("email") or "").strip().lower()
            if not name:
                errors.append(steps.on(1, _("Tell us your name.")))
            if not EMAIL.match(email):
                errors.append(steps.on(2, _("Enter a valid email.")))
            if len(re.sub(r"\D", "", post.get("phone") or "")) < 8:
                errors.append(steps.on(2, _("Enter your WhatsApp number.")))
            weak = env["res.users"]._kol_password_problem(post.get("password"), email)
            if weak:
                errors.append(steps.on(2, weak))
            if not turnstile.passed(env, post, address()):
                errors.append(steps.on(2, _("Tick the box to show you're a person, then try again.")))
            accounts, wrong = read_accounts(post)
            errors += wrong
            if not accounts and not wrong:
                errors.append(_("Add at least one account."))
            if not post.get("terms"):
                errors.append(steps.on(2, _("Please agree to the privacy notice.")))
            Users, Partner = env["res.users"].sudo(), env["res.partner"].sudo()
            if not errors and (Users.with_context(active_test=False).search_count([("login", "=", email)])
                               or Partner.search_count([("is_kol", "=", True), ("email", "=ilike", email)])):
                errors.append(steps.on(2, _("This email is already with us. Sign in, or use Forgot password.")))
            if not errors:
                form = request.httprequest.form
                partner = Partner.create({
                    "name": name, "email": email, "phone": post["phone"].strip()[:40], "is_kol": True, "kol_stage": "prospect",
                    "kol_application": "new", "kol_source": "Signed up at /join", "lang": lang,
                    "kol_location": (post.get("location") or "").strip()[:80] or False,
                    "kol_niche_ids": [(6, 0, env["kol.niche"].sudo().browse(ints(form.getlist("niche"))[:5]).exists().ids)],
                    "kol_language_ids": [(6, 0, env["kol.language"].sudo().browse(ints(form.getlist("language"))).exists().ids)],
                })
                for found, followers, views, price in accounts:
                    partner._kol_add_account(found, followers, views, price)
                if person and person.exists() and person._kol_claimable():  # they came with their own link, and signed up with other accounts than the ones we knew
                    partner._kol_absorb(person)
                if partner.kol_approach_ids:
                    partner.kol_source = _("We wrote to them")
                Users.with_context(no_reset_password=True).create({
                    "name": name, "login": email, "password": post["password"], "partner_id": partner.id, "lang": lang, "kol_email_unsure": True,
                    "groups_id": [(6, 0, [env.ref("base.group_portal").id])],
                })._kol_ask_email()
                notes.post(partner, f"Signed up at /join. The {'numbers and prices' if any(f or v for _a, f, v, _p in accounts) else 'prices'} are the creator's own: check them before saying yes.")
                env.cr.commit()
                request.session.authenticate(request.db, {"login": email, "password": post["password"], "type": "password"})
                env["kol.security.event"].sudo()._note("sign_up", "creator", email)
                env["kol.agreement"].sudo().with_context(lang=lang)._joined(Users.search([("login", "=", email)], limit=1), "creator", "privacy")
                return request.redirect("/my/kol")
        chosen = request.httprequest.form
        return request.render("ittify_kol.join_page", {
            "errors": errors, "st_at": steps.first(errors), "form": post, "rows": range(1, ROWS + 1), "page_class": "is-join",
            "niches": env["kol.niche"].sudo().search([]), "niche_ids": ints(chosen.getlist("niche")) or known.get("niches", []),
            "reads": platforms.by_itself(env), "own_script": "numbers",
            "talk": env["kol.language"].sudo().search([]), "talk_ids": ints(chosen.getlist("language")) or known.get("talk", []), "known": bool(known),
            "languages": active.items(), "current_lang": lang, "symbol": env.company.currency_id.symbol, "turnstile": turnstile.site_key(env),
        })

    @http.route("/my/kol/accounts", type="http", auth="user", methods=["POST"])
    def my_accounts(self, action="", **post):
        """Creators keep their own prices current and add accounts. A price they empty is gone, from their page too. Existing offers keep the price they were sent with."""
        partner = request.env.user.partner_id.sudo()
        if not partner.is_kol:
            return request.redirect("/my")
        back = "/my/kol/page?%s=%s" if post.get("from") == "page" else "/my/kol/me?%s=%s"
        if action == "add":
            accounts, errors = read_accounts(post)
            if errors or not accounts:
                return request.redirect(back % ("error", quote(errors[0] if errors else _("Add at least one account."))))
            for found, followers, views, price in accounts:
                partner._kol_add_account(found, followers, views, price)
                notes.post(partner, f"Added @{found[1]} in the portal." + (" The numbers are the creator's own: check them." if followers or views else ""))
            if partner.kol_application != "new":
                partner.kol_application = "new"
            return request.redirect(back % ("message", quote(_("Account added. We'll check it."))))

        changed, others = 0, KolPortal._more_prices(partner)
        ours = {f"rate_{rate.id}" for rate in partner.kol_rate_ids} | {more["key"] for more in others}
        wrong = next((typed.strip()[:30] for key, typed in post.items() if key in ours and typed.strip() and not 0 < amount(typed) <= 1_000_000), "")
        for more in others:
            price = amount(post.get(more["key"]))
            if 0 < price <= 1_000_000:
                request.env["kol.rate"].sudo().create({"partner_id": partner.id, "platform": more["on"], "content_format": more["format"], "price": price})
                notes.post(partner, f"Price for a {more['format']} added in the portal: {price:,.0f}.")
                changed += 1
        for rate in partner.kol_rate_ids:
            typed = post.get(f"rate_{rate.id}")
            price = amount(typed)
            if typed is not None and not typed.strip():
                notes.post(partner, f"{rate.content_format} on {rate.platform}: price of {rate.price:,.0f} taken off in the portal.")
                rate.unlink()
                changed += 1
            elif 0 < price <= 1_000_000 and price != rate.price:
                notes.post(partner, f"{rate.content_format} on {rate.platform}: price changed from {rate.price:,.0f} to {price:,.0f} in the portal.")
                rate.price = price
                changed += 1
        if wrong:  # the others are saved: this one is asked again, where they can type it
            return request.redirect("/my/kol/me?%serror=%s" % ("from=page&" if post.get("from") == "page" else "", quote(_('"%s" doesn\'t work here. Type a number, like 1,200.', wrong))))
        return request.redirect(back % ("message", quote(_("Prices saved. They apply to new offers.") if changed else _("Nothing changed."))))

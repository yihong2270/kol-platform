"""Creators sign themselves up at /join: their accounts, what they usually get, and what they charge.

They get a login straight away. Brands can't see or book them until staff say yes (models/join.py).
"""
import re
from urllib.parse import quote

from odoo import _, http
from odoo.http import request

from ..models.guard import address
from ..services import links, makes, notes, turnstile
from ..services.roster_csv import number
from .brand import EMAIL, ints
from .portal import LANGUAGES

ROWS = 3


def read_accounts(post):
    """The account rows of a form: ([(found, followers, views, price)], [what is wrong])."""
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
            errors.append(_("@%s is already with us. Sign in, or ask us for your invite link.", found[1]))
            continue
        followers, views, price = (number(post.get(f"{name}_{i}")) for name in ("followers", "views", "price"))
        if not (0 < followers <= 500_000_000 and 0 < views <= 500_000_000 and 0 < price <= 1_000_000):
            errors.append(_("Fill in followers, usual views and your price for @%s.", found[1]))
            continue
        accounts.append((found, followers, views, price))
    return accounts, errors


class CreatorJoin(http.Controller):

    @http.route("/join", type="http", auth="public", methods=["GET", "POST"], sitemap=True)
    def join(self, lang=None, **post):
        env = request.env
        if not env.user._is_public():
            return request.redirect("/")
        active = dict((code, label) for code, label in LANGUAGES
                      if env["res.lang"].sudo().search_count([("code", "=", code), ("active", "=", True)]))
        lang = lang if lang in active else "en_US"
        request.update_context(lang=lang)
        env = request.env
        errors, accounts = [], []
        if request.httprequest.method == "POST":
            env["kol.security.event"].sudo()._limit("sign-up", 15, 3600)
        if request.httprequest.method == "POST" and not post.get("website"):  # "website" is hidden: only bots fill it
            name, email = (post.get("name") or "").strip()[:80], (post.get("email") or "").strip().lower()
            if not name:
                errors.append(_("Tell us your name."))
            if not EMAIL.match(email):
                errors.append(_("Enter a valid email."))
            if len(re.sub(r"\D", "", post.get("phone") or "")) < 8:
                errors.append(_("Enter your WhatsApp number."))
            weak = env["res.users"]._kol_password_problem(post.get("password"), email)
            if weak:
                errors.append(weak)
            if not turnstile.passed(env, post, address()):
                errors.append(_("Tick the box to show you're a person, then try again."))
            accounts, wrong = read_accounts(post)
            errors += wrong
            if not accounts and not wrong:
                errors.append(_("Add at least one account."))
            if not post.get("terms"):
                errors.append(_("Please agree to the privacy notice."))
            Users, Partner = env["res.users"].sudo(), env["res.partner"].sudo()
            if not errors and (Users.with_context(active_test=False).search_count([("login", "=", email)])
                               or Partner.search_count([("is_kol", "=", True), ("email", "=ilike", email)])):
                errors.append(_("This email is already with us. Sign in, or use Forgot password."))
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
                Users.with_context(no_reset_password=True).create({
                    "name": name, "login": email, "password": post["password"], "partner_id": partner.id, "lang": lang, "kol_email_unsure": True,
                    "groups_id": [(6, 0, [env.ref("base.group_portal").id])],
                })._kol_ask_email()
                notes.post(partner, "Signed up at /join. The numbers and prices are the creator's own: check them before saying yes.")
                env.cr.commit()
                request.session.authenticate(request.db, {"login": email, "password": post["password"], "type": "password"})
                env["kol.security.event"].sudo()._note("sign_up", "creator", email)
                env["kol.agreement"].sudo().with_context(lang=lang)._joined(Users.search([("login", "=", email)], limit=1), "creator", "privacy")
                return request.redirect("/my/kol")
        chosen = request.httprequest.form
        return request.render("ittify_kol.join_page", {
            "errors": errors, "form": post, "rows": range(1, ROWS + 1), "page_class": "is-join",
            "niches": env["kol.niche"].sudo().search([]), "niche_ids": ints(chosen.getlist("niche")),
            "talk": env["kol.language"].sudo().search([]), "talk_ids": ints(chosen.getlist("language")),
            "languages": active.items(), "current_lang": lang, "symbol": env.company.currency_id.symbol, "turnstile": turnstile.site_key(env),
        })

    @http.route("/my/kol/accounts", type="http", auth="user", methods=["POST"])
    def my_accounts(self, action="", **post):
        """Creators keep their own prices current and add accounts. Existing offers keep the price they were sent with."""
        partner = request.env.user.partner_id.sudo()
        if not partner.is_kol:
            return request.redirect("/my")
        back = "/my/kol/me?%s=%s#accounts"
        if action == "add":
            accounts, errors = read_accounts(post)
            if errors or not accounts:
                return request.redirect(back % ("error", quote(errors[0] if errors else _("Add at least one account."))))
            for found, followers, views, price in accounts:
                partner._kol_add_account(found, followers, views, price)
                notes.post(partner, f"Added @{found[1]} in the portal. The numbers are the creator's own: check them.")
            if partner.kol_application != "new":
                partner.kol_application = "new"
            return request.redirect(back % ("message", quote(_("Account added. We'll check it."))))
        changed, story = 0, number(post.get("story"))
        if 0 < story <= 1_000_000 and partner.with_context(active_test=False).kol_account_ids.filtered(lambda a: a.platform == "instagram") and not partner.kol_rate_ids.filtered(
                lambda r: r.platform == "instagram" and makes.kind("instagram", r.content_format) == "story"):
            request.env["kol.rate"].sudo().create({"partner_id": partner.id, "platform": "instagram", "content_format": "Story", "price": story})
            notes.post(partner, f"Price for an Instagram Story added in the portal: {story:,.0f}.")
            changed += 1
        for rate in partner.kol_rate_ids:
            price = number(post.get(f"rate_{rate.id}"))
            if 0 < price <= 1_000_000 and price != rate.price:
                notes.post(partner, f"{rate.content_format} on {rate.platform}: price changed from {rate.price:,.0f} to {price:,.0f} in the portal.")
                rate.price = price
                changed += 1
        return request.redirect(back % ("message", quote(_("Prices saved. They apply to new offers.") if changed else _("Nothing changed."))))

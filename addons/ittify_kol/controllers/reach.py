"""Writing to creators who aren't here yet (the team), asking for somebody by name (a brand), and saying "not me" to either (the creator, with or without a login)."""
from urllib.parse import quote

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import request

from ..models.guard import address
from ..models.reach import HOWS
from ..services.roster_csv import ints
from .app import StaffApp, guard
from .brand import BrandChannel
from .join import in_language
from .portal import KolPortal

LANGS = [("en_US", "English"), ("ms_MY", "Malay"), ("zh_CN", "Chinese")]


class TeamReach(StaffApp):

    def _reach_panel(self, partner, lang=""):
        """What the page about a creator who isn't here yet needs, or nothing."""
        if not partner._may_write():
            return None
        lang = lang if lang in dict(LANGS) else partner._reach_lang()
        words, wish = partner._reach_words(lang), partner._reach_wish()
        ways, seen = [], partner.kol_approach_ids
        for way in partner._ways():
            url = f"{way['url']}?text={quote(words)}" if way["url"].startswith("https://wa.me/") else way["url"]
            sent = seen.filtered(lambda a, w=way: a.how == w["how"] and a.state in ("sent", "quiet"))[:1]
            ways.append({**way, "url": url, "label": dict(HOWS)[way["how"]], "sent": sent})
        return {"ways": ways, "words": words, "lang": lang, "langs": LANGS, "wish": wish, "log": seen, "mailed": bool(seen.filtered(lambda a: a.how == "email" and (not wish or a.campaign_id == wish)))}

    @http.route("/app/k/<int:partner_id>/reach", type="http", auth="user", methods=["POST"])
    @guard()
    def reach(self, partner_id, do="", lang="", **post):
        partner = self._creator(partner_id)
        if not partner:
            return request.redirect("/app/creators")
        verb, _sep, how = do.partition(":")

        def act():
            if verb == "mail":
                partner._reach("email", lang=lang)
                return _("Sent. They get one reminder after three days, and then no more.")
            if verb == "sent" and how in dict(HOWS):
                partner._reach(how, lang=lang)
                return _("Noted.")
            if verb == "no":
                partner._reach_stop()
                return _("Nobody will write to them again.")
            raise UserError(_("Unknown action."))
        return self._run(f"/app/k/{partner.id}", act)

    @http.route("/app/creators/reach", type="http", auth="user", methods=["POST"])
    @guard()
    def reach_many(self, **post):
        """Our email to everybody ticked whose profile shows an address."""
        people = request.env["res.partner"].browse(ints(request.httprequest.form.getlist("ids"))).exists()

        def act():
            if not people:
                raise UserError(_("Tick at least one creator."))
            if not request.env["res.users"]._kol_mail_on():
                raise UserError(_("Email isn't connected yet, so nothing would go out. Open a creator to write to them on their profile."))
            sent, without = 0, 0
            for partner in people:
                if not partner._may_write() or not any(w["how"] == "email" for w in partner._ways()):
                    without += 1
                    continue
                try:
                    with request.env.cr.savepoint():
                        partner._reach("email")
                    sent += 1
                except UserError:
                    without += 1
            return (_("%s emails on their way.", sent) if sent != 1 else _("1 email on its way.")) + (" " + _("%s left out: no address, already written to, or enough for today.", without) if without else "")
        return self._run("/app/creators?stage=prospect", act)


class BrandWish(BrandChannel):

    @http.route("/brand/c/<int:campaign_id>/wish", type="http", auth="user", methods=["POST"])
    def wish(self, campaign_id, link="", **post):
        """Somebody the brand has in mind. We ask them; the brand hears whether they want to."""
        campaign = self._campaign(campaign_id)
        if not campaign or campaign.state != "draft" or campaign.is_own:
            return request.redirect(f"/brand/c/{campaign_id}" if campaign else "/brand")
        request.env["kol.security.event"].sudo()._limit("asking for creators", 20, 86400, f"wish{campaign.client_id.commercial_partner_id.id}")
        back = f"/brand/c/{campaign.id}"
        try:
            with request.env.cr.savepoint():
                wish = campaign._wish(link)
        except UserError as exc:
            return request.redirect(f"{back}?error={quote(exc.args[0])}#wish")
        said = _("They don't want to be asked.") if wish.state == "no" else _("We're asking them. If they want to, you see their price here.")
        return request.redirect(f"{back}?message={quote(said)}#wish")


class CreatorWish(KolPortal):

    @http.route("/my/kol/deals/<int:campaign_id>/no", type="http", auth="user", methods=["POST"])
    def wish_no(self, campaign_id, **kw):
        partner = self._kol_partner()
        if not partner:
            return request.redirect("/my")
        campaign = request.env["kol.campaign"].sudo().browse(campaign_id).exists()
        if campaign and campaign._wishes(partner):
            campaign._wish_no(partner.sudo())
        return request.redirect("/my/kol/deals?message=" + quote(_("Noted. We told them it's not for you.")))


class NeverAgain(http.Controller):

    @http.route("/join/no/<string:token>", type="http", auth="public", methods=["GET", "POST"], sitemap=False, csrf=False)
    def never(self, token, lang=None, **post):
        """From the emails: don't write to me again. Opening the page changes nothing, because mail programs open links by themselves; the button does. It takes no form token: the secret
        in the address is enough for this, and mail programs that offer their own button send nothing else."""
        log = request.env["kol.security.event"].sudo()
        log._limit("invitations opened", 60, 3600)
        found = request.env["res.partner"].sudo().search([("kol_reach_token", "=", token)], limit=1) if len(token) >= 20 else None
        if not found:
            log._hit("badlink", address(), 10, 3600)
        done = not found or found.kol_reach_no
        if found and request.httprequest.method == "POST" and not done:
            found._reach_stop()
            done = True
        active, lang = in_language(lang)
        return request.render("ittify_kol.never_again", {"page_class": "is-join", "languages": active.items(), "current_lang": lang, "token": token, "done": done})

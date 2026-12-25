"""A company's own page at /brand/company: who it is, who can sign in, and every payment with its receipt."""
from urllib.parse import quote

from odoo import _, http
from odoo.http import request

from .brand import EMAIL, LINKISH, BrandChannel, _brand

MAX_PEOPLE = 25


class Company(BrandChannel):

    def _people(self, brand):
        return request.env["res.users"].sudo().with_context(active_test=False).search([("partner_id.commercial_partner_id", "=", brand.id), ("share", "=", True)], order="id")

    @http.route("/brand/company", type="http", auth="user")
    def company(self, **kw):
        brand = _brand()
        if not brand:
            return request.redirect("/brand")
        people = self._people(brand)
        waiting = people.filtered(lambda u: u.active and not u.login_date and u.partner_id.signup_type)
        campaigns = request.env["kol.campaign"].sudo().search([("client_id.commercial_partner_id", "=", brand.id), ("amount_paid", ">", 0), ("is_practice", "=", False), *request.env.user._kol_seen()], order="paid_at desc")
        houses = self._houses()
        return self._render("ittify_kol.brand_company", {
            "houses": houses, "sums": houses._sums(), "limited": bool(request.env.user.sudo().kol_house_ids), "agency": brand.kol_client_kind == "agency",
            "people": people.filtered("active"), "me": request.env.user, "links": {u.id: u.partner_id._get_signup_url_for_action(url="/brand")[u.partner_id.id] for u in waiting},
            "campaigns": campaigns, "spent": sum(campaigns.mapped("amount_paid")) - sum(campaigns.mapped("amount_refunded"))})

    @http.route("/brand/company/do", type="http", auth="user", methods=["POST"])
    def company_do(self, action="", **post):
        brand = _brand()
        if not brand or request.env.user.sudo().kol_house_ids:  # someone who only sees some brands has no say over the company
            return request.redirect("/brand")
        log = request.env["kol.security.event"].sudo()

        def back(message="", error=""):
            return request.redirect(f"/brand/company?{'error' if error else 'message'}={quote(error or message)}")

        if action == "save":
            name = (post.get("name") or "").strip()[:120]
            if not name or LINKISH.search(name):
                return back(error=_("The company needs a name, without a web address."))
            brand.write({"name": name, "kol_client_kind": "agency" if post.get("kind") == "agency" else "brand", "phone": (post.get("phone") or "").strip()[:40], "vat": (post.get("reg") or "").strip()[:30] or False, "kol_tin": (post.get("tin") or "").strip()[:20].upper() or False,
                         "kol_sst": (post.get("sst") or "").strip()[:30].upper() or False, "street": (post.get("address") or "").strip()[:200] or False})
            return back(_("Saved."))
        if action == "invite" and request.env.user._kol_must_confirm():
            return back(error=_("Confirm your own email first. We sent a link to %s.", request.env.user.login))
        if action == "invite":
            log._limit("colleague invitations", 20, 86400, f"brand{brand.id}")
            name, email = (post.get("name") or "").strip()[:80], (post.get("email") or "").strip().lower()[:120]
            Users = request.env["res.users"].sudo()
            if not name or not EMAIL.match(email):
                return back(error=_("Type their name and work email."))
            if len(self._people(brand).filtered("active")) >= MAX_PEOPLE:
                return back(error=_("That's the most logins one company can have. Write to us for more."))
            if Users.with_context(active_test=False).search_count([("login", "=", email)]):
                return back(error=_("%s can't be added. Ask them to use another email.", email))
            partner = request.env["res.partner"].sudo().create({"name": name, "parent_id": brand.id, "email": email})
            user = Users.with_context(no_reset_password=True).create({"name": name, "login": email, "partner_id": partner.id, "groups_id": [(6, 0, [request.env.ref("base.group_portal").id])]})
            user.partner_id.signup_prepare()
            template = request.env.ref("ittify_kol.mail_template_brand_colleague", raise_if_not_found=False)
            if template:
                template.sudo().with_context(from_name=request.env.user.name, link=partner._get_signup_url_for_action(url="/brand")[partner.id]).send_mail(partner.id, force_send=False)
            log._note("sign_up", f"Invited by {request.env.user.login}", email)
            return back(_("%s can join from the email we sent, or from the link below.", name) if Users._kol_mail_on() else _("%s can join from the link below. Send it to them.", name))
        if action.startswith("off:"):
            user = self._people(brand).filtered(lambda u: str(u.id) == action[4:] and u != request.env.user)
            if user:
                user.write({"active": False})
                log._note("password", f"Login switched off by {request.env.user.login}", user.login)
                return back(_("%s can't sign in any more.", user.name))
        return back(error=_("Nothing changed."))

    @http.route("/brand/c/<int:campaign_id>/receipt", type="http", auth="user")
    def receipt(self, campaign_id, **kw):
        campaign = self._campaign(campaign_id)
        if not campaign or not campaign.amount_paid or campaign.is_practice:
            return request.redirect("/brand/company")
        kept = campaign.amount_paid - campaign.amount_refunded
        return self._render("ittify_kol.brand_receipt", {"campaign": campaign, "payments": campaign._payments(), "kept": kept, "tax": kept - campaign._without_tax(kept)})

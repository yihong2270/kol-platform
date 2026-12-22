"""Where each kind of login lands. Staff go to the staff app, KOLs to their portal, brands to the brand channel.

Odoo's own back office at /odoo stays for administrators only (accounting set-up, deep settings).
"""
from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers.web import Home

STAFF, ADMIN = "ittify_kol.group_kol_staff", "base.group_system"
GENERIC = ("", "/", "/odoo", "/odoo?", "/web", "/my", "/my/home", "/web/login_successful")


def home_for(uid):
    user = request.env(user=uid)["res.users"].browse(uid)
    if user.has_group(STAFF):
        return "/app"
    if user._is_internal():
        return "/odoo"
    partner = user.partner_id.sudo()
    if partner.is_kol:
        return "/my/kol"
    if partner.commercial_partner_id.is_brand:
        return "/brand"
    return "/my"


class InstaKolHome(Home):

    @http.route()
    def index(self, *args, **kw):
        if not request.db:
            return super().index(*args, **kw)
        return request.redirect(home_for(request.session.uid) if request.session.uid else "/brand")

    def _login_redirect(self, uid, redirect=None):
        if (redirect or "") in GENERIC:
            redirect = home_for(uid)
        return super()._login_redirect(uid, redirect=redirect)

    @http.route()
    def web_client(self, s_action=None, **kw):
        uid = request.session.uid
        if request.db and uid:
            user = request.env(user=uid)["res.users"].browse(uid)
            if user.has_group(STAFF) and not user.has_group(ADMIN):
                return request.redirect("/app")
        return super().web_client(s_action, **kw)

"""Proof that an account belongs to the person who listed it, and official numbers for creators who sign in with the platform."""
import logging
import re
import secrets
from datetime import timedelta
from urllib.parse import quote

from odoo.addons.queue_job.job import identity_exact

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.sql import escape_psql

from ..services import connect, links, notes, platforms, vault
from .reference import TIMEZONE

_logger = logging.getLogger(__name__)
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no look-alikes


class KolAccountVerified(models.Model):
    _inherit = "kol.account"

    verified_by = fields.Selection([("login", "Signed in with the platform"), ("bio", "Code in their bio"), ("staff", "Checked by the team")],
                                   string="Proved by", index=True, copy=False)
    verified_at = fields.Datetime(copy=False)
    verify_code = fields.Char(copy=False, groups="base.group_system")
    verify_asked = fields.Boolean("Wants a person to check", copy=False, index=True)
    link_access = fields.Char(copy=False, groups="base.group_system")   # encrypted, never shown
    link_refresh = fields.Char(copy=False, groups="base.group_system")  # encrypted, never shown
    link_until = fields.Datetime(copy=False, groups="base.group_system")  # empty: it doesn't run out
    link_id = fields.Char(copy=False, index=True, groups="base.group_system")  # the account's number inside that sign-in. It stays when they change their name
    link_error = fields.Char(copy=False)

    def _verified(self, how):
        for account in self:
            account.write({"verified_by": how, "verified_at": fields.Datetime.now(), "verify_asked": False})
            notes.post(account.partner_id, _("@%(handle)s proved: %(how)s.", handle=account.handle.lstrip("@"),
                                             how=dict(self._fields["verified_by"].selection)[how].lower()))

    def _code(self):
        """What the creator puts in their bio. The same one until it has been used."""
        self.ensure_one()
        account = self.sudo()
        if not account.verify_code:
            account.verify_code = "IK-" + "".join(secrets.choice(LETTERS) for _i in range(6))
        return account.verify_code

    def _check_bio(self):
        """True when the code is on the public profile. Raises UserError when we can't look."""
        self.ensure_one()
        try:
            bio = platforms.fetch_bio(self.env, self)
        except platforms.PlatformError as exc:
            self.verify_asked = True
            raise UserError(_("We can't read that profile by machine right now, so someone from our team will check it. Leave the code in your bio until then.")) from exc
        if self._code().lower() not in re.sub(r"\s+", "", bio or "").lower():
            return False
        self._verified("bio")
        self.sudo().verify_code = False
        return True

    # ------------------------------------------------------------ signing in with the platform

    @api.model
    def _linked(self, partner, platform, me):
        """A creator signed in with a platform: put that account on their profile, proved."""
        Account = self.sudo().with_context(active_test=False)
        account = Account.search([("platform", "=", platform), "|", ("handle", "=ilike", me["handle"]), ("handle", "=ilike", f"@{me['handle']}")], limit=1)
        if not account and me.get("link_id"):  # they changed their username since
            account = Account.search([("platform", "=", platform), ("partner_id", "=", partner.id), "|", ("link_id", "=", me["link_id"]), ("external_id", "=", me["link_id"])], limit=1)
        if account and account.partner_id != partner:
            holder = account.partner_id
            if holder._kol_claimable():
                partner._kol_absorb(holder)
            elif account.verified_by == "login" or platform == "instagram" and account.verified_by:  # at Meta whoever looks after an account can share it, not only its owner
                raise UserError(_("@%s is already connected to another login. Write to us if that isn't you.", me["handle"]))
            else:  # the platform just told us whose it is, which beats what somebody typed
                notes.post(holder, _("@%s moved to %s, who signed in with the platform.", me["handle"], partner.name))
                account.partner_id = partner
        if not account:
            account = Account.create({"partner_id": partner.id, "platform": platform, "handle": me["handle"], "followers": me.get("followers") or 0})
        values = {"handle": me["handle"], "profile_url": links.page_of(platform, quote(me["handle"])), "link_error": False, "link_id": me.get("link_id") or False}
        if me.get("external_id"):
            values["external_id"] = me["external_id"]
        if me.get("followers"):
            values["followers"] = me["followers"]
        if me.get("access") and vault.ready():
            values.update(link_access=vault.lock(me["access"]), link_refresh=vault.lock(me["refresh"]) if me.get("refresh") else False,
                          link_until=fields.Datetime.now() + timedelta(seconds=int(me["seconds"])) if me.get("seconds") else False)
        account.write(values)
        account._verified("login")
        account.with_delay(priority=10, description=f"Official numbers of {me['handle']}")._track()
        return account

    def _access(self):
        """A working token, or nothing. Renews it when it's close to running out."""
        self.ensure_one()
        account = self.sudo()
        access = vault.unlock(account.link_access or "")
        if not access or account.platform not in connect.ready(self.env) or account.platform == "instagram" and not account.link_id:
            return ""
        spare = timedelta(minutes=30) if account.platform == "tiktok" else timedelta(days=10)
        if account.link_until and account.link_until - spare < fields.Datetime.now():
            try:
                access, refresh, seconds = connect.renew(self.env, account.platform, access, vault.unlock(account.link_refresh or ""))
            except connect.ConnectError as exc:
                if account.link_until < fields.Datetime.now():
                    account.write({"link_access": False, "link_refresh": False, "link_error": str(exc)})
                    return ""
                return access
            account.write({"link_access": vault.lock(access), "link_refresh": vault.lock(refresh) if refresh else False,
                           "link_until": fields.Datetime.now() + timedelta(seconds=int(seconds)) if seconds else False})
        return access

    def _unlink_login(self):
        self.sudo().write({"link_access": False, "link_refresh": False, "link_until": False, "link_error": False, "link_id": False})

    def _read_numbers(self):
        """Official numbers first; the public ones when there is no sign-in or it stopped working."""
        access = self._access()
        if access:
            try:
                data = connect.read_account(self.env, self.platform, access, self.sudo().link_id)
                self._called(data["handle"])
                return data
            except connect.ConnectError as exc:
                self.link_error = str(exc)[:200]
        return platforms.fetch_account(self.env, self)

    def _called(self, name):
        """The platform says what its owner calls the account now. The old name may be somebody else's by tomorrow, so nothing leads there any more."""
        me, like = self.sudo(), escape_psql(name)
        if name.lower() != (me.handle or "").strip().lstrip("@").lower() and not me.with_context(active_test=False).search_count([
                ("platform", "=", me.platform), ("id", "!=", me.id), "|", ("handle", "=ilike", like), ("handle", "=ilike", f"@{like}")]):
            me.write({"handle": name, "profile_url": links.page_of(me.platform, quote(name))})

    @api.model
    def _cron_renew(self):
        soon = fields.Datetime.now() + timedelta(days=12)
        for account in self.sudo().search([("link_access", "!=", False), ("platform", "=", "instagram"), ("link_until", "<", soon)], limit=200):
            account._access()


class KolPostOfficial(models.Model):
    _inherit = "kol.post"

    official = fields.Boolean("Official numbers", readonly=True, help="Read from the platform with the creator's own sign-in, reach included.")

    def _track(self, exact=False):
        """Creators who signed in with Instagram don't need to send screenshots: their reach comes from Instagram itself."""
        self.ensure_one()
        self = self.sudo()
        done = super()._track(exact)
        account = self.account_id
        if self.platform != "instagram" or not account:
            return done
        access = account._access()
        if not access:
            return done
        if self.content_format == "story":
            return self._track_story(access) or done
        try:
            code = platforms._instagram_shortcode(self.url)
            if not self.external_id or not self.external_id.isdecimal():
                hit = next((p for p in connect.read_account(self.env, "instagram", access, account.link_id)["posts"] if platforms._instagram_shortcode(p["url"] or "") == code), None)
                if not hit:
                    return done
                self.external_id = hit["external_id"]
                self.write({k: hit[k] for k in ("likes", "comments") if hit.get(k) is not None})
            numbers = connect.instagram_insights(self.env, self.external_id, access)
        except connect.ConnectError as exc:
            account.link_error = str(exc)[:200]
            return done
        if numbers.get("reach") is None:
            return done
        self.write({**{k: numbers[k] for k in ("views", "reach", "shares", "saves") if numbers.get(k) is not None},
                    "official": True, "last_error": False, "last_tracked": fields.Datetime.now()})
        self.env["kol.metric.snapshot"].create({"post_id": self.id, "source": "public", "views": self.views, "reach": self.reach, "likes": self.likes,
                                                "comments": self.comments, "shares": self.shares, "saves": self.saves})
        self.booking_id._check_insights_complete()
        return True

    def _track_story(self, access):
        """Instagram gives a Story's numbers while it is up and never again. So they are read now, and once more just before it goes: those count.
        When that doesn't work out, the creator is asked for a screenshot like anyone else."""
        now = fields.Datetime.now()
        try:
            mine = next((s for s in connect.instagram_stories(self.env, access, self.account_id.link_id) if s["posted_at"] and (links.post(s["url"]) or {}).get("id") == self.external_id), None)
        except connect.ConnectError as exc:
            self.account_id.link_error = str(exc)[:200]
            return False
        if not mine:
            return False
        left = mine["posted_at"] + timedelta(hours=24) - now
        last = left <= timedelta(hours=1)
        if not last:
            self.with_delay(priority=5, eta=max(60, int((left - timedelta(minutes=30)).total_seconds())), identity_key=identity_exact,
                            description=f"Last look at a Story of {self.partner_id.name}")._track()
        numbers = connect.instagram_insights(self.env, mine["id"], access, story=True)
        if numbers.get("reach") is None:
            return False
        views = numbers.get("views") or numbers["reach"]
        self.write({"views": views, "story_views": views, "reach": numbers["reach"], "shares": numbers.get("shares") or 0, "official": last, "last_error": False, "last_tracked": now,
                    "posted_on": fields.Datetime.context_timestamp(self.with_context(tz=TIMEZONE), mine["posted_at"]).date()})
        self.env["kol.metric.snapshot"].create({"post_id": self.id, "source": "public", "views": views, "story_views": views, "reach": self.reach, "shares": self.shares})
        self.booking_id._check_insights_complete()
        return True


class ResPartnerVerified(models.Model):
    _inherit = "res.partner"

    def _kol_verified(self):
        """At least one account is proved to be theirs."""
        self.ensure_one()
        return bool(self.sudo().with_context(active_test=False).kol_account_ids.filtered("verified_by"))

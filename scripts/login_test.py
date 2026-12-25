"""Getting in: a first password, a lost one, showing that an email address is yours, and what is said while email isn't connected. Run it in an Odoo
shell on a TEST database, with no server running on it:

    odoo shell -d test --no-http < scripts/login_test.py

The pages themselves are opened by scripts/smoke_test.py. What this one plays with is in scripts/test_kit.py. It says "All good" at the end.
"""
import html
import os
import re
from urllib.parse import parse_qs, urlparse

from odoo.modules import get_module_path

exec(open(os.path.join(get_module_path("ittify_kol"), "..", "..", "scripts", "test_kit.py")).read())  # noqa: F821
Users, Mail, Link = env["res.users"].with_context(no_reset_password=True), env["mail.mail"].sudo(), env["kol.brand.creator"]


def login(partner, name, **more):
    return Users.create({"login": f"{name}.{stamp}@example.com", "partner_id": partner.id, "groups_id": [(6, 0, env.ref("base.group_portal").ids)], **more})


def came_in(user):
    env["res.users.log"].with_user(user).sudo().create({"create_uid": user.id})
    env.cr.execute("UPDATE res_users_log SET create_uid = %s WHERE id = (SELECT max(id) FROM res_users_log)", [user.id])
    env.invalidate_all()


def address(partner, piece):
    """The link in the last email to them that has `piece` in it."""
    mail = Mail.search([("recipient_ids", "in", partner.ids)], order="id desc", limit=1)
    found = [html.unescape(link) for link in re.findall(r'href="([^"]+)"', str(mail.body_html or "")) if piece in link]
    return found[0] if found else ""


def token(link, name="token"):
    return (parse_qs(urlparse(link).query).get(name) or [""])[0]


def works(link):
    return bool(env["res.partner"].sudo()._get_partner_from_token(token(link)))


print("A first password")
nadia = creator("Nadia", tiktok=(20_000, 800))
check("nobody without a login gets a link", nadia._kol_first_link() == "")
nadia.action_kol_invite_link()
old = nadia.kol_invite_url
check("the link opens", works(old) and works(nadia._kol_first_link()))
nadia.sudo().signup_type = False  # what days, or another link, do to it
check("one that was kept can stop working", not works(old))
c = draw(rows=[("m", "Main", 1, "any")], stages=[("m", "Post", "tiktok", 1, 5, 8)])
pay(c)
offer = c.booking_ids.filtered(lambda b: b.partner_id == nadia)[:1]
mails()
env.ref("ittify_kol.mail_template_kol_offer").send_mail(offer.id)
check("so an offer brings a new one", works(address(nadia, "/web/signup")), address(nadia, "/web/signup"))
user = nadia.user_ids
Users.sudo().signup({"password": "kopi hujan 7 payung"}, token(address(nadia, "/web/signup")))
check("choosing it isn't a change somebody has to be warned about", mails("security") == 0)
came_in(user)
check("after that no email talks about a first time", nadia.kol_portal_state == "active" and nadia._kol_first_link() == "")
env.ref("ittify_kol.mail_template_kol_offer").send_mail(offer.id)
check("not the next offer either", address(nadia, "/web/signup") == "" and address(nadia, "/my/kol/booking/"))
mails()
user.write({"password": "teh tarik 9 cawan"})
check("changing it later is", mails("security") == 1)

print("A lost one")
Users._kol_password_link(user.login)
link = address(nadia, "/web/reset_password")
check("the email has a link that works", mails("new_password") == 1 and works(link), link)
user.kol_email_unsure = True
check("and shows whose inbox it is", Users._kol_email_owner(token(link, "t")) == user, link)
Users._kol_email_owner(token(link, "t"))._kol_email_mine()
check("so the address counts as theirs", not user.kol_email_unsure)
check("nobody else's", not Users._kol_email_owner("nonsense") and not Users._kol_email_owner(""))
Users._kol_password_link(f"nobody.{stamp}@example.com")
check("somebody we don't know gets nothing", mails() == 0)

print("People who came before email was connected")
type(env["res.users"])._kol_mail_on = lambda self: False
early = login(Partner.create({"name": "Early Bird", "parent_id": brand.id, "email": f"early.{stamp}@example.com"}), "early", kol_email_unsure=True)
early._kol_ask_email()
Users._kol_ask_late()
check("nothing is asked while there's no way to", mails() == 0 and not early.kol_email_asked and not early._kol_must_confirm())
own = Link.create({"brand_id": brand.id, "partner_id": nadia.id, "name": "Nadia", "email": f"nadia.{stamp}@example.com"})
check("an invitation doesn't count as sent", own._mail_invite() == 0 and not own.mailed_at and own.state == "listed")
type(env["res.users"])._kol_mail_on = lambda self: True
Users._kol_ask_late()
check("then they get their link", mails("confirm_email") >= 1 and early.kol_email_asked and early._kol_must_confirm())
Users._kol_ask_late()
check("once", mails("confirm_email") == 0)
check("and the invitation goes out", own._mail_invite() == 1 and own.mailed_at and own.state == "invited" and mails("kol_brand_invite") == 1)
check("Odoo's own welcome is gone", not env["kol.setup"]._setup_quiet() or not env.ref("auth_signup.mail_template_user_signup_account_created", raise_if_not_found=False))
done()

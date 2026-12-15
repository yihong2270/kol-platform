"""System notes on a record's history, written as OdooBot so they never depend on the user's own email setup."""


def post(record, body):
    bot = record.env.ref("base.partner_root")
    return record.sudo().message_post(body=body, author_id=bot.id, message_type="comment", subtype_xmlid="mail.mt_note")

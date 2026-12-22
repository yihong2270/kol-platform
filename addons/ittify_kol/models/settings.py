from odoo import fields, models

P = "ittify_kol."


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    kol_anthropic_api_key = fields.Char("Anthropic API key", config_parameter=P + "anthropic_api_key")
    kol_anthropic_model = fields.Char("Claude model", config_parameter=P + "anthropic_model",
                                      default="claude-haiku-5-5")
    kol_meta_access_token = fields.Char("Meta access token", config_parameter=P + "meta_access_token")
    kol_meta_ig_user_id = fields.Char("InstaKOL Instagram user ID", config_parameter=P + "meta_ig_user_id")
    kol_youtube_api_key = fields.Char("YouTube Data API key", config_parameter=P + "youtube_api_key")
    kol_tikhub_api_key = fields.Char("TikHub API key", config_parameter=P + "tikhub_api_key")
    kol_tikhub_cap = fields.Integer("TikHub requests per month (cap)", config_parameter=P + "tikhub_monthly_request_cap",
                                    default=25000)
    kol_whatsapp_token = fields.Char("WhatsApp Cloud API token", config_parameter=P + "whatsapp_token")
    kol_whatsapp_phone_id = fields.Char("WhatsApp phone number ID", config_parameter=P + "whatsapp_phone_number_id")
    kol_whatsapp_template = fields.Char("Reminder template name", config_parameter=P + "whatsapp_reminder_template",
                                       default="insights_reminder")
    kol_match_tolerance = fields.Float("Screenshot vs public tolerance", config_parameter=P + "screenshot_match_tolerance",
                                       default=0.10, help="0.10 = screenshots may differ from public numbers by 10%.")
    kol_default_markup = fields.Float("Default markup on KOL fee (%)", config_parameter=P + "default_markup",
                                      default=30.0,
                                      help="Client price starts at the KOL fee plus this markup. Staff can change it per KOL.")
    kol_brevo_api_key = fields.Char("Brevo API key", config_parameter=P + "brevo_api_key")
    kol_email_from = fields.Char("Send email as", config_parameter=P + "email_from",
                                 help="A sender address verified in Brevo, for example hello@instakol.my.")
    kol_stripe_secret_key = fields.Char("Stripe secret key", config_parameter=P + "stripe_secret_key")
    kol_stripe_webhook_secret = fields.Char("Stripe webhook signing secret", config_parameter=P + "stripe_webhook_secret")
    kol_min_budget = fields.Float("Minimum brand budget", config_parameter=P + "min_budget", default=1000.0)
    kol_offer_hours = fields.Integer("Hours a KOL has to answer an offer", config_parameter=P + "offer_hours", default=48)

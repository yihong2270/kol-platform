"""Plain SQL views for Metabase. Metabase connects with a read-only database user to these views only.

They contain no IC numbers or bank details.
"""
from odoo import fields, models, tools


class KolReportPost(models.Model):
    _name = "kol.report.post"
    _description = "Report: one row per post"
    _auto = False

    campaign_id = fields.Many2one("kol.campaign")
    campaign_name = fields.Char()
    client_name = fields.Char()
    kol_name = fields.Char()
    platform = fields.Char()
    content_format = fields.Char()
    url = fields.Char()
    posted_on = fields.Date()
    fee = fields.Float()
    views = fields.Integer()
    reach = fields.Integer()
    impressions = fields.Integer()
    story_views = fields.Integer()
    likes = fields.Integer()
    comments = fields.Integer()
    shares = fields.Integer()
    saves = fields.Integer()
    engagements = fields.Integer()
    has_kol_numbers = fields.Boolean()

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT p.id AS id,
                       c.id AS campaign_id,
                       c.name AS campaign_name,
                       client.name AS client_name,
                       kol.name AS kol_name,
                       p.platform,
                       p.content_format,
                       p.url,
                       p.posted_on,
                       COALESCE(b.agreed_fee, b.proposed_rate) /
                           NULLIF((SELECT COUNT(*) FROM kol_post p2 WHERE p2.booking_id = b.id), 0) AS fee,
                       p.views, p.reach, p.impressions, p.story_views,
                       p.likes, p.comments, p.shares, p.saves, p.engagements,
                       EXISTS (SELECT 1 FROM kol_submission s
                               WHERE s.post_id = p.id AND s.state = 'approved') AS has_kol_numbers
                  FROM kol_post p
                  JOIN kol_booking b ON b.id = p.booking_id
                  JOIN kol_campaign c ON c.id = b.campaign_id
                  JOIN res_partner kol ON kol.id = b.partner_id
                  LEFT JOIN res_partner client ON client.id = c.client_id
                 WHERE b.state NOT IN ('cancelled', 'declined') AND c.active
            )""")


class KolReportCampaign(models.Model):
    _name = "kol.report.campaign"
    _description = "Report: one row per campaign"
    _auto = False

    campaign_name = fields.Char()
    client_name = fields.Char()
    start_date = fields.Date()
    end_date = fields.Date()
    target_views = fields.Integer()
    kol_count = fields.Integer()
    total_fees = fields.Float()
    views = fields.Integer()
    reach = fields.Integer()
    engagements = fields.Integer()
    cost_per_view = fields.Float()
    cost_per_engagement = fields.Float()

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                SELECT c.id AS id,
                       c.name AS campaign_name,
                       client.name AS client_name,
                       c.start_date, c.end_date, c.target_views,
                       COUNT(DISTINCT b.partner_id) AS kol_count,
                       (SELECT COALESCE(SUM(COALESCE(b2.agreed_fee, b2.proposed_rate)), 0)
                          FROM kol_booking b2 WHERE b2.campaign_id = c.id AND b2.state NOT IN ('cancelled', 'declined')) AS total_fees,
                       COALESCE(SUM(p.views), 0) AS views,
                       COALESCE(SUM(p.reach), 0) AS reach,
                       COALESCE(SUM(p.engagements), 0) AS engagements,
                       (SELECT COALESCE(SUM(COALESCE(b2.agreed_fee, b2.proposed_rate)), 0)
                          FROM kol_booking b2 WHERE b2.campaign_id = c.id AND b2.state NOT IN ('cancelled', 'declined'))
                           / NULLIF(SUM(p.views), 0) AS cost_per_view,
                       (SELECT COALESCE(SUM(COALESCE(b2.agreed_fee, b2.proposed_rate)), 0)
                          FROM kol_booking b2 WHERE b2.campaign_id = c.id AND b2.state NOT IN ('cancelled', 'declined'))
                           / NULLIF(SUM(p.engagements), 0) AS cost_per_engagement
                  FROM kol_campaign c
                  LEFT JOIN res_partner client ON client.id = c.client_id
                  LEFT JOIN kol_booking b ON b.campaign_id = c.id AND b.state NOT IN ('cancelled', 'declined')
                  LEFT JOIN kol_post p ON p.booking_id = b.id
                 WHERE c.active
                 GROUP BY c.id, client.name
            )""")

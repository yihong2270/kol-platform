-- Metabase: New > SQL query, database "InstaKOL (reports)". Add a filter variable {{campaign}} of type Text.
-- Save as "Campaign summary" and add to a dashboard together with the per-post query below.

SELECT campaign_name                          AS "Campaign",
       client_name                            AS "Client",
       kol_count                              AS "KOLs",
       total_fees                             AS "Total fees (RM)",
       views                                  AS "Views",
       target_views                           AS "Target views",
       ROUND(100.0 * views / NULLIF(target_views, 0), 1) AS "% of target",
       reach                                  AS "Reach (KOL-submitted)",
       engagements                            AS "Engagements",
       ROUND(cost_per_view::numeric, 4)       AS "Cost per view (RM)",
       ROUND(cost_per_engagement::numeric, 3) AS "Cost per engagement (RM)"
  FROM kol_report_campaign
 WHERE campaign_name = {{campaign}};

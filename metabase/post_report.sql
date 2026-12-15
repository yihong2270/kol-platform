-- Per-post table for the campaign report. Same {{campaign}} variable.

SELECT kol_name        AS "KOL",
       platform        AS "Platform",
       content_format  AS "Type",
       posted_on       AS "Posted",
       url             AS "Link",
       views           AS "Views",
       reach           AS "Reach",
       likes           AS "Likes",
       comments        AS "Comments",
       shares          AS "Shares",
       saves           AS "Saves",
       engagements     AS "Engagements",
       ROUND((fee / NULLIF(views, 0))::numeric, 4) AS "Cost per view (RM)",
       CASE WHEN has_kol_numbers THEN 'Public + KOL-submitted' ELSE 'Public only' END AS "Source"
  FROM kol_report_post
 WHERE campaign_name = {{campaign}}
 ORDER BY views DESC NULLS LAST;

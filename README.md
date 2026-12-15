# ITTIFY KOL system

KOL roster, campaign sheets, a separate KOL portal, AI-read insight screenshots, client reports and the payment list for finance.

It is built from open-source parts, with one custom Odoo module (`addons/ittify_kol`) of about 2,900 lines of views, rules and logic.

## What comes from where

| Need | Open-source part used as-is | What the custom module adds |
| --- | --- | --- |
| Staff screens, search, filters, Excel export | Odoo Community 18 (LGPL): list, kanban and form views, export | KOL fields, campaign, booking, post and submission records |
| Logins kept apart | Odoo user types: *portal* users (KOLs) can never open the back office; *internal* users (staff) | Two staff groups: Campaign staff and Campaign manager |
| Staff two-step login | Odoo `auth_totp` | - |
| KOL portal | Odoo `/my` customer portal, password set by Odoo's portal invitation email | Three portal pages: my campaigns, payment details, one campaign |
| IC and bank details hidden from staff | Odoo field groups and record rules | Rules so only Campaign managers see KOL IC numbers and bank accounts |
| Email reminders | Odoo mail and templates, sent through Brevo SMTP | Insight-request email |
| Scheduled jobs | Odoo scheduled actions (`ir.cron`) | Tracking, AI reading, reminders, bills |
| Vendor bills | Odoo Invoicing (Community) | Draft bill per approved booking |
| Client reports | Metabase (AGPL) | Two SQL views and two report queries |

Baserow and Activepieces from the earlier design are not needed: Odoo already covers the database screens, access rules and scheduled jobs.

## How the workflow maps to the system

| Step | Where it happens |
| --- | --- |
| A. Track posts and numbers | Scheduled job: Instagram Business Discovery, YouTube Data API, TikHub (TikTok, XHS). Live campaign KOLs daily, active roster weekly, everyone else monthly. |
| B. Tag niches | Scheduled job: Claude tags from your niche list. Tags typed by staff (`Niches set by staff`) are never overwritten. |
| C. Find KOLs for a brief | Campaign > **Find KOLs for this brief**: filters on platform, language and budget, scores with the agreed weights, Claude explains the top 50. |
| 1. Outreach | KOL contact > **Invite to KOL portal** (Odoo sends the sign-up email). |
| 2. Details form | KOL portal > Payment details. IC and bank go only to campaign-manager fields. A bank change archives the old account and asks for a phone check. |
| 3-4. Propose and approve | Campaign sheet tab: KOL fee and client price per KOL (client price starts at the fee plus the default markup, 30%, set in Settings). **Download proposal (Excel)** gives the client sheet: KOLs, numbers and client prices, never fees or margins. **Approve** per row. Approval locks the fee and the client price; only a Campaign manager can unlock them. |
| 5. Post | KOL pastes post links in the portal. Public numbers are pulled on days 1, 3, 7 and 30, and daily while the campaign runs. |
| 6. Screenshots, 7 days | **End campaign** emails and WhatsApps every KOL. Reminders on days 3, 5 and 7, then a to-do for the campaign owner. Claude reads uploads; checks compare with public numbers; only exceptions reach **Screenshots to review**. |
| 7. Report | Metabase dashboard from `kol_report_campaign` and `kol_report_post`. Paste its link on the campaign. |
| 8. Payment | Approved insights create a draft vendor bill. **Payment list** (Campaign managers only) > select rows > **Download for finance (Excel)** > send to finance through a restricted link > **Mark paid**. Each download is noted on the booking. |

## Staff back office

- **Overview** (the KOL app's home page): cards counting what needs attention, in three columns: selling, running, closing and paying. Red numbers are problems (overdue insights, missing IC or bank details, tracking errors, screenshots to review, payments due within 7 days). Click a card to open the list. Payment cards show only to Campaign managers.
- **Campaigns:** reference numbers (KC2026-001), pipeline board by stage, client total, KOL fees, margin, budget left, views and client cost per view. Smart buttons for KOLs, posts, screenshots to review and bills.
- **Roster:** filter by niche and language from the side panel, by size (under 10k, 10k to 100k, 100k and up) and reliability. Shows platforms, total followers and best median views.
- **Analysis** (Campaign managers): campaign money by client and quarter, margin by month, KOL earnings and margin, post results.
- **Company:** on every start the system makes sure the company is ITTIFY, in Malaysia, in MYR, with the Malaysian chart of accounts and the Kuala Lumpur time zone. Currency and chart only change while there are no accounting entries.
- **Brand colour:** one line in `addons/ittify_kol/static/src/scss/primary_variables.scss`.

## Deploy on Railway (Pro plan, Singapore region)

1. **Postgres:** New > Database > PostgreSQL.
2. **Odoo:** New > GitHub repo (this folder). Settings > Build: Dockerfile path `odoo/Dockerfile`. Add a volume at `/var/lib/odoo`.
   Variables:
   - `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`: reference the Postgres service variables
   - `ODOO_MASTER_PASSWORD`: a long random string
   - `ODOO_DB_NAME`: `ittify`
   - `ODOO_INIT`: `1` for the first deploy only, then delete it
   - `ODOO_ADMIN_PASSWORD`: the `admin` login's password, set on every start
   - `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`: from Brevo > SMTP and API
3. **Metabase:** New > Docker image `metabase/metabase`. Run `metabase/setup.sql` on Postgres first. Variables: `MB_DB_TYPE=postgres`, `MB_DB_DBNAME=metabase`, `MB_DB_HOST/PORT/USER/PASS` from Postgres, `JAVA_TOOL_OPTIONS=-Xmx1g`. In Metabase, add the database `ittify` with the `metabase_reader` login. It can only read the two report views.
4. **Backups:** Postgres > Backups: daily. Add Railway's "Postgres S3 Backups" template pointed at a Cloudflare R2 bucket for a copy outside Railway.
5. **Domains:** one domain for the KOL portal (for example `kol.ittify.my`, which KOLs use at `/my`) and one for Metabase.

## First-day setup in Odoo

1. Sign in as `admin` with the `ODOO_ADMIN_PASSWORD` variable. To change it, change the variable and redeploy. Turn on two-step login under Settings > Users.
2. Settings > Users: give campaign staff **Campaign staff**, and the people allowed to see IC and bank details **Campaign manager**. Finance needs no login.
3. KOL > Configuration > Settings: paste the API keys (Claude, Meta, YouTube, TikHub, WhatsApp). Set the TikHub monthly cap.
4. Replace the starter niche list (KOL > Roster > KOLs > any KOL > Niches) with ITTIFY's own.
5. Import the roster: `python3 scripts/import_roster.py roster.csv --url https://kol.ittify.my --user you@ittify.my --dry-run`, check, then run without `--dry-run`.
6. Settings > Translations: add Malay and Chinese so the portal can be translated.

## Accounts you need

| Service | Used for | Setup |
| --- | --- | --- |
| Anthropic Console | Claude API (`claude-haiku-5-5`) | API key |
| Meta for Developers | Instagram Business Discovery | Business app, ITTIFY's own Instagram professional account, long-lived token. Advanced Access may need App Review. |
| Google Cloud | YouTube Data API v3 | API key |
| TikHub | TikTok and XHS public numbers | API key. **Check the endpoint paths** in `services/config.py` against TikHub's current docs; responses are parsed by key name. |
| Meta WhatsApp Cloud API | Reminders | Phone number ID, token, and an approved utility template `insights_reminder` with 3 variables: name, campaign, due date |
| Brevo | Email | SMTP login |

## What was tested

Installed on a clean Odoo 18 Community database and run end to end: shortlist, approval, fee lock, post, campaign end, screenshot submission, review, approval, bill, payment list, paid, both report views, staff blocked from IC and bank accounts. The KOL portal was tested over HTTP as a signed-in KOL: back office blocked, details form with IC validation, bank change, post link check, screenshot upload, other KOLs' bookings hidden.

Not tested, because no API keys were available: live calls to Claude, Meta, YouTube, TikHub and WhatsApp. Test them first with the 10-15 screenshot reading test and the 200-KOL pilot.

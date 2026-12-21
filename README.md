# ITTIFY KOL system

A self-serve creator campaign channel: a brand signs up, describes its product, budget and dates, gets an AI-built plan of creators, pays online, and the campaign runs itself. Behind it: the KOL roster, AI-read insight screenshots, a separate KOL portal and the payment list for finance.

It is built from open-source parts. One custom Odoo module (`addons/ittify_kol`) holds ITTIFY's own records, rules and screens.

## What comes from where

| Need | Open-source part used as-is | What the custom module adds |
| --- | --- | --- |
| Data, staff screens, search, Excel export | Odoo Community 18 (LGPL) | KOL, campaign, booking, post and submission records |
| Modern back-office look, app sidebar, phone layout | MuK Backend Theme (LGPL), in `addons/muk_web_*` | ITTIFY colours and logo, applied on start |
| Background jobs with retries and a job list | OCA `queue_job` (LGPL), in `addons/queue_job` | One job per account, post and screenshot upload |
| Front door, compression, security headers | Caddy (Apache-2.0), in the same container | `odoo/Caddyfile` |
| Logins kept apart | Odoo user types: *portal* users (KOLs) can never open the back office | Two staff groups: Campaign staff and Campaign manager |
| Staff two-step login | Odoo `auth_totp` | - |
| IC and bank details hidden from staff | Odoo field groups and record rules | Only Campaign managers see KOL IC numbers and bank accounts |
| Vendor bills | Odoo Invoicing with the Malaysian chart of accounts | Draft bill as soon as a KOL's insights are approved |
| Charts | Chart.js, bundled with Odoo | Staff dashboard |

Metabase is no longer needed for the client report: the report is now a page in this system. The two SQL views in `metabase/` remain for anyone who wants ad-hoc analysis later.

## The self-serve brand channel

| Step | Where it happens |
| --- | --- |
| Sign up | **/brand**: a landing page, then **Start a campaign**: company, name, work email, password. Brands are portal users: they never see the back office, other brands, creators' names before they accept, KOL fees or margins. |
| Describe | **/brand/new**: product, what it is and who it's for, objective (be seen, get engagement, send traffic), platforms, languages (or let the AI decide), budget (minimum in Settings, default RM 1,000), dates (from 3 days ahead), competitors to avoid. |
| AI plan | The AI reads the description and picks niches, languages and audience; the roster is scored for the brief; the budget is filled with the best value creators for the objective (fit x expected views, or engagement, per ringgit), up to 12. Only roster KOLs with an email and a usual rate are offered. The brand sees **Creator A, B, C**: platform, city, followers, typical views, engagement, deliverable, price and why they fit; expected views, total and cost per view. They can remove creators, change the budget, fill it or rebuild the plan. |
| Pay | **Pay by card or FPX** opens Stripe Checkout for the plan total (MYR). Payment is confirmed on return and by Stripe's signed webhook (`/brand/stripe/webhook`). |
| Creators confirm | Each KOL gets an email and a portal offer: brand, product, deliverable, dates and their own fee. They have 48 hours (Settings) to accept or decline. Accepting locks the fee. A decline or no answer offers that money to the next best creators who fit it; whatever can't be placed is refunded to the brand through Stripe straight away. The brand sees each creator's name and account once they accept, and gets an email when all offers are answered. |
| Runs itself | Every hour: on the start date the campaign goes live (brand emailed); if nobody accepted, the brand is refunded in full. After the end date insights are requested; once all are in, or 3 days after the deadline, the report goes to the brand. The brand's campaign page shows each post and its numbers, then the live report. |
| Staff | Self-serve campaigns carry a **Self-serve** ribbon and a **Brand and payment** tab (paid, refunded, committed, free money). Staff only review doubtful screenshots and pay KOLs from the payment list. Keep each roster KOL's email and usual rates up to date: that is what makes them bookable. |

## Staff tools (also used for managed campaigns)

| Step | Where it happens |
| --- | --- |
| Start of day | **Overview**: campaigns by stage, a list of what needs action (overdue insights, screenshots to review, missing IC or bank details, payments due), money booked this quarter, the next 14 days of deadlines. Every row opens the records behind it. |
| 1. Brief | **New campaign**: client, dates, budget, platforms, languages, niches, audience, competitor brands to avoid. |
| Explore | **KOL > Explore**: the roster as cards with followers, median views, engagement, platforms, niches, languages and usual rate. Filter by platform, size, language, niche and track record; sort by followers, views, engagement, rate or views per ringgit. Click a card for the KOL in depth: every account, follower trend, recent posts, rates, past campaigns with us, notes. Pick several and add them to a campaign's shortlist. |
| 2. Shortlist | **Find KOLs for this brief** scores each KOL who meets the brief (niche 30, audience 25, views for the price 25, track record 10, no competitor posts 10), Claude explains the top 50, and Explore opens ranked for that brief with the fit score and reason on each card. Staff pick who goes on the shortlist; nothing is added automatically. The campaign sheet then shows followers, median views, KOL fee, client price, margin and fit. Add a KOL by hand and the system fills in their account, usual rate and client price. |
| New KOLs | **Roster > Add prospects from links**: paste profile links found anywhere (ZXKOL, a hashtag search, a client's wish list), one per line. Each becomes a prospect, tagged in Explore, and the system starts reading their numbers. ZXKOL has no connection of its own: its finds come in as links. **Move to roster** once they agree to work with ITTIFY. |
| Niche tags | The AI tags a KOL by itself only when it is sure. Otherwise its suggestion waits in **Niche tags to confirm** (on the Overview): accept or dismiss, one by one or in bulk. Accepted tags are locked so the AI won't change them. |
| Outreach | On the KOL's profile, **Create portal invite link** makes their login and a personal link to send by WhatsApp; **Email the invite** sends Odoo's invitation instead. The profile shows whether they are not invited, invited or using the portal. |
| 3. Propose | Client price starts at the KOL fee plus the default markup (30%, in Settings). **Client shortlist link** opens a view-only page for the client: each proposed KOL with accounts, numbers, deliverables and the client price, no login. **Proposal (Excel)** gives the same as a sheet. Neither ever shows fees or margins. **Send shortlist to client** moves the campaign on. |
| 4. Approve | The client tells you who to go ahead with. **Approve** per row, or select rows in KOLs > **Client approved**. Approval locks the fee and client price; only a Campaign manager can unlock them. KOLs not approved are dropped. |
| 5. Run | **Start campaign**. KOLs paste post links in the portal (staff can add them too). The sheet shows posts in against posts agreed. **Remind KOLs** chases everyone who still owes a link. Public numbers are read on days 1, 3, 7 and 30, and daily while the campaign runs. |
| 6. Insights, 7 days | **End campaign and request insights** emails and WhatsApps every KOL. Automatic reminders on days 3, 5 and 7, then a to-do for the campaign owner. Claude reads each upload within a minute; only doubtful ones reach **Screenshots to review**, where the images sit beside the numbers and the public counts. Rejecting with a reason asks the KOL to resend. |
| 7. Report | **Client report** opens a live page with a secret link: views, reach, engagements, cost per view, results by platform, creator and post. No login for the client; **Save as PDF** prints it. It never shows KOL fees or margins. **Reset link** cancels an old link. |
| 8. Pay | A draft vendor bill is made the moment a KOL's insights are approved. **Payment list** (Campaign managers only) > select rows > **Download for finance (Excel)** > after finance confirms, **Mark paid**. The campaign closes itself when everyone is paid. |

Roster: each KOL has a profile page with social accounts, usual rates, campaign history, portal status and, for managers, payment details. Filter by niche, language, size and reliability.

## Who can do what

| | Campaign staff | Campaign manager |
| --- | --- | --- |
| Roster, campaigns, shortlists, proposals, reminders, screenshot review, client report | Yes | Yes |
| See KOL IC numbers and bank accounts | No | Yes |
| Unlock an agreed fee | No | Yes |
| Payment list, Excel for finance, mark paid | No | Yes |
| Margin analysis | No | Yes |

Each campaign step also checks the stage on the server, so a step can't be run twice or out of order.

## What clients and KOLs can never see

KOL fees, margins and markups stay inside the back office.

- **Client report page:** built from results and the client's own total only. KOL fees and margins are not in the page at all.
- **Proposal Excel:** one sheet with KOLs, their numbers and client prices. The "Why this KOL" text is written by AI, so the AI is never given rates, and any sentence that mentions money, scores or ratings is removed before export.
- **KOLs:** a KOL login sees only that KOL's own agreed fee. It cannot read client prices, margins or other KOLs' records.
- **No login:** staff downloads (proposal, payment list, backup) refuse anyone who isn't signed in as staff.

`scripts/check_client_privacy.py` tests all of this against a running system: it reads the real fees and margins as staff, then fails if any of those figures or words appear in a client report, a proposal or the KOL portal.

## Deploy on Railway (Singapore region)

1. **Postgres:** a PostgreSQL service whose user is not `postgres` (Odoo refuses that user).
2. **Odoo:** a service built from this repo (`railway.json` points at `odoo/Dockerfile` and sets the health check). Volume at `/var/lib/odoo`.
   Variables:
   - `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`: reference the Postgres service variables
   - `ODOO_MASTER_PASSWORD`: a long random string
   - `ODOO_DB_NAME`: `ittify`
   - `ODOO_ADMIN_PASSWORD`: the `admin` login's password, set on every start
   - `PORT`: `8069`
   - API keys, any of: `ANTHROPIC_API_KEY`, `YOUTUBE_API_KEY`, `TIKHUB_API_KEY`, `META_ACCESS_TOKEN`, `META_IG_USER_ID`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. A key typed in KOL > Configuration > Settings wins over the variable.
   - Payments: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. In Stripe, add a webhook to `https://<your domain>/brand/stripe/webhook` for `checkout.session.completed` and `checkout.session.async_payment_succeeded`, and switch on FPX and cards. Without the key, brands can build plans but the pay button says online payment opens soon.
   - Email: `BREVO_API_KEY` and `EMAIL_FROM` (a sender verified in Brevo). Emails then go through Brevo's web API, which works on Railway's Hobby plan (that plan blocks SMTP). Without the key, Odoo uses SMTP with `SMTP_USER` and `SMTP_PASSWORD`.
   - Optional: `ODOO_WORKERS` (default 2), `QUEUE_WORKERS` (default 2), `ODOO_PROXY=0` to run one Odoo process without Caddy.

How a start works (`odoo/start.sh`): install the module if the database is new, otherwise update it, run the setup step (company in Malaysia and MYR, theme, portal languages, admin password, a check of every API key with the result written to the log as `ITTIFY check: ...`), then start Caddy on `$PORT` in front of Odoo's worker processes. Railway only switches to a new deploy once `/web/health` answers, so a broken build never replaces a working one.

**Backups:** a full database dump is written to the Odoo volume every night and the newest 7 are kept. KOL > Configuration > Settings shows the last backup, with **Back up now** and **Download latest**. Download one now and then to keep a copy outside Railway.

## First-day setup

1. Sign in as `admin` with the `ODOO_ADMIN_PASSWORD` variable. Turn on two-step login under Settings > Users.
2. Settings > Users: give campaign staff **Campaign staff**, and the people allowed to see IC and bank details **Campaign manager**. Finance needs no login.
3. Add the API keys (as Railway variables or in KOL > Configuration > Settings), then press **Test connections**.
4. Replace the starter niche list with ITTIFY's own.
5. Import the roster: `python3 scripts/import_roster.py roster.csv --url https://<your domain> --user you@ittify.my --dry-run`, check, then run without `--dry-run`.

## Accounts you need

| Service | Used for | Setup |
| --- | --- | --- |
| Anthropic Console | Claude API (`claude-haiku-5-5`): reads screenshots, tags niches, explains matches | API key |
| Meta for Developers | Instagram Business Discovery | Business app, ITTIFY's own Instagram professional account, long-lived token. Advanced Access may need App Review. |
| Google Cloud | YouTube Data API v3 | API key |
| TikHub | TikTok and XHS public numbers | API key. The endpoint paths in `services/config.py` are unverified; **Test connections** reports whether the response has the expected fields. |
| Meta WhatsApp Cloud API | Reminders | Phone number ID, token, and an approved utility template `insights_reminder` with 3 variables: name, campaign, due date |
| Brevo | Email (portal invites, reminders, offers, brand updates) | API key and a verified sender address |
| Stripe | Brands pay campaigns (card, FPX), refunds | Secret key and webhook signing secret; Malaysian Stripe account |

## Look and languages

- **Logo:** imported once from ittify.com on the server (`kol.setup._setup_brand()`) and used in the sidebar, login page, client report, shortlist page, KOL portal, browser tab and app icon. To change it, upload a new one under Settings > Companies.
- **Colours:** ITTIFY's purple top bar, a white sidebar carrying the logo, and the logo's teal-to-purple gradient as a thin line under page headings. Values are in `models/setup.py` (`THEME_COLORS`, `THEME_APPBAR`); bump `THEME_VERSION` to re-apply them.
- **KOL portal** at `/my/kol`: phone-first, with the next thing to do, a campaign timeline, uploads with previews, money and profile. It runs in English, Malay and Chinese (`i18n/ms.po`, `i18n/zh_CN.po`); the KOL switches language at the top.

## Where it runs

Railway project "ITTIFY KOL Platform", both services in the Singapore region (`asia-southeast1-eqsg3a`).

## What was tested

- Clean install and upgrade on Odoo 18 Community with the Malaysian setup.
- The whole campaign, over the API, as a Campaign staff user and a Campaign manager (not as administrator): brief, shortlist, proposal Excel, approval and fee lock, start, reminders, posts, end, screenshot review, bill, client report without login, payment Excel, mark paid, automatic close. Staff were refused IC numbers, the payment list, fee unlock and mark paid; out-of-order steps were refused.
- New in this round, also run as staff: Explore search and shortlist, client shortlist page without login, prospects from links, niche accept, portal invite link (opens the set-password page), email through the Brevo API against a stand-in server, the portal in Malay and Chinese.
- Background jobs ran through the job queue. Every back-office screen was opened in a browser with no errors.

- Client privacy check: 40 checks across 17 test campaigns found no fee, margin or markup in any client report, proposal Excel or KOL portal page, including a proposal where a leaky AI sentence was planted.

- Self-serve channel, against a stand-in Stripe server: sign-up, plan building, remove and refill, other brands and KOLs blocked from a brand's campaign, payment confirmed by return page and by signed webhook (bad and replayed signatures refused), KOL accept in the portal, decline and expiry with replacement and refunds, automatic start, end and report. The privacy check now also scans brand pages: 55 checks found no fee, margin or early creator name.

Not tested: real Stripe payments, live calls to Claude, Meta, YouTube, TikHub and WhatsApp (no keys yet), and email delivery.

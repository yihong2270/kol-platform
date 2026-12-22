# InstaKOL

*I have a product, and a budget.* InstaKOL is a self-serve creator campaign channel for Malaysia. A brand types those two things, the AI plans the creators, the brand pays online, and the campaign runs itself: offers, posts, results, report, refunds.

One custom Odoo module (`addons/ittify_kol`) holds everything. Working on it with Claude Code? Start with [CLAUDE.md](CLAUDE.md).

## The three doors

| Who | Address | What they do there |
| --- | --- | --- |
| Brands | `/brand` | Set the budget, describe the product, see the plan, pay, follow the posts, open the report |
| Creators | `/join`, `/my/kol` | Join by themselves, set their prices, accept or decline offers, add post links, send insight screenshots, see payments. English, Malay, Chinese |
| Staff | `/app` | Schedule board, campaigns, creators, review desk, payouts, settings. Ctrl or Cmd + K jumps anywhere |

Everyone signs in at the same page and lands in the right place. Odoo's own back office stays at `/odoo`, for administrators only.

## How a campaign bought online runs

1. **Brief.** Product, who it's for, goal, platforms, dates, budget (from RM 1,000, set in Settings).
2. **Plan.** Claude reads the brief and picks niches and languages. The roster is scored against it, and the budget is filled with the best value creators, up to 12. Only roster creators with an email, an account with views and a usual rate can be picked. The brand can remove people, change the budget or dates, or start over. If nobody fits, the brief waits: it is tried again every hour, and the brand gets an email when its plan is ready.
3. **Pay.** Stripe Checkout, card or FPX. Confirmed on return and by Stripe's signed webhook.
4. **Offers.** Each creator has 48 hours to answer in their portal. A no goes to the next best fit, or back to the brand as a refund.
5. **Posts.** The campaign starts on its date even if someone hasn't answered: open offers are closed and refunded.
6. **Results.** Creators are asked for insight screenshots within 7 days. Claude reads them, checks them against the public numbers, and sends only the doubtful ones to staff.
7. **Report.** A live page for the brand, by secret link.
8. **Payouts.** A Campaign manager downloads the Excel for finance, then marks the payments as paid. Creators get an email.

Clients who brief the team directly go through the same system from **New campaign** in the staff app. There, staff rank the roster, set fees and send a shortlist link, and the client approves.

## How creators get in

They sign up at `/join` with their profile links, usual views and price, in English, Malay or Chinese, and get a login at once. They wait under **New creators to check** until staff say yes. Then brands can book them and they get an email. Staff can also add creators one by one, from profile links, or from a CSV.

## Try it without keys or creators

**Practice** on the staff home page runs one campaign from brief to report with sample creators. Switch between what the brand, the creator and the team see, and press Next to move it along. No money moves, nobody is emailed, and nothing shows up in real lists, totals or payouts.

## Staff app

| Page | What it is for |
| --- | --- |
| Home | An eight-week board of every campaign, what needs someone today, dates ahead, money this quarter |
| Campaigns | Each one shows its run, the one next step, the creators' sheet, posts, brief, client links and history |
| Creators | Search and filter the roster, rank it for a brief, add people one by one, by profile link, or by loading a CSV |
| Review | Screenshots beside the public numbers. Correct and approve, or send back with a reason |
| Payouts | Campaign managers only: who to pay, bank details, Excel for finance, mark as paid |
| Settings | Administrators only: which keys are set and whether they work, selling rules, team, backups |

| | Campaign staff | Campaign manager | Administrator |
| --- | --- | --- | --- |
| Campaigns, creators, review, client links | Yes | Yes | Yes |
| IC numbers, bank accounts, payouts, unlock a fee | No | Yes | Yes |
| Settings, team, Odoo underneath | No | No | Yes |

## What clients and KOLs can never see

Creator fees, margins and markups stay inside the staff app.

- **Brand pages and emails:** the client price only. Creators are "Creator A, B, C" until they accept. The public budget estimate gives totals only.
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
   - API keys, any of: `ANTHROPIC_API_KEY`, `YOUTUBE_API_KEY`, `TIKHUB_API_KEY`, `META_ACCESS_TOKEN`, `META_IG_USER_ID`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. 
   - Payments: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. In Stripe, add a webhook to `https://<your domain>/brand/stripe/webhook` for `checkout.session.completed` and `checkout.session.async_payment_succeeded`, and switch on FPX and cards. Without the key, brands can build plans but the pay button says online payment opens soon.
   - Email: `BREVO_API_KEY` and `EMAIL_FROM` (a sender verified in Brevo). Emails then go through Brevo's web API, which works on Railway's Hobby plan (that plan blocks SMTP). Without the key, Odoo uses SMTP with `SMTP_USER` and `SMTP_PASSWORD`.
   - Optional: `ODOO_WORKERS` (default 2), `QUEUE_WORKERS` (default 2), `ODOO_PROXY=0` to run one Odoo process without Caddy.

How a start works (`odoo/start.sh`): install the module if the database is new, otherwise update it, run the setup step (company in Malaysia and MYR, theme, portal languages, admin password, a check of every API key with the result written to the log as `InstaKOL check: ...`), then start Caddy on `$PORT` in front of Odoo's worker processes. Railway only switches to a new deploy once `/web/health` answers, so a broken build never replaces a working one.

**Backups:** a full database dump is written to the Odoo volume every night and the newest 7 are kept. **Settings** in the staff app shows the last one, with **Back up now** and **Download the latest**. Download one now and then to keep a copy outside Railway.

## First day

1. Sign in as `admin` with the `ODOO_ADMIN_PASSWORD` variable. Turn on two-step login under **Password and security**.
2. **Creators > Add creators**: download the template, fill it from your sheet, load it. Loading the same people twice updates them. Until there are creators with accounts, views and rates, brands get no plan.
3. **Settings > Team**: add people and send each their invite link.
4. Add the API keys as Railway variables, then **Settings > Test connections**.
5. Read `/brand/terms` with a lawyer before taking the first payment. It describes what the system does, in plain words. It is a draft, not legal advice.

## Accounts you need

| Service | Used for | Setup |
| --- | --- | --- |
| Anthropic Console | Claude API (`claude-haiku-5-5`): reads screenshots, tags niches, explains matches | API key |
| Meta for Developers | Instagram Business Discovery | Business app, InstaKOL's own Instagram professional account, long-lived token. Advanced Access may need App Review. |
| Google Cloud | YouTube Data API v3 | API key |
| TikHub | TikTok and XHS public numbers | API key. The endpoint paths in `services/config.py` are unverified; **Settings > Test connections** reports whether the response has the expected fields. |
| Meta WhatsApp Cloud API | Reminders | Phone number ID, token, and an approved utility template `insights_reminder` with 3 variables: name, campaign, due date |
| Brevo | Email (portal invites, reminders, offers, brand updates) | API key and a verified sender address |
| Stripe | Brands pay campaigns (card, FPX), refunds | Secret key and webhook signing secret; Malaysian Stripe account |

## Open-source parts

Odoo Community 18 (LGPL), MuK backend theme (LGPL), OCA `queue_job` (LGPL), Caddy (Apache-2.0), Bricolage Grotesque and Instrument Sans (OFL). Details in [THIRD_PARTY.md](THIRD_PARTY.md). Nine is Catcha Group's mascot and is not open source. The two SQL views in `metabase/` are for ad-hoc analysis only.

## What was tested

On Odoo 18 Community, on a local copy, before each push:

- Clean install and upgrade, with an empty roster and with test data.
- `scripts/smoke_test.py`: a managed campaign from brief to payout as staff, manager, administrator and creator, including roster loading, permissions and steps out of order.
- The whole online purchase against a stand-in for Stripe: sign-up, plan, payment, signed webhook (bad and repeated signatures refused), accept, decline, expiry, replacement, refunds, start and end by date, report.
- `scripts/check_client_privacy.py`: no fee, margin or early creator name in any brand, client or creator page, or in the Excel.
- Every page on a laptop and a phone, in a browser, with no errors.

Not tested, because the keys aren't set yet: real Stripe payments, Claude, Meta, YouTube, TikHub, WhatsApp and email delivery.

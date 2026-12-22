# InstaKOL

*I have a product, and a budget.* InstaKOL is a self-serve creator campaign channel for Malaysia. A brand types those two things, the AI plans the creators, the brand pays online, and the campaign runs itself: offers, posts, results, report, refunds.

One custom Odoo module (`addons/ittify_kol`) holds everything. Working on it with Claude Code? Start with [CLAUDE.md](CLAUDE.md).

## The three doors

| Who | Address | Signs in at | What they do there |
| --- | --- | --- | --- |
| Brands | `/brand` | `/brand/login` | Buy a campaign: product, budget, plan, pay, posts, report. Or bring their own creators: upload the list, track, invite, run campaigns together |
| Creators | `/join`, `/my/kol` | `/creator/login` | Join, verify their accounts, find deals, answer offers, add posts, send insights, see payments. English, Malay, Chinese |
| Staff | `/app` | `/team/login` | Schedule board, campaigns, creators, tracking, finding talent, review desk, payouts, security, settings |

The three sign-in pages never open for each other's accounts. Odoo's own back office stays at `/odoo`, for administrators only.

## A company with its own creators

1. **Upload.** At `/brand/creators` a company uploads the Excel or CSV it already keeps: any layout, several sheets, headings in English, Malay or Chinese, links hidden behind words. Claude sorts the columns when its key is set; without it, built-in rules do. The company checks the result, then adds everyone. The file isn't kept.
2. **Track.** Followers, growth, and the usual likes, comments, shares, saves and views a post on every platform, read weekly, daily during a campaign. One creator on several companies' lists is one profile, read once. Fees, contacts and notes stay with the company that typed them.
3. **Invite.** Each creator has a private link (copy, WhatsApp or email). They set a password and are connected.
4. **Run it together.** The company picks people, dates, a brief and a fee for each. Creators who joined get the offer in their portal. For those who haven't, the company can mark them as agreed and add their posts. Tracking, insights and the report work the same way.
5. **Pay.** The company pays its creators itself and ticks them off. InstaKOL takes no money and adds no markup here.

**Settings > Creators a company can track** sets the most per company (300 to start with).

## Verified creators

Creators prove an account is theirs in **Profile**, one of three ways: sign in with TikTok, Instagram or YouTube; put a short code in their bio and press Check; or a person on the team looks at the bio. Brands and staff see a Verified mark. Creators who sign in with Instagram don't need to send screenshots: reach, saves and shares come from Instagram itself. Keys are stored encrypted and deleted when they disconnect. A Story is read while it is up and once more in its last hour, because Instagram gives its numbers for 24 hours only. A Story link that comes later needs a screenshot.

## Use it from Claude (MCP)

The server address is `https://<your domain>/mcp`. In Claude: **Settings > Connectors > Add custom connector**, paste the address, sign in to InstaKOL, say yes. It works for all three kinds of login and shows each one what its own pages show:

- **Brands:** campaigns, estimates, draft plans, their creators and numbers, adding creators and posts, starting a campaign with their own creators.
- **Team:** what needs attention, campaigns, the roster, new talent, adding prospects.
- **Creators:** offers, open deals, their numbers.

Nothing can be paid, refunded or approved through it, and IC and bank details are never returned. The person chooses at sign-in whether the app may make changes or only look. **Password and security** lists every connected app, with a button to disconnect it, and makes keys for apps that can't sign in by themselves.

## How a campaign bought online runs

1. **Brief.** Product, who it's for, goal, platforms, dates, budget (from RM 1,000, set in Settings), what must be in every post and what to avoid, and how creators get the product: nothing needed, sent to them, or they visit. The brand can change or delete it until it pays.
2. **Plan.** The brand can say what the creators should post about. Otherwise Claude reads the brief and picks niches and languages, and without Claude the words in the brief decide. The roster is scored against it. The plan is the mix of up to 12 creators that should bring the most for the money: views, or reactions when the brand wants people talking. It spends the whole budget unless the last ringgit would bring next to nothing, and someone outside the niche has to be about three times the value to get in. Only roster creators with an email, known numbers and a price for a full post can be picked; a Story price is never used for a post. The brand can remove people, change the budget or dates, or start over. The estimate on the landing page is worked out the same way, for an ordinary niche, so it matches what a brand then gets.
3. **Pay.** Stripe Checkout, card or FPX. Confirmed on return, by Stripe's signed webhook, and by an hourly look for payments we weren't told about. A payment page always matches the plan: changing the plan closes the page, and only what was paid for gets an offer.
4. **Offers.** Each creator has 48 hours to answer in their portal. A no goes to the next best fit, or back to the brand as a refund. The brand can cancel by itself until the first yes; after that a campaign manager can.
5. **The product.** When it has to be sent, creators give an address with their yes, the brand sees it on the campaign page (or as Excel for a courier), adds a tracking number, and the creator says when it arrives. Addresses are forgotten six weeks after the campaign.
6. **Posts.** The campaign starts on its date even if someone hasn't answered: open offers are closed and refunded. Any way a phone shares a link works. A post from someone else's account, or from before the campaign, is flagged and holds that payout until staff say it's fine. A creator who can't do it hands the job back.
7. **Results.** The day the campaign ends, creators are asked for insight screenshots within 7 days. Someone who hasn't posted 3 days after the end (Settings) is closed without payment, and their share goes back to the brand. Claude reads them, checks them against the public numbers, and sends only the doubtful ones to staff.
8. **Report.** A live page for the brand, by secret link.
9. **Payouts.** A Campaign manager ticks who to pay and makes a payment run. A second manager approves it (with only one manager, they can approve their own, and it is logged). The Excel for finance opens only for an approved run, with a reference for every transfer. Then the run is marked as paid and creators get an email. A disputed or hand-refunded payment in Stripe holds that campaign's payouts until a manager releases them.

Refunds are written down first and sent by a job with a fixed key, so a retry can't send one twice. One that Stripe turns down is tried again every hour and shows up under **Refunds turned down**.

Clients who brief the team directly go through the same system from **New campaign** in the staff app. There, staff rank the roster, set fees and send a shortlist link, and the client approves.

## How creators get in

They sign up at `/join`, or through a company's invitation, with their profile links, usual views and price, in English, Malay or Chinese, and get a login at once. They wait under **New creators to check** until staff say yes. Then brands can book them and they get an email. Staff can also add creators one by one, from profile links, or from a CSV.

## Try it without keys or creators

**Practice** on the staff home page runs one campaign from brief to report with sample creators. Switch between what the brand, the creator and the team see, and press Next to move it along. No money moves, nobody is emailed, and nothing shows up in real lists, totals or payouts.

## Staff app

| Page | What it is for |
| --- | --- |
| Home | An eight-week board of every campaign, what needs someone today, dates ahead, money this quarter |
| Campaigns | Each one shows its run, the one next step, the creators' sheet, posts, brief, client links and history |
| Brands | Every company that signed up: what they planned and paid, who still needs a hello, notes, and a new password link for someone who can't get email |
| Creators | Search and filter the roster, rank it for a brief, add people one by one, by profile link, or by loading a CSV |
| Review | Screenshots beside the public numbers. Correct and approve, or send back with a reason |
| Tracking, Find new creators | Under Creators: every account's numbers side by side, odd ones flagged, and a search of TikTok, Instagram, YouTube and XiaoHongShu for people not on file |
| Payouts | Campaign managers only: payment runs, approval, Excel for finance, mark as paid, and a sales file per month for the books |
| Security | Administrators only: what is protected, the log, blocked visitors, reset someone's two-step sign-in |
| Settings | Administrators only: which keys are set and whether they work, your company's name and how to reach you, what TikHub and Claude were used for this month, selling rules, team, backups |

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

## Security

- **Separate sign-ins** for brands, creators and the team. The team must use two-step sign-in and is signed out after 2 idle hours or 12 in all. Brands and creators can switch it on.
- **Limits** on sign-in, sign-up, uploads, estimates, searches and downloads. Too many wrong passwords lock the login for 15 minutes. Passwords found in known leaks are refused.
- **Scrapers:** scripts and AI crawlers are turned away, a hidden trap page blocks whoever opens it, guessing private links ends in a block, and budget estimates give totals only.
- **IC numbers and creators' platform keys** are encrypted with `DATA_KEY` before they reach the database. **Never lose or change `DATA_KEY`**: without it they can't be read again.
- **Payments** need two people and are confirmed only by Stripe's signature.
- **Log:** sign-ins, blocks, exports, opened bank details, payment runs and connected apps, under Security in the staff app.
- **Email addresses** are confirmed with a link once Brevo is connected. Until then nobody can pay or invite people in that name. A lost password gets the same answer whether or not the account exists, and every change to a login sends its owner an email.
- **Every email comes from InstaKOL**, whoever's click caused it, so a creator's "no" never reaches a brand with that creator's name on it.
- **Lost phone:** an administrator resets it under Security. For the administrator's own, set `ADMIN_RESET_TWO_STEP=1` in Railway, redeploy, sign in, then remove it.

### When the domain is ready (Cloudflare)

1. Add the domain to Cloudflare and as a custom domain on the Railway service. DNS: a proxied CNAME to the Railway address. SSL mode: Full (strict).
2. A Transform Rule that adds the header `X-Origin-Secret: <long random text>` to every request, and the same text as `ORIGIN_SECRET` in Railway. From then on the site answers only Cloudflare.
3. `PUBLIC_URL=https://<domain>` in Railway, and the new domain on the Turnstile widget.
4. WAF: block `/web/database`, `/xmlrpc`, `/jsonrpc`; challenge visitors from hosting networks, except on `/mcp`, `/oauth/`, `/.well-known/` and `/web/health`. Anthropic calls `/mcp` from `160.79.104.0/21`.
5. Keep the Stripe webhook on the Railway address (Bot Fight Mode can't be skipped on the free plan). It checks Stripe's own signature and doesn't need the header.
6. Optional: `TEAM_HOST=team.<domain>` puts the staff app on its own address and closes it everywhere else.
7. Creators' sign-in with TikTok, Instagram and YouTube, and apps connected through `/mcp`, are tied to the address: update the redirect addresses and connect again.

## Deploy on Railway (Singapore region)

1. **Postgres:** a PostgreSQL service whose user is not `postgres` (Odoo refuses that user).
2. **Odoo:** a service built from this repo (`railway.json` points at `odoo/Dockerfile` and sets the health check). Volume at `/var/lib/odoo`.
   Variables:
   - `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`: reference the Postgres service variables
   - `ODOO_MASTER_PASSWORD`: a long random string
   - `ODOO_DB_NAME`: `ittify`
   - `ODOO_ADMIN_PASSWORD`: the `admin` login's password, set on every start
   - `PORT`: `8069`
   - `DATA_KEY`: a long random string that encrypts IC numbers and creators' platform keys. Keep a copy somewhere safe
   - `PUBLIC_URL`: the address people use, for links in emails and sign-ins
   - `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`: Cloudflare's person check on the forms
   - API keys, any of: `ANTHROPIC_API_KEY`, `YOUTUBE_API_KEY`, `TIKHUB_API_KEY`, `META_ACCESS_TOKEN`, `META_IG_USER_ID`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. 
   - Payments: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. In Stripe, add a webhook to `https://<your domain>/brand/stripe/webhook` for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `charge.refunded`, `refund.failed`, `charge.dispute.created` and `charge.dispute.closed`, and switch on FPX and cards. Without the key, brands can build plans but the pay button says online payment opens soon.
   - Email: `BREVO_API_KEY` and `EMAIL_FROM` (a sender verified in Brevo). Emails then go through Brevo's web API, which works on Railway's Hobby plan (that plan blocks SMTP). Without the key, Odoo uses SMTP with `SMTP_USER` and `SMTP_PASSWORD`.
   - Optional: `ODOO_WORKERS` (pages, default 3), `QUEUE_WORKERS` (jobs at once, default 3), `ODOO_PROXY=0` to run one Odoo process without Caddy.
   - The volume belongs to root, so Railway needs `RAILWAY_RUN_UID=0`. The start script hands it to the `odoo` user and stops being root before anything else runs.

How a start works (`odoo/start.sh`): install the module if the database is new, otherwise update it, run the setup step (company in Malaysia and MYR, theme, portal languages, admin password, a check of every API key with the result written to the log as `InstaKOL check: ...`), then start three programs: Caddy on `$PORT`, Odoo's worker processes that only answer people, and a second Odoo that does everything in the background (jobs, timed work, email). A slow answer from Claude or TikHub holds up a thread there, never somebody's page. Railway only switches to a new deploy once `/web/health` answers, so a broken build never replaces a working one.

**Backups:** a full database dump is written to the Odoo volume every night and the newest 7 are kept. **Settings** in the staff app shows the last one, with **Back up now** and **Download the latest**. A second copy is made just before every update (the newest 3, in `/var/lib/odoo/before-update`). All of these sit on Railway, so download one now and then, or move the Railway workspace to the Pro plan and switch on its own volume backups.

## First day

The staff home page shows an administrator what is still missing before you open, and the list goes away when it's done.

1. Sign in as `admin` with the `ODOO_ADMIN_PASSWORD` variable. It asks you to set up two-step sign-in with an authenticator app: do that, and save the backup codes.
2. **Creators > Add creators**: download the template, fill it from your sheet, load it. Loading the same people twice updates them. Until there are creators with accounts, views and rates, brands get no plan.
3. **Settings > Team**: add people and send each their invite link.
4. Add the API keys as Railway variables, then **Settings > Test connections**. In **Settings > Your company**, fill in the name, registration number and how to reach you: it goes on every page, the terms and receipts.
5. Read `/brand/terms` with a lawyer before taking the first payment. It describes what the system does, in plain words. It is a draft, not legal advice.

## Accounts you need

| Service | Used for | Setup |
| --- | --- | --- |
| Anthropic Console | Claude API (`claude-haiku-5-5`): reads screenshots, tags niches, explains matches | API key |
| Meta for Developers | Instagram Business Discovery | Business app, InstaKOL's own Instagram professional account, long-lived token. Advanced Access may need App Review. |
| Google Cloud | YouTube Data API v3 | API key |
| TikHub | TikTok, XHS and Instagram public numbers, and finding new creators | API key. The endpoints in `services/config.py` come from TikHub's published API description; **Settings > Test connections** reports whether the answers have the expected fields. |
| TikTok for Developers | Creators sign in with TikTok | An app with Login Kit and the scopes `user.info.basic`, `user.info.profile`, `user.info.stats`, `video.list`. Redirect address: `https://<domain>/my/kol/connect/tiktok/back`. Needs TikTok's app review. `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` |
| Meta for Developers | Creators sign in with Instagram | An app with "Instagram API with Instagram Login" and `instagram_business_basic`, `instagram_business_manage_insights`. Redirect: `.../my/kol/connect/instagram/back`. Needs App Review. `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET` |
| Google Cloud | Creators sign in with YouTube | An OAuth web client with `youtube.readonly`. Redirect: `.../my/kol/connect/youtube/back`. Needs Google's verification. `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| Meta WhatsApp Cloud API | Reminders | Phone number ID, token, and an approved utility template `insights_reminder` with 3 variables: name, campaign, due date |
| Brevo | Email (portal invites, reminders, offers, brand updates) | API key and a verified sender address |
| Stripe | Brands pay campaigns (card, FPX), refunds | Secret key and webhook signing secret; Malaysian Stripe account |

## Open-source parts

Odoo Community 18 (LGPL), MuK backend theme (LGPL), OCA `queue_job` (LGPL), Caddy (Apache-2.0), Bricolage Grotesque and Instrument Sans (OFL). Details in [THIRD_PARTY.md](THIRD_PARTY.md). Nine is Catcha Group's mascot and is not open source. The two SQL views in `metabase/` are for ad-hoc analysis only.

## What was tested

On Odoo 18 Community, on a local copy, before each push:

- Clean install and upgrade, with an empty roster and with test data.
- `scripts/smoke_test.py`: a managed campaign from brief to payout as staff, manager, administrator and creator, including roster loading, permissions and steps out of order.
- `scripts/money_test.py`: 30 checks of every way money moves, against a stand-in for Stripe: plans changed behind an open payment page, paying twice, lost answers, four creators saying no at once, one creator replacing one, refunds turned down, no-shows and cancelling.
- `scripts/plan_test.py`: plans against every possible plan (300 cases: never under 95% of the best one, 100% on average), a roster of 4,000, and briefs in English, Malay and Chinese without Claude.
- `scripts/pick_test.py`: who a plan picks and at what price: Story prices, two accounts, XiaoHongShu, someone who asks for less than usual.
- Every page at desktop and phone size with axe-core: no accessibility faults, nothing scrolls sideways. The public pages score 100 in Lighthouse.
- 5,000 creators: a plan in under 2 seconds, every staff page in under a second.
- The whole online purchase against a stand-in for Stripe: sign-up, plan, payment, signed webhook (bad and repeated signatures refused), accept, decline, expiry, replacement, refunds, start and end by date, report.
- A company's own list, invitation, campaign, posts and app connection, in the same smoke test. Account proof and official numbers against stand-ins for TikTok, Instagram and Google.
- `scripts/security_test.py`: the three doors, two-step sign-in, closed addresses, app sign-in, stolen codes, scrapers, guessing and lockout.
- The MCP server with the official MCP client library.
- `scripts/check_client_privacy.py`: no fee, margin or early creator name in any brand, client or creator page, or in the Excel.
- Every page on a laptop and a phone, in a browser, with no errors.

Not tested, because the keys aren't set yet: real Stripe payments and disputes, Claude, Meta, YouTube, TikHub, creators signing in with TikTok, Instagram and Google, WhatsApp and email delivery.

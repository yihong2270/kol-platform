# InstaKOL: notes for Claude Code

A self-serve creator campaign channel for Malaysia, run by iMedia Asia (Catcha Group). Brands type a product and a budget, get a plan from the matching AI, pay online, and the campaign runs itself. Staff handle doubtful screenshots and payouts.

## Shape of the code

One custom Odoo 18 Community module does everything: `addons/ittify_kol`. The technical name and the database name (`ittify`) stay as they are, because renaming them would mean migrating data. Never show "ittify" or "Kolab" to anyone: the product is **InstaKOL**.

| Where | What |
| --- | --- |
| `controllers/brand.py` | `/brand`: landing, sign-up, brief, plan, payment, Stripe webhook |
| `controllers/portal.py` | `/my/kol`: creator portal (offers, posts, insights, money, profile). English, Malay, Chinese |
| `controllers/join.py`, `models/join.py` | `/join`: creators sign themselves up and wait for staff to say yes. Also briefs that wait until a creator fits |
| `controllers/practice.py`, `models/practice.py` | `/app/practice`: staff run a campaign start to finish with sample creators, no keys, no money, no email |
| `controllers/app.py` | `/app`: staff app (home, campaigns, creators, review, payouts, settings, search) |
| `controllers/report.py`, `excel.py` | Client report and shortlist by secret link; Excel for clients and finance |
| `controllers/home.py` | Where each login lands. `/odoo` is for administrators only |
| `models/selfserve.py` | Planning, budget estimate, payment, offers, refunds, the hourly job that runs campaigns |
| `models/campaign.py`, `booking.py`, `submission.py` | The campaign, one creator on it, one insight upload |
| `services/` | Claude, Stripe, platform numbers, WhatsApp, roster import, config keys |
| `static/src/portal/*.scss` | All styling. `portal.scss` holds the design tokens and rules. Read its header first |
| `static/src/portal/{app,brand,portal}.js` | Small helpers for each part. The landing page redraws its plan card here |
| `design/nine/` | Source of the wordmark, the app icon and Nine's portrait. Run `logo.py`, then `export.py` |
| `odoo/` | Dockerfile, start script, Caddy front door |

Every InstaKOL page is server-rendered QWeb with one stylesheet bundle (`ittify_kol.assets_portal`). There is no front-end framework and no build step. Pages must work without JavaScript.

## Rules that must not break

1. **Brands and clients never see creator fees, margin or markup.** Not in a page, an Excel file, an email, JSON or an error. They see the client price. Creators see their own fee and never the client price.
2. **Brands see "Creator A, B, C"** until that creator accepts the offer.
3. **IC numbers and bank accounts** are for Campaign managers only. Finance has no login: they get the Excel from Payouts.
4. **Creators, brands and staff are separate.** Every route checks who is asking before it uses `sudo()`.
5. **Money moves only through Stripe's answer.** Never mark a campaign paid from the browser alone.
6. **No secrets in the repo.** Keys are Railway variables. The settings page shows which are set, never their values.
7. **Practice never touches real work.** Everything in a practice campaign is archived. Read it through `campaign._practice()`, create its records from that record's `env`, and never search with `active_test=False` in a list, total, payout or job.
8. Numbers a creator types about themselves aren't shown to brands until staff have said yes.
9. After any change to a client, brand or creator page, run `scripts/check_client_privacy.py`.

## Look and voice

- Ink `#1A1918`, lime `#C8F250`, coral `#FF6A4D`, paper `#F3F2EE`, white. No other colours, gradients or shadows. Coral means late or needs a person.
- Fun but professional, never a cartoon. The fun comes from lime, big plain type and things you can move, not from drawings.
- The logo is the word InstaKOL and nothing else. No cat, no icon next to it.
- Bricolage Grotesque 700 for headings. Instrument Sans for everything else.
- Time and money are drawn as bars: flat, square-ish (6px corners), each with its own label ("1 of 3 posted"). No outlines, stripes, diamonds or legends.
- Nine, the mascot, is one 44px portrait next to words the AI wrote on a plan. Nowhere else.
- Plain short sentences, sentence case, buttons that say what happens. No exclamation marks.

## Traps

- `t-out` with `False` or `None` drops the whole tag. For `<textarea>` put `<t t-out="value or ''"/>` inside.
- Sass tries to compute `min()`. Write `MIN()` (browsers read it the same).
- Text inside a shell template that starts with DOCTYPE isn't picked up for translation. Put it in a separate template.
- `followers` clashes with Odoo's mail followers: use another label.
- Browsers keep `/static` files for a week. In a template always add `?v=#{static_v}` to a logo, picture or script address (see `models/static_version.py`), or people keep seeing the old one.
- Bump `THEME_VERSION` in `models/setup.py` after changing the logo or the emails, so the live site reloads them.
- After changing words in the creator portal, update `i18n/ms.po` and `i18n/zh_CN.po`.

## Test before pushing

Pushing to `main` deploys to Railway. On a local database (never the live one):

```bash
odoo -d test -u ittify_kol --stop-after-init
python3 scripts/smoke_test.py --url http://localhost:8069 --db test --staff ... --manager ... --admin ... --kol ...
python3 scripts/check_client_privacy.py --url http://localhost:8069 --db test --user ... --password ...
```

Also run `env['kol.setup']._setup_all()` in an Odoo shell: that is what the live site runs on every start, and an error there only shows up in the deploy log.

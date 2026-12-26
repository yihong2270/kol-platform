# InstaKOL: notes for Claude Code

A self-serve creator campaign channel for Malaysia, run by iMedia Asia (Catcha Group). Brands type a product and a budget, get a plan from the matching AI, pay online, and the campaign runs itself. Staff handle doubtful screenshots and payouts.

## Shape of the code

One custom Odoo 18 Community module does everything: `addons/ittify_kol`. The technical name and the database name (`ittify`) stay as they are, because renaming them would mean migrating data. Never show "ittify" or "Kolab" to anyone: the product is **InstaKOL**.

| Where | What |
| --- | --- |
| `controllers/brand.py` | `/brand`: landing, sign-up, brief, plan, payment, Stripe webhook |
| `controllers/portal.py` | `/my/kol`: creator portal (offers, posts, insights, money, profile). English, Malay, Chinese |
| `controllers/join.py`, `models/join.py` | `/creator`: the front page for creators. `/join`: creators sign themselves up and wait for staff to say yes. Also briefs that wait until a creator fits |
| `controllers/practice.py`, `models/practice.py` | `/app/practice`: staff run a campaign start to finish with sample creators, no keys, no money, no email |
| `controllers/app.py` | `/app`: staff app (home, campaigns, creators, review, payouts, settings, search) |
| `controllers/workspace.py`, `models/workspace.py`, `services/sheet_reader.py` | `/brand/creators`: a company uploads its own creator list, tracks it, invites people, and runs campaigns with them (`/brand/own/new`, `kol.campaign.is_own`) |
| `controllers/company.py` | `/brand/company`: people, receipts, details |
| `controllers/rosters.py`, `models/rosters.py`, `views/roster_templates.xml` | Lists of creators (`kol.roster`) for a company and for the team, `/shortlist/list/<token>`, creators asked first (`first_ids`, `only_first`), and `/brand/c/<id>/choose` where a brand picks for itself (`_others`, `_choose`) |
| `models/creator_page.py`, `controllers/creator_page.py`, `views/creator_page_templates.xml`, `static/src/portal/creator_page.scss` | A creator's own page: what kind of creator, how many Reels, how those do. On top of `/app/k/<id>` for the team, and the same behind `/shortlist/creator/<token>`, `/shortlist/list/<token>/<key>` and `/shortlist/<token>/<key>`. `_page()` is what it says, `drawn()` and `work()` in the controller what of it is shown and which picture hangs where, `_count_reels()` counts them one by one, `kol.content.kind` is what a post is. It's a price card too: `_card_for()` has the amounts for whoever looks, `/card/<token>` is the link a creator hands out, `/my/kol/page` where they see it and get that link (`OwnPage`, `share.js`), `/brand/card/<token>` the way from either link to an account, the prices or a brief about only them (`/brand/new?who=`: `_first()` and `_card_rows()` in `controllers/brand.py`, `_one_costs()` in `models/selfserve.py`, and `_only_one()`, `_left_out()` in `models/rosters.py` for a plan without them) |
| `models/covers.py`, `services/pictures.py` | The pictures on that page: small copies (`kol.cover`) of the covers of posts and of the photo on a profile, got right after a read (`_ask_covers()`), shown by `/shortlist/picture/<key>` |
| `services/contacts.py`, `models/reach.py`, `controllers/reach.py`, `views/reach_templates.xml` | Writing to creators who aren't here yet: ways to reach them read from their own profile, `kol.approach` (what was sent), the personal link (`/join/<token>`, `/join/no/<token>`), and creators a brand asks for by name (`kol.wish`) |
| `models/helper.py`, `services/helper.py`, `models/questions.py` | Answers from the record: what a question is about in three languages (`topics()`), what may be said to a creator (`_knows()`) and to a brand (`_knows_for_brand()`), and questions before a yes (`kol.question`) |
| `models/cases.py`, `controllers/cases.py`, `views/case_templates.xml` | Problems (`kol.case`): reported, answered, decided by a manager, and what that does to the fee, the price and the refund. Also the page with every conversation, and writing to everyone (`_say_all()`) |
| `models/writer.py`, `controllers/writer.py`, `services/writer.py`, `services/shop.py`, `services/pasted.py`, `views/writer_templates.xml` | Help with writing: a brief from a link or notes (`kol.paste`; `shop.py` opens public addresses only, `pasted.py` sorts what has a label without Claude), and scripts for a stage (`kol.script`), written by Claude or, without a key, from the outlines in `services/writer.py` |
| `controllers/houses.py`, `models/clients.py` | `/brand/company/brands`: agencies and companies with several brands (`kol.house`). `campaign._house()` is the name everybody reads, `_through()` the agency behind it. People can be limited to some brands |
| `controllers/brands.py` | `/app/brands`: the team's view of companies that signed up. Sales file for the books |
| `controllers/reset.py`, `models/account.py` | Lost passwords, confirming an email address, login warnings, the team's morning email. `_kol_mail_on()` says whether email is connected at all |
| `controllers/steps.py` | Which step of a long form an error is about (`steps.on(2, "...")`), so the page opens there again |
| `controllers/connect.py`, `models/verify.py`, `services/connect.py` | `/join/<token>` invitations. Creators prove an account: sign in with TikTok, Instagram or YouTube, or a code in their bio |
| `controllers/deals.py`, `models/deals.py` | `/my/kol/deals`: creators ask for open campaigns at their own price |
| `controllers/tracking.py`, `models/tracking.py`, `models/talent.py` | `/app/tracking` and `/app/find`: numbers per post on every platform, and finding new creators |
| `models/money.py` | The payment page, refunds (`kol.refund`), the hourly look for money left behind |
| `models/life.py` | Product delivery, handing a job back, no-shows, cancelling |
| `models/payout.py` | Payment runs with a second approver; Stripe disputes and refunds that hold payouts |
| `controllers/mcp.py`, `models/mcp.py` | `/mcp` for Claude and other apps, with OAuth sign-in. Tools are listed per kind of login |
| `controllers/doors.py`, `controllers/security.py`, `models/guard.py` | Three separate sign-in pages, two-step sign-in, limits, bot traps, the security log. Every request passes `_kol_guard` first |
| `controllers/report.py`, `excel.py` | Client report and shortlist by secret link; Excel for clients and finance |
| `models/client_page.py` | The client of a campaign the team runs has no login: it ticks who it wants on its page (`/shortlist/<token>`), and the team confirms |
| `controllers/home.py` | Where each login lands. `/odoo` is for administrators only |
| `models/selfserve.py` | Planning, budget estimate, payment, offers, refunds, the hourly job that runs campaigns |
| `models/agreements.py`, `controllers/agreements.py`, `views/terms_templates.xml` | What people said yes to, in the words they saw: jobs, other dates, orders, terms, the privacy notice (English, Malay, Chinese) |
| `models/talk.py`, `controllers/talk.py`, `static/src/portal/talk.js` | Messages between a brand and a creator, and what is taken out of them (`tidy()`) |
| `models/blind.py` | Who a job is for stays secret until a creator's yes: what they read instead (`_title_for()`, `_brand_for()`, `_picture_for()`), the day to hand it back, and what somebody never promotes (`kol.touchy`) |
| `models/promise.py` | What else a price is for: how long posts stay up (and what happens when one is gone), no competitors for a while, paying by views (`_promise()`, `_views_settled()`) |
| `models/ads.py` | Running a post as an ad: what it adds to a price, the codes, giving that part back |
| `models/whatsapp.py`, `services/messaging.py` | WhatsApp next to the emails: six approved texts in three languages (`MOMENTS`) |
| `models/leaving.py` | A copy of someone's details, closing an account, and what stays for seven years |
| `models/identity.py`, `controllers/identity.py`, `views/identity_templates.xml`, `static/src/portal/identity.{js,scss}` | Who a creator is: `/my/kol/identity` (tick, IC, a look up and down, name and number) and `/app/identity` (the desk for managers). `kol.identity`, one row per step (`kol.identity.step`: a job reads one while the creator is at the next), encrypted pictures (`kol.identity.picture`). `_identity_needed("yes"/"pay")` is what the rest asks |
| `identity/`, `services/identity.py`, `odoo/identity-requirements.txt` | The engine: a program of its own (`engine.py` talks in lines of JSON; `card.py`, `read.py`, `face.py`, `score.py`), with its models, without Odoo, keys or network. `design/identity/measure.py` says how good it is |
| `models/numbers.py`, `controllers/numbers.py` | `/app/numbers`: the year for campaign managers, and as Excel |
| `models/sales.py`, `controllers/sales.py`, `views/sales_templates.xml` | Commission: a code for each creator, what was sold with it, what the brand pays and the creator gets. The money is bookings of its own (`is_sales`), which aren't a job |
| `controllers/help.py`, `services/guide.py`, `guide_brand.py`, `guide_creator.py`, `guide_team.py`, `views/help_templates.xml`, `static/src/portal/help.{scss,js}` | Help for each door. The words are data, read by the pages and by the handbooks. `NEAR` says which subject belongs to which page |
| `controllers/phone.py`, `views/phone_templates.xml` | InstaKOL on a phone's home screen, and posts shared to it from another app |
| `design/handbook/` | `sample.py` (a made-up world), `shots.py` (every picture of a page), `book.py` (the PDFs, into `addons/ittify_kol/handbook`). The team's pictures and handbook go out through `/app/help/...` only |
| `models/stages.py` | Groups (`kol.group`) and stages (`kol.stage`) of a campaign, results asked per post on its own day, the daytime reminders. Start here for anything about stages |
| `models/layout.py`, `services/dates.py` | The calendar: reading, checking, saving, drawing it and running it again (`_lay_like`); public holidays, sale days and the fixed pay days |
| `models/casting.py`, `models/drafts.py`, `models/changes.py` | Filling every group inside the budget; drafts; moving, removing or adding a stage after paying |
| `controllers/stages.py`, `views/stage_templates.xml`, `static/src/portal/calendar.{js,scss}` | `/brand/c/<id>/calendar` and what a brand can do with its stages |
| `models/campaign.py`, `booking.py`, `submission.py` | The campaign, one creator on it, one insight upload |
| `services/` | Claude, Stripe, platform numbers, WhatsApp, roster import, config keys. `links.py` reads any link a phone shares. `usage.py` counts paid calls. `checks.py` tries every connected service for Settings, Connections |
| `services/makes.py` | What can be made, how long, what a price is guessed from, and where nobody can count views (`SEEN`) |
| `services/mix.py`, `services/words.py` | Which creators bring the most for a budget (plans, replacements and the public estimate all use it). What a brief is about when Claude can't say, and which drawing stands for a product |
| `views/mail_views.xml`, `data/mail_templates.xml` | Every email: one look, then the words; and who gets which |
| `views/{landing,creators}_templates.xml`, `static/src/portal/{landing,creators}.scss` | The two front pages, `/brand` on lime and `/creator` on coral, with a switch between them. The first half of the styles is the page standing still, the second half (`body.is-film`) is the same page as a film that runs with the scroll. What both have is in `landing.scss` |
| `static/src/portal/film.js`, `landing.js`, `creators.js` | The film: the engine, and what happens in each of the two |
| `views/door_templates.xml`, `static/src/portal/auth.scss` | `door_shell`: the one frame around signing in, signing up, `/join`, invitations and passwords. A picture on a coloured half, the form on white |
| `static/src/portal/*.scss` | All styling. `portal.scss` holds the design tokens and rules. Read its header first |
| `static/src/portal/{app,brand,portal}.js` | Small helpers for each part. The landing page redraws its plan card here |
| `design/art/` | Source of the drawings: posts, people, Nine, and one for every subject of the help (`help.py`, 360 by 220, no words). `python3 design/art/export.py` writes `static/img/art/`, the drawings that move by themselves (`views/nine_templates.xml`: Nine, the creator with your product, the list) and the two drawings inside `odoo/Caddyfile`. Never edit those by hand |
| `design/nine/` | Source of the wordmark, the app icon, Nine's portrait and the pictures WhatsApp shows next to a link. Run `logo.py`, then `export.py` (after `design/art/export.py`) |
| `odoo/` | Dockerfile, start script, Caddy front door. Pages and background work run in two separate Odoo processes |

Every InstaKOL page is server-rendered QWeb with one stylesheet bundle (`ittify_kol.assets_portal`). There is no front-end framework and no build step. Pages must work without JavaScript.

## Rules that must not break

1. **Brands and clients never see creator fees, margin or markup.** Not in a page, an Excel file, an email, JSON or an error. They see the client price. Creators see their own fee and never the client price.
2. **Brands see "Creator A, B, C"** until that creator accepts the offer. The one exception: creators it asks for by name (`_known_already()`), because they said yes to the same company before, or because it came from that creator's own page. What stands for somebody on the choosing page is a key that is another one on every campaign (`_choice()`), never a record number.
3. **IC numbers and bank accounts** are for Campaign managers only. Finance has no login: they get the Excel from Payouts.
4. **Creators, brands and staff are separate.** Every route checks who is asking before it uses `sudo()`.
5. **Money moves only through Stripe's answer.** Never mark a campaign paid from the browser alone.
6. **No secrets in the repo.** Keys are Railway variables. The settings page shows which are set, never their values.
7. **Practice never touches real work.** Everything in a practice campaign is archived. Read it through `campaign._practice()`, create its records from that record's `env`, and never search with `active_test=False` in a list, total, payout or job.
8. Numbers a creator types about themselves aren't shown to brands until staff have said yes.
9. **What a company types about its own creators is private to it**: fee, contacts, tags and notes live on `kol.brand.creator`. Never copy them to the creator, to another company or into a shared list. Only public accounts are shared.
10. Campaigns with `is_own` have no InstaKOL money: no markup, no bill, no payout, and they stay out of the team's totals.
11. A connected app never gets more than the page would show. No tool pays, refunds, approves, or returns IC or bank details.
12. Payments leave only in an approved run. The person who prepares a run doesn't approve it.
13. New public, brand or creator addresses must be added to `OPEN` or `ALSO` in `models/guard.py`, or they answer 404.
14. Refunds only go out through `kol.refund`. Never call Stripe for one directly, and never change `amount_refunded` without one. While offers wait for an answer before the start (`_still_asking()`), what's left stays for the next replacement and goes back once, when everybody has answered.
15. A plan that changes closes its open payment page first (the hooks on `kol.booking` in `models/money.py`). Offers only go to what was paid for.
16. Slow work (Claude, TikHub, Stripe refunds, email) runs in a job, never while a page waits.
17. After any change to a client, brand or creator page, run `scripts/check_client_privacy.py`.
18. The public estimate and the plan choose the same way. Change them together, and run `scripts/plan_test.py` and `scripts/pick_test.py`.
19. One `kol.booking` is one creator in one stage. All of a creator's bookings on a campaign are one offer: use `_packs()` and `_mine()`, never answer, replace or hand back a single one.
20. Staff-run campaigns, and those paid before the calendar existed, have no groups or stages. Everything has to work with `stage_id` empty.
21. The dragged calendar and the typed one end in the same check, `_calendar_read`. What the browser says is never trusted.
22. A draft is one round, and silence is yes. Its files are for the brand, the creator and staff only, and are deleted after a month.
23. A refund goes back to the payment the money came from: the first one, or the one that paid for an added stage (`kol.payment`).
24. An agreement is written once and never changed. The creator's copy has the fee; the brand's is written without it, not hidden when it's shown.
25. What a brand and a creator write goes through `tidy()` before it's saved: no way to reach each other outside, no fee, no price. A brief and what a stage says are refused instead (`words.contact()`), so nothing disappears from them unseen. What stands under "What must be in every post?" is for the public and may have a phone number. A company and its own creators write freely.
26. Service tax is inside every price a brand sees. Use `_without_tax()` for sales and margin, and `campaign.tax_percent` (kept from the day it was paid), never the setting.
27. Personal details go through `_leave()` only. Something new that is kept about a person needs a line there, in `_my_copy()` and in the privacy notice.
28. The terms and the notice describe what the system does. Change them together, in all three languages.
29. Before a yes a creator never reads the brand, the product, a link or the brief: not on a page, in an email or WhatsApp, in an error, or through a connected app. On anything a creator reads use `booking._title()`, `_brand()` and `_look()`, and `campaign._nameless()` for the brand's own words. Never `campaign.name` or `client_id`.
30. A price by views is settled once, in `_views_settled()`, before the bill is written, and for the creator and the brand by the same share. What a creator promised is fixed with the offer. Never promise views of a Story, a photo, XiaoHongShu or Facebook.
31. Somebody at a company may only see some of its brands (`res.users.kol_house_ids`). Every page, list, file and app tool for a company goes through `_campaign()`, `_kol_sees()` or `_kol_seen()`; payments, people and the company's details are for those who see everything.
32. To creators and in reports a campaign is `campaign._house()`'s, never `client_id.commercial_partner_id`: that can be an agency.
33. Somebody who isn't here yet is written to through `_reach()` only: one email and one reminder, never after a no, never more a day than the setting. Contacts come from their own public profile (`services/contacts.py`), are kept only while they aren't here, and are never shown to a brand.
34. A brand that asks for somebody by name (`kol.wish`) learns whether they want to, never whether they were here or on its plan already.
35. The helper says only what `_knows()` and `_knows_for_brand()` say, to whoever asked (`kol.message.only`). A new sentence there is read by one side: no fee for a brand, no price and no name before a yes for a creator.
36. A question before a yes reaches the brand without a name, a number or a price. Creators read its answer through `_answer_for()` only.
37. A problem holds the payment of the jobs it's about until it's closed. Only a campaign manager decides, `_cut_to()` takes the same share off the fee and the price, and the refund goes out through `_refund_free_money()`. A creator's problem with their own payment is never shown to the brand (`TO_TEAM`).
38. A script is a suggestion. It never goes into an agreement, creators read the brand's one after their yes only (`_given()`), and a creator's own is nobody else's.
39. An address somebody typed is only opened through `services/shop.py` (or `links.expand` for the platforms' short links): it refuses everything that isn't on the public internet, at every hop.

40. A LIVE is never promised, counted or run as an ad: its numbers come from the creator's screenshot. A video the brand posts itself (`make == "clip"`, `_is_clip()`) has no post and no insights: the brand's yes, or its silence, hands it over (`_hand_over()`) and that is the whole job.
41. The brand reads what it pays of a sale (`sales_percent`), the creator what they get (`sales_share`), and neither the other's. What was paid can't be typed lower afterwards. Anything that goes through jobs skips `is_sales`.
42. A new button name, page or rule changes the help too: `services/guide_*.py`, then `shots.py` for the pictures, then `book.py`. `scripts/guide_test.py` says what's missing. The repository is public: no sentence or picture says what is added to a fee.
43. A client's answer on its page is to the price and the work that stood there: change either and it's asked again (`write` and `_client_now()` in `models/client_page.py`). It books nobody by itself, the team confirms.

44. In an identity check the computer only ever says yes. Whatever it isn't sure of, or can't do, goes to a Campaign manager (`HOLD_BACK` in `models/identity.py`), and nobody is turned down by a score.
45. Pictures of an IC or a face are written with `kol.identity.picture._keep()` and read with `_open()`, never any other way, and shown to the team only by `/app/identity/<id>/<picture>`, which writes who is looking across them. Opening the desk is logged. No list, export, email, report, job name or connected app has them, or the marks of a face.
46. What somebody agrees to before the first picture (`_words()`), the privacy notice and the creators' terms say the same, in three languages. A new use of these pictures needs all three changed, and a new yes.
47. Only models and packages that a company may use (`identity/models/LICENSES.txt`), each with its checksum. No InsightFace. The engine never gets a key, the database or the network.
48. A new model, or another way to cut out a face, needs `design/identity/measure.py` again, and its numbers in `face.py`: 80 has to stay one stranger in 10,000.
49. A card in a test, a picture or a handbook says TEST CARD and has a number nobody can have (00 where the state stands). No real card or face goes into this repository.
50. A post counts for a job only on the platform the job is for, and only from that creator (`_other_place()` and `_elsewhere()` in `models/post.py`): somebody else's or another place is refused, or waits in the team's queue.
51. Nothing says that an email went out when it couldn't: ask `_kol_mail_on()` before you write "sent" on a record or a page, and offer the link to copy instead.
52. A link to a first password is made when it's shown or sent (`_kol_first_link()`), never kept: a kept one is too old by the next offer.
53. A creator's page (`_page()`) has public numbers only, the same for the team and for a brand: no fee, contact, note, warning or name of a brand. Prices aren't in it: see 58. A line of a caption with a way to reach somebody is left out (`reaches()`), and so are views only the owner sees (`makes.in_public()`). Who has a page is decided by `_page_open()`, and nobody a company brought itself is linked from its list.
54. How many Reels there are is counted or left out, never estimated: Instagram's own number is every post. Counting costs a paid call for every 50, so all of them are only counted when somebody asks (`_ask_count()`), never because a page was opened or an account was read. A read turns the pages back to the last one it knows, and no further.
55. What is usual for a creator, and how steady, comes from posts in a row (`kept_since`, `platforms.in_a_row()`): old ones pinned to the top of a profile and gaps between two reads aren't among them. Fewer than five of a kind have no usual one. A post that is missing from an answer isn't shown (`missed`), and only leaves the count when the next answer hasn't got it either.
56. A creator's page is one look: who it is, three numbers, one even grid of eight at most, one button. What was watched most hangs first, and what only shows its likes after that. Whatever else is worth knowing goes behind "More about", in plain lines, and nothing is said twice. What it costs is one short list (seven lines, or `PRICES` of them and the rest behind "More about") and, for a brand, the one lime button: "Book", "See prices", or where a client picks its creators the one that ticks them on its page (`?tick=`) and sends nothing. On a phone the bar at the bottom has that button and the first price. Every post is its picture and opens the live post itself in a new tab, the photo opens the profile (`_live()`). Nothing of ours lies on a cover, and none is larger or marked because it did better: below it stands how often it was watched, or liked where nobody outside sees that. A picture is a copy of ours, never the platform's own address: that stops working within days and would tell the platform who is looking. Only of whom `_pictured()` says, only what a page can show (`_needs()`), gone at night when it isn't (`_tidy()`), and all of it when somebody leaves.
57. A picture from somewhere else is opened by `services/pictures.py` only: it comes through `services/shop.py`, is checked for its size before it's unpacked, and is written anew, small and without what the camera noted. None are made while the disk is almost full.
58. Who looks decides which number stands on a creator's page, and nobody reads both. The creator: what they get, on `/my/kol/page` only. A brand: what it pays (`_with_markup()`, tax in it), like in a plan. Our link for brands and the team's lists show that to whoever has them, except to a creator who is signed in. The link a creator hands out shows an amount to a brand or the team once they're signed in, and to everybody else only what there is a price for. On a client's page it's the price of that campaign, on a list a company passes on none at all. A new place for a price asks `_card_for()`, and `scripts/page_test.py` ("What it costs, and who reads that") gets a line for it. A price is only there when its name says one plain thing (`makes.plain()`, `kol.rate.odd`): what somebody typed next to it can be their fee, a brand or a phone number. For the same reason a job is called what is made and nothing else (`makes.told()` in `kol.rate._one()`).
59. The price in a brief about one creator is the plan's, to the ringgit: `_one_costs()` goes through the same steps, so change them together. `/brand/estimate` answers signed-in brands only: whoever may try every budget knows what one creator costs. When the creator isn't on the plan, it says which it is, too dear or can't, and never why they can't. The budget of a plan about one creator (`_only_one()`) isn't typed, it's what they cost (`_budget_for_one()`, also after its calendar changes). Such a plan is one line, whatever shape, older draft or app it came from (`_in_one_group()`). It has only what they have a price for (`_theirs()`, `_for_one()` in `controllers/stages.py`), and a stage nobody named is called what it is (`makes.called()`). Words for several people don't fit there: a new one on those pages asks `only`. Their no ends it (`_fill_or_refund()`, `_over_without_anyone()`), and "Ask other creators" is about the others (`_said_no()`).

## Look and voice

- Ink `#1A1918`, lime `#C8F250`, coral `#FF6A4D`, paper `#F3F2EE`, white. No other colours, gradients or shadows. Inside the app coral means late or needs a person.
- Fun but professional, never a cartoon. The fun comes from lime, big plain type, flat drawings and things you can move.
- **A drawing instead of a paragraph.** Each part of a front page is a few words and one picture. If a picture needs explaining, change the picture.
- Every campaign has its own drawing, picked from its product by `picture()` in `services/words.py` (`campaign._picture()`), and it's the same one on the brand's, the creator's and the team's pages and in the report. New kinds of products get a new one in `design/art/posts.py`.
- The colour of a door says whose it is: lime for brands, coral for creators, ink for the team.
- The logo is the word InstaKOL and nothing else. No cat, no icon next to it.
- Bricolage Grotesque 700 for headings, and no other weight. Instrument Sans for everything else.
- Time and money are drawn as bars: flat, square-ish (6px corners), each with its own label ("1 of 3 posted"). No outlines, stripes, diamonds or legends.
- Plain short sentences, sentence case, buttons that say what happens. No exclamation marks.

**Nine, the mascot,** shows up when something happens to a person, once on a page (twice on a front page), and says nothing. The poses come from the "Catcha Group mascot" boards:

| He | Where |
| --- | --- |
| watches (`nine_watching`) | the front pages: on the pile, and on the top step at the end. The doors, while a plan is made, the first page of the help. His eyes follow what you type and close for a password (`brand.js`) |
| pounces | the front pages' last call (in the film he leaps onto the steps), a brand's campaign when the offers are out and when it's finished |
| sleeps (`nine-loaf`) | an empty list, nothing to do, slow down |
| wears a plaster (`nine-oops`) | error pages |
| looks on, 44px | next to words the AI wrote on a plan |

Never in the logo, in an email, in the client report, in a table, or on a page where someone is working through something.

**The film.** Only the two front pages move like this: everywhere else motion answers something a person did, and is over in a blink.

- The scroll is the clock. `landing.js` and `creators.js` have an `Act` for each part (`film.js`): `act.move(element, "translate", [when, value, easing], ...)`, with `when` in screens of scrolling. No scroll is ever taken over, slowed down or snapped.
- What stands where is in the styles, what moves is in the script. Take the script away and every word, picture and button is still there: that's also what people see who ask for less motion, who print, or whose window is lower than 480 px.
- Windows and many offices switch animations off for a whole computer. Those people get "See it move" next to the main button (`lp-motion`, in `film.js`), and the browser remembers it. Nobody else sees that button. If somebody says the front page doesn't move, look at that first.
- One thing happens at a time, and it says something about the product: the post you typed becomes the campaign, the budget lights up who it buys, the days fill, the views count up to the estimate above. For creators: offers fly to her, some get a yes, three posts go up, the days come off the calendar until it's pay day, and the payments add up to the price she typed.
- Words lie over what flies past, and are still long enough to read. The button "Get my plan" is never more than a flick away.
- Only `translate`, `scale`, `rotate`, `clip-path` and `opacity` move. Keep a frame under 1 ms of script.

## One thing at a time

More choices make people slower (Hick's law), and so do more words, so every page keeps to this. `scripts/smoke_test.py` counts both on the pages people use most.

1. One main button (`kp-btn-hot`, lime) on a page, in view without scrolling. On a phone, and on the calendar, `kb-paybar` holds it at the bottom until the real one is in view.
2. No more than about seven things to fill in or choose from at a time. A longer form goes in steps (`data-st="1"` on the form, one `<section class="st-part">` for each step); `data-st="edit"` shows the same parts as tabs. Without the script everything is on the page.
3. What someone has to do comes before what they can look at: drafts to answer, parcels to send and a stage to pay stand above the numbers. Once it's done it's folded away.
4. What has a good answer already sits in a fold (`kb-fold`, `ia-fold` for the team, `kp-folds` for creators) with that answer in its small line: "Results after 7 days, no draft first". A field in a brand's fold brings its own words (`data-line`, read by `brand.js`), so the line follows what is chosen.
5. Taking something away is there but quiet (`is-quiet`), never red. Coral is for late, or for something that needs a person.
6. A button that only works once something is ticked or changed appears then (`data-ia-ticked`, `data-ia-changed`, `data-kp-changed`).
7. On a phone a table becomes short rows (`is-short`): what it is on the left, its numbers on the right. A date that needs its name in front gets `is-said`, and cells with nothing in them go (`is-nil`).
8. Each front page stays under 170 words, a door under 40, joining under 190 for all its steps ("The look" in the smoke test). Don't raise a limit: take something out.
9. A line of help only where people get it wrong without it. What the heading or the button already says isn't said again.
10. One line for each creator, however many stages they do. The stages are columns, or open under the line. A column nobody has anything in isn't there.
11. A list shows what needs someone first, then a dozen or so, then "Show all".
12. A reason that holds for many rows is said once, above them (`ia-group`, `tk-asleep`). What can't be used yet isn't offered.

## Traps

- `t-out` with `False` or `None` drops the whole tag. For `<textarea>` put `<t t-out="value or ''"/>` inside.
- Sass tries to compute `min()`. Write `MIN()` (browsers read it the same).
- Text inside a shell template that starts with DOCTYPE isn't picked up for translation. Put it in a separate template.
- `followers` clashes with Odoo's mail followers: use another label.
- Write an account's name with `account._shown()`, not `handle`: the handle of a XiaoHongShu account can be a long number.
- Browsers keep `/static` files for a week. In a template always add `?v=#{static_v}` to a logo, picture or script address (see `models/static_version.py`), or people keep seeing the old one.
- Bump `THEME_VERSION` in `models/setup.py` after changing the logo or `data/mail_templates.xml`, so the live site reloads them.
- The language of a page is decided in one place, `_kol_lang` in `models/guard.py`: pages for brands and the team (`ENGLISH`) are in English whatever a phone says, creators get what they chose or the language of their phone. New pages for brands go under one of those addresses. Odoo's own way, a language in the address (`/ms/brand`), is switched off in `_match`.
- Chinese has no spaces, so a heading breaks in the middle of a word. Its translation says where a line may end with U+200B; the styles forbid every other place (`word-break: keep-all`), and `film.js` splits headings there.
- Everyone is on Malaysian time: `TIMEZONE` in `models/reference.py`, put on every request in `models/guard.py`. Use `context_today()`, never `Date.today()`, or it is yesterday until 8 in the morning. The day of a moment that was kept is `day_of(moment)`, never `moment.date()`, for the same reason.
- Style names are shared by every page: search all the `.scss` files before using one again. `.ia-more` once hid a button on another page.
- Records found by a public page keep the visitor's language and rights: `with_user` or `sudo()` before sending email or writing notes.
- `.kp-next` is dark, everything else in the creator portal is light. White text belongs only inside it.
- A new dark bar or card goes into two lists: `--ring` in `portal.scss` (or nobody sees where the keyboard is) and the hover of `.kp-btn-hot` at the end of `app.scss` (or the lime button vanishes under the mouse).
- A limit that lasts a day says "tomorrow", one that lasts an hour says so: `_limit()` picks the words by its seconds.
- One mistake in one `.scss` file and every page loses its whole stylesheet, without an error in the log. The compiler is an old libsass: no `@supports selector(...)`, no `min()`. "The look" in the smoke test catches it.
- A 0 in `t-att-value` leaves the attribute out, and the form sends an empty field: write `str(n)`.
- QWeb has no `next()`, and what is typed between the tags of a `<t t-set>` gets translated. Code words go in `t-value="'creator'"`.
- After changing words in the creator portal, update `i18n/ms.po` and `i18n/zh_CN.po`. The live site reloads them by itself when the files differ (`_setup_words`). A phrase is translated per page: one that moved to another template needs that template in its `#:` line.
- `t-foreach` runs before `t-if` on the same tag, so never give such a tag a `t-else`.
- Numbers from a form or an address go through `number()`, `ints()` (record numbers) and `as_date()` in `services/roster_csv.py`. Plain `int()` breaks on what people paste. `number()` makes a 0 of what it can't read, so where a 0 would be believed (a fee, a markup, a tax, what was sold, views in a review) ask `unread()` first, or use `typed()`. Where creators type a count it's `amount()`, because many write 1,900 as 1.900, and a price is `priced()`: 1.9 isn't one.
- People are greeted with `partner._first()` or `words.first_name()`: Lim Mei Yi is Mei Yi, Siti Nabila isn't Siti.
- Odoo sends emails of its own (a weekly digest, "Welcome", reminders about users) in its own look. `_setup_quiet()` in `models/setup.py` switches them off at every start; add the next one there.
- To see everything that only happens with email connected, set `ittify_kol.brevo_url` to a small server of your own and `BREVO_API_KEY` to anything.
- What goes wrong on our pages is drawn by `views/error_templates.xml` (`_handle_error` in `models/guard.py`), and by `odoo/Caddyfile` for files over the limit and while Odoo restarts. `?debug=1` works for administrators only.
- Holidays that move every year (Raya, Chinese New Year, Deepavali) are a list in `services/dates.py`: add the next year when the government publishes it.
- `%%` in a `t-value` breaks once the page is drawn ("incomplete format"), and only when there is a number to show. Write `'%.1f' % x + '%'`.
- An update keeps the old translation of a phrase that is nearly the same as a new one. `_setup_words` puts it right when the site starts, so locally run `_setup_all()` before looking at Malay or Chinese.
- The platforms' answers carry other people's numbers under the same names, sometimes right before the post's own (TikTok's `authorStats`). Read a post through `_counts()` only, never one number at a time, and add the real layout to `scripts/reader_test.py`.
- A job (`with_delay`) can't commit, and one that writes to a row somebody else wrote to meanwhile runs again from its first line. Where that would pay twice, one job only reads and a second, short one keeps the answer (`_count_reels()` and `_keep_count()` in `models/creator_page.py`). Long work gets a line of its own in `odoo/start.sh` (`root.count`), or it keeps all workers from the rest. Such a line needs a record of its own too (`channel_count` in `data/queue_data.xml`): without one nobody clears away its finished jobs.
- Odoo's Pillow only knows a few kinds of pictures until another one is imported by name (`WebPImagePlugin`), and it opens half a file without a word. A search in `ir.attachment` leaves out the files of fields unless the domain names `res_field`.
- On paper a creator's page is one sheet, also with five platforms, a long name and three topics. After a change to `creator_page.scss` print the fullest one.
- Claude thinks before it answers and that counts towards `max_tokens`: a tight limit cuts the answer off. Leave out `temperature` and `budget_tokens`; use `effort`.
- A meta refresh to an address that ends in `#something` only jumps there when it's the page you're on. Give it a query that changes.
- Someone whose login ran out signs in and lands on the address of the form they sent. `FORM_PAGE` in `models/guard.py` sends them to the page it was on: add new pages with forms below them.
- An animation from a script beats one from the stylesheet on the same property. In `landing.scss` the opening uses `transform`, because the film uses `translate`, `scale` and `rotate`.
- People in lime clothes vanish on lime: `person-hafiz-coral.svg` and `person-jason-coral.svg` are for lime ground.
- Something with `visibility: hidden` can't get the cursor, and screen readers skip it. The film only makes the first screen see-through once it's covered, so its form stays within reach.
- In the film a poster's own style needs `&.is-pick` and so on next to it, or the one for the page that stands still wins.
- No model method may be called `_name`: it replaces the model's name and the whole registry fails.
- Nobody can switch off the login they're using, not even with `sudo()`: `_leave()` runs as `with_user(SUPERUSER_ID)`. A person with a closed login is only found with `active_test=False`, and only archived with `active_test=True`.
- `data-ia-confirm` and other `data-` words aren't translated. In a page that has languages, put them in a `<t t-set>` body and use `t-att-data-ia-confirm`.
- `_()` inside a generator or a lambda doesn't know which language is wanted (`" ".join(_("...") for b in jobs)`): use a loop.
- A phrase from Python needs `#. odoo-python` above it in the `.po` file, or Odoo leaves it in English.
- A script that changes what is on the page (one step of a form, the calendar, the film) stands in the `<head>` with `defer` and `blocking="render"`: nothing is drawn before it ran, so nothing jumps. At the end of the body it would.
- The heading font on the site has one weight, 700 (`design/fonts.py` cuts it out of the full one). The families "Text Before" and "Heading Before" are fonts a phone already has, stretched to the width of ours: measure them again when a font changes.
- Browsers fetch pages ahead. Opening a talk marks it as read, so `/*/talk/*` is left out of the speculation rules and answers 503 to `Sec-Purpose: prefetch`. Do the same for any page that changes something by being opened.

- Since October 2026 a new Meta app only gets the "Unified Login" for Instagram: `facebook.com/dialog/oauth` with a `config_id`, `graph.facebook.com`, and the accounts somebody shared under `/me/assigned_instagram_accounts`. Nearly every example on the web is still the older one (`instagram_business_*`, `graph.instagram.com`), which new apps can't set up. At Meta whoever looks after an account can share it, not only its owner: that's why it never takes a proved one from somebody (`_linked()`).
- `link_id` is an account's number inside its owner's sign-in, `external_id` the one everybody can see. They're different on Instagram and TikTok, and the daily read writes the second one.
- Followers and views are typed only where we can't read them: `platforms.by_itself()` tells the form, `numbers.js` opens the fold for those addresses. XiaoHongShu shows no views, so plans count them from likes and saves (`UNSEEN`), unless somebody typed them: a read never replaces known views with 0.
- MediaPipe for Python from 0.10.33 and for the web from 0.10.22 on report home. Stay with the pinned ones (`odoo/identity-requirements.txt`, `static/lib/vision`), and keep the face model the same file for both.
- The camera is off on every page but `/my/kol/identity` (`Permissions-Policy` in `models/guard.py`), and only that page may run WebAssembly. A browser gives a camera to `https` and `localhost` only.
- What the browser finds in the camera's picture only picks good moments. Whatever counts is looked at again by the server.
- A look is photographed on the way past, and that very picture is measured (`follow()` in `identity.js`): a quick head on a slow phone is gone a moment later. No face at all means "too far, come back", not "further".
- What stands before the imports in `identity/engine.py` (`shut_in()`, `os.environ`) has to stay there. Libraries look at it once, a process with threads can't be cut off from the network any more, and OpenBLAS starts a thread for every core: the website's server has so many that the engine died there at once (code -11) and never here. ONNX Runtime from 1.29 on reports to Microsoft unless `ORT_DISABLE_TELEMETRY` is set.
- The deploy log says `InstaKOL identity engine: ok` a minute after a start. If it doesn't, the line above it says where it stopped (`_last_words()`).
- The engine may not write files, its own output included: try it through a pipe (`| cat`), never with `> file`.
- Without `/opt/identity` (a computer without the engine) every check goes to a manager and Settings says why. To try the real thing locally set `IDENTITY_PYTHON` and `IDENTITY_LIB`.

## Test before pushing

Pushing to `main` deploys to Railway. On a local database (never the live one):

```bash
python3 scripts/plan_test.py                             # no Odoo needed
python3 scripts/reader_test.py                           # the same: what TikTok, Instagram, XiaoHongShu and Claude send
python3 scripts/brief_test.py                            # the same: old briefs in three languages, sorted without Claude
python3 scripts/guide_test.py                            # the same: the help and the handbooks say what the product has
python3 scripts/engine_test.py                           # the same: the identity engine on a server with many cores, and that it can't reach the network. After any change to its packages
odoo -d test -u ittify_kol --stop-after-init
odoo shell -d test --no-http < scripts/pick_test.py
odoo shell -d test --no-http < scripts/money_test.py     # with no server running on that database
odoo shell -d test --no-http < scripts/stage_test.py     # the same
odoo shell -d test --no-http < scripts/deal_test.py      # the same: pay days, tax, ads, agreements, messages, leaving, numbers
odoo shell -d test --no-http < scripts/open_test.py      # the same: what creators read before a yes, asking, being picked, handing back
odoo shell -d test --no-http < scripts/promise_test.py   # the same: lengths, photos and Shorts, posts that stay up, no competitors, paying by views
odoo shell -d test --no-http < scripts/kinds_test.py     # the same: LIVEs, videos the brand posts itself, commission
odoo shell -d test --no-http < scripts/reach_test.py     # the same: writing to creators who aren't here yet, and those a brand asks for by name
odoo shell -d test --no-http < scripts/page_test.py      # the same: a creator's own page: counting Reels, what a usual one is, its pictures and where they lead, who has one, its links
odoo shell -d test --no-http < scripts/roster_test.py    # the same: lists, asking the same creators first, a brand that chooses for itself
odoo shell -d test --no-http < scripts/login_test.py     # the same: first and lost passwords, whose address it is, what is said while email isn't connected
odoo shell -d test --no-http < scripts/case_test.py      # the same: answers from the record, questions before a yes, one message to everyone, problems and their money
odoo shell -d test --no-http < scripts/writer_test.py    # the same: briefs from a link, scripts, with stand-ins for a shop and Claude
odoo shell -d test --no-http < scripts/connect_test.py   # the same: signing in with TikTok, Instagram and YouTube, with stand-ins for the three, and joining without typing numbers
odoo shell -d test --no-http < scripts/identity_test.py  # the same: who a creator is, with a stand-in for the engine and the real score
odoo shell -d test --no-http < scripts/clients_test.py   # the same: agencies, their brands, and people who only see some of them
python3 scripts/smoke_test.py --url http://localhost:8069 --db test --staff ... --manager ... --admin ... --kol ...
python3 scripts/check_client_privacy.py --url http://localhost:8069 --db test --user ... --password ... --brand-user ... --brand-password ... --kol-user ... --kol-password ...
python3 scripts/security_test.py --url http://localhost:8069 --db test --staff ... --admin ... --kol ... --brand ...
```

`scripts/test_kit.py` is what the stage, deal and open-job tests share: a stand-in for Stripe, creators, campaigns, days that pass.

The smoke and privacy tests need `TEAM_TWO_STEP=0` on the server. The security test needs it on (the default). Set `DATA_KEY` to anything locally.

Also run `env['kol.setup']._setup_all()` in an Odoo shell: that is what the live site runs on every start, and an error there only shows up in the deploy log.

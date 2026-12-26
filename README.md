# InstaKOL

*I have a product, and a budget.* InstaKOL is a self-serve creator campaign channel for Malaysia. A brand types those two things, the AI plans the creators, the brand pays online, and the campaign runs itself: offers, posts, results, report, refunds.

One custom Odoo module (`addons/ittify_kol`) holds everything. Working on it with Claude Code? Start with [CLAUDE.md](CLAUDE.md).

**Handbooks** (PDF, a picture of every page): [for brands](addons/ittify_kol/handbook/InstaKOL%20for%20brands.pdf) · for creators in [English](addons/ittify_kol/handbook/InstaKOL%20for%20creators.pdf), [Malay](addons/ittify_kol/handbook/InstaKOL%20for%20creators%20ms.pdf) and [Chinese](addons/ittify_kol/handbook/InstaKOL%20for%20creators%20zh.pdf) · [the whole one, for the team](addons/ittify_kol/handbook/InstaKOL%20handbook.pdf). The same help is on the site: `/brand/help`, `/creator/help`, `/app/help`.

## The three doors

| Who | Address | Signs in at | What they do there |
| --- | --- | --- | --- |
| Brands | `/brand` | `/brand/login` | Buy a campaign: product, budget, plan, pay, posts, report. Or bring their own creators: upload the list, track, invite, run campaigns together |
| Creators | `/creator`, `/join`, `/my/kol` | `/creator/login` | Join, verify their accounts, find deals, answer offers, add posts, send insights, see payments. English, Malay, Chinese |
| Staff | `/app` | `/team/login` | Schedule board, campaigns, creators, tracking, finding talent, review desk, payouts, the year's numbers, security, settings |

The three sign-in pages never open for each other's accounts. Odoo's own back office stays at `/odoo`, for administrators only.

## Brands and agencies

A company says at sign-up whether it is a brand or an agency. A brand that sells one thing never notices the difference. An agency says for which client each campaign is, and a company with more than one brand can do the same (**Company > More than one brand**).

- **A brand has its own page:** its campaigns, views and spend, and rules that go into every brief written for it (what must be in a post, what to avoid, competitors, what not every creator promotes).
- **Kept apart.** The list of campaigns has a tab for each brand. Creators, agreements, messages and the report go by the brand's name; the report adds "by" the agency, and leaves out what it cost unless the agency ticks it. Two clients of one agency still count as competitors.
- **People see what they should.** A colleague can be limited to some brands: only those campaigns, no payments, no people, also through a connected app.

## A company with its own creators

1. **Upload.** At `/brand/creators` a company uploads the Excel or CSV it already keeps: any layout, several sheets, headings in English, Malay or Chinese, links hidden behind words. Claude sorts the columns when its key is set; without it, built-in rules do. The company checks the result, then adds everyone. The file isn't kept.
2. **Track.** Followers, growth, and the usual likes, comments, shares, saves and views a post on every platform, read weekly, daily during a campaign. One creator on several companies' lists is one profile, read once. Fees, contacts and notes stay with the company that typed them.
3. **Invite.** Each creator has a private link (copy, WhatsApp or email). They set a password and are connected.
4. **Run it together.** The company picks people, dates, a brief and a fee for each, for one post or for stages on the calendar, and sends it when it's right. Creators who joined get the offer in their portal. For those who haven't, the company can mark them as agreed and add their posts. Drafts, tracking, insights and the report work the same way.
5. **Pay.** The company pays its creators itself and ticks them off. InstaKOL takes no money and adds no markup here.

**Settings > Creators a company can track** sets the most per company (300 to start with).

## Lists, and choosing creators yourself

- **Lists.** A company ticks creators, or presses **Save them as a list** on a campaign, and books the same ones again later. On a list go its own creators and those from InstaKOL who said yes to it before (**Creators > Worked with you**). A list can be copied, renamed and shown to somebody with a secret link: names, accounts and public numbers, no fees, no contacts.
- **Asked first.** A brief that starts from a list, or from **Run it again**, asks: ask them first and then find others, only them, or find new ones. The first places go to them at their own price, as far as the budget reaches. **Find more creators like them** starts a brief from what they have in common.
- **Choose them yourself.** On a plan the brand can open everyone else who fits, with numbers and prices but no names, and tick who it wants. The total counts along, and the budget follows when the pick costs more. Creators it worked with before have their names.
- **The team** has lists of its own at **Creators > Lists**, and adds a whole list to a campaign with one press.

## A creator's own page

What a brand wants to know before it says yes, in one look, like a profile in a portfolio: the creator's photo, what kind of creator it is (size, topics, city, languages), three numbers (how many Reels, how many views a usual one gets, how many followers), and one grid with their best Reels and photo posts, whatever platform those are on, the most watched first. **Every picture opens the live post,** the photo opens the profile, and one button leads to all of them. What only some people ask for is behind **More about Aisyah**: every account with its own numbers, how often they post, how steady the views are.

- **It's a price card too.** Next to the numbers stands what each kind of work costs a brand, made from the creator's own prices with service tax in it, the usual kind first. Only prices with a plain name are there, like Reel or Story: a package, or a price with a note in it, stays with the team. **Book Aisyah** starts a brief about only them. It asks one thing, what they should make, with the price of each kind, and the plan comes to exactly the price that stood there. Others can be asked after them. **Add another post** opens a calendar with only them on it, and the price follows. If they say no, everything goes back and the campaign is over, with one button to ask others.
- **The team** has it on top of every creator's page. **Make a link for brands** gives it an address of its own to send to a brand, prices included, and **Take it back** closes that again.
- **Creators hand out their own.** **Share your prices** in their profile shows them what brands see, with what they themselves get for each kind of work. **Get my link** gives them an address for their bio or a chat. Whoever opens it sees the page and what there's a price for. The amounts are for brands that are signed in, and an account is free, so a creator never reads what a brand pays. They change their prices in their profile, and one they empty is gone from their page.
- **Clients and lists.** On a client's shortlist and on a shared list every name opens the same page, with a way back. A client reads the price of its own campaign there (a creator who opens a client's page lands on their own), the team's lists show what a brand pays, and a list that a company passes on shows no prices. Where the client is still choosing, a button there ticks the creator on its shortlist; it still sends its answer itself. Creators a company brought itself have none.
- **Reels are counted one by one**, because Instagram and YouTube only say how many posts there are: when somebody presses **Refresh numbers**, makes a link, or sends a shortlist or one of the team's lists, and at most once a month. From then on every read adds the new ones and takes off what was taken down. TikTok and XiaoHongShu say their number themselves.
- **What counting costs.** On Instagram it's a paid TikHub call for every 50 Reels, unless Meta is connected. Counting stops once half of the monthly limit in Settings is used, so there is always enough left for reading accounts and posts. One account is counted at a time.
- **The pictures are small copies of the covers,** made after every read, because the platforms' own addresses for them stop working after hours or days. Only of creators on the roster and of those who asked to join, never of somebody the team only found. They take about half a megabyte for every account, and none are made while the volume is almost full. What no page shows any more is deleted at night, and all of it when a creator leaves. A post without a picture shows its first words. The night after the first update every creator on the roster is read once for this.
- **Public numbers only,** apart from the price: no fee, no contact, no brand they worked for, and no number they typed that nobody has looked at. Name, city, topics and languages are the creator's own words; a phone number or an address in them is refused. What a platform doesn't say isn't there. Views of a XiaoHongShu note are one example, so likes take their place.
- **Save as PDF** makes one sheet of A4 with all of it.

## Creators who aren't here yet

- **Found by the team** (**Creators > Find new**), or **asked for by a brand**: on a plan, **Someone you have in mind?** takes a link to a profile. The brand reads only how it goes: asked, wants to do it, not this time. It isn't told whether they were here already.
- **How to reach them** is read from what their own profile shows: an email address, a WhatsApp number, another account, a link page, the contact buttons of a business profile. Nothing is looked up elsewhere. Their page puts the surest way first, with the words ready in English, Malay and Chinese and their own link to join.
- **Email goes out from here**: one, and one reminder after three days, with "Don't write to me again" in it. No more a day than **Settings > Emails a day to creators who aren't here yet**. **WhatsApp, Instagram, TikTok and XiaoHongShu** are opened and sent by a person, because no platform lets a machine start a conversation; **I wrote to them** writes it down, and Home reminds the team after three days.
- **Their link** opens the form to join with everything their profile says filled in; they add a price, a password and how to pay them. After staff say yes, whoever was asked for by a brand gets that job first, without its name, and says a price or no.
- **"No" is kept.** What we had is deleted and nobody can add them again. Whoever never answers is forgotten after a year.

## Verified creators

Creators prove an account is theirs in **Profile**, one of three ways: sign in with TikTok, Instagram or YouTube; put a short code in their bio and press Check; or a person on the team looks at the bio. Brands and staff see a Verified mark. Creators who sign in with Instagram don't need to send screenshots: reach, saves and shares come from Instagram itself. Keys are stored encrypted and deleted when they disconnect. A Story is read while it is up and once more in its last hour, because Instagram gives its numbers for 24 hours only. A Story link that comes later needs a screenshot.

**Followers and usual views come in by themselves** once there is a key to read them with. With TikHub's, joining asks for a link and a price and nothing else: the numbers are read from the public profile a moment later (YouTube's with its own free key). Only Facebook's still have to be typed, and the form opens the fields for them. XiaoHongShu shows no views, so plans count them from likes and saves unless somebody has typed them. Signing in brings the platform's own numbers instead, with the last 20 posts. All of them are read again every day while a campaign runs, every week for creators who work with us, and every month for the rest. Without any key creators type them, and brands don't see them until the team has said yes.

## Who a creator is

Before their first yes to a job a creator shows who they are, once, at `/my/kol/identity`. It takes about two minutes on a phone, in English, Malay or Chinese. On a computer a code to scan moves it to the phone.

1. **They say yes to it,** in plain words, with a tick of its own. The words are kept as an agreement.
2. **Their IC,** front and back (the old and the new MyKad, MyPR, MyKAS), or a passport. The page finds the card by itself, says what is wrong (too dark, shine, not sharp) and takes the picture.
3. **Their face:** straight ahead, then up, down and to one side. The order is another one every time, and the next look is only told once the last one is in.
4. **Name and number,** read from the card. They put right what was misread.

This server then gives each of three parts a score of 0 to 100: is it a card whose numbers fit together, is somebody really there, and are the two one person. The lowest one counts. **From 80 they pass by themselves:** one stranger in 10,000 gets that far. Below it, and whenever something is odd (a number or a face that another creator has, photos instead of the camera, a camera that is a program, under 18), a Campaign manager compares them under **Creators > Identities**, and says yes, asks for new pictures, or says no with a reason. The computer never turns anybody down.

- **When it's asked** and the score are in **Settings > Identity checks**: before the first yes to a job (the default), before the first payment, or never. Nobody is paid before it's through. A creator who can't use a camera sends photos, or is seen on a video call: **I checked it another way** on their page.
- **What is kept:** the card, the face and its marks, encrypted one by one with a key made from `DATA_KEY`. Only Campaign managers can open them, their login stands across each picture, and every time is in the security log. A line about faith is covered before the card is kept. Creators see and delete theirs in their profile. When somebody leaves all of it goes, except the front of the card of those who were paid: seven years, with the payment.
- **Nothing goes to another company.** The engine (`addons/ittify_kol/identity`) is a program of its own that gets no keys and no database. It's cut off from the network before the first of its libraries is loaded, so none of them can report home. It starts when there's something to look at, takes about 1.5 seconds a picture and 700 MB, and ends after 5 quiet minutes. Where it can't run, everybody goes to a manager.

It's put together from open-source models a company may use: YuNet finds faces, SFace and an Intel model compare them, MediaPipe reads where a head turns (in the browser too), two MiniFASNet models look for screens and prints, and PP-OCR reads the card. What is on top of them is ours: the random looks, the test whether a face is flat like a photo, the checks of the number, and one scale that says how many strangers would get as far.

How good that is, measured with `design/identity/measure.py`: of 1,134 people in two public sets, with one picture made as small and pale as the portrait on a card, this many are recognised when one stranger in 10,000 gets through.

| | 700 people from Indonesia, pictures often decades apart | 434 people from everywhere | All |
| --- | --- | --- | --- |
| SFace alone | 65% | 84% | 75% |
| **Both together, as here** | **69%** | **88%** | **77%** |

With the mark at 80, 71 of 100 of all these people pass by themselves, and 3 strangers in 100,000. On the untouched Indonesian pictures, and as strict as one in 10,000, the well-known `face_recognition` library finds 32% of the pairs that belong together, SFace alone 87%, this 90%. Everybody else goes to a manager, so a low number means more work, not somebody turned away.

**Before you rely on it:** it was tried with made-up cards and with films of two people, never with a real MyKad or somebody's own phone. Try yours first, and keep an eye on what lands under Identities in the first weeks. No camera check stops a good mask or a film that is fed straight into a phone. What a computer reads from a face is sensitive personal data under Malaysian law: **Help > For your lawyer** in the staff app has what a lawyer needs to look at it.

## Use it from Claude (MCP)

The server address is `https://<your domain>/mcp`. In Claude: **Settings > Connectors > Add custom connector**, paste the address, sign in to InstaKOL, say yes. It works for all three kinds of login and shows each one what its own pages show:

- **Brands:** campaigns with every stage, estimates, draft plans (one post each, one of the ready-made calendars, or groups and stages of their own), their creators and numbers, adding creators and posts, starting a campaign with their own creators, codes to run posts as ads, messages, one message to everyone, answering creators' questions, giving creators a script, and what is open as a problem.
- **Team:** what needs attention, campaigns, the roster, new talent, adding prospects, messages, questions and problems.
- **Creators:** offers with their pay days, open deals, their numbers, messages, asking something before a yes.

Nothing can be paid, refunded or approved through it, and IC and bank details are never returned. The person chooses at sign-in whether the app may make changes or only look. **Password and security** lists every connected app, with a button to disconnect it, and makes keys for apps that can't sign in by themselves.

## How a campaign bought online runs

1. **Brief,** in three short steps. It can start from a link to the product, an old brief or notes: InstaKOL reads it and fills in the form for the brand to check. Labels like "Must:", "Bajet:" or "平台：" are enough for it, in English, Malay or Chinese; with a Claude key it also reads what has none. The product, who it's for and whether creators need to have it. Where they post, the dates, and whether everyone posts once or in stages. Then what matters most and the language, both optional. Rules for the posts, running them as ads, topics, places and competitors are folded away for the few who need them. The budget (from RM 1,000, set in Settings) stays in view with what it buys. The brand can change or delete all of it until it pays.
2. **Calendar.** "In stages" opens the calendar (below), drawn as a launch. One press turns it into the same people again and again, waves of different people, a sale day, or an empty one.
3. **Plan.** The brand can say what the creators should post about. Otherwise Claude reads the brief and picks niches and languages, and without Claude the words in the brief decide. The roster is scored against it. Every group is filled with the mix of creators, up to 12 in all, that should bring the most for the money: views, or reactions when the brand wants people talking. Whoever is in a group can do every stage in it. The plan spends the whole budget unless the last ringgit would bring next to nothing, and someone outside the niche has to be about three times the value to get in. Only roster creators with an email, known numbers and a price for a full post can be picked. A Story price is never used for a post, and someone without a Story price is planned at 30% of their other Instagram price. The brand can remove people, change the budget or dates, or start over. The estimate on the landing page is worked out the same way, for an ordinary niche, so it matches what a brand then gets.
4. **Pay.** Once, for all stages. Stripe Checkout, card or FPX. Confirmed on return, by Stripe's signed webhook, and by an hourly look for payments we weren't told about. A payment page always matches the plan: changing the plan closes the page, and only what was paid for gets an offer. What was bought is written down as an order with the payment.
5. **Offers.** One offer covers everything a creator does in the campaign, with what it pays and on which day, and they have 48 hours to answer it in their portal. Their yes is saved as an agreement (below). A no goes to the next best fit, who takes every stage that's left. What nobody takes goes back to the brand in one refund, once everyone has answered. The brand can cancel by itself until the first yes; after that a campaign manager can.
6. **The product.** When it has to be sent, creators give an address with their yes, the brand sees it on the campaign page (or as Excel for a courier), adds a tracking number, and the creator says when it arrives. Addresses are forgotten six weeks after the campaign.
7. **Drafts,** when the brand asked to see them. Creators send a video, pictures or a link early enough to leave three days for an answer and one for a change. One round. No answer counts as yes. A post that goes up before the brand saw it holds its payout until staff have looked. The files are deleted a month after the stage.
8. **Posts.** The campaign starts on its first date, whoever hasn't answered yet. An offer that nobody could do in time any more is closed, and its money goes to someone else or back. Any way a phone shares a link works. It has to be on the platform the job is for: a TikTok link isn't taken for an Instagram job. A post from someone else's account, or from before the campaign, is flagged and holds that payout until staff say it's fine. Someone who hasn't posted 3 days after a stage ends (Settings) isn't paid for it, and that money goes back to the brand. A creator who can't do it hands the rest of the job back. The brand gets an email when the first post is up. When its posts may run as ads, the creator hands over the code for each one, and is asked for it until they do.
9. **Results.** The brand sets the day: 1 to 30 days after each post, 1 for a Story, 7 for a short video or a note, 14 for YouTube unless it says otherwise. That day the creator is asked for a screenshot of that post's insights and has 3 days to send it, with a reminder on the last day and two days later. Claude reads it, checks it against the public numbers, and sends only the doubtful ones to staff.
10. **Report.** A live page for the brand, by secret link, with every stage's own numbers.
11. **Payouts.** Each stage is paid by itself, on the last fixed pay day (the 14th or the 28th, set in Settings) within 30 days of its results being checked, or the working day before when that's a weekend or a holiday. Creators see the day from the offer on. A Campaign manager ticks who to pay and makes a payment run. A second manager approves it (with only one manager, they can approve their own, and it is logged). The Excel for finance opens only for an approved run, with a reference for every transfer. Then the run is marked as paid and creators get an email. A disputed or hand-refunded payment in Stripe holds that campaign's payouts until a manager releases them.
12. **Once more.** **Run it again** on a finished campaign fills in the same brief, the same calendar and new dates. After a brief about one creator it's the short one about them again, at today's prices. With a company's own creators, the same people and fees too.

### Open jobs, and who they're for

A brand chooses who picks: InstaKOL (creators can ask too), only InstaKOL, or the brand itself from the creators who ask.

| When | What a creator reads | What the brand reads |
| --- | --- | --- |
| Open, or an offer | "A vitamin C serum for dull skin", the kind of brand, what to make, the days, the pay, the area of a visit, and anything not everybody promotes (alcohol, loans, ...) | A number, the platform, the numbers of the account, the jobs done here, why they'd fit, and the price. No name |
| They said yes | The brand, the product, the whole brief. A day to hand it back without it counting, three times in 90 days | Their name and links |
| Handed back | Nothing more. Keeping quiet until the post is up is in the terms | "Handed back", and who is asked next |

The brand, the product, links and hashtags are taken out of everything before the yes: the page, the email, WhatsApp and connected apps. A competitor who signs up as a creator learns that a serum is coming, not whose, and nobody can take a brief to someone cheaper. A brand that wants to be seen can switch it off. Creators say in their profile what they never promote and which kind of brand they're under contract with until when. Those jobs never reach them.

### What a price is for

A stage says what each creator makes: a TikTok video, a Reel, an Instagram photo post, Stories, a XiaoHongShu note, a YouTube video or Short, a Facebook post, or whatever they do best. And how long: 15 to 30 seconds, 30 to 60, up to three minutes, longer on YouTube, or how many photos. A creator who never gave a price for Stories, photos or Shorts is offered a share of their usual one, and sees the sum first.

The rest of the deal is one fold in the brief, with answers most brands never touch:

- **Posts stay up** 30 days, 90 days or a year. They're looked at daily during the campaign and weekly after it. When one isn't there on two days in a row, its creator hears it and can put it back or give the new link. After three more days the team and the brand hear it, and the payment waits.
- **Fixed price, or by views.** By views, each creator promises 80% of their usual views. A post that is short on its results day gets a second week, and the higher number counts. What is still missing comes off the price for both sides, never under 60% of it, and the brand's part goes back. Stories, photos, XiaoHongShu and Facebook always have a fixed price, because nobody can count their views from outside.
- **No competitors** for 14, 30 or 60 days after the last post, for 20% on top for each 30 days. InstaKOL doesn't offer those creators a job for another brand of the same kind meanwhile.
- **A commission.** The brand can add 5, 10, 15 or 20% of what is sold with each creator's own code, on top of the price: see below.

The percentages are in **Settings > Selling rules**. A campaign keeps those of the day it was made.

### LIVEs, and videos the brand posts itself

- **A TikTok LIVE** is bought by the hour, one to three. The creator pastes its link while they're live. Nobody can count a LIVE from outside, so the numbers come from a screenshot the day after, and a plan never promises them.
- **A video for the brand** never goes up on the creator's account. They send it on the job's page, the brand says yes or asks for one change within three days (no answer is a yes), and that's the whole job: no post, no insights, and the payment gets its day. The brand downloads it within 90 days and may use it for a year, on its own accounts, its website and in ads. A creator who never gave a price for either is offered a guess from their usual one, and sees the sum first.

### Commission on sales

The brand makes a code for each creator in its own shop and types them on the campaign's page; each creator gets theirs. It counts until 30 days after the last day to post. The brand types what was sold with each code and pays the commission online, as often as it likes. Creators see what was typed, and their part goes to their next pay day. The brand reads the rate it pays, never what a creator gets of it. What nobody settles two weeks after the codes stopped is on the team's list.

### Scripts

For each stage a brand can have a script written: what to show in the first three seconds, what comes next, how it ends, and the caption, for a video of any length, Stories, photos or a XiaoHongShu note, in English, Malay or Chinese. It gives one to its creators, who read it next to the brief once they've said yes. It's a start, not a rule, and isn't part of what they agreed to. Creators can have their own written, which nobody else sees. With a Claude key scripts are made from the brief; without one InstaKOL gives an outline for that kind of post and product. Everything can be changed by hand. Contacts and prices are taken out of what creators read.

### Agreements

Every yes is kept in the words people saw: a creator's yes to a job or to other dates, a brand's order when it pays, and the terms and privacy notice each person signed up with. An agreement has the posts, dates, fee, pay day, draft rules and ad rights, who said yes, when and from where, and a fingerprint that shows if a letter was changed later. The creator's copy has the fee. The brand's copy never does. Both sides and the team can open and print it. For a creator the team booked by phone, InstaKOL asks for their own yes in the portal.

`/brand/terms`, `/creator/terms` and `/privacy` hold the terms and the notice. The last two are in English, Malay and Chinese. When the words change, the new version is kept next to the old ones.

### Messages

A brand and a creator can write to each other from the creator's yes until a month after the campaign. Phone numbers, emails, links to other chat apps and amounts close to the fee or the price are taken out, because neither side may learn the other's. The same goes for notes on drafts, and a brief or a stage with a phone number in it isn't taken. A number people order at stays when the brand put it under what every post needs. Whoever hasn't read a message after five minutes gets an email (creators WhatsApp too). The team can read every talk, and is the other side itself on campaigns it runs for a client.

**One message to everyone** goes to all creators of a campaign, or of one stage. Each answers in their own conversation, and all of them are on one page.

**What the record knows is answered at once.** "When do I get paid?", "How long do I keep it up?", "When do they post next?": InstaKOL reads questions in English, Malay and Chinese and answers from the job itself. Only whoever asked sees that answer, and one press sends the question to the other side after all. With a Claude key it also reads the brief. It never promises or changes anything, and never says what the other side pays or gets.

**Questions before a yes.** Someone with an offer, or looking at an open job, can ask first. What isn't in the record goes to the brand without a name, a number or a price. The brand's answer is there for everybody who is deciding, without the brand's name, and whoever asked gets at least 12 hours to decide with it.

### When something goes wrong

From a conversation or a job's page, a brand or a creator can say what is wrong, with pictures, about the whole job or one stage. From then on the payment for that part waits.

| Step | Who | How long |
| --- | --- | --- |
| Say what happened | Brand or creator (or the team, for a client without a page) | Up to 60 days after the campaign |
| Say your side | The other one | Three days. Without an answer it goes on |
| Decide | A Campaign manager, with the agreement, drafts, posts, screenshots and messages on one page | |
| Paid as agreed, put right by a day, part of the price, or nothing | Follows by itself: the creator's fee and the brand's price go down by the same share, and the brand's part goes back to its card | |

Both read the same decision and the reason, never the other's sum. What a creator reports about their own payment stays between them and InstaKOL. Whoever reported something can also say it's settled.

### Posts as ads

In the brief a brand can ask to run its creators' posts as ads for 30 or 60 days. That adds 20% for every 30 days (Settings) to each price and to each creator's fee, Stories excepted. Creators hand over the code TikTok, Instagram, Facebook or XiaoHongShu makes for the post, or say yes to the brand's request on YouTube, and aren't paid before they have. The brand uses it in its own ad account: InstaKOL never runs an ad. Someone whose account can't do it says so, and that part of the price goes back.

### The calendar

A row is a group of creators, a block is a stage they post in. The black part is when they post, the green part after it is the wait for their results. Click a block to say what they make and how many, the dates, the day the results are due and whether you want to see a draft. Its name, who does it and what to say are one press further. Drag it to other days or another row, stretch it, copy it, or type everything: it works with a finger, a keyboard, and without JavaScript. Stages may overlap. It says what's wrong before it saves: a stage that starts before a draft or a parcel could be ready, or someone in two groups. A company can put its own creators in a row beside the ones it buys; it pays those itself.

After paying, a stage that hasn't started can:

- **move** by up to a week, once everyone booked on it says yes. They have 48 hours, and one no keeps the dates.
- **be taken out.** Its creators are told, and its money goes back to the payment it came from.
- **get company.** One more stage, for the same people or new ones, is a payment of its own.

Campaigns staff run for a client, and the ones paid for before the calendar existed, have no stages. Their creators are asked for insights once, when the campaign ends, and have 7 days.

Refunds are written down first and sent by a job with a fixed key, so a retry can't send one twice. One that Stripe turns down is tried again every hour and shows up under **Refunds turned down**.

Clients who brief the team directly go through the same system from **New campaign** in the staff app. There, staff rank the roster, set fees and send the client the link to its own page. It needs no login: the client ticks who it wants, sees what they cost together, and sends its answer. Home tells the team, who confirm and drop the others. Somebody new, or another price, after its answer is marked on its page and asked again.

## How creators get in

`/creator` is their front page: they type their name and price and see what a job looks like. (It moves with the scroll, like `/brand`. On a computer with animations switched off both stand still until someone presses **See it move**.) They sign up at `/join`, or through a company's invitation, with their profile links, usual views and price, in English, Malay or Chinese, and get a login at once. They wait under **New creators to check** until staff say yes. Then brands can book them and they get an email. Staff can also add creators one by one, from profile links, or from a CSV.

## Try it without keys or creators

**Practice** on the staff home page runs one campaign from brief to report with sample creators, in any of the ready-made shapes. Switch between what the brand, the creator and the team see, and press Next to move it along. No money moves, nobody is emailed, and nothing shows up in real lists, totals or payouts.

## Help, and InstaKOL on a phone

- **Help** is in the menu of every page and opens the subject that belongs to it: a drawing, the page itself with numbers on it, and a few sentences. For creators in three languages. Anybody can read what is there for brands and creators; the team's part needs its login.
- **The handbooks** say the same on paper. The words are in `addons/ittify_kol/services/guide_*.py`, the pictures are taken from a made-up world by script, and `scripts/guide_test.py` says when a button in them isn't on a page any more.
- **On the home screen** InstaKOL opens like an app, without a store (**Profile > InstaKOL on your phone**). On Android it's then in the list when a creator taps Share on a post, and the link lands on the job that waits for it.

To make them again after a change: `design/handbook/sample.py` (a made-up world in an empty local database), `shots.py` (every picture), `book.py` (the PDFs).

## Leaving, and personal data

Under **Password and security** brands and creators can download what InstaKOL has about them as Excel, or close their account. It closes at once, or by itself as soon as open jobs and payments are settled. Names and IC numbers of people who were paid, payments, receipts and agreements stay for seven years, because tax law asks for them. The picture of the front of their IC stays with the payments too. Everything else goes for good, faces first of all. The team can do the same for someone who asks by email (**Delete their details** on a creator or a company), and a creator who left can't be put back on a list by a company.

## Staff app

| Page | What it is for |
| --- | --- |
| Home | What needs you (messages to answer too) and what waits for a brand or a creator, dates ahead, then an eight-week board of every campaign and the money this quarter |
| Campaigns | Each one shows its run, the one next step, the creators' sheet, its calendar and drafts, posts, brief, client links and history |
| Brands | Every company that signed up: what they planned and paid, who still needs a hello, notes, and a new password link for someone who can't get email |
| Creators | Search and filter the roster, rank it for a brief, add people one by one, by profile link, or by loading a CSV |
| Problems | Under Campaigns: what a brand or a creator reported, both sides, everything on record, and the decision |
| Review | Screenshots beside the public numbers. Correct and approve, or send back with a reason |
| Tracking, Find new creators | Under Creators: every account's numbers side by side, odd ones flagged, and a search of TikTok, Instagram, YouTube and XiaoHongShu for people not on file |
| Identities | Campaign managers only, under Creators: the portrait on an IC next to the face of today, what the computer noticed, and yes, ask again or no |
| Payouts | Campaign managers only: who is paid on which pay day, payment runs, approval, Excel for finance, mark as paid, and a sales file per month for the books |
| Numbers | Campaign managers only: a year of sales, fees and margin by month, which brands come back, which creators and platforms bring views, how many people get from sign-up to paying. Also as Excel |
| Security | Administrators only: what is protected, the log, blocked visitors, reset someone's two-step sign-in |
| Settings | Administrators only: which services are connected and whether they really work, your company's name and how to reach you, what TikHub and Claude were used for this month, selling rules (markup, pay days, ads, service tax), WhatsApp texts, team, backups |

| | Campaign staff | Campaign manager | Administrator |
| --- | --- | --- | --- |
| Campaigns, creators, review, client links | Yes | Yes | Yes |
| IC numbers, bank accounts, identity checks, payouts, the year's numbers, unlock a fee | No | Yes | Yes |
| Settings, team, Odoo underneath | No | No | Yes |

## What clients and KOLs can never see

Creator fees, margins and markups stay inside the staff app.

- **Brand pages and emails:** the client price only. Creators are "Creator A, B, C" until they accept. What a budget buys is answered for signed-in brands only, in totals.
- **Client report page:** built from results and the client's own total only. KOL fees and margins are not in the page at all.
- **Proposal Excel:** one sheet with KOLs, their numbers and client prices. The "Why this KOL" text is written by AI, so the AI is never given rates, and any sentence that mentions money, scores or ratings is removed before export.
- **KOLs:** a KOL login sees only that KOL's own agreed fee. It cannot read client prices, margins or other KOLs' records.
- **No login:** staff downloads (proposal, payment list, backup) refuse anyone who isn't signed in as staff.

`scripts/check_client_privacy.py` tests all of this against a running system: it reads the real fees and margins as staff, then fails if any of those figures or words appear in a client report, a proposal or the KOL portal.

## Security

- **Separate sign-ins** for brands, creators and the team. The team must use two-step sign-in and is signed out after 2 idle hours or 12 in all. Brands and creators can switch it on.
- **Limits** on sign-in, sign-up, uploads, estimates, searches and downloads. Too many wrong passwords lock the login for 15 minutes. Passwords found in known leaks are refused.
- **Scrapers:** scripts and AI crawlers are turned away, a hidden trap page blocks whoever opens it, guessing private links ends in a block, and budget estimates are for signed-in brands and give totals only.
- **IC numbers, pictures of ICs and faces, and creators' platform keys** are encrypted with `DATA_KEY` before they reach the database or the disk. **Never lose or change `DATA_KEY`**: without it they can't be read again.
- **The camera** is allowed on one page only, the one where creators show who they are.
- **Payments** need two people and are confirmed only by Stripe's signature.
- **Log:** sign-ins, blocks, exports, opened bank details, payment runs and connected apps, under Security in the staff app.
- **Email addresses** are confirmed with a link once Brevo is connected; whoever signed up before gets theirs then. Until it's confirmed nobody can pay or invite people in that name. Without Brevo nothing says an email went out: links to join are shown, to copy and send. A lost password gets the same answer whether or not the account exists, and every change to a login sends its owner an email.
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
   - `DATA_KEY`: a long random string that encrypts IC numbers, pictures of ICs and faces, and creators' platform keys. Keep a copy somewhere safe. Without it nobody can be asked to show who they are
   - `PUBLIC_URL`: the address people use, for links in emails and sign-ins
   - `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`: Cloudflare's person check on the forms
   - API keys, any of: `ANTHROPIC_API_KEY`, `YOUTUBE_API_KEY`, `TIKHUB_API_KEY`, `META_ACCESS_TOKEN`, `META_IG_USER_ID`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. 
   - Payments: `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`. In Stripe, add a webhook to `https://<your domain>/brand/stripe/webhook` for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `charge.refunded`, `refund.failed`, `charge.dispute.created` and `charge.dispute.closed`, and switch on FPX and cards. Without the key, brands can build plans but the pay button says online payment opens soon.
   - Email: `BREVO_API_KEY` and `EMAIL_FROM` (a sender verified in Brevo). Emails then go through Brevo's web API, which works on Railway's Hobby plan (that plan blocks SMTP). Without the key, Odoo uses SMTP with `SMTP_USER` and `SMTP_PASSWORD`.
   - Optional: `ODOO_WORKERS` (pages, default 3), `QUEUE_WORKERS` (jobs at once, default 3), `ODOO_PROXY=0` to run one Odoo process without Caddy.
   - The volume belongs to root, so Railway needs `RAILWAY_RUN_UID=0`. The start script hands it to the `odoo` user and stops being root before anything else runs.

How a start works (`odoo/start.sh`): install the module if the database is new, otherwise update it, run the setup step (company in Malaysia and MYR, theme, portal languages, admin password), then start three programs: Caddy on `$PORT`, Odoo's worker processes that only answer people, and a second Odoo that does everything in the background (jobs, timed work, email). A slow answer from Claude or TikHub holds up a thread there, never somebody's page. When a key was added or changed, that second Odoo tries it out by itself and Settings shows the result. Railway only switches to a new deploy once `/web/health` answers, so a broken build never replaces a working one.

**Backups:** a full database dump is written to the Odoo volume every night and the newest 7 are kept. **Settings** in the staff app shows the last one, with **Back up now** and **Download the latest**. A second copy is made just before every update (the newest 3, in `/var/lib/odoo/before-update`). That is the database: what people uploaded (screenshots, drafts, the pictures of ICs and faces, which stay locked) comes with **Download the uploads**, and goes back with `tar -xf <file> --strip-components=1 -C /var/lib/odoo/filestore/ittify` and the same `DATA_KEY`. All of it sits on Railway, so download both now and then, or move the Railway workspace to the Pro plan and switch on its own volume backups. When the volume is almost full, administrators see it on Home and in the morning email. When nothing more fits, creators can only send drafts as links.

## First day

The staff home page shows an administrator what is still missing before you open, and the list goes away when it's done.

1. Sign in as `admin` with the `ODOO_ADMIN_PASSWORD` variable. It asks you to set up two-step sign-in with an authenticator app: do that, and save the backup codes.
2. **Creators > Add creators**: download the template, fill it from your sheet, load it. Loading the same people twice updates them. Until there are creators with accounts, views and rates, brands get no plan.
3. **Settings > Team**: add people and send each their invite link.
4. Add the API keys as Railway variables and redeploy. **Settings > Connections** then shows whether each one really works: it is used once, the way the daily work does it (a profile, its latest posts, one post by itself, a search, a test screenshot), and says what came back, so you can hold it against the app on your phone. **Test connections** does it again. In **Settings > Your company**, fill in the name, registration number and how to reach you: it goes on every page, the terms and receipts.
5. **Settings > Selling rules**: the markup, the pay days, what ads add, and service tax. The tax is 0% to start with. Once the company is registered for it, type the rate and your SST number: it's inside the prices brands see, and on their receipts and in the sales file by itself.
6. Read `/brand/terms`, `/creator/terms`, `/privacy` and **Help > For your lawyer: ICs and faces** with a lawyer before taking the first payment. They describe what the system does, in plain words. They are a draft, not legal advice.
7. For WhatsApp, **Settings > WhatsApp** has the six texts to have approved, ready to copy.

## Accounts you need

| Service | Used for | Setup |
| --- | --- | --- |
| Anthropic Console | Claude API (`claude-haiku-5-5`): reads screenshots, tags niches, explains matches | API key. Claude thinks before it answers and that counts towards the length limit, so keep `MAX_TOKENS` in `services/ai.py` roomy: only what is used is paid for. |
| Meta for Developers | Instagram Business Discovery | Business app, InstaKOL's own Instagram professional account, long-lived token. Advanced Access may need App Review. |
| Google Cloud | YouTube Data API v3 | API key |
| TikHub | TikTok, XHS and Instagram public numbers, and finding new creators | API key. The endpoints in `services/config.py` come from TikHub's published API description. Instagram's cheap count (V2) can be days old, so on the days that end up in a report, and when a screenshot comes in, the exact one (V3) is read too. |
| TikTok for Developers | Creators sign in with TikTok | InstaKOL's own domain first: TikTok wants proof that every address in the app is yours. Then an app with Login Kit and the scopes `user.info.basic`, `user.info.profile`, `user.info.stats`, `video.list`. Redirect address: `https://<domain>/my/kol/connect/tiktok/back`. Needs TikTok's app review. `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` |
| Meta for Developers | Creators sign in with Instagram | Since October 2026 new apps only get Meta's "Unified Login". An app that belongs to the company's business portfolio, with the use case "Manage messaging & content on Instagram". Under API setup with Unified login, a configuration with a system user access token that never expires and two permissions, `instagram_basic` and `instagram_manage_insights`: take the others off, because the privacy notice says we read numbers and nothing else. Redirect: `.../my/kol/connect/instagram/back`. Needs business verification and App Review (Advanced Access for both), then Live mode. The app's ID and secret and the configuration's ID: `META_APP_ID`, `META_APP_SECRET`, `INSTAGRAM_CONFIG_ID`. Creators need a Creator or Business account in a business portfolio of their own, both free |
| Google Cloud | Creators sign in with YouTube | An OAuth web client with `youtube.readonly`. Redirect: `.../my/kol/connect/youtube/back`. Needs Google's verification. `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| Meta WhatsApp Cloud API | Creators hear about offers, drafts, time to post, insights, messages and payments, unless they switch it off | Phone number ID, token, and six approved Utility templates (`instakol_offer`, `instakol_draft`, `instakol_post`, `instakol_insights`, `instakol_message`, `instakol_paid`) in English, Malay and Chinese. **Settings > WhatsApp** has the texts to copy |
| Brevo | Email (portal invites, reminders, offers, brand updates) | API key and a verified sender address |
| Stripe | Brands pay campaigns (card, FPX), refunds | Secret key and webhook signing secret; Malaysian Stripe account |

## Open-source parts

Odoo Community 18 (LGPL), MuK backend theme (LGPL), OCA `queue_job` (LGPL), Caddy (Apache-2.0), for the identity checks ONNX Runtime (MIT), OpenCV and MediaPipe (Apache-2.0) and [seven models](addons/ittify_kol/identity/models/README.md) (MIT and Apache-2.0), Bricolage Grotesque and Instrument Sans (OFL). Details in [THIRD_PARTY.md](THIRD_PARTY.md). Nine is Catcha Group's mascot and is not open source. The two SQL views in `metabase/` are for ad-hoc analysis only.

## What was tested

On Odoo 18 Community, on a local copy, before each push:

- Clean install and upgrade, with an empty roster and with test data.
- `scripts/smoke_test.py`: a managed campaign from brief to payout as staff, manager, administrator and creator, including roster loading, permissions and steps out of order. It also counts what the main pages ask of a person: one main button, no more than seven things to fill in at a time, and a limit on words.
- `scripts/money_test.py`: 34 checks of every way money moves, against a stand-in for Stripe: plans changed behind an open payment page, paying twice, lost answers, four creators saying no at once, one refund once everyone has answered, one creator replacing one, refunds turned down, no-shows and cancelling.
- `scripts/plan_test.py`: plans against every possible plan (300 cases: never under 95% of the best one, 100% on average), a roster of 4,000, and briefs in English, Malay and Chinese without Claude.
- `scripts/pick_test.py`: who a plan picks and at what price: Story prices, two accounts, XiaoHongShu, someone who asks for less than usual.
- `scripts/reader_test.py`: the right numbers out of answers laid out like the real ones from TikTok, Instagram, XiaoHongShu and Claude: a creator's own totals next to a post's, hidden likes, a post that was taken down, no credit left, long scroll captures, an answer that was cut off. All their Reels, page by page, from TikHub, Meta and YouTube, and never more than half of the month's calls. The cover of every post and the photo on every profile.
- `scripts/brief_test.py`: old briefs in three languages, with labels, lists, tables or none: every part in its own field, and never a budget or a phone number in what creators read.
- `scripts/stage_test.py`: campaigns with stages, day by day from the first drawing to the last payment: every group filled inside the budget, one offer for all of it, drafts, results on each post's own day, a stage moved, taken out or added after paying, replacements, no-shows, cancelling halfway, a company's own creators, and the same through a connected app.
- `scripts/open_test.py`: what a creator reads before and after a yes in every place, handing a job back in time and too late, who isn't asked, asking for a job, being picked, turned down or the replacement.
- `scripts/promise_test.py`: photo posts, Shorts and lengths, prices with and without competitors, views promised, counted, counted again and paid by, and posts that come down, come back or move.
- `scripts/reach_test.py`: what a bio says about reaching somebody, one email and one reminder, "never again", and creators a brand asks for by name.
- `scripts/login_test.py`: a first password and a lost one, links that are used up, showing that an address is yours, and what is said while email isn't connected.
- `scripts/page_test.py`: a creator's own page: how many Reels, kept up to date after every read, what a usual one is, how the pictures hang and that each opens its own post, whose pictures are kept and for how long, who has a page and who doesn't, the secret links, and what is never on it. It opens the page itself, so it needs no server.
- `scripts/roster_test.py`: who may be on a list, copying and sharing it, asking the same creators first, a brand that chooses for itself, and lists when somebody leaves.
- `scripts/case_test.py`: what a question is about in three languages, answers from the record and who sees them, questions before a yes, one message to everyone, and problems from the report to the decision, with the fee, the price and the refund, payment runs that wait, and what stays when somebody leaves.
- `scripts/writer_test.py`: which addresses are never opened, reading a product's page, briefs from a link and from notes, an outline for every kind of post and length in three languages, scripts with a stand-in for Claude, who reads which one, and what is taken out of them.
- `scripts/clients_test.py`: brands of one company and their rules, whose name each side reads, people who only see some brands, competitors inside one agency, and who hears what.
- `scripts/kinds_test.py`: TikTok LIVEs and videos the brand posts itself from the price to the payment, and commission: codes, what was typed, what the brand pays and each creator gets, and that no ringgit is lost.
- `scripts/identity_test.py`: an identity check from the tick to the answer, with a stand-in for the engine and the real rules for the score: what passes, what is asked again, what goes to a manager and what they can do, one IC or one face used twice, photos instead of the camera, yes and payments that wait, who can open what, that nothing readable is on the disk, and what stays when somebody leaves.
- `scripts/connect_test.py`: signing in with TikTok, Instagram and YouTube, with stand-ins for the three: followers and views that come in by themselves, keys that run out or are taken back, two accounts at a time, another name later, somebody else's account, disconnecting, and joining with only a link and a price.
- `scripts/engine_test.py`: the real engine on servers with 1 to 192 cores under the limits Odoo hands down, that it has no way out to the network, and that nothing in it looks for one.
- The identity engine by itself: old and new cards, passports, blur, shine and darkness; two people on film with their own card and with the other's; and twelve tricks (a photo held up, tilted or cut out, a film on a screen, another order, somebody else halfway), none of which passes. In Chrome, with a film as the camera, from the tick to the answer in three languages, on a phone's and a laptop's window. The server's part in a clean Ubuntu, the way the Dockerfile builds it.
- `scripts/guide_test.py`: every button, picture and address in the help and the handbooks is really there, in every language, and every page has a subject.
- `scripts/deal_test.py`: pay days with weekends and holidays, service tax, ads and their codes, what each side's agreement says, what is taken out of messages, WhatsApp, closing an account, the year's numbers, and the same through a connected app.
- Campaigns that were running when the calendar came in: a copy of the version before it, updated, then run to their end.
- The website's version of 23 December with 24 campaigns in every state, updated to this one: every fee, price, payment and refund the same, every timed job run, and 900 pages opened as the brand, its creators and the team.
- Every page at desktop and phone size with axe-core: no accessibility faults, nothing scrolls sideways. The front page, joining and the notices score 99 or 100 in every part of Lighthouse, on a phone and a laptop, and nothing jumps while a page loads.
- 5,000 creators: a plan in under 2 seconds, every staff page in under a second.
- The whole online purchase against a stand-in for Stripe: sign-up, plan, payment, signed webhook (bad and repeated signatures refused), accept, decline, expiry, replacement, refunds, start and end by date, report.
- The calendar with a mouse, a finger, a keyboard and no script; a company's own list, invitation, campaign, drafts, posts and app connection, in the smoke test and in a browser. Account proof and official numbers against stand-ins for TikTok, Instagram and Google.
- `scripts/security_test.py`: the three doors, two-step sign-in, closed addresses, app sign-in, stolen codes, scrapers, guessing and lockout.
- The MCP server with the official MCP client library.
- `scripts/check_client_privacy.py`: no fee, margin or early creator name in any brand, client or creator page, or in the Excel.
- Every page on a laptop and a phone, in a browser, with no errors; every button and link pointed at with the mouse, reached with the Tab key and followed to where it leads.
- Every main journey clicked through in a browser, one step at a time, with stand-ins for Stripe, TikHub, Claude and Brevo: a new brand from sign-up to its report, stages on the calendar, LIVEs, videos to use, commission, views promised, a creator from joining to pay day, a company with its own creators, a client without a login, somebody asked for by name, a problem from report to decision, and lost passwords.

Not tested with a real MyKad, a real phone's camera, or more than two people on film. Not tested against the real services, because the keys aren't set yet: real Stripe payments and disputes, Claude, Meta, YouTube, TikHub, creators signing in with TikTok, Instagram and Google, WhatsApp and email delivery.

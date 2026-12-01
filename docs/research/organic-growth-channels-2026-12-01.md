# Organic growth channels for a solo voice-quiz app (2026-12-01)

**Ask (founder, 2026-12-01):** what organic, near-zero-budget channels can still move installs for Trubbo: AI assistants, "app in ChatGPT" surfaces, communities, press, web, founder videos.
Builds on, and does not repeat: [growth-strategy-2026-10-21.md](growth-strategy-2026-10-21.md) (funnel numbers: ~50-200 short-video views per install, trivia store page converts 5.2 %, featuring is the biggest free lever), [social-marketing-2026-10-19.md](social-marketing-2026-10-19.md) (free content stack, automation, Product Hunt weak, Reddit rules), [aso-app-store-copy-2026-11-25.md](aso-app-store-copy-2026-11-25.md) (custom product pages, events), [live-hosted-stream-quiz-2026-11-25.md](live-hosted-stream-quiz-2026-11-25.md).
Evidence labels: **official** (platform docs) · **data** (study with numbers) · **secondary** (blog/vendor) · **UNVERIFIED**. Searches were run 2026-12-01; where a source is older than 2026 it is said so. Vendor blogs have an interest in their own numbers.

## TL;DR

- **AI assistants mostly echo the App Store and the open web, not hidden tricks.** The only app-specific study (ChatGPT, US, May 2026): about 47 % of cited sources were store listings, 27 % open web, 22.6 % no source. Fix the store description, own site and third-party mentions first; skip llms.txt.
- **"App inside ChatGPT" is possible but is a weak install channel and cannot sell Trubbo's subscription or packs.** Digital goods and upgrade promotion are banned there. Treat it as an optional experiment after cheaper moves.
- **Biggest free upside:** Apple featuring nomination (two-week minimum notice, three months recommended), because Trubbo fits Apple's stated criteria (localization, accessibility, a fresh take on a familiar category).
- **The web is the most under-used asset:** a playable daily question on trubbo.app plus a smart app banner. Risk: Google's AI answers cut clicks on plain question/answer pages, so the page must be an experience, not a list.
- **Evidence for most local channels (Slovak/Czech media, pub-quiz leagues, Facebook groups) is thin or absent.** They are cheap bets, not proven ones.
- **Founder face videos:** no data found that face-to-camera beats faceless in trivia; the case for it is differentiation (faceless AI quiz is crowded) and being the only Slovak-language one.

---

## 1. Being recommended by AI assistants

**What the evidence shows**
- ChatGPT app recommendations: 125,000+ responses, May 2026 snapshot. Store listings about 47 % of citations (App Store 37.6 %, Google Play 9.6 %; the source headline rounds this to 47.5 %), open web 27 % (brand pages, aggregators), no source 22.6 %. Games draw App Store citations at 42.6 % and roughly 5x the Reddit and Wikipedia citations of non-game apps. Citation likelihood falls with rank: 80-85 % at positions 1-4, under 50 % by position 7. Education has the most uncited answers (29.1 %). Method used non-branded prompts, US only, ChatGPT only. [AppTweak, Sept 2026](https://www.apptweak.com/en/aso-blog/which-sources-do-ai-search-engines-cite-when-recommending-mobile-apps) (data, vendor)
- Sources differ by engine: ChatGPT and Perplexity lean on independent reviews and comparison sites, Google AI Overviews / AI Mode lean more on brand and vendor pages (July 2026 analysis, summarized via search; I did not open the original). Overlap is low: AI Overviews and ChatGPT named the same brands 38 % of the time (Sourceable, Mar-May 2026). [Ahrefs: top sources are not shared across assistants](https://ahrefs.com/blog/top-mentioned-sources-are-not-shared-across-ai-assistants) · [Sourceable](https://dev.to/sourceable/google-ai-overviews-are-the-biggest-ai-search-channel-brands-arent-tracking-heres-the-data-46hm) (secondary)
- Reddit/Quora rank high only in AI Overviews (7.4 % / 3.6 % of cited sources), not in ChatGPT or Perplexity top 10; that is June 2025 data on general queries, not apps. [Ahrefs via search summary](https://ahrefs.com/blog/top-mentioned-sources-are-not-shared-across-ai-assistants) (older, secondary)
- No study isolating Reddit or listicles for app queries was found. UNVERIFIED for apps.

**Proven vs hype**
- **llms.txt: no measurable effect.** SE Ranking, ~300k domains, found no link to citation frequency (Nov 2025, vendor, correlational). [SEJ](https://www.searchenginejournal.com/llms-txt-shows-no-clear-effect-on-ai-citations-based-on-300k-domains/561542/) Ahrefs: 97 % of llms.txt files got zero requests in May 2026. [Ahrefs](https://ahrefs.com/blog/llmstxt-study/) Google says no special files or markup are needed for AI Overviews / AI Mode. [Google Search Central](https://developers.google.com/search/docs/appearance/ai-features) (official). One claim that Claude respects llms.txt is UNVERIFIED.
- **Structured data:** Google says no AI-specific schema; use markup that matches visible text. [Google](https://developers.google.com/search/docs/appearance/ai-features) (official). Any AI-citation boost from schema is not proven here.
- **Crawler access is the one hard requirement:** OpenAI says sites opted out of OAI-SearchBot are not shown in ChatGPT search answers; blocking GPTBot (training) does not affect search. [OpenAI bots](https://developers.openai.com/api/docs/bots) (official). Google needs the page indexable and snippet-eligible, nothing more.
- **Consistency across surfaces** (store listing, own site, reviews, community) is AppTweak's main recommendation; this is an opinion built on citation shares, not an experiment.

**Small languages (Slovak/Czech)**
- No study of Czech or Slovak app recommendations exists in what I found. A 2026 test of Claude across five languages (English, Arabic, Russian, Chinese, Persian) shows recommended brands change with the query language, and Gemini/ChatGPT show the same; small sample, one afternoon, none of our languages. [SEJ](https://www.searchenginejournal.com/lost-in-translation-how-language-changes-which-brand-ai-recommends/591585/) (secondary)
- A multilingual audit of mental-health queries (not Czech/Slovak) found fewer sources in non-English answers and only 3.3 % national-domain citations for low-resource languages. [arXiv audit](https://arxiv.org/pdf/2609.00319) (data, different domain)
- Implication: few Slovak/Czech pages compete for "kvíz do auta" style prompts, but the models also have less local material to draw on. Both are hypotheses.

**What this means for Trubbo**
1. Treat the App Store long description and sk/cs/en listings as the top AI-visibility asset (already ASO work); keep name, tagline and claims identical on trubbo.app, store, socials.
2. Make sure robots.txt allows OAI-SearchBot and Googlebot (10-minute check). Skip llms.txt or add it only as a no-cost afterthought.
3. Run a monthly manual probe: ask ChatGPT, Gemini, Perplexity, Claude in en/sk/cs ("najlepšia kvízová appka do auta", "voice trivia app for road trip") and log whether Trubbo or competitors appear and which URLs are cited. This is the cheapest way to get the data nobody has published.
4. Earn third-party mentions (a Reddit thread, a listicle, a local article) since non-brand sources feed ChatGPT and Perplexity.

---

## 2. "App inside ChatGPT" and equivalents

**ChatGPT apps / Apps SDK** (official guidelines page undated; fetched 2026-12-01)
- Apps are now described as "plugins" in the submission docs (the same system also serves Codex); the directory opened to submissions 2025-12-17. [OpenAI announcement](https://openai.com/index/developers-can-now-submit-apps-to-chatgpt/) · [submission guidelines](https://developers.openai.com/apps-sdk/app-submission-guidelines)
- **Who:** verified individuals or organizations (OpenAI Platform dashboard). Needs published privacy policy, support contact, general-audience content (ages 13-17 ok, no targeting under 13), reliable on desktop and mobile; "trial or demo" apps are rejected; a demo account is required if login is needed.
- **Monetization:** commerce for physical goods only. No digital goods, subscriptions, tokens or credits; apps may not show plans, start subscriptions or promote upgrades (informational link at most); no ads; checkout must be external on your own domain. Real-money gambling banned. Games are not mentioned either way.
- **Review/featuring:** only one version in review at a time; apps with strong utility and satisfaction may get better placement or proactive suggestions.
- **Trivia examples exist:** third-party catalogues list Trivana (AI-hosted group trivia, added 2026-06-10), QuizStage, TriviaQuiz; one catalogue counted 2,289 apps / 2,007 developers in Aug 2026. [node8 catalogue](https://node8.ai/ai-connectors/chatgpt/) · [awesome-chatgpt-apps](https://github.com/rdmgator12/awesome-chatgpt-apps) (secondary). No traffic, install or revenue results found for any of them.
- **Install path to an iOS app:** not documented. The guidelines allow external links for physical-goods checkout; a plain "open in the App Store" link from a quiz app is inferred as possible, not verified. UNVERIFIED.
- **Fit:** the quiz would play as text/widget inside ChatGPT, which duplicates the product for free (no voice-in-car flow, no monetization). Its value is only discovery.

**Claude connectors directory** (official)
- Remote MCP servers submit through the developer portal; paid-plan users can submit; automatic policy scan, listed by default as a "Community" connector, may be escalated to "Verified". Requirements: tool annotations on every tool, read and write tools separated, no AI image/video/audio generation, no financial transfers, own first-party APIs, public documentation by publish date. [review criteria](https://claude.com/docs/connectors/building/review-criteria) · [submission](https://claude.com/docs/connectors/building/submission)
- No evidence of any traffic or install effect for consumer apps; audience is people using Claude with connectors (skews professional). Weak channel for a voice trivia app.

**Gemini:** no official third-party app directory or submission route for consumer apps was found in this run. UNVERIFIED; do not plan on it.

**Alexa:** custom skills still supported on classic Alexa; Alexa+ has its own SDKs and an MCP-based builder path (July 2026); automotive skills discontinued 2026-08-07. [Alexa+ docs](https://developer.amazon.com/docs/alexaplus/home) · [Alexa+ for builders, July 2026](https://developer.amazon.com/alexaplus/blogs/2026/07/alexa-plus-new-ways-to-build-experiences). Nothing on Slovak/Czech availability checked; Alexa's reach in Slovakia is likely small (UNVERIFIED).

**Apple Siri / App Intents:** WWDC26 session 8011 says App Intents schemas let apps connect to Siri AI (app actions, personal context, onscreen awareness); Siri AI is English-first beta, not in the EU at launch, not in China. [Apple newsroom, June 2026](https://www.apple.com/uk/newsroom/2026/06/apple-unveils-next-generation-of-apple-intelligence-siri-ai-and-more/) · [WWDC26 8011](https://developer.apple.com/videos/play/wwdc2026/8011/). AppTweak notes App Intents replaces SiriKit. [WWDC 2026 recap](https://www.apptweak.com/en/aso-blog/apple-wwdc-2026-recap). Slovakia/Czechia are EU, and sk/cs are not English: little reach for us now.

**CarPlay:** entitlements are category-based (navigation, communication, audio, EV charging, parking, food ordering), one per app, no trivia category found; Apple suggested filing Feedback Assistant for new categories. [Requesting entitlements](https://developer.apple.com/documentation/carplay/requesting-carplay-entitlements.md) · [forum](https://developer.apple.com/forums/thread/831817). (The repo already gates CarPlay behind a build flag; see `.claude/rules/shared.md`, Releases.)

**App Clips:** an ASO blog claims iOS 26 widened discovery to Spotlight and Safari, unconfirmed against Apple docs. [appsops](https://appsops.store/news/app-clips-ios26-discovery-surfaces-2026) (secondary, UNVERIFIED). A voice-driven game inside a 50 MB-limited clip has no precedent in my sources.

**What this means for Trubbo**
- Do not build a ChatGPT or Claude app now. If tried later: a small read-only "question of the day" + link to the App Store is the only shape that fits the monetization rules; expect discovery only.
- Siri/App Intents is worth it for the product itself (hands-free is the product) but not as acquisition in sk/cs yet.
- Skip Alexa, Gemini, App Clips for acquisition.

---

## 3. Channels not yet tried, ranked (expected installs per unit of effort)

Rank is my judgment from the evidence below; there are no per-channel install benchmarks for apps of this type in sk/cs.

| # | Channel | Evidence | Effort | Realistic outcome |
|---|---|---|---|---|
| 1 | Apple featuring nomination + In-App Events | official | low | Unlikely but the largest upside; free to try |
| 2 | Web playable daily question + app banner (section 4) | mixed | medium, one-off | Slow compounding |
| 3 | Custom product pages per video/theme | official | low | Small lift per page |
| 4 | Local Slovak/Czech media pitches | thin | low | A few hundred installs per hit at best (UNVERIFIED) |
| 5 | Facebook groups and Czech/Slovak communities | none found | low-medium | Unknown; test one post |
| 6 | Pub-quiz hosts and leagues | thin | medium | Small but high-intent audience |
| 7 | Reddit (English niches) | weak | low | Tens to low thousands per good post, unpredictable |
| 8 | Podcasts, newsletters | none found | medium | Unknown |
| 9 | Product Hunt / Hacker News | weak | high | Tens of installs |
| 10 | Teachers/schools, car/travel/radio partnerships | none found | high | Skip for now |

**Apple featuring nomination (official).** Nominate in App Store Connect > Featuring Nominations (+ then Create Nomination). Apple asks for at least two weeks' notice and recommends up to three months ahead; there is "no checklist" but editors weigh user experience, UI, innovation, uniqueness ("a fresh approach to a familiar category"), accessibility, **localization** ("high-quality support for multiple languages with culturally relevant content") and product-page quality; selections are regionally curated. [Getting featured](https://developer.apple.com/app-store/getting-featured/) · [nomination help](https://developer.apple.com/help/app-store-connect/manage-featuring-nominations/nominate-your-app-for-featuring/). Pitch the Slovak/Czech storefronts and voice accessibility; each new content drop (daily challenge, seasonal packs) is a separate nomination. June 2026 additions: Creative Assets (header images/video that can show in search results), Asset Library (publish creative without an app update), Personalized Collections (US/English first), and game-only offer nominations. [Apple newsroom, June 2026](https://www.apple.com/ie/newsroom/2026/06/apple-expands-app-store-capabilities-to-help-developers-grow-and-reach-new-users/) · [AppTweak recap](https://www.apptweak.com/en/aso-blog/apple-wwdc-2026-recap). Older median lifts (2018) are in growth-strategy; no 2026 featuring numbers found.

**In-App Events and custom product pages (official).** Events may appear in Today/Games/Apps tabs, search and the product page; custom pages can be tied to keywords. Already in the ASO research; the new part is that Creative Assets and the Asset Library cut the work per page. The daily challenge and seasonal themes are natural events.

**Local media (thin).** Concrete outlets found: Letem světem Applem (Czech Apple site, 85,000+ articles, news/reviews/podcast; [about](https://www.letemsvetemapplem.eu/sk/o-nas)), Startitup.sk (Slovak startups; [example article](https://www.startitup.sk/?p=313207)), Lupa.cz (Czech internet media; the "Křišťálová Lupa 2026" award page lists a mobile-app category but I could not confirm nomination rules or Slovak eligibility; [Lupa mobile apps](https://www.lupa.cz/n/mobilni-aplikace/)), Touchit.sk (mostly hardware reviews, app reviews not confirmed). The Recursive's list of Slovak consumer startups is a possible listicle target. [The Recursive](https://therecursive.com/?p=39215). Not verified in this run: Živé.sk, Forbes.sk, CzechCrunch, iPure, Macblog.sk, Alza/Mobil.cz. Pitch angle: "Slovak voice quiz in Slovak and Czech, built solo", not "new app".

**Pub-quiz community (thin).** Czech scene is established: a league of about 25 venues run by Chytrý Kvíz and standings on hospodskykviz.cz. [Novinky.cz](https://www.novinky.cz/muzi/clanek/pro-pivo-s-kamarady-muzete-mit-i-inteligentni-zaminku-40299385) · [hospodskykviz.cz](https://www.hospodskykviz.cz/). For Slovakia I found only a 2017 English-language piece and no league. [Spectator 2017](https://spectator.sme.sk/culture-and-lifestyle/c/pub-quiz-take-your-friends-order-drinks-and-put-your-heads-together) (old). The same-room multiplayer mode is the natural hook: offer quiz hosts the app as a warm-up or tiebreaker. Needs manual outreach and a local check; no result data.

**Reddit.** Per-subreddit rules decide; the old sitewide 10:1 guideline is gone but still lives in subreddit norms; credibility building of ~2 weeks before posting is the common advice. [Redship 2026](https://redship.io/blog/reddit-self-promotion-rules-2026) (secondary). Games get ~5x the Reddit citations in ChatGPT of other apps (AppTweak above), which gives a small AI-visibility reason on top of direct traffic. English only in practice; there is no known Slovak equivalent of r/iosapps traffic (UNVERIFIED). Check each subreddit's rules, share a genuinely useful thing (a trivia dataset, a free daily question), not a launch post.

**Product Hunt / Hacker News.** Product Hunt's own Q2 2026 report says iOS category growth is down 5 % year over year; mobile adds install friction; no benchmarks. [PH Q2 2026](https://www.producthunt.com/p/general/product-hunt-s-state-of-tech-discovery-q2-2026). A 2026 dev.to review of ten iOS channels: Show HN about 50 views per install, one attempt gave 0 conversions; Product Hunt "signal, not money"; paid YouTube reviews $100-300 for ~50-200 installs; press releases "skip"; writing is the only compounding channel for developer audiences. [dev.to](https://dev.to/snake_sun/i-researched-10-ios-distribution-channels-for-2026-here-is-what-indie-devs-should-skip-58gj) (anecdotal, one author). Not our audience; skip unless free time.

**Facebook groups, podcasts, newsletters, micro-influencers, teachers/schools, partnerships (cars, travel, radio), YouTube long-form.** I found no 2026 evidence for any of these specific to quiz apps or to Slovakia/Czechia. Notes without proof: a quiz fits long-form YouTube/podcast guesting as "play with the host" content (short videos feed long-form per a vendor guide, [Typito](https://typito.com/blog/trivia-video-ideas-formats/)); teachers/schools conflicts with the ChatGPT-style audience rules and with the "no targeting under 13" constraint of most platforms. Treat each as a one-post test, not a program.

**What this means for Trubbo**
- Do first: featuring nomination for the next content drop (3 months of lead time favors nominating the 1.4/1.5 features now), one custom product page per video theme, an In-App Event around the daily challenge.
- Then a small outreach batch: 5 Czech/Slovak outlets above plus 5 pub-quiz organisers, with a Slovak pitch and a TestFlight/promo code.
- Skip Product Hunt and Hacker News unless an English launch is planned.

---

## 4. Web as an acquisition channel

**Google AI answers and Q&A-style pages**
- Ahrefs (Feb 2026): AI Overviews correlate with a 58 % click-through drop for top-ranking pages (34.5 % in April 2025); Pew average -46 %; Similarweb: zero-click searches 69 % of queries; Amsive: branded queries with AI Overviews saw +18 % CTR. Google announced in May 2026 changes to send more traffic to publishers. [SEJ](https://www.searchenginejournal.com/google-ai-overviews-impact-on-publishers-how-to-adapt-into-2026/556843/) · [TNW May 2026](https://thenextweb.com/news/google-ai-overviews-publisher-links-search-traffic) (secondary; mixed quality, one small opt-out test of ~0.9 % CTR for AI impressions). Nothing specific to trivia pages found.
- Bare "question and answer" pages are the content AI answers replace best; a page where you play is not.

**Programmatic SEO risk.** Google's spam policy on scaled content abuse (introduced 2024-03-05) targets many pages made mainly to rank, regardless of how they are produced; generating many pages with AI without added user value may violate it. Several 2026 spam updates are reported (March, August, September), but the traffic-loss figures are anecdotal. [Google on generative AI content](https://developers.google.com/search/docs/fundamentals/using-gen-ai-content) (official) · [GSQi Aug 2026](https://gsqi.com/marketing-blog/august-2026-google-spam-update-case-studies/) (secondary). The topic pages with sk/cs questions already live must show something a copy can't: sources per question (already mandatory in the project), a playable card, daily freshness.

**Converting visitors to installs**
- Smart App Banner: Safari shows it from the page meta tag and Universal Links; it cannot be turned off by JS while Universal Links are enabled; one iOS 26 report of Smart Banner launching an App Clip failing for an unlisted app. [Apple forum](https://developer.apple.com/forums/thread/814015) (developer report). Use the standard banner with the app ID.
- Deferred deep links need a third-party provider because Universal Links do not survive an install; Firebase Dynamic Links shut down August 2025; vendors claim large conversion gains (email-to-app 17.7 %, "51 % with deep links") that are unverified vendor numbers. [Adapty](https://adapty.io/blog/deferred-deep-linking) · [Airbridge](https://www.airbridge.io/blog/deferred-deeplink-vs-standard-deep-link). For a quiz, "continue in the app with today's question" is a real use; cost and SDK weight must be weighed against a solo project.
- Playable web demo: no conversion study found. Wordle's history shows a web game can drive huge attention but the one visible download spike (a lookalike app, ~80k in a week in January 2022) came from name confusion, not a funnel. [Appfigures 2022](https://appfigures.com/resources/insights/20220121/3-whats-wrong-with-this-wordle) (old). Treat as a bet: voice answers do not work in every browser, so the demo should be tap-to-answer, ending with "answer by voice in the app".
- Email-to-app is the best converting source in Adapty's data (vendor) but needs a list; an embeddable or emailed daily question (5 questions everyone gets) fits the existing daily challenge.

**What this means for Trubbo**
- Build the smallest thing first: today's daily question playable on trubbo.app (3 taps), result page with "play the other 4 in the app", Smart App Banner, UTM-tagged App Store links (custom product page per source).
- Keep topic pages indexable but add a reason to stay (answer reveal, source, "play this pack"); do not mass-generate new thin pages.
- Measure: web visitors to App Store taps to installs per page, before investing in deferred deep links.

---

## 5. Founder "watch me play" videos in Slovak

- **Formats:** quiz reels that make viewers answer before the reveal, 5-7 questions per short, hook in the first seconds (counterintuitive claim, no context first), shorts feeding longer videos. All from tool-vendor blogs with no measured effect sizes. [Typito quiz reels](https://typito.com/blog/quiz-reels-trend-report-boost-engagement/) · [Typito trivia formats](https://typito.com/blog/trivia-video-ideas-formats/) · [Ghostshorts](https://ghostshorts.com/blog/how-to-make-quiz-videos-for-tiktok-and-youtube-shorts-2026) (secondary).
- **Faceless vs founder:** a vendor guide calls the faceless quiz niche crowded in late 2026 [Typito](https://typito.com/blog/faceless-quiz-video-ideas/); no source compares face-to-camera with faceless. Our existing hook-rate research already covers hooks and captions ([social-reels-hook-rate-2026-10-23.md](social-reels-hook-rate-2026-10-23.md)); founder footage adds what the automated videos lack: a real person, reaction, and the app in use, in Slovak.
- **Cadence:** no tested figure; the only claim is "several times a week" as audience expectation. Keep the automated stream and add 1-2 founder clips per week.
- **Views to installs:** TikTok clickable bio links gate at 1,000 followers for personal accounts per most sources; business accounts reportedly can add one without the threshold, with conflicting claims; the alternatives are an Instagram link in bio connected to TikTok, plain text in the bio, and a pinned comment. [Stan store guide](https://stan.store/blog/tiktok-link-bio-requirements-2026-guide/) · [Buffer](https://buffer.com/library/how-to-put-a-link-in-tiktok-bio/) (secondary). Not confirmed against TikTok's help center. Instagram bio link and YouTube description link carry no such threshold (general knowledge, not re-verified here).
- **Install funnel numbers (from the earlier research):** talking head 1-2 % (1 install per 50-100 views), slideshows 0.2-0.4 % (1 per 250-500 views): so 10,000 views is about 100-200 installs for talking head and 20-40 for slideshows. [Agniverse](https://agniverse.co/ugc-content-benchmarks) (weak). One anecdote: 2,000 TikTok views produced 11 downloads. [Indie Hackers](https://www.indiehackers.com/post/day-10-11-downloads-2-000-tiktok-views-and-the-mistake-that-killed-my-us-conversions-1dcfbbeff5)

**What this means for Trubbo**
- One link target per theme: end card says one short phrase ("Trubbo v App Store"), pinned comment with the custom-product-page link for that theme, bio link to a trubbo.app/hra page that routes by platform.
- Film in Slovak first (no direct competitor found in the sk-language quiz-app niche, UNVERIFIED), tag Czech variants later.
- Safety: driver never touches the phone on camera (already in social-marketing).
- Tag every video theme with its own custom product page so per-theme conversion becomes measurable.

---

## 6. Common mistakes small apps make

- Marketing only after launch, and treating a good app as self-marketing. [Setapp](https://setapp.com/tech-talks/app-marketing-mistakes-indie-developers) · [MobileAction](https://www.mobileaction.co/blog/dont-let-these-aso-myths-fool-you/) (secondary)
- Dropping links or buying ads instead of building organic traction; single-channel dependence. [Growthmap](https://growthmap-www.pages.dev/blog/indie-app-marketing-mistakes/) · [AppLovin on indie mistakes](https://blog.applovin.com/blog/common-indie-game-dev-mistakes/) (secondary, mixed dates)
- Static, boring store screenshots; no measurement at all. [AppScreenshotStudio 2026](https://appscreenshotstudio.com/blog/why-great-apps-fail-the-2026-marketing-reality-check) (vendor)
- Chasing launch sites and press releases with low return: Show HN ~50:1 views to installs, paid PR "$200-500 for second-tier outlets". [dev.to](https://dev.to/snake_sun/i-researched-10-ios-distribution-channels-for-2026-here-is-what-indie-devs-should-skip-58gj) (anecdotal)
- Optimizing for followers rather than installs and paying users: growth-strategy shows ~100 installs per payer on freemium.
- Sources found were generic; I found no evidence specific to quiz apps, and none on vanity metrics or press releases beyond the above.

**What this means for Trubbo**
- Do not spend effort on llms.txt, a Product Hunt launch, press-release wires or a ChatGPT/Claude app until the store page and web funnel are measured.
- Give every effort a unique link so the next research round has numbers instead of claims.

---

## Not verified in this run

- Any per-channel install benchmark for Slovakia/Czechia; Slovak pub-quiz league existence; Křišťálová Lupa nomination rules and whether Slovak apps qualify.
- Whether a ChatGPT app can link to an iOS App Store page; install or usage results of any ChatGPT game app; whether ChatGPT "apps" are now named "plugins" everywhere (docs say so, directory pages still say apps).
- Gemini third-party app route; Alexa availability in Slovakia; App Clip discovery claims.
- TikTok's own help-center rules for bio links; the original July 2026 study on engine source differences; the claim that Claude respects llms.txt.
- Whether AI Overviews specifically cut traffic to trivia/quiz pages (only general informational-query data found).

# Visit page redesign (UX-12, built)

**Status:** built on 2026-12-01 (ADR-063, accepted). The owner settled section 8 the same day: the pay line states facts ("What you owe so far"), the EOB card always comes first, and the bars keep red text on its wash. The section 9 revision went straight into the build: `templates/visit.html`, `visit_row` in `_macros.html`, `style.css`, with the mapping in `web/visit_view.py`. This record keeps the history.

**Where things are**
- **The three concepts (2026-11-30, before the decisions):** [`visit-page-concepts.html`](visit-page-concepts.html), a record copy of the first version of the page, rebuilt on 2026-12-01.
- **Mock-up (current version):** [`visit-page-mockup.html`](visit-page-mockup.html). It's a standalone page; open it in a browser. The same page is published as a private artifact at https://claude.ai/artifact/MZ5TYKz3KoB2zu9yr2UeTb (version 5).
- **Fictional samples only:** Riverview, Lakeside, Northside, Summit, Harbor, Alex, Sam and Jordan are made up.
- **Work method:** the `impeccable` skill (`/impeccable shape`, `critique` twice, `polish`) under the project's rules: UI_GUIDE.md, DESIGN.md and PRODUCT.md. Its launcher wasn't allowed (CLAUDE.md), so its detector didn't run and its critique history wasn't saved. Both critique runs are recorded here instead.

## 1. The ask (owner, 2026-11-30)

Make the experience "super easy" and lower the cognitive load of evaluating a visit.

**The owner's idea:** for each appointment, three cards: provider bill, EOB and HSA.
- A green check in the top right when they match.
- A red X on a mismatch.
- A greyed-out "not on file" style watermark when a record isn't there.

**Also asked for:**
- Two more creative approaches.
- A look at how insurers and providers present this information most simply.

## 2. Three concepts (2026-11-30)

Shown side by side, as first presented, in [`visit-page-concepts.html`](visit-page-concepts.html).

All three answer the same questions, in order: *Is this visit all right? If not, how much, and which record is off? What do I do next?* All three lead with a one-sentence verdict that names the amount, then one blue action. The usability review (`docs/My_Health_Spend_Usability_Review.md`) asked the visit page for exactly that.

**Three cards (the owner's idea).**
- **What it shows:** the bill, the EOB and the payment side by side, each with one corner mark: agrees, doesn't agree, or not on file yet.
- **Strengths:** best at "is it all right?" and "which record is off?". Lowest build effort, because the checks already exist.
- **Weaknesses:** weaker at "how much?" and at waiting.

**One line.**
- **What it shows:** each record's "you owe" drawn as a bar on one scale. When the visit is right, they all end at one green line; the overrun is hatched and circled.
- **Strengths:** best at "how much?", because the gap's size is visible.
- **Weaknesses:** a missing record is a missing bar, which is easy to overlook. It's a weaker "it's fine" signal than a check.

**The tracker.**
- **What it shows:** a visit as a delivery with stops: visit, EOB, bill, paid, settled. Done stops are green, the stop with a problem is red, and the next stop shows its expected date.
- **Strengths:** best at "what am I waiting for, and when?". Most visits on a given day are waiting, not wrong. It works well as a list row.
- **Weaknesses:** documents don't arrive in order, and it says *that* something's wrong more than *what*.

**Comparison**

| Question | Three cards | One line | Tracker |
|---|---|---|---|
| Is this visit all right? | Best | Good | Good |
| How much is off? | Good | Best | Weak |
| Which record is off? | Best | Good | Good |
| What am I waiting for, and when? | Fair | Weak | Best |
| As a list row | Good | Fair | Best |
| Build effort | Low | Medium | Medium |

**Recommendation (accepted):** combine them.
- Three cards at the top of the visit page.
- One line's bars as the explanation under a red X.
- The tracker's steps in each Visits row.
- The rest of today's visit page folded below.

## 3. How insurers and billers simplify (research, 2026-11-30)

- **Lead with three numbers.** Plain-language EOB redesigns cut the page to billed, plan paid and your share, and drop jargon from the headline:
  - Cigna and Humana (within CMS rules);
  - BCBS Texas ("streamlined layout, clarified claims math, simplified language");
  - the Center for Plain Language's Anthem study ("your share" column).
  - Aetna aimed to make its EOB read like a bank statement. CMS's guidance stresses that an EOB isn't a bill.
- **One card per visit.**
  - RadNet's redesigned statement makes each encounter its own card and says the bill's purpose in words at the top left.
  - Cedar-built statements show one amount due with a per-visit breakdown.
  - The UVM Medical Center redesign started from "is it easy to see how much I owe and what the bill is for?".
- **Track the claim.** Collective Health shows each claim's status, adding payment stages once approved. UnitedHealthcare markets real-time claim tracking.
- **The gap CareBack can own:** none of these put the bill, the EOB and the payment side by side.

Searches found nothing specific on Oscar's claim page or on bank-style "matched" check marks. The sources:
- [Healthcare Finance News: insurers give EOBs a facelift](https://www.healthcarefinancenews.com/news/not-bill-insurers-give-explanations-benefits-facelift)
- [KFF Health News: insurers trade jargon for plain English](https://kffhealthnews.org/insurance/communications-sidebar/)
- [BCBS Texas EOB redesign](https://elnvoice.bcbstx.com/employer/news/2021_04_22.htm)
- [Center for Plain Language: transforming the Anthem EOB](https://centerforplainlanguage.org/wp-content/uploads/2018/04/Transforming_the_Anthem_Explanation_of_Benefits.pdf)
- [CMS: how to read an EOB](https://www.cms.gov/medical-bill-rights/help/guides/explanation-of-benefits)
- [Toptal: medical billing UX (RadNet)](https://www.toptal.com/designers/ux/medical-billing-ux)
- [UVM Medical Center bill redesign](https://medium.com/design-uvmmc/making-medical-bills-less-terrifying-with-human-centered-design-6ebe20d877d4)
- [Cedar sample statement (Marshfield Clinic)](https://marshfieldclinic.org/Documents/MCHS-Cedar-statement-SAMPLE.pdf)
- [Collective Health: claim status tracking](https://collectivehealth.com/blog/under-the-hood/product-spotlight-submit-out-of-network-claims-easily)
- [UnitedHealthcare: simpler digital experiences](https://www.uhc.com/agents-brokers/employer-sponsored-plans/news-strategies/simpler-digital-experiences)

## 4. Owner decisions (2026-12-01)

1. **Combine the concepts** as recommended in section 2.
2. **A missing record says "Not on file yet".** "Not captured" is system language, "not available" sounds final, and "yet" says it's expected.
3. **The EOB is the yardstick, and its card comes first:** EOB, then provider bill, then payment. The bill and payment cards are marked against it, so the X lands on the record that's off. The EOB card gets an X only when its own math doesn't add up or it differs from the plan (REC-06).
4. **A card with a green check still shows its figures.**
5. **No EOB on file: one choice, "No insurance claim for this visit", not separate "No insurance" and "Self-pay" options.**
   - It's the existing `payment_path: self_pay` ("Self-pay (no claim)", `visit.html` near line 395, route `/visits/{id}/payment-path`). `core/` already treats uninsured and self-pay the same: no EOB is expected and the bill is checked on its own (check `self_pay`).
   - It's a link that asks for confirmation, with Undo, not a checkbox. A checkbox on a card reads as "mark done" and is easy to tick by accident.
   - It sits under **Upload the EOB**, the card's main action (from critique 1).
6. **After critique 1:** fix decision safety first and take on all five issues. The fold should "open what matters", and the list steps carry check or X glyphs.
7. **After critique 2:** fold "Why $150.00" into "More about this visit" and drop the "where the charge went" strip. Take on all five issues plus the minor errors. The "Should I pay?" question is still open (see section 8).

## 5. The design as it stands (mock-up version 5)

The visit page, top to bottom:
1. **Header:** breadcrumbs (← Visits, Older, Newer), the provider, the date, the kind of visit, the member, and the status badge (always in words).
2. **The verdict sentence:** it names the documents and the amount in findings language. Example: "The bill asks for $348.00, but your insurer says you owe $198.00. $150.00 is worth a closer look."
3. **"Should I pay?"** (open question, section 8).
4. **Finding rows**, one per finding:
   - the kind (`FINDING_KINDS`), which document it's against and who to ask, the amount and one line of detail;
   - an **Ask …** button. The largest finding's is the one blue button; others are outlined.
   - **Close this finding**, which opens "It was a real problem" or "It was wrong" (PLT-02), then shows "Closed by you" with Reopen.
5. **Three cards:**

   | Card | Big figure | Rows | Link |
   |---|---|---|---|
   | EOB | You owe | Charged, plan discount, insurer paid | View the EOB |
   | Provider bill | Asked of you | Charged, discount works out to, insurer paid | View the bill |
   | Payment | Paid | You owe per EOB, still owed | View the receipt |

   Each card has a corner mark in words with an icon.
6. **Why $150.00:** bars on one scale that should end at a green line, plus the "where the charge went" strip. Both are to move or go in the next revision.
7. **More about this visit**, folded, with Open all:
   - **Line by line**, open when a line differs;
   - **Who pays what**;
   - **HSA and tax**;
   - **Documents**;
   - **Case history**.

**Card marks**

| Card | Marks |
|---|---|
| EOB | Adds up · Doesn't add up · Differs from plan · Not on file yet · No claim |
| Bill | Agrees · Doesn't agree · Can't check yet (bill arrived before the EOB) · Not on file yet · Adds up (no claim) |
| Payment | Agrees · Doesn't agree · Still owed $X (amber: a balance, not a finding) · Not on file yet |

- **Findings with no single card** (network status, repeat service, over the estimate, claim not filed) get a finding row and no card X.
- **Several bills or EOB versions** stack in one card with a count.

**States mocked up**

| Visit | Status | What it shows |
|---|---|---|
| Riverview | Discrepancy found | Bill missed $150.00 of the plan discount |
| Lakeside | Complete | All three agree |
| Northside | Awaiting EOB | Upload first, interactive no-claim with Undo |
| Summit | Discrepancy found | Two findings: duplicate X-ray $95.00 against the bill, coinsurance $40.00 against the EOB |
| Harbor | Discrepancy found | Two HSA payments of $64.00 look like the same charge |

**Visits list.** Each row has:
- the date;
- the visit and a one-line reason;
- four steps (EOB, bill, paid, settled), each with ✓, ✕, a clock or an empty ring, and an aria-label;
- the "At issue" amount;
- the status badge.

The always-green "visit" step was dropped.

**Built without a change to `core/`.** The statuses, checks (C1, C2, C4, settlement, self_pay, plan) and finding kinds already say which pair disagrees. The page maps them to cards.

## 6. Critique 1 (2026-12-01, on mock-up version 2): 25/40, Acceptable

**Method:** two isolated reviewers, one doing the design review and one measuring in the browser. The bundled detector didn't run.

| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | System status | 3 | "Asks after 30 days" is vague; the no-claim change isn't announced |
| 2 | Real world | 3 | "The yardstick" metaphor; "Adds up" vs "Agrees" |
| 3 | User control | 2 | "It's not a problem" closed a finding in one click |
| 4 | Consistency | 2 | It dropped PLT-02's real/wrong verdict; a dashed amber border clashed with "Needs review" |
| 5 | Error prevention | 2 | Awaiting EOB's only action was the opt-out |
| 6 | Recognition | 3 | No link from a card to its document |
| 7 | Efficiency | 2 | Everything folded on every visit |
| 8 | Minimalist | 3 | $150 stated six times |
| 9 | Error recovery | 3 | Only bill-vs-EOB findings had a place |
| 10 | Help | 2 | Status help text gone |

**Priority issues, all addressed in version 3:**
- **P1:** the fold hid evidence, and most finding kinds had no card.
- **P1:** "Should I pay?" was never answered.
- **P1:** "It's not a problem" broke PLT-02.
- **P1:** Awaiting EOB had no safe primary action, and no-claim over-asserted "you owe".
- **P2:** colour-only list dots and phone and app-rule breaks:
  - `.btn.sm` stayed 36px on phones;
  - the breakpoint was 700px, not 860px;
  - the charge strip clipped at 390px;
  - 29 inline styles and 3 gradients;
  - the landing-page shadow was used on app cards.

**Measured:** no overflow, no contrast failures, focus visible at all 20 stops. Mark pills overlapped card labels at 720px; the green line crossed its caption at 390px; Escape didn't close the no-claim panel.

## 7. Critique 2 (2026-12-01, on mock-up version 5, after polish): 25/40, Acceptable

Same method. The total didn't change, but the reasons did: user control and error prevention went up, minimalist design and recognition went down.

| # | Heuristic | Score | Key issue |
|---|---|---|---|
| 1 | System status | 3 | After "It was wrong", the verdict, badge, red $150.00 and At issue amount don't change |
| 2 | Real world | 3 | "Plan discount" / "Discount works out to" don't match paper EOB words ("Allowed", "Adjustment") |
| 3 | User control | 3 | Undo, Reopen, Cancel and Escape are all there |
| 4 | Consistency | 2 | Finding rows differ; Summit's second has no Close |
| 5 | Error prevention | 3 | Upload first and no-claim confirms, but "Should I pay?" could lead someone to withhold payment |
| 6 | Recognition | 2 | List dots unlabelled on phones; a dashed ring means three things |
| 7 | Efficiency | 2 | No "next visit needing attention"; rows aren't links |
| 8 | Minimalist | 2 | $198.00 about 8 times and $150.00 about 5 on Riverview |
| 9 | Error recovery | 3 | Each finding names its document, party and amount |
| 10 | Help | 2 | No help text for "EOB", "Missed adjustment" or "Settled" |

**Measured (1280, 720 and 390px, light and dark, before and after interactions):**
- **No problems found:**
  - no overflow;
  - 0 text contrast failures across 352 elements;
  - nothing under 13px;
  - focus visible on 25 of 25 stops;
  - no console errors;
  - no gradients, inline styles or wrong shadows;
  - one blue button per view.
- **Failures:**
  - At 390px, Summit's "Cost sharing differs from your plan" chip runs into "$40.00".
  - The green line is 1.71:1 over the dark bar (1.17:1 in dark mode) and invisible on the green bar.
  - The charge strip's first two segments are 1.01:1 against each other.
  - Escape doesn't close the no-claim panel once focus has moved back to the link.
  - The crumbs are 22px tall on desktop.
  - Summit's and Harbor's close buttons aren't wired up (mock-up only).

**Priority issues, pending (section 9):**
1. **[P1] "Should I pay?" gives advice, not information.** "You can hold the other $150.00", "Not yet" and "No more" are payment instructions, with late-fee and collections risk. They cut against information-not-advice and "the member decides", and nothing in UI_GUIDE or BACKGROUND.md covers them.
2. **[P1] The same figures are shown five times:** verdict, cards, Why bars, charge strip and line table. That's about 450px before the folded detail.
3. **[P1] A closed finding still looks open.** The red chip, red amount, "Discrepancy found" badge and verdict stay after closing, which goes against the Red Pen Rule.
4. **[P2] Finding rows don't share one layout.** Summit's second row has no Close, has an extra Coverage link, and collides at 390px.
5. **[P2] The list dots don't work on phones.** There are no labels once the header is hidden, the dashed ring is overloaded, and rows aren't links.

**Minor:**
- Summit's EOB math doesn't reconcile: 30% of $400.00 is $120.00, not $160.00.
- "We'll remind you then" promises a reminder CareBack doesn't send.
- The no-claim payment card should say "Not paid yet, $240.00", not "Not on file yet".
- "Overpayment" and "Missed adjustment" read as conclusions.
- On desktop the badge sits far from the verdict.
- The list header wraps at 1280px.
- `<i>` elements sit inside a `<dl>`.

**Personas:**
- **Screen-reader user:** "green line" refers to a colour, the legend is hidden, and the badge is unchanged after a close.
- **Power user:** no next-needing-attention and no bulk close.
- **Phone user:** about 2,700px of page, and the Ask button scrolls away.
- **Member 55+:** reads the pay line as orders, can't map "Plan discount" to their paper EOB, and "EOB" is never explained.
- **Adult child handling a parent's bills:** whose visit it is shows in small grey text, and "Ask" doesn't say that a letter is drafted and nothing is sent.

**Questions raised:**
- With the verdict naming all three amounts, what does "Why $150.00" add if it's folded?
- Can "Should I pay?" be answered honestly for all nine statuses, and who answers for it when it's wrong?
- When the EOB is the record that's wrong, should it still come first as "the others are checked against this"?
- Is "Settled" a step the member can act on, or would the At issue amount do that job?

## 8. Open questions for the owner

- **"Should I pay?"** The options from critique 2:
  - facts plus what to ask, under a title such as "What you owe so far" (recommended);
  - keep it as advice, with a deadline caveat;
  - remove it.

  Whichever is chosen, the wording goes into UI_GUIDE.md (and BACKGROUND.md if it's used outside the app) before it reaches a template.
- **The red-pen loop on the bars** was dropped in version 3, because DESIGN.md keeps the drawn loop for the landing page and uses red text on its wash in the app. Bring it back?
- **Card order when the EOB is the record in question** (Summit): keep it first, or reorder?
- **Statuses not mocked up yet:**
  - In dispute;
  - Needs review (where "Yes, it's this visit" goes);
  - Missing and Awaiting documents;
  - Resolved;
  - the newer-EOB choice (MAT-08);
  - a visit whose only finding is cost-share.

## 9. Next revision (agreed scope, not started)

All five critique-2 issues plus the minor ones, then `/impeccable polish` and `/impeccable critique` again:

1. **The pay line:** rewrite to the owner's chosen option (section 8).
2. **Repetition:**
   - Fold "Why $150.00" into "More about this visit".
   - Drop the charge strip.
   - Keep its three figures in the EOB card.
   - This also clears the green-line and strip contrast failures.
3. **Closed findings:**
   - Mute a closed row.
   - Recompute the verdict, badge and At issue amount.
   - Mock up the "all findings closed" end state.
4. **Finding rows:**
   - One layout per row: kind, document and who to ask, amount, Ask, Close.
   - Let the chip wrap.
   - Move "Compare on Coverage" into the detail.
   - Wire Summit and Harbor.
5. **Phone list:**
   - Tiny labels under the steps at 860px and narrower.
   - A distinct mark for "not settled".
   - Whole rows as links.
6. **Minor:**
   - Fix Summit's math.
   - "CareBack will flag it if it hasn't arrived by Dec 18".
   - "Not paid yet" on the no-claim payment card.
   - Escape on the link too.
   - 24px crumbs.
   - Valid `dl` markup.

**Then, to build it:**
- Accept ADR-063.
- Change `templates/visit.html`, `_macros.html` (`visit_row`) and `style.css` only. `core/` doesn't change.
- Keep templates CSP-clean, with the bars as template SVG (as `/charges` does).
- Add the new pages and states to `tests/test_ux_layout.py`.

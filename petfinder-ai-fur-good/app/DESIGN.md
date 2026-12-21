# PawTrust design system (S5, 2026-12-21)

Audience: Kaggle judges (first filter is a 3-minute video, then 5 minutes of clicking), Malaysian donors on a phone,
rescuers filling a form on a phone, a clinic receptionist on a desktop. The product must read as a calm financial tool
with warmth, never as a charity poster. Light theme only.

## Keep
The identity already works and stays: warm paper background, deep green accent, serif display face for headlines,
sans for everything else, mono for ids and hashes, hairline borders, one accent. Do not re-skin; refine.

## Tokens (`src/styles.css` → `:root`)
```
--paper: #F6F3EC;  --paper-2: #FFFDF8;  --paper-3: #EFEBE2;      /* page, card, sunken */
--ink: #1C1B18;    --ink-2: #4A4842;    --ink-3: #7B786F;          /* text, secondary, muted (AA on paper) */
--line: #E2DDD1;   --line-2: #CFC9BB;
--green: #0F6E56;  --green-ink: #0B5A46;  --green-soft: #E3F0EA;   /* accent, hover, tint */
--amber: #9A6700;  --amber-soft: #FBF1DC;                           /* review / simulated */
--red: #B3261E;    --red-soft: #F9E5E3;                             /* blocked */
--blue: #27548A;   --blue-soft: #E6EEF8;                            /* held / escrow */
--radius: 10px; --radius-lg: 16px; --shadow: 0 1px 2px rgb(28 27 24 / .06), 0 8px 24px -16px rgb(28 27 24 / .18);
--font-display: "Fraunces", "Iowan Old Style", Georgia, serif;     /* opsz 9..144, weight 400/500, no italics */
--font-sans: "Inter Tight", "Inter", system-ui, sans-serif;        /* body, UI */
--font-mono: "JetBrains Mono", ui-monospace, monospace;            /* ids, hashes, amounts in tables */
```
Type scale (rem): 3.0 / 2.0 / 1.5 / 1.25 display; 1.0 body (line-height 1.55); 0.875 secondary; 0.75 labels (uppercase,
letter-spacing .06em). `text-wrap: balance` on headings, `font-variant-numeric: tabular-nums` wherever digits align.
Spacing on an 8-px grid; section rhythm 48/32/16. Max content width 1120 px; 16-px side gutter at every width.

## Components (one file each in `src/components/ui/`)
- **Button**: primary (green, white text, 44-px tall), secondary (paper-2 + line), ghost, danger. Disabled = 45 %
  opacity, never a different colour. Loading state swaps the icon for a spinner and keeps the width.
- **Badge/TrustChip**: verified (green-soft/green), review (amber), blocked (red), held (blue), simulated (amber
  outline, lab-flask icon). Same height, same padding, icon 14 px.
- **Progress**: 6-px bar; never exceeds 100 %: when raised ≥ goal, fill 100 % and label "funded"; show "RM 143 of
  RM 160" in tabular mono; over-funding is shown as "+RM 15 extra" in ink-3, not as a longer bar.
- **Money**: `RM 1,355` with thin space, tabular nums; large money uses display face.
- **Hash**: mono, first 8 + ellipsis + last 4, copy button, full value in `title` and on click.
- **Card**: paper-2, 1-px line, radius-lg, shadow only on hover for clickable cards (translateY(-1px), 150 ms).
- **Field**: label above, 44-px input, helper or error text below (red), prefix slot for "RM". Focus ring 2 px green
  outside the border. Every control has an `id` and a `<label>`.
- **Skeleton**: paper-3 blocks with a slow shimmer; used for lists and the appeal page while loading. No spinners
  in content areas.
- **EmptyState**: icon, one sentence, one action.
- **Toast**: bottom-centre, 4 s, for copy/payout/sign-in.
- **Stepper** (create flow): 3 steps with numbers, done = green check.

## Pages
1. **Home `/`**: hero as now but tighter (headline 3.0 rem max two lines, lead 1.0 rem, two buttons). Stats strip
   becomes three inline figures with hairline separators, not a card. Filters stay. **Appeal card** redesigned: cover
   4:3 with the trust chip top-left; name + species; location and clinic on one muted line each with 14-px icons;
   ONE aggregate progress bar ("RM 158 of RM 2,180 · 7 %"); below it the single most urgent unfunded item as
   "Next: Spay (female dog) · RM 1,355"; footer "by Rescuer B0B0 · 3 days ago". Max 3 lines of text under the bar.
   Blocked cards: cover desaturated with a red chip and "Hidden from donors" ribbon; no progress bar.
2. **Appeal `/appeal/:id`**: two columns ≥ 1024 px (content 7/12, pay panel 5/12, panel sticky). Gallery: cover
   16:10 with thumbnails; the cover suggested by the coach gets a small "coach pick" tag. Trust panel: each rule is a
   row with status icon, title, one-line reason; a "Why these rules" disclosure holds the long paragraph.
   Copy fix: the reused-photo row must say "Checked against 68,223 indexed photos and every published appeal: no match"
   (never "could not be checked yet"). Pay panel: items as checkbox rows with the amount input inline; fully funded
   items are collapsed under "2 items funded"; method selector is a segmented control (Card · FPX · DuitNow · e-wallet)
   with "simulated" micro-chips on the last three; sponsor line and tip toggle; the total row is bold; the primary
   button reads "Pay RM 160 by card" and is disabled only while the total is 0. After Stripe returns, a **Receipt
   panel** replaces the pay panel: big check, "RM 16 earmarked to Puchong Companion Animal Clinic", lines, receipt
   hash with copy, link to the ledger row, and the held/escrow notice when it applies.
3. **Create `/new`**: 3-step stepper (Animal & photos → Costs & clinic → Review). Photo tiles 1:1 with the coach score
   as a small ring gauge, species chip, duplicate warning as a red banner inside the tile. Server analysis shows a
   skeleton over the tile until it answers. Step 2: items table with procedure autocomplete, amount with RM prefix,
   live "within published range / above range" hint per row; clinic select shows the verified chip. Step 3: a live
   preview of the appeal card and the trust panel ("what donors will see"). Sign-in gate is a card with the reason
   and the button, as now, but with the Cognito email flow explained in one line.
4. **Ledger `/ledger`**: toolbar with search (appeal, clinic), type filter chips, and a CSV download of what is on
   screen. Table: Date (mono, short), Appeal (link), Item, Type (chip: donation / sponsor match / tip / payout),
   Amount (right, mono), Clinic, Receipt (Hash component). Row height 44 px; zebra off; hairlines. Held entries show
   the blue "held" chip in the Type cell. ≤ 768 px the table becomes stacked cards.
5. **Clinic panel `/clinic`** (new, auth + group `clinic`): header with the clinic name, registration number and the
   verification chip; if unverified, a "Verify this clinic" card (registration input, Verify button, explanation that
   the registry is a demo copy of the MVC format). Then a table of appeals assigned to the clinic: appeal, items
   funded / goal, raised, paid out, available to pay out, held; row action "Pay out RM 173" opens a confirm dialog
   (in-page, not `confirm()`), on success a receipt sheet with the lines and hash. Below: payout history. Empty state
   when the clinic has no appeals. A "Use the demo clinic" button appears in DemoMode for judges.
6. **Sponsor `/sponsor`** (new, public): who the fictional sponsor is, the matching rule in one sentence, total
   matched so far, per-appeal cap and progress, and the list of matched entries. Clearly marked fictional/simulated.
7. **Admin `/admin`**: list of review + blocked appeals with the rule that fired; uses GET /admin/alerts.
8. **404** and an **error boundary** with the same chrome.
9. **Footer**: PawTrust line, PDPA line, data credits (PetFinder.my Adoption Prediction, Pawpularity), "Open source
   notebook" link, "Hackathon MVP, simulated payments" line. No other participant, no I2zeta, no "certified".

## Motion and states
150-ms ease-out transitions on hover/focus only; respect `prefers-reduced-motion`. Every async action has loading,
success and error states visible in place. Keyboard focus visible everywhere. Images have alt text (animal name +
species). Contrast ≥ 4.5:1 for text, ≥ 3:1 for chips.

## Copy rules
Short, concrete, numbers with units. Always "verified", never "certified". Simulated things are labelled where they
appear, once, not in every sentence. No exclamation marks.

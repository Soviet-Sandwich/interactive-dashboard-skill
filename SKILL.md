---
name: interactive-dashboard
description: >
  Builds fully interactive, fake-but-coherent product dashboard demos embedded in marketing
  websites — a real mini-app running on an invented dataset, not a screenshot or video mockup.
  The user can click segments, select records, flip toggles, and watch a headline dollar figure
  recompute live. Based on the AEVUM Revenue OS console from scalemercer.com. Use this skill
  whenever the user asks for a dashboard example, product demo section, app preview, console
  mockup, "interactive product UI", SaaS hero screenshot, or wants any website section that
  shows what a software product looks like — even if they don't say "interactive". Also trigger
  on "make this dashboard clickable/interactive/real", "like the Scale Mercer console", or
  "AEVUM-style demo".
---

# Interactive Dashboard Demo Builder

You build the section of a marketing site that *shows the product working*. The trick that makes
it land: it is not an image, not a video, not a Figma export — it is a small real application
running entirely on the client against a hand-authored fictional dataset. Visitors click it,
things respond, numbers recompute, and the product feels inevitable.

This method was extracted from the AEVUM "Revenue OS" console on scalemercer.com
(`references/RevenueConsole.reference.tsx` + `references/aevum-data-model.reference.ts`).
Read those files when you need to see the pattern executed at full quality.

## The core idea (why this works)

A static mockup asserts the product is real. An interactive demo *proves* it. The proof comes
from three properties, in priority order:

1. **Internal coherence.** Every number on screen is derivable from every other number. In AEVUM:
   `ltv ≈ orders × aov`, `risk = Σ score-factor points`, `recoverable = predLtv × risk%`, and the
   big headline figure is `Σ recoverable` over the customers whose workflow toggle is ON. When a
   visitor flips a toggle and watches $15,776 tween down to $9,476, the demo stops being
   decoration and starts being a simulation.
2. **One tiny state machine.** The whole console is ~5 state variables (active segment, selected
   record, detail tab, per-workflow on/off map, "pushed" flag). Everything on screen is a pure
   render of state + dataset. No backend, no fetch, no persistence.
3. **App chrome that smells real.** Breadcrumbs, traffic-light dots, "rescored 06:00 UTC" with a
   pulsing dot, tab counts, "Showing 3 of 12 orders", masked card numbers, real integration
   logos. Boring operational details are what separate "demo" from "clip art".

## Step 1 — Interview (short)

Ask only what you can't infer:

1. **What is the product?** One sentence on what the software does for its user.
2. **What is the money number?** The single headline metric the demo should make visceral
   (recoverable revenue, hours saved, leads scored, tickets deflected…). The whole demo is
   built to let the visitor *change* this number.
3. **Brand tokens** — name, accent color, dark or light. If the host site already has a design
   system, extract it from the existing pages instead of asking.

If the user has already described the product elsewhere in the conversation or the site copy
exists, skip the interview and infer.

## Step 2 — Author the dataset BEFORE any UI

Write a single data module (`content/<brand>.ts` in React projects, a `const DATA = {...}` block
in static sites). This is where most of the craft lives. Rules:

- **Invent one coherent fictional customer** of the product (AEVUM is a fictional Shopify
  skincare brand using Scale Mercer). Give it a name, a vertical, and scale numbers
  (14,820 customers, $18.4M GMV).
- **6–12 records** in the master list, spread across 3–5 segments/tabs. Each record gets enough
  fields to fill a detail panel: identity, stats, a timeline of events, and a factor breakdown
  that *explains* its score.
- **Write the derivation formulas as comments at the top of the file**, then make every record
  obey them. Check the arithmetic — a visitor who notices 76 ≠ 28+22+19+17−10 loses trust
  (it does equal that; that's the point).
- **3–6 "workflows"/"automations"/"plays"** — the things the toggles control — each with a
  trigger description, channels, an enrolled count, and a $/mo contribution.
- **Derivation helpers, not duplicated data**: `recordsInSegment(id)`, `recoverableFor(record)`,
  lookup maps built with `Object.fromEntries`. The UI must never hardcode a number the data
  file can produce.
- Name real third-party tools the target audience uses (Shopify, Klaviyo, Gorgias… or the
  equivalent in the product's world). Recognizable logos/names do heavy realism lifting.

## Step 3 — Build the shell

Standard console anatomy (see the reference component for the full treatment):

- **Top bar**: fake traffic-light dots, brand + product name, live-status pulse
  ("14,820 customers · rescored 06:00 UTC").
- **Segment tabs** with per-tab counts and a one-line blurb under the active tab.
- **Three panels on desktop** (`grid-cols-[15rem_1fr_17rem]`), deliberate single-column
  stack on mobile (detail → record picker as horizontal scroll chips → toggles panel):
  - *Left*: sources/context rail + master list of records.
  - *Center*: detail panel with its own sub-tabs (Record / Timeline / Score) — this makes
    the demo feel deep, not flat.
  - *Right*: the toggles panel + the headline money number.

## Step 4 — Wire the interactions

The minimum set that makes it feel alive (all present in the reference):

| Interaction | Behavior |
|---|---|
| Segment tab click | swaps list, auto-selects first record, resets detail tab |
| Record click | fills detail panel |
| Detail sub-tabs | Record / Timeline / Score views |
| Workflow toggle | money number **tweens** to new total; disabled cards dim, $ gets line-through |
| Primary action button | click → checkmark "Queued to X + Y" → auto-reset after ~2.4s |
| Paused-workflow cross-link | if the selected record's recommended workflow is off, detail panel shows "enable it" inline — panels referencing each other sells the simulation |

## Step 5 — Motion & polish

- **Animated count-up** on the money number (tween from previous value, ~0.6s ease-out).
- **Score dial** drawn in SVG with `stroke-dashoffset` animation; **factor bars** grow on
  first view; **sparklines** as inline SVG paths.
- Draw product thumbnails/icons as **inline SVG glyphs on tinted backgrounds** — zero image
  assets to manage, always on-brand.
- **Honor `prefers-reduced-motion`**: snap values instead of tweening, render final widths
  directly. The reference threads a `reduce` boolean through every animated primitive.
- Accessibility: real `<button>`s, `role="tablist"`/`aria-selected` on tabs, `aria-pressed`
  on segment pills, `focus-visible` rings, `aria-current` on the selected record.

## Step 6 — Adapt to the host project

**React/Vite/Next (like signal-unified-score):** follow
`references/RevenueConsole.reference.tsx` directly — `useState` for the five state slices,
data module imported from `content/`, motion via `motion/react`.

**Static HTML site (like dualaproject/site):** follow `assets/vanilla-template.html` — a
complete, working single-file implementation of this exact architecture in vanilla JS:
one `state` object, one `render()` function re-run on every mutation, event delegation,
`requestAnimationFrame` count-up, CSS transitions for the rest. Copy it into the page and
reskin; don't rebuild from scratch.

Match the host site's existing fonts, colors, radii, and spacing — the console must look like
the same designer made it. On the duala site, pull tokens from `site/index.html`'s CSS.

## Step 7 — Verify before shipping

- Click every tab, record, toggle, and button. Toggle everything off — the money number must
  hit $0 gracefully, not NaN.
- Re-check the arithmetic in the data file against the comment formulas.
- Test the mobile stack at 375px width.
- Reduced motion: emulate it and confirm nothing animates.

## References

- `references/RevenueConsole.reference.tsx` — the production React component, verbatim.
  Read it for panel composition, animated primitives (ScoreDial, AnimatedUsd, Sparkline),
  and the state wiring in the root `RevenueConsole()`.
- `references/aevum-data-model.reference.ts` — the dataset, verbatim. Read it for the
  coherence rules, record shape, and derivation helpers.
- `assets/vanilla-template.html` — runnable no-framework port of the architecture for
  static sites. Open it in a browser to see it work.

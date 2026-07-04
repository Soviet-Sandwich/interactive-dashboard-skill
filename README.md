# Interactive Dashboard Demo Builder — a Claude Code Skill

A [Claude Code skill](https://docs.claude.com/en/docs/claude-code/skills) that builds the section of a marketing site that *shows the product working* — not a screenshot, not a video mockup, but a small real application running entirely on the client against a hand-authored fictional dataset. Visitors click segments, select records, flip toggles, and watch a headline dollar figure recompute live.

**Live example:** the hero "Revenue OS" console and the eight product panels on [dualasolutions.com](https://dualasolutions.com) were built with this skill.

## Why this works

A static mockup *asserts* the product is real. An interactive demo *proves* it:

1. **Internal coherence** — every number on screen is derivable from every other number (`ltv ≈ orders × aov`, `risk = Σ factor points`, headline = Σ over toggled-on records). When a visitor flips a toggle and watches the total tween down, the demo stops being decoration and starts being a simulation.
2. **One tiny state machine** — ~5 state variables; everything on screen is a pure render of state + dataset. No backend, no fetch, no persistence.
3. **App chrome that smells real** — traffic-light dots, "rescored 06:00 UTC" pulses, tab counts, masked card numbers, recognizable integration names.

## What's inside

| File | Purpose |
|---|---|
| `SKILL.md` | The skill itself — the method, step by step: interview → author the dataset first → build the shell → wire interactions → motion & polish → verify |
| `assets/vanilla-template.html` | A complete, runnable no-framework implementation of the architecture (open it in a browser). Copy and reskin for static sites |
| `references/RevenueConsole.reference.tsx` | Production React component executed at full quality — panel composition, animated primitives (ScoreDial, AnimatedUsd, Sparkline), state wiring |
| `references/aevum-data-model.reference.ts` | The reference dataset — coherence rules, record shape, derivation helpers |

## Install

Drop the folder into your project's skills directory:

```
your-project/
  .claude/
    skills/
      interactive-dashboard/
        SKILL.md
        assets/
        references/
```

Then ask Claude Code to make any dashboard, product preview, or console mockup interactive — the skill triggers on requests like "make this dashboard clickable", "add a product demo section", or "AEVUM-style demo".

## The method in one paragraph

Author the dataset **before any UI**: one coherent fictional customer of your product, 6–12 records spread across segments, derivation formulas written as comments and obeyed by every record, and 3–6 toggleable "plays" that let the visitor change the money number. Then render everything from one small state object, tween the headline on every change, honor `prefers-reduced-motion`, and ship real `<button>`s with ARIA states.

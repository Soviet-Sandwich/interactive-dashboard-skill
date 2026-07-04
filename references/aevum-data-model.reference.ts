// AEVUM — the demo Shopify Plus store the Revenue OS Console runs on.
//
// One internally-coherent book of business. The numbers are not decoration:
//   • ltv ≈ orders × aov               (historical spend)
//   • risk = Σ factor points           (the score is explained, not asserted)
//   • recoverable = predLtv × risk%    (expected LTV at risk — see recoverableFor)
//   • the segment's "Recoverable · this month" = Σ recoverable of the flagged
//     customers whose Next-Best-Action workflow is currently live.
// Every tagged source (Recharge, Klaviyo, Gorgias, Loop…) is a real tool in the
// integration registry, so the chips render true logos.
//
// Maya R. is preserved with her film-exact identity tokens (14 orders, $1,240
// LTV, active subscriber, reorder ~Day 47) so the unified record in the brand
// film and the record in this console read as the same person.

export type SegmentId = "at-risk" | "replenishment" | "vip" | "lapsing" | "all";

export type WorkflowId =
  | "winback"
  | "cancel-save"
  | "replenish"
  | "refund-to-exchange"
  | "vip-concierge";

export type Lifecycle =
  | "At-Risk"
  | "Replenishment"
  | "VIP"
  | "Lapsing"
  | "Loyal"
  | "New";

export type SubState =
  | "Active"
  | "Paused"
  | "Cancelling"
  | "Cancelled"
  | "None";

export interface ScoreFactor {
  /** Contribution to the churn score (negative = protective). Σ ≈ risk. */
  points: number;
  label: string;
  /** Tool the signal was read from — must match a name in the registry. */
  source: string;
}

export interface TimelineEvent {
  t: string; // relative time ("now", "−2d")
  source: string; // tool name (renders a real logo chip)
  text: string;
}

export interface Customer {
  id: string;
  name: string;
  email: string;
  location: string;
  since: string; // cohort year
  segment: Exclude<SegmentId, "all">;
  lifecycle: Lifecycle;
  orders: number;
  aov: number;
  ltv: number; // ≈ orders × aov
  predLtv: number; // model's forward 12-mo value if retained
  sub: SubState;
  subProduct?: string;
  subTenure?: string; // e.g. "3 mo"
  risk: number; // 0–100 churn risk = Σ factor points
  nextOrder: string; // human label ("Day 47", "Overdue 34d", "in 6 days")
  nbaId: WorkflowId; // recommended next best action → a workflow
  nbaText: string; // the operator-facing sentence
  ltvTrend: number[]; // 8-pt sparkline (0–100)
  factors: ScoreFactor[]; // Σ points ≈ risk
  timeline: TimelineEvent[];
}

export interface Workflow {
  id: WorkflowId;
  name: string;
  trigger: string;
  channel: string; // tools it writes back to
  enrolled: number; // customers currently in it
  recovered: number; // $/mo attributable, book-wide
  defaultOn: boolean;
}

export const STORE = {
  name: "AEVUM",
  tagline: "Skincare & longevity",
  platform: "Shopify Plus",
  gmv: 18.4e6,
  customers: 14820,
  lastRescore: "06:00 UTC",
} as const;

export const SEGMENTS: { id: SegmentId; label: string; blurb: string }[] = [
  { id: "at-risk", label: "At-Risk", blurb: "About to lapse — recover now" },
  { id: "replenishment", label: "Replenishment", blurb: "Reorder window opening" },
  { id: "vip", label: "VIP", blurb: "Top decile — protect, don't discount" },
  { id: "lapsing", label: "Lapsing", blurb: "Gone quiet — last chance" },
  { id: "all", label: "All", blurb: "The whole book, rescored" },
];

export const WORKFLOWS: Workflow[] = [
  {
    id: "winback",
    name: "D60 win-back",
    trigger: "No order in 60d · churn ≥ 0.40",
    channel: "Klaviyo · Gorgias",
    enrolled: 1840,
    recovered: 14200,
    defaultOn: true,
  },
  {
    id: "cancel-save",
    name: "Cancel intercept",
    trigger: "Subscription cancel attempt",
    channel: "Recharge · Attentive",
    enrolled: 612,
    recovered: 9800,
    defaultOn: true,
  },
  {
    id: "replenish",
    name: "Replenishment nudge",
    trigger: "Predicted reorder window opens",
    channel: "Attentive · Klaviyo",
    enrolled: 3920,
    recovered: 11400,
    defaultOn: true,
  },
  {
    id: "refund-to-exchange",
    name: "Refund → exchange",
    trigger: "Return initiated in Loop",
    channel: "Loop · Gorgias",
    enrolled: 480,
    recovered: 6300,
    defaultOn: true,
  },
  {
    id: "vip-concierge",
    name: "VIP concierge",
    trigger: "LTV decile 10 · risk ≥ 0.30",
    channel: "Gorgias · Postscript",
    enrolled: 210,
    recovered: 7900,
    defaultOn: true,
  },
];

export const workflowById: Record<WorkflowId, Workflow> = Object.fromEntries(
  WORKFLOWS.map((w) => [w.id, w]),
) as Record<WorkflowId, Workflow>;

/** Which workflows are in play for a segment — drives the inspector + the
 *  contextual recoverable figure. */
export const segmentWorkflows: Record<SegmentId, WorkflowId[]> = {
  "at-risk": ["winback", "cancel-save", "refund-to-exchange"],
  replenishment: ["replenish"],
  vip: ["vip-concierge", "cancel-save"],
  lapsing: ["winback"],
  all: ["winback", "cancel-save", "replenish", "refund-to-exchange", "vip-concierge"],
};

/** Tools wired into AEVUM — the "Sources" row in the console. */
export const consoleSources = [
  { name: "Shopify", file: "/logos/shopify.svg" },
  { name: "Recharge", file: "/logos/recharge.svg" },
  { name: "Klaviyo", file: "/logos/klaviyo.svg" },
  { name: "Gorgias", file: "/logos/gorgias.svg" },
  { name: "Attentive", file: "/logos/attentive.svg" },
  { name: "Loop", file: "/logos/loop.svg" },
  { name: "Smile.io", file: "/logos/smile.svg" },
  { name: "Triple Whale", file: "/logos/triple-whale.svg" },
];

export const CUSTOMERS: Customer[] = [
  // ---------------- AT-RISK ----------------
  {
    id: "daniel-k",
    name: "Daniel K.",
    email: "daniel.k@aevum.co",
    location: "Toronto, ON",
    since: "2023",
    segment: "at-risk",
    lifecycle: "At-Risk",
    orders: 22,
    aov: 131,
    ltv: 2882,
    predLtv: 5500,
    sub: "Paused",
    subProduct: "Renewal Serum",
    risk: 76,
    nextOrder: "Overdue 34d",
    nbaId: "winback",
    nbaText:
      "Fire the D60 win-back — refill incentive via Klaviyo, CX callback via Gorgias.",
    ltvTrend: [62, 70, 74, 78, 72, 58, 44, 30],
    factors: [
      { points: 28, label: "Subscription paused 16 days ago", source: "Recharge" },
      { points: 22, label: "68 days since last order — cycle is 34", source: "Shopify" },
      { points: 19, label: "Email opens down 60% over 4 sends", source: "Klaviyo" },
      { points: 17, label: "Support ticket reopened, negative tone", source: "Gorgias" },
      { points: -10, label: "1,240 loyalty points unredeemed", source: "Smile.io" },
    ],
    timeline: [
      { t: "now", source: "Recharge", text: "Subscription paused — 'too much on hand'" },
      { t: "−2d", source: "Gorgias", text: "Ticket reopened: delivery delay unresolved" },
      { t: "−9d", source: "Klaviyo", text: "Stopped opening — 4 sends ignored" },
      { t: "−34d", source: "Shopify", text: "Order #7710 — Renewal Serum, $131" },
      { t: "−61d", source: "Loop", text: "Exchange started, then abandoned" },
    ],
  },
  {
    id: "priya-n",
    name: "Priya N.",
    email: "priya.n@aevum.co",
    location: "Austin, TX",
    since: "2022",
    segment: "at-risk",
    lifecycle: "At-Risk",
    orders: 16,
    aov: 96,
    ltv: 1536,
    predLtv: 4800,
    sub: "Cancelling",
    subProduct: "Night Cream",
    risk: 68,
    nextOrder: "Overdue 12d",
    nbaId: "cancel-save",
    nbaText:
      "Intercept the cancel — offer a 1-month pause + 15% via Recharge & Attentive before it processes.",
    ltvTrend: [48, 55, 60, 66, 62, 54, 46, 38],
    factors: [
      { points: 30, label: "Cancellation started in Recharge", source: "Recharge" },
      { points: 18, label: "Exit survey: 'too expensive'", source: "Recharge" },
      { points: 14, label: "SMS clicks down vs. 90-day baseline", source: "Attentive" },
      { points: 6, label: "One-star review on last product", source: "Okendo" },
    ],
    timeline: [
      { t: "now", source: "Recharge", text: "Cancellation flow started" },
      { t: "−1d", source: "Recharge", text: "Exit survey: 'too expensive'" },
      { t: "−6d", source: "Attentive", text: "SMS unclicked — bundle promo" },
      { t: "−28d", source: "Shopify", text: "Order #7544 — Night Cream refill, $96" },
    ],
  },
  {
    id: "marcus-w",
    name: "Marcus W.",
    email: "marcus.w@aevum.co",
    location: "Chicago, IL",
    since: "2021",
    segment: "at-risk",
    lifecycle: "At-Risk",
    orders: 27,
    aov: 118,
    ltv: 3186,
    predLtv: 7300,
    sub: "None",
    risk: 74,
    nextOrder: "Overdue 51d",
    nbaId: "winback",
    nbaText:
      "Trigger win-back — exchange-credit offer via Klaviyo, reorder reminder via Attentive.",
    ltvTrend: [70, 76, 80, 82, 74, 60, 48, 34],
    factors: [
      { points: 26, label: "92 days since last order — cycle 41", source: "Shopify" },
      { points: 21, label: "Two refunds in the last quarter", source: "Loop" },
      { points: 19, label: "Stopped opening campaigns (6 sends)", source: "Klaviyo" },
      { points: 12, label: "Browse-only sessions, no add-to-cart", source: "Triple Whale" },
      { points: -4, label: "Still subscribed to SMS", source: "Attentive" },
    ],
    timeline: [
      { t: "now", source: "Klaviyo", text: "6th campaign unopened" },
      { t: "−5d", source: "Triple Whale", text: "Browsed SPF, no add-to-cart" },
      { t: "−22d", source: "Loop", text: "Refund processed — $74" },
      { t: "−92d", source: "Shopify", text: "Order #7012 — Eye Complex, $118" },
    ],
  },
  {
    id: "ava-r",
    name: "Ava R.",
    email: "ava.r@aevum.co",
    location: "Brooklyn, NY",
    since: "2023",
    segment: "at-risk",
    lifecycle: "At-Risk",
    orders: 14,
    aov: 88,
    ltv: 1232,
    predLtv: 4650,
    sub: "Active",
    subProduct: "Tinted SPF",
    risk: 63,
    nextOrder: "Return open",
    nbaId: "refund-to-exchange",
    nbaText:
      "Convert the refund to an exchange in Loop — propose the correct shade, hold the margin.",
    ltvTrend: [52, 58, 62, 60, 55, 50, 45, 40],
    factors: [
      { points: 24, label: "Return initiated, no exchange chosen", source: "Loop" },
      { points: 18, label: "Refund would end a 2-yr subscription", source: "Recharge" },
      { points: 15, label: "Sizing/shade complaint in ticket", source: "Gorgias" },
      { points: 6, label: "Email engagement flat", source: "Klaviyo" },
    ],
    timeline: [
      { t: "now", source: "Loop", text: "Return initiated — no exchange selected" },
      { t: "−1d", source: "Gorgias", text: "Ticket: 'shade too light'" },
      { t: "−12d", source: "Klaviyo", text: "Opened 'Your refill is due'" },
      { t: "−40d", source: "Shopify", text: "Order #7390 — Tinted SPF, $88" },
    ],
  },

  // ---------------- REPLENISHMENT ----------------
  {
    id: "maya-r",
    name: "Maya R.",
    email: "maya.r@aevum.co",
    location: "Vancouver, BC",
    since: "2023",
    segment: "replenishment",
    lifecycle: "Replenishment",
    orders: 14,
    aov: 89,
    ltv: 1240,
    predLtv: 2600,
    sub: "Active",
    subProduct: "Renewal Serum",
    subTenure: "3 mo",
    risk: 22,
    nextOrder: "Day 47",
    nbaId: "replenish",
    nbaText:
      "Send the replenishment nudge — her reorder lands Day 47; confirm via Attentive.",
    ltvTrend: [30, 38, 45, 52, 58, 63, 68, 72],
    factors: [
      { points: 12, label: "Approaching reorder window (Day 47)", source: "Shopify" },
      { points: 8, label: "One skipped delivery this cycle", source: "Recharge" },
      { points: 6, label: "Opened last 2 campaigns, no click", source: "Klaviyo" },
      { points: -4, label: "Active subscriber, 14 orders", source: "Recharge" },
    ],
    timeline: [
      { t: "now", source: "Klaviyo", text: "Opened 'Your refill is due'" },
      { t: "−3d", source: "Recharge", text: "Skipped one delivery" },
      { t: "−21d", source: "Shopify", text: "Order #7600 — Renewal Serum 2×, $178" },
      { t: "−47d", source: "Attentive", text: "Replenishment SMS — reorder scheduled" },
    ],
  },
  {
    id: "sofia-t",
    name: "Sofia T.",
    email: "sofia.t@aevum.co",
    location: "Denver, CO",
    since: "2024",
    segment: "replenishment",
    lifecycle: "Replenishment",
    orders: 12,
    aov: 92,
    ltv: 1104,
    predLtv: 3100,
    sub: "Active",
    subProduct: "Eye Complex",
    risk: 31,
    nextOrder: "in 6 days",
    nbaId: "replenish",
    nbaText: "Open the reorder window now — Attentive nudge + Klaviyo refill flow.",
    ltvTrend: [28, 34, 40, 48, 52, 55, 58, 60],
    factors: [
      { points: 16, label: "Reorder window opens in 6 days", source: "Shopify" },
      { points: 10, label: "Cart abandoned twice this month", source: "Triple Whale" },
      { points: 9, label: "Lower email engagement", source: "Klaviyo" },
      { points: -4, label: "Redeemed a loyalty reward recently", source: "Smile.io" },
    ],
    timeline: [
      { t: "now", source: "Triple Whale", text: "Cart abandoned — Eye Complex" },
      { t: "−9d", source: "Klaviyo", text: "Clicked 'Restock your routine'" },
      { t: "−30d", source: "Shopify", text: "Order #7588 — Eye Complex, $92" },
    ],
  },
  {
    id: "liam-o",
    name: "Liam O.",
    email: "liam.o@aevum.co",
    location: "Portland, OR",
    since: "2024",
    segment: "replenishment",
    lifecycle: "Replenishment",
    orders: 9,
    aov: 86,
    ltv: 774,
    predLtv: 2400,
    sub: "Active",
    subProduct: "Daily SPF",
    risk: 27,
    nextOrder: "in 11 days",
    nbaId: "replenish",
    nbaText: "Queue the replenishment reminder for Day 11; cross-sell the Eye Complex.",
    ltvTrend: [22, 28, 33, 38, 42, 46, 49, 52],
    factors: [
      { points: 14, label: "Reorder due in 11 days", source: "Shopify" },
      { points: 9, label: "Single product, no cross-category", source: "Shopify" },
      { points: 8, label: "Opens steady, clicks declining", source: "Klaviyo" },
      { points: -4, label: "Positive last review", source: "Junip" },
    ],
    timeline: [
      { t: "now", source: "Klaviyo", text: "Opened 'Pair your SPF'" },
      { t: "−18d", source: "Junip", text: "Left a 5-star review" },
      { t: "−42d", source: "Shopify", text: "Order #7470 — Daily SPF, $86" },
    ],
  },

  // ---------------- VIP ----------------
  {
    id: "eleanor-v",
    name: "Eleanor V.",
    email: "eleanor.v@aevum.co",
    location: "London, UK",
    since: "2020",
    segment: "vip",
    lifecycle: "VIP",
    orders: 48,
    aov: 168,
    ltv: 8064,
    predLtv: 16200,
    sub: "Active",
    subProduct: "Full Regimen",
    subTenure: "4 yr",
    risk: 19,
    nextOrder: "in 9 days",
    nbaId: "vip-concierge",
    nbaText:
      "Route to VIP concierge — personal note + early access via Gorgias & Postscript. Protect, don't discount.",
    ltvTrend: [60, 66, 72, 78, 83, 88, 92, 96],
    factors: [
      { points: 10, label: "Slight slowdown vs. her cadence", source: "Shopify" },
      { points: 7, label: "One unresolved concierge ticket", source: "Gorgias" },
      { points: 5, label: "Did not open the last VIP drop", source: "Klaviyo" },
      { points: -3, label: "Top-decile lifetime value", source: "Shopify" },
    ],
    timeline: [
      { t: "−2d", source: "Postscript", text: "VIP early-access SMS sent" },
      { t: "−5d", source: "Gorgias", text: "Concierge ticket awaiting reply" },
      { t: "−24d", source: "Shopify", text: "Order #7501 — Full Regimen, $168" },
    ],
  },
  {
    id: "james-h",
    name: "James H.",
    email: "james.h@aevum.co",
    location: "San Francisco, CA",
    since: "2021",
    segment: "vip",
    lifecycle: "VIP",
    orders: 39,
    aov: 152,
    ltv: 5928,
    predLtv: 12800,
    sub: "Active",
    subProduct: "Renewal Serum",
    subTenure: "3 yr",
    risk: 24,
    nextOrder: "in 5 days",
    nbaId: "vip-concierge",
    nbaText:
      "Concierge outreach — offer the pause he asked about, keep the relationship warm.",
    ltvTrend: [50, 57, 63, 70, 76, 80, 84, 88],
    factors: [
      { points: 12, label: "No order in 40 days (cadence 28)", source: "Shopify" },
      { points: 8, label: "Reduced SMS engagement", source: "Postscript" },
      { points: 6, label: "Asked about pausing in chat", source: "Gorgias" },
      { points: -2, label: "Redeemed a loyalty-tier perk", source: "Smile.io" },
    ],
    timeline: [
      { t: "−3d", source: "Gorgias", text: "Chat: 'thinking of pausing'" },
      { t: "−8d", source: "Postscript", text: "VIP SMS delivered, unclicked" },
      { t: "−40d", source: "Shopify", text: "Order #7468 — Renewal Serum, $152" },
    ],
  },

  // ---------------- LAPSING ----------------
  {
    id: "grace-m",
    name: "Grace M.",
    email: "grace.m@aevum.co",
    location: "Miami, FL",
    since: "2022",
    segment: "lapsing",
    lifecycle: "Lapsing",
    orders: 11,
    aov: 79,
    ltv: 869,
    predLtv: 3900,
    sub: "Cancelled",
    risk: 58,
    nextOrder: "Lapsed 118d",
    nbaId: "winback",
    nbaText:
      "Last-chance win-back — strongest offer via Klaviyo; if no open in 7d, suppress paid spend.",
    ltvTrend: [66, 70, 68, 60, 48, 36, 24, 14],
    factors: [
      { points: 24, label: "118 days since last order", source: "Shopify" },
      { points: 18, label: "No email open in 90 days", source: "Klaviyo" },
      { points: 12, label: "Unsubscribed from SMS", source: "Attentive" },
      { points: 4, label: "Loyalty tier lapsed", source: "Smile.io" },
    ],
    timeline: [
      { t: "−14d", source: "Klaviyo", text: "Win-back email — not opened" },
      { t: "−60d", source: "Attentive", text: "Unsubscribed from SMS" },
      { t: "−118d", source: "Shopify", text: "Order #6904 — Night Cream, $79" },
    ],
  },
  {
    id: "noah-b",
    name: "Noah B.",
    email: "noah.b@aevum.co",
    location: "Seattle, WA",
    since: "2023",
    segment: "lapsing",
    lifecycle: "Lapsing",
    orders: 7,
    aov: 74,
    ltv: 518,
    predLtv: 2200,
    sub: "None",
    risk: 51,
    nextOrder: "Lapsed 96d",
    nbaId: "winback",
    nbaText:
      "Final win-back attempt — single best offer via Klaviyo, then move to suppression.",
    ltvTrend: [54, 58, 54, 46, 36, 28, 20, 12],
    factors: [
      { points: 22, label: "96 days since last order", source: "Shopify" },
      { points: 15, label: "Email engagement near zero", source: "Klaviyo" },
      { points: 10, label: "Abandoned a win-back offer", source: "Klaviyo" },
      { points: 4, label: "No subscription on file", source: "Recharge" },
    ],
    timeline: [
      { t: "−7d", source: "Klaviyo", text: "Win-back offer — opened, no purchase" },
      { t: "−96d", source: "Shopify", text: "Order #6720 — Daily SPF, $74" },
    ],
  },
];

/* ============================ catalogue ============================ */
// The AEVUM product line. Tints are muted product-shot colours (amber glass,
// sage cream, warm sand) so the thumbnails read as real merchandise on the
// dark console without breaking the ink + gold register.

export type ProductId =
  | "renewal-serum"
  | "eye-complex"
  | "night-cream"
  | "barrier-cream"
  | "tinted-spf"
  | "daily-spf"
  | "peptide-mist"
  | "full-regimen";

export type ProductGlyph = "dropper" | "jar" | "tube" | "bottle" | "kit";

export interface Product {
  name: string;
  size: string;
  price: number;
  glyph: ProductGlyph;
  tint: string; // tile base colour
}

export const PRODUCTS: Record<ProductId, Product> = {
  "renewal-serum": { name: "Renewal Serum", size: "30 ml", price: 85, glyph: "dropper", tint: "#c9a86a" },
  "eye-complex": { name: "Eye Complex", size: "15 ml", price: 72, glyph: "dropper", tint: "#c4b187" },
  "night-cream": { name: "Night Cream", size: "50 ml", price: 64, glyph: "jar", tint: "#9ba086" },
  "barrier-cream": { name: "Barrier Cream", size: "50 ml", price: 46, glyph: "jar", tint: "#aeb79c" },
  "tinted-spf": { name: "Tinted SPF", size: "40 ml", price: 44, glyph: "tube", tint: "#caa97f" },
  "daily-spf": { name: "Daily SPF", size: "50 ml", price: 38, glyph: "tube", tint: "#cdc1a2" },
  "peptide-mist": { name: "Peptide Mist", size: "100 ml", price: 42, glyph: "bottle", tint: "#b7bca6" },
  "full-regimen": { name: "Full Regimen", size: "5-step", price: 168, glyph: "kit", tint: "#cdb985" },
};

export type OrderStatus = "Fulfilled" | "Refunded" | "Cancelled" | "Return";

export interface Order {
  id: string; // bare number, rendered as #AEV-{id}
  date: string; // short label, e.g. "Apr 10"
  ago: string; // relative, e.g. "68d"
  lines: ProductId[]; // repeat an id for qty > 1
  total: number;
  status: OrderStatus;
  via: string; // "Subscription" | "Online store" | "Loop" …
}

/** Active/lapsed subscriptions, keyed to a catalogue product + cadence. */
export const SUBSCRIPTIONS: Record<string, { id: ProductId; every: string }> = {
  "daniel-k": { id: "renewal-serum", every: "30 days" },
  "priya-n": { id: "night-cream", every: "30 days" },
  "ava-r": { id: "tinted-spf", every: "45 days" },
  "maya-r": { id: "renewal-serum", every: "30 days" },
  "sofia-t": { id: "eye-complex", every: "45 days" },
  "liam-o": { id: "daily-spf", every: "60 days" },
  "eleanor-v": { id: "full-regimen", every: "45 days" },
  "james-h": { id: "renewal-serum", every: "30 days" },
  "grace-m": { id: "night-cream", every: "30 days" },
};

/** Recent order ledger per customer — consistent with each timeline + AOV. */
export const ORDER_HISTORY: Record<string, Order[]> = {
  "daniel-k": [
    { id: "7710", date: "Apr 10", ago: "68d", lines: ["renewal-serum", "barrier-cream"], total: 131, status: "Fulfilled", via: "Subscription" },
    { id: "7611", date: "Mar 09", ago: "100d", lines: ["renewal-serum"], total: 85, status: "Fulfilled", via: "Subscription" },
    { id: "7505", date: "Feb 06", ago: "131d", lines: ["renewal-serum", "eye-complex"], total: 157, status: "Fulfilled", via: "Online store" },
  ],
  "priya-n": [
    { id: "7544", date: "May 20", ago: "28d", lines: ["night-cream"], total: 96, status: "Fulfilled", via: "Subscription" },
    { id: "7430", date: "Apr 18", ago: "60d", lines: ["night-cream", "peptide-mist"], total: 106, status: "Fulfilled", via: "Subscription" },
    { id: "7322", date: "Mar 19", ago: "90d", lines: ["night-cream"], total: 64, status: "Refunded", via: "Online store" },
  ],
  "marcus-w": [
    { id: "7012", date: "Mar 17", ago: "92d", lines: ["eye-complex"], total: 118, status: "Fulfilled", via: "Online store" },
    { id: "6890", date: "Feb 12", ago: "125d", lines: ["eye-complex", "daily-spf"], total: 110, status: "Refunded", via: "Online store" },
    { id: "6775", date: "Jan 09", ago: "159d", lines: ["renewal-serum"], total: 85, status: "Refunded", via: "Online store" },
  ],
  "ava-r": [
    { id: "7455", date: "Jun 15", ago: "2d", lines: ["tinted-spf"], total: 88, status: "Return", via: "Loop" },
    { id: "7390", date: "May 08", ago: "40d", lines: ["tinted-spf"], total: 88, status: "Fulfilled", via: "Subscription" },
    { id: "7280", date: "Apr 06", ago: "72d", lines: ["tinted-spf", "daily-spf"], total: 82, status: "Fulfilled", via: "Online store" },
  ],
  "maya-r": [
    { id: "7600", date: "May 27", ago: "21d", lines: ["renewal-serum", "renewal-serum"], total: 178, status: "Fulfilled", via: "Subscription" },
    { id: "7488", date: "Apr 26", ago: "52d", lines: ["renewal-serum"], total: 89, status: "Fulfilled", via: "Subscription" },
    { id: "7361", date: "Mar 28", ago: "81d", lines: ["renewal-serum"], total: 89, status: "Fulfilled", via: "Subscription" },
  ],
  "sofia-t": [
    { id: "7588", date: "May 18", ago: "30d", lines: ["eye-complex"], total: 92, status: "Fulfilled", via: "Subscription" },
    { id: "7466", date: "Apr 15", ago: "63d", lines: ["eye-complex", "tinted-spf"], total: 116, status: "Fulfilled", via: "Online store" },
    { id: "7340", date: "Mar 14", ago: "95d", lines: ["eye-complex"], total: 72, status: "Fulfilled", via: "Subscription" },
  ],
  "liam-o": [
    { id: "7470", date: "May 06", ago: "42d", lines: ["daily-spf", "daily-spf"], total: 86, status: "Fulfilled", via: "Subscription" },
    { id: "7351", date: "Apr 02", ago: "76d", lines: ["daily-spf"], total: 38, status: "Fulfilled", via: "Subscription" },
    { id: "7240", date: "Feb 28", ago: "109d", lines: ["daily-spf", "peptide-mist"], total: 80, status: "Fulfilled", via: "Online store" },
  ],
  "eleanor-v": [
    { id: "7501", date: "May 24", ago: "24d", lines: ["full-regimen"], total: 168, status: "Fulfilled", via: "Subscription" },
    { id: "7388", date: "Apr 09", ago: "69d", lines: ["full-regimen"], total: 168, status: "Fulfilled", via: "Subscription" },
    { id: "7266", date: "Feb 23", ago: "114d", lines: ["full-regimen", "renewal-serum"], total: 253, status: "Fulfilled", via: "Online store" },
  ],
  "james-h": [
    { id: "7468", date: "May 08", ago: "40d", lines: ["renewal-serum", "eye-complex"], total: 152, status: "Fulfilled", via: "Subscription" },
    { id: "7344", date: "Apr 06", ago: "72d", lines: ["renewal-serum"], total: 85, status: "Fulfilled", via: "Subscription" },
    { id: "7219", date: "Mar 02", ago: "107d", lines: ["renewal-serum", "peptide-mist"], total: 127, status: "Fulfilled", via: "Online store" },
  ],
  "grace-m": [
    { id: "6904", date: "Feb 19", ago: "118d", lines: ["night-cream"], total: 79, status: "Fulfilled", via: "Subscription" },
    { id: "6788", date: "Jan 16", ago: "152d", lines: ["night-cream"], total: 64, status: "Cancelled", via: "Subscription" },
    { id: "6670", date: "Dec 12", ago: "187d", lines: ["night-cream", "tinted-spf"], total: 103, status: "Fulfilled", via: "Online store" },
  ],
  "noah-b": [
    { id: "6720", date: "Mar 13", ago: "96d", lines: ["daily-spf", "peptide-mist"], total: 74, status: "Fulfilled", via: "Online store" },
    { id: "6588", date: "Jan 30", ago: "138d", lines: ["daily-spf"], total: 38, status: "Fulfilled", via: "Online store" },
  ],
};

export function ordersFor(c: Customer): Order[] {
  return ORDER_HISTORY[c.id] ?? [];
}

export function subscriptionFor(
  c: Customer,
): (Product & { id: ProductId; every: string }) | null {
  const s = SUBSCRIPTIONS[c.id];
  if (!s || c.sub === "None") return null;
  return { id: s.id, every: s.every, ...PRODUCTS[s.id] };
}

/** Expected LTV at risk — the money the Next-Best-Action workflow can recover. */
export function recoverableFor(c: Customer): number {
  return Math.round((c.predLtv * c.risk) / 100);
}

/** Customers shown for a segment ("all" = the whole book). */
export function customersInSegment(id: SegmentId): Customer[] {
  return id === "all" ? CUSTOMERS : CUSTOMERS.filter((c) => c.segment === id);
}

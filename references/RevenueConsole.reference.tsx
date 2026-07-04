import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { animate, motion } from "motion/react";
import { ArrowRight, ArrowUpRight, Check } from "lucide-react";

import { Reveal, RevealGroup, RevealItem } from "@/components/motion/Reveal";
import { useReducedMotionSafe } from "@/components/motion/useReducedMotionSafe";
import { Switch } from "@/components/ui/switch";
import { BrandLogo } from "./BrandLogo";
import { EASE } from "@/lib/motion";
import {
  consoleSources,
  CUSTOMERS,
  customersInSegment,
  ordersFor,
  PRODUCTS,
  recoverableFor,
  SEGMENTS,
  STORE,
  segmentWorkflows,
  subscriptionFor,
  workflowById,
  type Customer,
  type Order,
  type OrderStatus,
  type ProductGlyph,
  type ProductId,
  type SegmentId,
  type WorkflowId,
} from "@/content/aevum";

type RecordView = "record" | "timeline" | "score";
type Enabled = Record<WorkflowId, boolean>;

export const fmtUsd = (n: number) => `$${Math.round(n).toLocaleString("en-US")}`;
const SWITCH_ON = "data-[state=checked]:bg-foreground/80";

/* ============================ primitives ============================ */

/** Compact churn-score ring that lives in the record header. Single ember
 *  gradient; the valence reads from the number, not extra colour. */
export function ScoreDial({ value, reduce }: { value: number; reduce: boolean }) {
  const pct = Math.max(0, Math.min(100, value)) / 100;
  const r = 26;
  const circ = 2 * Math.PI * r;
  const gid = `dial-${useId().replace(/:/g, "")}`;
  return (
    <div className="relative h-[68px] w-[68px] shrink-0">
      <svg viewBox="0 0 68 68" className="block h-full w-full -rotate-90">
        <circle
          cx="34"
          cy="34"
          r={r}
          fill="none"
          stroke="oklch(1 0 0 / 0.10)"
          strokeWidth="5"
        />
        <motion.circle
          cx="34"
          cy="34"
          r={r}
          fill="none"
          stroke={`url(#${gid})`}
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={circ}
          {...(reduce
            ? { style: { strokeDashoffset: circ * (1 - pct) } }
            : {
                initial: { strokeDashoffset: circ },
                animate: { strokeDashoffset: circ * (1 - pct) },
                transition: { duration: 0.8, ease: EASE },
              })}
        />
        <defs>
          <linearGradient id={gid} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#e6c558" />
            <stop offset="0.5" stopColor="#c9a227" />
            <stop offset="1" stopColor="#8a6e1a" />
          </linearGradient>
        </defs>
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-lg font-extrabold leading-none tabular-nums">
          {value}
        </span>
        <span className="mt-0.5 text-[8px] uppercase tracking-[0.18em] text-muted-foreground">
          risk
        </span>
      </div>
    </div>
  );
}

/** Hand-drawn product silhouette — reads as a real SKU thumbnail on a tinted
 *  label, no external imagery to manage or drift off-brand. */
function BottleGlyph({ kind }: { kind: ProductGlyph }) {
  const ink = "rgba(22,19,14,0.52)";
  const lite = "rgba(255,247,233,0.34)";
  return (
    <svg viewBox="0 0 24 24" className="h-[56%] w-[56%]" aria-hidden>
      {kind === "dropper" && (
        <g>
          <rect x="10" y="2" width="4" height="3" rx="1" fill={ink} />
          <rect x="9" y="5" width="6" height="2" rx="1" fill={ink} />
          <path
            d="M9 8h6a1 1 0 0 1 1 1v10.5a2.5 2.5 0 0 1-2.5 2.5h-3A2.5 2.5 0 0 1 8 19.5V9a1 1 0 0 1 1-1Z"
            fill={ink}
          />
          <rect x="10.4" y="10.5" width="1.3" height="8.5" rx="0.6" fill={lite} />
        </g>
      )}
      {kind === "jar" && (
        <g>
          <rect x="6" y="4" width="12" height="3.2" rx="1.6" fill={ink} />
          <path
            d="M6.6 8h10.8l-.7 11a2 2 0 0 1-2 1.9H9.3a2 2 0 0 1-2-1.9L6.6 8Z"
            fill={ink}
          />
          <rect x="8.6" y="10.5" width="1.3" height="7.5" rx="0.6" fill={lite} />
        </g>
      )}
      {kind === "tube" && (
        <g>
          <rect x="9" y="2" width="6" height="2.6" rx="1.3" fill={ink} />
          <path d="M8.6 5h6.8v13.5a3.4 3.4 0 0 1-6.8 0V5Z" fill={ink} />
          <rect x="10.5" y="8" width="1.3" height="8.5" rx="0.6" fill={lite} />
        </g>
      )}
      {kind === "bottle" && (
        <g>
          <rect x="10.4" y="1.6" width="3.2" height="4" rx="0.5" fill={ink} />
          <rect x="8.4" y="3.6" width="3.4" height="3" rx="1" fill={ink} />
          <path d="M8 8h8v11a3 3 0 0 1-3 3h-2a3 3 0 0 1-3-3V8Z" fill={ink} />
          <rect x="10" y="10.5" width="1.3" height="8.5" rx="0.6" fill={lite} />
        </g>
      )}
      {kind === "kit" && (
        <g>
          <rect x="3.5" y="9" width="7" height="11" rx="1.4" fill={ink} />
          <rect x="13.5" y="9" width="7" height="11" rx="1.4" fill={ink} />
          <rect x="6" y="4.6" width="5" height="3.2" rx="1" fill={ink} />
          <rect x="13" y="4.6" width="5" height="3.2" rx="1" fill={ink} />
          <rect x="5.2" y="11.5" width="1.2" height="6" rx="0.6" fill={lite} />
          <rect x="15.2" y="11.5" width="1.2" height="6" rx="0.6" fill={lite} />
        </g>
      )}
    </svg>
  );
}

/** Tinted product thumbnail. Colour comes from the catalogue tint so the row of
 *  orders reads like a real merchandised store, not abstract chips. */
export function ProductTile({ id, size = "md" }: { id: ProductId; size?: "sm" | "md" }) {
  const p = PRODUCTS[id];
  const box = size === "sm" ? "h-9 w-9 rounded-md" : "h-11 w-11 rounded-lg";
  return (
    <div
      className={`relative flex shrink-0 items-center justify-center overflow-hidden hairline ${box}`}
      style={{
        background: `radial-gradient(120% 120% at 30% 18%, ${p.tint}f2 0%, ${p.tint}cc 46%, ${p.tint}80 100%)`,
      }}
    >
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "linear-gradient(150deg, rgba(255,247,233,0.32) 0%, rgba(255,247,233,0) 42%)",
        }}
      />
      <BottleGlyph kind={p.glyph} />
    </div>
  );
}

export function Avatar({ name }: { name: string }) {
  const initials = name
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
  return (
    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full hairline bg-secondary font-display text-sm font-bold text-foreground/80">
      {initials}
    </div>
  );
}

export function Tag({ children }: { children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-md hairline bg-card/50 px-1.5 py-0.5 text-[10px] text-muted-foreground">
      {children}
    </span>
  );
}

function OrderStatusLabel({ status }: { status: OrderStatus }) {
  const flagged = status === "Refunded" || status === "Return";
  const label = status === "Return" ? "Return open" : status;
  return (
    <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
      <span
        className={`h-1.5 w-1.5 rounded-full ${flagged ? "bg-ember/70" : "bg-foreground/30"}`}
      />
      {label}
    </span>
  );
}

function summarizeLines(lines: ProductId[]): string {
  const counts = new Map<ProductId, number>();
  for (const id of lines) counts.set(id, (counts.get(id) ?? 0) + 1);
  return [...counts.entries()]
    .map(([id, n]) => `${PRODUCTS[id].name}${n > 1 ? ` ×${n}` : ""}`)
    .join(" + ");
}

const cardLabel = (id: string) => {
  const brands = ["Visa", "Amex", "Mastercard"];
  let h = 0;
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
  return `${brands[h % brands.length]} ···· ${String(1000 + (h % 9000))}`;
};

export function Sparkline({ points }: { points: number[] }) {
  const w = 100;
  const h = 30;
  const max = Math.max(...points);
  const min = Math.min(...points);
  const span = max - min || 1;
  const d = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * w;
      const y = h - ((p - min) / span) * (h - 3) - 1.5;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      preserveAspectRatio="none"
      className="h-8 w-full text-foreground/40"
    >
      <path
        d={d}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
        strokeLinecap="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

/** Live $ figure that tweens from its previous value to the new one (snaps under
 *  reduced motion). SSR renders the true value, so no hydration drift. */
export function AnimatedUsd({
  value,
  reduce,
  className,
}: {
  value: number;
  reduce: boolean;
  className?: string;
}) {
  const [display, setDisplay] = useState(value);
  const prev = useRef(value);
  useEffect(() => {
    if (reduce) {
      setDisplay(value);
      prev.current = value;
      return;
    }
    const controls = animate(prev.current, value, {
      duration: 0.6,
      ease: EASE,
      onUpdate: (v) => setDisplay(v),
    });
    prev.current = value;
    return () => controls.stop();
  }, [value, reduce]);
  return <span className={className}>{fmtUsd(display)}</span>;
}

export function SourceChip({ name }: { name: string }) {
  return (
    <span className="rounded-md hairline bg-card/60 px-1.5 py-0.5 text-[10px] text-foreground/80">
      {name}
    </span>
  );
}

export function LifecyclePill({ customer }: { customer: Customer }) {
  return (
    <span className="rounded-full hairline bg-card/60 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-foreground/70">
      {customer.lifecycle}
    </span>
  );
}

/* ============================ record panel ============================ */

export function StatStrip({ c }: { c: Customer }) {
  const cells = [
    { label: "Lifetime value", value: fmtUsd(c.ltv) },
    { label: "Orders", value: String(c.orders) },
    { label: "Avg order", value: fmtUsd(c.aov) },
    { label: "Predicted LTV", value: fmtUsd(c.predLtv) },
  ];
  return (
    <div className="grid grid-cols-2 gap-px overflow-hidden rounded-xl hairline bg-border/60 sm:grid-cols-4">
      {cells.map((s) => (
        <div key={s.label} className="bg-background/70 px-3 py-2.5">
          <div className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
            {s.label}
          </div>
          <div className="mt-0.5 font-display text-sm font-semibold tabular-nums text-foreground">
            {s.value}
          </div>
        </div>
      ))}
    </div>
  );
}

function SubscriptionCard({ c }: { c: Customer }) {
  const sub = subscriptionFor(c);
  if (!sub) {
    return (
      <div className="rounded-xl hairline bg-card/30 px-3.5 py-3">
        <div className="text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Subscription
        </div>
        <div className="mt-1 text-xs text-muted-foreground">
          No active subscription · one-time buyer
        </div>
      </div>
    );
  }
  const tone =
    c.sub === "Active"
      ? "text-foreground/70"
      : c.sub === "Cancelled"
        ? "text-foreground/40"
        : "text-ember/85";
  return (
    <div className="rounded-xl hairline bg-card/45 px-3.5 py-3">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
          Subscription · Recharge
        </span>
        <span className={`text-[10px] font-semibold uppercase tracking-wide ${tone}`}>
          {c.sub}
        </span>
      </div>
      <div className="mt-2.5 flex items-center gap-3">
        <ProductTile id={sub.id} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold text-foreground">{sub.name}</div>
          <div className="mt-0.5 text-[11px] text-muted-foreground">
            Every {sub.every} · {fmtUsd(sub.price)}/delivery
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div className="text-[10px] text-muted-foreground">Next charge</div>
          <div className="text-xs font-semibold tabular-nums text-foreground/85">
            {c.nextOrder}
          </div>
        </div>
      </div>
      <div className="mt-2.5 flex items-center justify-between border-t border-border pt-2 text-[11px] text-muted-foreground">
        <span>{cardLabel(c.id)}</span>
        <span>{sub.size}</span>
      </div>
    </div>
  );
}

export function OrderRow({ o }: { o: Order }) {
  const extra = o.lines.length - 1;
  return (
    <div className="flex items-center gap-3 py-2.5">
      <div className="relative">
        <ProductTile id={o.lines[0]} size="sm" />
        {extra > 0 && (
          <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full hairline bg-background px-1 text-[9px] font-semibold tabular-nums text-foreground/70">
            +{extra}
          </span>
        )}
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="font-display text-xs font-semibold tabular-nums text-foreground">
            #AEV-{o.id}
          </span>
          <span className="text-[11px] text-muted-foreground">{o.date}</span>
        </div>
        <div className="mt-0.5 truncate text-[11px] text-muted-foreground">
          {summarizeLines(o.lines)} · {o.via}
        </div>
      </div>
      <div className="shrink-0 text-right">
        <div className="font-display text-sm font-semibold tabular-nums text-foreground">
          {fmtUsd(o.total)}
        </div>
        <div className="mt-0.5">
          <OrderStatusLabel status={o.status} />
        </div>
      </div>
    </div>
  );
}

function RecordBody({ c }: { c: Customer }) {
  const orders = ordersFor(c);
  return (
    <div className="space-y-4">
      <StatStrip c={c} />

      <div className="rounded-xl hairline bg-card/30 px-3.5 py-3">
        <div className="flex items-center justify-between">
          <span className="text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
            Value trend
          </span>
          <span className="text-[11px] tabular-nums text-muted-foreground">
            {fmtUsd(c.ltv)} → {fmtUsd(c.predLtv)}
          </span>
        </div>
        <div className="mt-2">
          <Sparkline points={c.ltvTrend} />
        </div>
      </div>

      <SubscriptionCard c={c} />

      <div>
        <div className="mb-1 flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
            Recent orders
          </span>
          <span className="text-[10px] tabular-nums text-muted-foreground">
            {c.orders} lifetime
          </span>
        </div>
        <div className="divide-y divide-border rounded-xl hairline bg-background/50 px-3.5">
          {orders.map((o) => (
            <OrderRow key={o.id} o={o} />
          ))}
        </div>
        <div className="mt-1.5 text-[10px] text-muted-foreground">
          Showing {orders.length} of {c.orders} orders · customer since {c.since}
        </div>
      </div>
    </div>
  );
}

function TimelineBody({ c }: { c: Customer }) {
  return (
    <ol className="relative ml-3 space-y-3 border-l border-border">
      {c.timeline.map((e, i) => (
        <li key={i} className="relative pl-4">
          <span className="absolute -left-[5px] top-1.5 h-2 w-2 rounded-full bg-ember" />
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="w-12 shrink-0 text-muted-foreground">{e.t}</span>
            <SourceChip name={e.source} />
            <span className="text-foreground/85">{e.text}</span>
          </div>
        </li>
      ))}
    </ol>
  );
}

function ScoreBody({ c, reduce }: { c: Customer; reduce: boolean }) {
  const maxMag = Math.max(...c.factors.map((f) => Math.abs(f.points)));
  return (
    <div>
      <div className="space-y-2.5">
        {c.factors.map((f, i) => {
          const protective = f.points < 0;
          const w = `${(Math.abs(f.points) / maxMag) * 100}%`;
          return (
            <div key={i} className="grid grid-cols-[1fr_auto] items-center gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <SourceChip name={f.source} />
                  <span className="truncate text-xs text-foreground/85">{f.label}</span>
                </div>
                <div className="mt-1.5 h-1 overflow-hidden rounded-full bg-secondary">
                  <motion.div
                    className={`h-full rounded-full ${
                      protective ? "bg-foreground/30" : "bg-ember/45"
                    }`}
                    {...(reduce
                      ? { style: { width: w } }
                      : {
                          initial: { width: 0 },
                          whileInView: { width: w },
                          viewport: { once: true },
                          transition: { duration: 0.7, ease: EASE, delay: i * 0.05 },
                        })}
                  />
                </div>
              </div>
              <span
                className={`w-10 text-right font-display text-sm font-semibold tabular-nums ${
                  protective ? "text-foreground/55" : "text-foreground"
                }`}
              >
                {f.points > 0 ? `+${f.points}` : f.points}
              </span>
            </div>
          );
        })}
      </div>
      <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs">
        <span className="text-muted-foreground">Composite churn score</span>
        <span className="font-display text-base font-bold tabular-nums text-ember">
          {c.risk}/100
        </span>
      </div>
    </div>
  );
}

const VIEWS: { id: RecordView; label: string }[] = [
  { id: "record", label: "Record" },
  { id: "timeline", label: "Timeline" },
  { id: "score", label: "Score" },
];

function RecordPanel({
  active,
  view,
  setView,
  enabled,
  onEnable,
  pushed,
  onPush,
  reduce,
}: {
  active: Customer;
  view: RecordView;
  setView: (v: RecordView) => void;
  enabled: Enabled;
  onEnable: (w: WorkflowId) => void;
  pushed: boolean;
  onPush: () => void;
  reduce: boolean;
}) {
  const wf = workflowById[active.nbaId];
  const live = enabled[active.nbaId];
  const channels = wf.channel.split(" · ");

  return (
    <div className="flex h-full flex-col rounded-2xl hairline bg-background/40 p-5">
      {/* admin toolbar */}
      <div className="-mx-5 -mt-5 mb-4 flex items-center justify-between gap-3 border-b border-border px-5 py-2.5">
        <div className="flex min-w-0 items-center gap-1.5 text-[11px] text-muted-foreground">
          <span>Customers</span>
          <span className="text-muted-foreground/50">›</span>
          <span className="truncate font-medium text-foreground/80">{active.name}</span>
        </div>
        <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-muted-foreground">
          Open in Shopify <ArrowUpRight className="h-3 w-3" />
        </span>
      </div>

      {/* identity */}
      <div className="flex items-start gap-3">
        <Avatar name={active.name} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-display text-lg font-bold leading-tight">{active.name}</span>
            <LifecyclePill customer={active} />
          </div>
          <div className="mt-0.5 truncate text-xs text-muted-foreground">{active.email}</div>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Tag>{active.location}</Tag>
            <Tag>Since {active.since}</Tag>
            {active.sub !== "None" && <Tag>Subscriber</Tag>}
          </div>
        </div>
        <ScoreDial value={active.risk} reduce={reduce} />
      </div>

      {/* view switcher */}
      <div
        role="tablist"
        aria-label="Customer record view"
        className="mt-4 inline-flex w-full max-w-xs rounded-lg hairline bg-card/40 p-0.5"
      >
        {VIEWS.map((v) => {
          const on = v.id === view;
          return (
            <button
              key={v.id}
              role="tab"
              aria-selected={on}
              onClick={() => setView(v.id)}
              className={`flex-1 rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                on
                  ? "bg-foreground/90 text-background"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {v.label}
            </button>
          );
        })}
      </div>

      {/* body */}
      <div className="mt-5 min-h-[200px] flex-1">
        {view === "record" && <RecordBody c={active} />}
        {view === "timeline" && <TimelineBody c={active} />}
        {view === "score" && <ScoreBody c={active} reduce={reduce} />}
      </div>

      {/* next best action */}
      <div className="mt-5 rounded-xl hairline bg-card/50 p-4">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            Next best action
          </span>
          <span className="text-[10px] text-muted-foreground">via {wf.name}</span>
        </div>
        <p className="mt-2 text-sm leading-relaxed text-foreground/90">{active.nbaText}</p>

        {live ? (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <button
              onClick={onPush}
              disabled={pushed}
              className="inline-flex items-center gap-1.5 rounded-full bg-gradient-ember px-3.5 py-1.5 text-xs font-semibold text-background transition-transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:translate-y-0 motion-reduce:hover:translate-y-0"
            >
              {pushed ? (
                <>
                  <Check className="h-3.5 w-3.5" /> Queued to {channels.join(" + ")}
                </>
              ) : (
                <>
                  Push to tools <ArrowRight className="h-3.5 w-3.5" />
                </>
              )}
            </button>
            {!pushed &&
              channels.map((ch) => <SourceChip key={ch} name={ch} />)}
          </div>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <span>
              “{wf.name}” is paused — enable it to act on {active.name.split(" ")[0]}.
            </span>
            <button
              onClick={() => onEnable(active.nbaId)}
              className="rounded-full hairline bg-card/60 px-3 py-1 font-semibold text-foreground/85 transition-colors hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Enable
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

/* ============================ recovery panel ============================ */

function RecoveryPanel({
  segment,
  enabled,
  toggle,
  recoverable,
  reduce,
}: {
  segment: SegmentId;
  enabled: Enabled;
  toggle: (w: WorkflowId) => void;
  recoverable: number;
  reduce: boolean;
}) {
  const ids = segmentWorkflows[segment];
  const liveCount = ids.filter((id) => enabled[id]).length;

  return (
    <div className="flex h-full flex-col rounded-2xl hairline bg-background/40 p-5">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-ember">
          Recovery
        </span>
        <span className="text-[10px] text-muted-foreground">
          {liveCount}/{ids.length} live
        </span>
      </div>

      <div className="mt-4 space-y-2.5">
        {ids.map((id) => {
          const w = workflowById[id];
          const on = enabled[id];
          return (
            <div
              key={id}
              className={`rounded-xl hairline p-3 transition-colors ${
                on ? "bg-card/55" : "bg-card/20"
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div
                    className={`text-sm font-semibold ${on ? "text-foreground" : "text-muted-foreground"}`}
                  >
                    {w.name}
                  </div>
                  <div className="mt-0.5 text-[11px] text-muted-foreground">{w.trigger}</div>
                </div>
                <Switch
                  checked={on}
                  onCheckedChange={() => toggle(id)}
                  aria-label={`${w.name} workflow`}
                  className={SWITCH_ON}
                />
              </div>
              <div className="mt-2.5 flex items-center justify-between">
                <div className="flex flex-wrap gap-1.5">
                  {w.channel.split(" · ").map((ch) => (
                    <SourceChip key={ch} name={ch} />
                  ))}
                </div>
                <div className="text-right">
                  <div
                    className={`text-xs font-semibold tabular-nums ${on ? "text-foreground/90" : "text-muted-foreground line-through"}`}
                  >
                    {fmtUsd(w.recovered)}/mo
                  </div>
                  <div className="text-[10px] text-muted-foreground tabular-nums">
                    {w.enrolled.toLocaleString("en-US")} enrolled
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* recoverable total */}
      <div className="mt-5 rounded-xl bg-gradient-ember-soft p-4 hairline">
        <div className="text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
          Recoverable · this month
        </div>
        <AnimatedUsd
          value={recoverable}
          reduce={reduce}
          className="mt-1 block font-display text-3xl font-extrabold tabular-nums text-gradient-ember"
        />
        <div className="mt-1 text-[11px] text-muted-foreground tabular-nums">
          {fmtUsd(recoverable * 12)} / yr · expected LTV at risk
        </div>
      </div>
    </div>
  );
}

/* ============================ chrome ============================ */

function TopBar() {
  const [live, setLive] = useState(false);
  useEffect(() => setLive(true), []);
  return (
    <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
      <div className="flex items-center gap-3">
        <div className="hidden gap-1.5 sm:flex" aria-hidden>
          <span className="h-2.5 w-2.5 rounded-full bg-foreground/15" />
          <span className="h-2.5 w-2.5 rounded-full bg-foreground/15" />
          <span className="h-2.5 w-2.5 rounded-full bg-foreground/15" />
        </div>
        <div className="font-display text-sm font-bold tracking-tight">
          {STORE.name}
          <span className="ml-2 font-sans text-xs font-normal text-muted-foreground">
            Revenue OS
          </span>
        </div>
      </div>
      <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
        <span className="hidden tabular-nums sm:inline">
          {STORE.customers.toLocaleString("en-US")} customers
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className={`h-1.5 w-1.5 rounded-full bg-ember ${live ? "animate-pulse-glow" : ""}`}
          />
          rescored {STORE.lastRescore}
        </span>
      </div>
    </div>
  );
}

function SegmentTabs({
  segment,
  onSelect,
}: {
  segment: SegmentId;
  onSelect: (id: SegmentId) => void;
}) {
  const blurb = SEGMENTS.find((s) => s.id === segment)?.blurb;
  return (
    <div className="border-b border-border px-4 py-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {SEGMENTS.map((s) => {
          const on = s.id === segment;
          const count = customersInSegment(s.id).length;
          return (
            <button
              key={s.id}
              onClick={() => onSelect(s.id)}
              aria-pressed={on}
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                on
                  ? "bg-foreground/90 text-background"
                  : "hairline bg-card/40 text-muted-foreground hover:text-foreground"
              }`}
            >
              {s.label}
              <span
                className={`tabular-nums ${on ? "text-background/60" : "text-muted-foreground/70"}`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>
      {blurb && <p className="mt-2 text-xs text-muted-foreground">{blurb}</p>}
    </div>
  );
}

function SourcesRail() {
  return (
    <div className="rounded-2xl hairline bg-background/40 p-5">
      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
          Sources
        </span>
        <span className="text-[10px] text-muted-foreground">20 connected</span>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-x-2 gap-y-3">
        {consoleSources.map((s) => (
          <div key={s.name} className="flex items-center justify-center">
            <BrandLogo name={s.name} file={s.file} height={16} />
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground">
        Every order, ticket, return and send — folded into one record per customer.
      </p>
    </div>
  );
}

function CustomerRow({
  c,
  active,
  enabled,
  onSelect,
}: {
  c: Customer;
  active: boolean;
  enabled: Enabled;
  onSelect: () => void;
}) {
  const paused = !enabled[c.nbaId];
  return (
    <button
      onClick={onSelect}
      aria-current={active}
      className={`w-full rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
        active ? "hairline bg-card/70" : "hover:bg-card/40"
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-sm font-medium text-foreground">{c.name}</span>
        <span className="shrink-0 font-display text-xs font-bold tabular-nums text-foreground/80">
          {c.risk}
        </span>
      </div>
      <div className="mt-0.5 flex items-center justify-between gap-2">
        <span className="truncate text-[11px] text-muted-foreground">
          {paused ? "workflow paused" : fmtUsd(recoverableFor(c)) + " at risk"}
        </span>
        <span className="shrink-0 text-[10px] uppercase tracking-wide text-muted-foreground/70">
          {c.lifecycle}
        </span>
      </div>
    </button>
  );
}

/* ============================ root ============================ */

export function RevenueConsole() {
  const reduce = useReducedMotionSafe();
  const [segment, setSegment] = useState<SegmentId>("at-risk");
  const [customerId, setCustomerId] = useState("daniel-k");
  const [view, setView] = useState<RecordView>("record");
  const [enabled, setEnabled] = useState<Enabled>(
    () =>
      Object.fromEntries(
        Object.keys(workflowById).map((k) => [k, true]),
      ) as Enabled,
  );
  const [pushed, setPushed] = useState(false);

  const segCustomers = customersInSegment(segment);
  const active = CUSTOMERS.find((c) => c.id === customerId) ?? segCustomers[0];

  const recoverable = segCustomers
    .filter((c) => enabled[c.nbaId])
    .reduce((sum, c) => sum + recoverableFor(c), 0);

  function selectSegment(id: SegmentId) {
    setSegment(id);
    setCustomerId(customersInSegment(id)[0].id);
    setView("record");
    setPushed(false);
  }
  function selectCustomer(id: string) {
    setCustomerId(id);
    setPushed(false);
  }
  function toggle(w: WorkflowId) {
    setEnabled((e) => ({ ...e, [w]: !e[w] }));
    setPushed(false);
  }
  function enableWf(w: WorkflowId) {
    setEnabled((e) => ({ ...e, [w]: true }));
  }
  function onPush() {
    setPushed(true);
    window.setTimeout(() => setPushed(false), 2400);
  }

  const recordPanel = (
    <RecordPanel
      active={active}
      view={view}
      setView={setView}
      enabled={enabled}
      onEnable={enableWf}
      pushed={pushed}
      onPush={onPush}
      reduce={reduce}
    />
  );
  const recoveryPanel = (
    <RecoveryPanel
      segment={segment}
      enabled={enabled}
      toggle={toggle}
      recoverable={recoverable}
      reduce={reduce}
    />
  );

  return (
    <section id="console" className="relative overflow-hidden py-24 md:py-32">
      <div
        aria-hidden
        className="pointer-events-none absolute left-1/2 top-1/3 -z-10 h-[40rem] w-[60rem] max-w-[120vw] -translate-x-1/2 -translate-y-1/2 rounded-full bg-gradient-ember opacity-[0.05] blur-[150px]"
      />
      <div className="mx-auto max-w-6xl px-6">
        <RevealGroup className="max-w-3xl" stagger={0.1}>
          <RevealItem>
            <span className="text-xs font-semibold uppercase tracking-[0.25em] text-ember">
              The Console
            </span>
          </RevealItem>
          <RevealItem>
            <h2 className="mt-3 font-display text-3xl font-extrabold leading-[1.1] tracking-tight md:text-[2.75rem]">
              We unify every customer, score who’s about to churn, and{" "}
              <span className="text-gradient-ember">fire the play that wins them back.</span>
            </h2>
          </RevealItem>
        </RevealGroup>

        <Reveal className="mt-10">
          <div className="overflow-hidden rounded-3xl hairline bg-background shadow-panel glow-ember">
            <TopBar />
            <SegmentTabs segment={segment} onSelect={selectSegment} />

            {/* desktop: three-panel console */}
            <div className="hidden gap-4 p-4 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)_17rem]">
              <div className="flex flex-col gap-4">
                <SourcesRail />
                <div className="rounded-2xl hairline bg-background/40 p-3">
                  <div className="px-1 pb-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
                    Customers ·{" "}
                    {SEGMENTS.find((s) => s.id === segment)?.label}
                  </div>
                  <div className="max-h-[26rem] space-y-1 overflow-y-auto pr-0.5">
                    {segCustomers.map((c) => (
                      <CustomerRow
                        key={c.id}
                        c={c}
                        active={c.id === active.id}
                        enabled={enabled}
                        onSelect={() => selectCustomer(c.id)}
                      />
                    ))}
                  </div>
                </div>
              </div>
              {recordPanel}
              {recoveryPanel}
            </div>

            {/* mobile: deliberate single-column stack (record → customers → recovery) */}
            <div className="space-y-4 p-4 lg:hidden">
              {recordPanel}
              <div className="rounded-2xl hairline bg-background/40 p-3">
                <div className="px-1 pb-2 text-[10px] font-semibold uppercase tracking-[0.2em] text-muted-foreground">
                  Customers · {SEGMENTS.find((s) => s.id === segment)?.label}
                </div>
                <div className="flex gap-2 overflow-x-auto pb-1">
                  {segCustomers.map((c) => {
                    const on = c.id === active.id;
                    return (
                      <button
                        key={c.id}
                        onClick={() => selectCustomer(c.id)}
                        aria-current={on}
                        className={`shrink-0 rounded-xl px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                          on ? "hairline bg-card/70" : "bg-card/30"
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium">{c.name}</span>
                          <span className="font-display text-xs font-bold tabular-nums text-foreground/80">
                            {c.risk}
                          </span>
                        </div>
                        <div className="mt-0.5 text-[10px] text-muted-foreground">
                          {enabled[c.nbaId]
                            ? fmtUsd(recoverableFor(c)) + " at risk"
                            : "paused"}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
              {recoveryPanel}
            </div>
          </div>
        </Reveal>
      </div>
    </section>
  );
}

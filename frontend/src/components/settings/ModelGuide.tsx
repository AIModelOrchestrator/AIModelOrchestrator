"use client";

import { useMemo, useState } from "react";
import type { ModelRef, RegistryModel } from "@/lib/api";
import { int, providerName } from "@/lib/format";
import { ACCESS_LABEL, accessOf, applyFilters, type Filters, keyOfModel, NO_FILTERS, sortFreeFirst, suggestSetup } from "@/lib/modelInsights";
import { Button, cx, inputClass, Notice } from "../ui";

const PAGE = 12;
const SIZE_LABEL = { small: "Small", medium: "Medium", large: "Large", unknown: "Size unknown" } as const;

function Badge({ tone, children, title }: { tone: "ok" | "warn" | "neutral" | "err"; children: React.ReactNode; title?: string }) {
  return (
    <span title={title} className={cx("rounded-control px-1.5 py-0.5 text-xs",
      tone === "ok" && "bg-ok-bg text-ok", tone === "warn" && "bg-warn-bg text-warn", tone === "err" && "bg-err-bg text-err",
      tone === "neutral" && "bg-surface-2 text-ink-2")}>{children}</span>
  );
}

const ctx = (n: number | null) => (n == null ? null : n >= 1_000_000 ? `${+(n / 1_000_000).toFixed(1)}M tokens context` : `${Math.round(n / 1000)}K tokens context`);

function ModelCard({ m, inCheap, isStrong, onCheap, onStrong }: {
  m: RegistryModel; inCheap: boolean; isStrong: boolean; onCheap: () => void; onStrong: () => void;
}) {
  const a = accessOf(m);
  const facts = [
    providerName(m.provider), m.family && m.family !== providerName(m.provider) ? m.family : null, m.parameters_b ? `about ${m.parameters_b}B parameters` : null, ctx(m.context_window),
    m.images === "yes" ? "reads images" : m.images === "no" ? "no images" : null,
    m.price ? `price you entered: $${m.price.input_per_mtok} in / $${m.price.output_per_mtok} out per million tokens` : null,
  ].filter(Boolean);
  return (
    <li className="rounded-block border border-line p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[13px] [overflow-wrap:anywhere]">{m.model_id}</span>
        <Badge tone={a === "free" ? "ok" : a === "paid" ? "neutral" : "warn"} title={m.access_note}>{ACCESS_LABEL[a]}</Badge>
        <Badge tone="neutral" title="Worked out from the model name, not from a test">{SIZE_LABEL[m.size_class ?? "unknown"]}</Badge>
        {m.likely_reasoning && <Badge tone="warn" title="Models like this think before answering and need a larger answer limit">Thinks at length</Badge>}
      </div>
      <p className="mt-1 text-xs text-ink-2">{facts.join(" · ")}</p>
      {m.access_note && <p className="mt-0.5 text-xs text-ink-3">{m.access_note}</p>}
      {m.note && <p className="mt-0.5 text-xs text-warn">{m.note}</p>}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="secondary" className="h-8" disabled={inCheap} onClick={onCheap}>{inCheap ? "In cheap tier" : "Add to cheap tier"}</Button>
        <Button variant="secondary" className="h-8" disabled={isStrong} onClick={onStrong}>{isStrong ? "Escalation model" : "Use for escalation"}</Button>
      </div>
    </li>
  );
}

/**
 * Browse, filter and compare the models the person's keys can reach before choosing tiers.
 * Facts shown come from names and provider information; they are hints, not measured quality.
 */
export function ModelGuide({ models, preferred, cheap, strong, onCheap, onStrong, onApply }: {
  models: RegistryModel[]; preferred: string[]; cheap: ModelRef[]; strong: ModelRef | null;
  onCheap: (v: ModelRef[]) => void; onStrong: (v: ModelRef | null) => void; onApply: (cheap: ModelRef[], strong: ModelRef | null) => void;
}) {
  const [f, setF] = useState<Filters>(NO_FILTERS);
  const [shown, setShown] = useState(PAGE);
  const [notes, setNotes] = useState<string[] | null>(null);
  const providers = useMemo(() => [...new Set(models.map((m) => m.provider))], [models]);
  const sorted = useMemo(() => sortFreeFirst(models, preferred), [models, preferred]);
  const list = useMemo(() => applyFilters(sorted, f), [sorted, f]);
  const set = (patch: Partial<Filters>) => { setF({ ...f, ...patch }); setShown(PAGE); };
  const freeCount = models.filter((m) => accessOf(m) === "free").length;

  function suggest() {
    const s = suggestSetup(models, preferred);
    onApply(s.cheap, s.strong);
    setNotes([
      s.cheap.length ? `Cheap tier: ${s.cheap.map((c) => c.model_id).join(", ")}.` : "No cheap models could be suggested.",
      s.strong ? `Escalation model: ${s.strong.model_id}.` : "No escalation model suggested.",
      "Chosen from names and provider information, not from tests of quality. Review them, then save.",
      ...s.notes,
    ]);
  }

  return (
    <div className="space-y-4 rounded-block border border-line p-4">
      <div>
        <h3 className="text-sm font-medium">Find and compare models</h3>
        <p className="mt-1 text-xs text-ink-2">
          {int(models.length)} models are available with your keys ({int(freeCount)} free). Free models are listed first.
          Sizes and “thinks at length” come from the model name, and “free tier” comes from third-party pages that may be out of date, so treat them as hints.
        </p>
      </div>

      <details className="rounded-control bg-surface px-3 py-2 text-sm">
        <summary className="cursor-pointer font-medium">How to choose the cheap tier and the escalation model</summary>
        <ul className="mt-2 list-disc space-y-1.5 pl-5 text-ink-2">
          <li><span className="text-ink">Cheap tier:</span> two or three small or medium models. Prefer free ones, and models from different makers, because models from the same family tend to make the same mistakes and then agree when they are wrong.</li>
          <li><span className="text-ink">Escalation model:</span> the strongest model you can use. It is only asked when the cheap models disagree, so it can be bigger and costlier.</li>
          <li><span className="text-ink">Keep a gap:</span> if the cheap models are already as strong as the escalation model, escalating gains nothing.</li>
          <li><span className="text-ink">Thinks at length:</span> these models can use the whole answer limit while thinking and show no answer. Raise “Maximum answer length” below for them.</li>
          <li><span className="text-ink">Free tiers have limits:</span> a long experiment can stop when a daily limit runs out.</li>
        </ul>
      </details>

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="primary" onClick={suggest} disabled={models.length === 0}>Suggest a setup</Button>
        <span className="text-xs text-ink-2">Fills the tiers below for you to review. Nothing is saved until you press Save settings.</span>
      </div>
      {notes && <Notice tone="neutral"><ul className="space-y-1">{notes.map((n) => <li key={n}>{n}</li>)}</ul></Notice>}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <input aria-label="Search models" placeholder="Search by name or maker" className={inputClass} value={f.query} onChange={(e) => set({ query: e.target.value })} />
        <select aria-label="Cost" className={inputClass} value={f.access} onChange={(e) => set({ access: e.target.value as Filters["access"] })}>
          <option value="all">Any cost</option><option value="free">Free only</option><option value="free_or_tier">Free and free tier</option><option value="paid">Paid only</option>
        </select>
        <select aria-label="Provider" className={inputClass} value={f.provider} onChange={(e) => set({ provider: e.target.value })}>
          <option value="all">All providers</option>
          {providers.map((p) => <option key={p} value={p}>{providerName(p)}</option>)}
        </select>
        <select aria-label="Size" className={inputClass} value={f.size} onChange={(e) => set({ size: e.target.value as Filters["size"] })}>
          <option value="all">Any size</option><option value="small">Small (good for the cheap tier)</option>
          <option value="medium">Medium</option><option value="large">Large (good for escalation)</option>
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.images} onChange={(e) => set({ images: e.target.checked })} />Reads images</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.hideReasoning} onChange={(e) => set({ hideReasoning: e.target.checked })} />Hide models that think at length</label>
      </div>

      <p className="text-xs text-ink-2" role="status">{int(list.length)} of {int(models.length)} models shown</p>
      {list.length === 0 ? <p className="text-sm text-ink-2">No models match these filters.</p> : (
        <ul className="space-y-2">
          {list.slice(0, shown).map((m) => (
            <ModelCard
              key={keyOfModel(m)} m={m}
              inCheap={cheap.some((c) => keyOfModel(c) === keyOfModel(m))}
              isStrong={!!strong && keyOfModel(strong) === keyOfModel(m)}
              onCheap={() => onCheap([...cheap, { provider: m.provider, model_id: m.model_id }])}
              onStrong={() => onStrong({ provider: m.provider, model_id: m.model_id })}
            />
          ))}
        </ul>
      )}
      {list.length > shown && <Button variant="ghost" onClick={() => setShown(shown + PAGE)}>Show {Math.min(PAGE, list.length - shown)} more</Button>}
    </div>
  );
}

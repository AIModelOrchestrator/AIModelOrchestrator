import type { ModelRef, RegistryModel } from "./api";

export type Access = NonNullable<RegistryModel["access"]>;

export const ACCESS_LABEL: Record<Access, string> = {
  free: "Free",
  free_tier: "Free tier, with limits",
  unknown: "Cost unknown",
  paid: "Paid",
};
const ACCESS_RANK: Record<Access, number> = { free: 0, free_tier: 1, unknown: 2, paid: 3 };

export const accessOf = (m: RegistryModel): Access => m.access ?? "unknown";
export const keyOfModel = (m: ModelRef) => `${m.provider}:${m.model_id}`;

/** Free models first, then free tier, unknown and paid. Inside a group, preferred providers first, then bigger models. */
export function sortFreeFirst(models: RegistryModel[], preferred: string[] = []): RegistryModel[] {
  const rank = (p: string) => { const i = preferred.indexOf(p); return i < 0 ? 999 : i; };
  return [...models].sort((a, b) =>
    ACCESS_RANK[accessOf(a)] - ACCESS_RANK[accessOf(b)]
    || rank(a.provider) - rank(b.provider)
    || a.provider.localeCompare(b.provider)
    || (b.parameters_b ?? 0) - (a.parameters_b ?? 0)
    || a.model_id.localeCompare(b.model_id));
}

export type Filters = {
  query: string;
  access: "all" | "free" | "free_or_tier" | "paid";
  provider: string;
  size: "all" | "small" | "medium" | "large";
  images: boolean;
  hideReasoning: boolean;
};
export const NO_FILTERS: Filters = { query: "", access: "all", provider: "all", size: "all", images: false, hideReasoning: false };

export function applyFilters(models: RegistryModel[], f: Filters): RegistryModel[] {
  const q = f.query.trim().toLowerCase();
  return models.filter((m) => {
    const a = accessOf(m);
    if (q && !`${m.provider} ${m.model_id} ${m.family ?? ""}`.toLowerCase().includes(q)) return false;
    if (f.access === "free" && a !== "free") return false;
    if (f.access === "free_or_tier" && a !== "free" && a !== "free_tier") return false;
    if (f.access === "paid" && a !== "paid") return false;
    if (f.provider !== "all" && m.provider !== f.provider) return false;
    if (f.size !== "all" && (m.size_class ?? "unknown") !== f.size) return false;
    if (f.images && m.images !== "yes") return false;
    if (f.hideReasoning && m.likely_reasoning) return false;
    return true;
  });
}

export type Suggestion = { cheap: ModelRef[]; strong: ModelRef | null; notes: string[] };

/**
 * A starting point, not a recommendation of quality. Cheap tier: up to `n` small or medium, free or free-tier models from
 * different families (so their mistakes are less alike), avoiding models that likely reason at length. Escalation: the largest
 * model by name, free if possible. All of it comes from names, so the person should check the result.
 */
export function suggestSetup(models: RegistryModel[], preferred: string[] = [], n = 3): Suggestion {
  const notes: string[] = [];
  const usable = (m: RegistryModel) => !m.note;
  const sorted = sortFreeFirst(models.filter(usable), preferred);
  const free = (m: RegistryModel) => accessOf(m) === "free" || accessOf(m) === "free_tier";
  const strongPool = sorted.filter((m) => m.size_class === "large");
  const strong = strongPool.find(free) ?? strongPool[0] ?? null;
  if (!strong) notes.push("No model that looks large was found, so no escalation model was suggested. Pick the strongest one you have.");

  const pick = (allowReasoning: boolean) => {
    const out: RegistryModel[] = [];
    const seen = new Set<string>();
    for (const m of sorted) {
      if (out.length >= n) break;
      if (strong && keyOfModel(m) === keyOfModel(strong)) continue;
      if (m.suggested_role !== "cheap" || !free(m)) continue;
      if (!allowReasoning && m.likely_reasoning) continue;
      const fam = (m.family ?? m.model_id).split(" ")[0]; // same maker (Google Gemini and Gemma) counts as one
      if (seen.has(fam)) continue;
      seen.add(fam);
      out.push(m);
    }
    return out;
  };
  let cheap = pick(false);
  if (cheap.length < 2) {
    cheap = pick(true);
    if (cheap.some((m) => m.likely_reasoning)) notes.push("Some suggested models probably think at length. Raise “Maximum answer length” in Orchestration so they do not run out of tokens.");
  }
  if (cheap.length < 2) notes.push("Fewer than two free small models from different families were found. Add another provider key for a better cheap tier.");
  if (cheap.some((m) => accessOf(m) === "free_tier")) notes.push("Free tiers have daily limits. Large experiments may stop early.");
  return { cheap: cheap.map(({ provider, model_id }) => ({ provider, model_id })), strong: strong && { provider: strong.provider, model_id: strong.model_id }, notes };
}

import { describe, expect, it } from "vitest";
import type { RegistryModel } from "../api";
import { applyFilters, NO_FILTERS, sortFreeFirst, suggestSetup } from "../modelInsights";

const mk = (provider: string, model_id: string, o: Partial<RegistryModel> = {}): RegistryModel => ({
  provider, model_id, display_name: model_id, tier: "unassigned", is_local: false, context_window: null, price: null, ...o,
});

const models = [
  mk("openai", "gpt-5", { access: "paid", size_class: "large", suggested_role: "strong", family: "OpenAI GPT", parameters_b: null }),
  mk("groq", "openai/gpt-oss-120b", { access: "free_tier", size_class: "large", suggested_role: "strong", family: "OpenAI open", parameters_b: 120, likely_reasoning: true }),
  mk("groq", "openai/gpt-oss-20b", { access: "free_tier", size_class: "small", suggested_role: "cheap", family: "OpenAI open", parameters_b: 20, likely_reasoning: true }),
  mk("gemini", "gemini-3.5-flash-lite", { access: "free_tier", size_class: "small", suggested_role: "cheap", family: "Google Gemini" }),
  mk("openrouter", "google/gemma-4-26b-a4b-it:free", { access: "free", size_class: "small", suggested_role: "cheap", family: "Google Gemma", parameters_b: 26, images: "yes" }),
  mk("ollama_cloud", "ministral-3:8b-cloud", { access: "free_tier", size_class: "small", suggested_role: "cheap", family: "Mistral", parameters_b: 8 }),
  mk("groq", "llama-3.3-70b-versatile", { access: "free_tier", size_class: "medium", suggested_role: "cheap", family: "Meta Llama", note: "Reported shut down" }),
];

describe("sortFreeFirst", () => {
  it("puts free before free-tier before paid", () => {
    const order = sortFreeFirst(models).map((m) => m.access);
    expect(order[0]).toBe("free");
    expect(order[order.length - 1]).toBe("paid");
  });
});

describe("applyFilters", () => {
  it("filters by access, provider, size, images and reasoning", () => {
    expect(applyFilters(models, { ...NO_FILTERS, access: "free" })).toHaveLength(1);
    expect(applyFilters(models, { ...NO_FILTERS, access: "paid" }).map((m) => m.provider)).toEqual(["openai"]);
    expect(applyFilters(models, { ...NO_FILTERS, provider: "groq" })).toHaveLength(3);
    expect(applyFilters(models, { ...NO_FILTERS, size: "large" })).toHaveLength(2);
    expect(applyFilters(models, { ...NO_FILTERS, images: true })).toHaveLength(1);
    expect(applyFilters(models, { ...NO_FILTERS, provider: "groq", hideReasoning: true }).map((m) => m.model_id)).toEqual(["llama-3.3-70b-versatile"]);
    expect(applyFilters(models, { ...NO_FILTERS, query: "GEMMA" })).toHaveLength(1);
  });
});

describe("suggestSetup", () => {
  it("picks cheap models from different makers and a large strong model", () => {
    const s = suggestSetup(models);
    expect(s.strong?.model_id).toBe("openai/gpt-oss-120b"); // free tier beats paid
    const fams = s.cheap.map((c) => models.find((m) => m.model_id === c.model_id)?.family?.split(" ")[0]);
    expect(new Set(fams).size).toBe(fams.length);
    expect(s.cheap.some((c) => c.model_id === "openai/gpt-oss-20b")).toBe(false); // reasoning models avoided when possible
    expect(s.cheap.some((c) => c.model_id === "llama-3.3-70b-versatile")).toBe(false); // flagged models skipped
    expect(s.cheap.length).toBeGreaterThanOrEqual(2);
  });

  it("says so when nothing suitable exists", () => {
    const s = suggestSetup([mk("openai", "gpt-5", { access: "paid", size_class: "unknown" })]);
    expect(s.strong).toBeNull();
    expect(s.notes.length).toBeGreaterThan(0);
  });
});

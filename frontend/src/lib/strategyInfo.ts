/** Plain-language description of each orchestration mode, shown under the mode picker. */
export const STRATEGY_INFO: Record<string, { summary: string; cost: string }> = {
  direct: {
    summary: "You pick one model and it answers. Nothing else runs.",
    cost: "1 call",
  },
  auto_router: {
    summary: "A rule-based router reads your message and sends it to one model: a cheap one for simple questions, the strong one for hard ones.",
    cost: "1 call",
  },
  unanimous_deo: {
    summary: "All cheap models answer. If they all agree, that answer is used. If any disagree, the strong model answers instead.",
    cost: "Several cheap calls, plus the strong model when they disagree",
  },
  majority_deo: {
    summary: "All cheap models answer. If most of them agree, the majority answer is used. If there is no majority, the strong model answers.",
    cost: "Several cheap calls, plus the strong model on a split vote",
  },
  progressive_deo: {
    summary: "Asks the cheap models one at a time and stops as soon as enough of them agree. Only escalates to the strong model if they never do.",
    cost: "Fewest calls when models agree early",
  },
  calibrated_deo: {
    summary: "Uses a table built from labelled past results to decide when an agreement pattern is reliable enough to accept. Needs calibration data from an experiment.",
    cost: "Cheap calls, strong model only for untrusted patterns",
  },
  audit_gated_deo: {
    summary: "Needs no labels. It escalates until it has seen enough of each agreement pattern to trust it, then accepts those patterns, and randomly double-checks some accepted answers with the strong model.",
    cost: "Cheap calls, strong model while learning, plus random checks",
  },
  always_ensemble: {
    summary: "Every cheap model and the strong model all answer, and the answers are compared. The most thorough option and the most expensive.",
    cost: "All models, every time",
  },
};

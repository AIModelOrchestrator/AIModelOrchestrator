# Experiments and reproduction

## Datasets
Upload JSONL, CSV or JSON. The query column may be named `query`, `question`, `prompt`, `input` or `text`; ground truth `answer`, `gold`, `label`, `target` or `output`. Datasets are stored by sha256, and experiments record that hash. Items without ground truth are excluded from accuracy.

## Running
Choose a dataset, strategy, cheap pool, strong model, comparator, budgets (`max_model_calls`, `max_budget_usd`), seed, and item limit. Selecting several strategies runs them one after another on the same items. Results show accuracy with a Wilson interval, cost per query, escalation rate, latency, and where supported AUROC, macro precision/recall/F1 (not reported above 20 classes), and routing precision/recall. Cost shows Unavailable unless every call had a price and token counts. Latency uses only items where every call was live.

## Calibrated strategy
Build a calibration table from a labelled run, then reference it by id. Build it on data **disjoint from the evaluation set**; evaluating on the data a table was built from leaks labels and inflates results (the UI warns).

## Audit-gated strategy
Runs with an empty audit table that is learned during the run, item by item (offline default: 50 observations per pattern before trusting it). Results include the learned table. Early items escalate heavily, so use a long enough run; report that cold-start cost honestly.

## Comparing two runs
Run both strategies on the **same dataset, seed and limit**, then tick both on the Experiments page (or call `/api/compare-experiments`, or run `research/compare_exports.py` on two exported JSON files). You get the exact McNemar test on discordant items, a paired bootstrap 95% interval for the accuracy difference, and regret (items A got wrong that B got right). No correction for multiple comparisons is applied.

## Reproducing a run
1. Export JSON from the experiment page. It holds the config, seed, dataset sha256 and per-item results.
2. Upload the same dataset (the hash must match) and recreate the experiment with the same config and seed.
3. With `use_cache` on, identical requests replay from the response cache, so the replay is exact; cached items are marked and excluded from latency.
4. Without the cache, live providers may answer differently run to run even at temperature 0. Treat live reruns as statistically comparable, not identical.
5. Export CSV for spreadsheets. Cells that could be read as formulas are neutralised.

No benchmark numbers are bundled and none should be quoted from this repository: results come only from runs you perform with your own models and data.

## Risk control and the synthetic study
`app/experiments/risk_control.py::calibrate(items, alpha, delta)` takes `(pattern, loss)` pairs from a labelled calibration sample in which the strong model answered **every** query, and returns the set of agreement patterns whose cheap answer may be accepted, with `P(regret risk <= alpha) >= 1 - delta` under i.i.d. calibration and deployment. Use `label_free=True` losses (cheap answer differs from strong answer) only if no labels exist; that bound is conservative and was too strict to accept anything in the synthetic study unless `alpha` exceeds the strong model's own error rate.

`research/synthetic_study.py` (run from `backend/`) regenerates `research/synthetic_results.json` in about three minutes (`--quick` for a smoke run). It is synthetic: use it to check the statistics, never to claim anything about real models. To check the guarantee on real data, export a labelled run in which both the tier and the strong model answered every query, build `(pattern, loss)` pairs, call `calibrate`, and score the chosen set on a held-out split.

## How correctness is judged
- **Final answer matches (default).** The reply may be a full sentence or contain LaTeX; it counts as correct when its *final* answer equals the ground truth. Numbers are compared as numbers (408.0 = 408, 0.75 = 3/4, units ignored; "2 x 3 = 6" does not match 5), yes/no by the verdict in the last sentence, and words or phrases by whole-word containment ignoring case, punctuation, articles, hyphens and plurals. It is a heuristic: a reply that lists several options including the right one can pass, and an unusual phrasing of a correct answer can fail. Spot-check a sample of items before quoting accuracy. See `app/experiments/grading.py` and `tests/test_grading.py`.
- **Canonical answers match (strict).** The whole reply, normalised, must equal the ground truth. Only sensible with the answer format set to number/label/option, or when models reply with just the answer.
- **Token F1.** Word overlap with the ground truth, above a threshold.
- **Ask models to reply with only the final answer** (on by default). Verbose replies also make cheap models look like they disagree, which makes every strategy escalate.

## Rate limits on free keys
"provider: rate limited" on an item means the provider refused the request after retries; the item has no answer and no correctness, and is counted as failed, not wrong. For free tiers, set concurrency to 1, run fewer items per run, or split the run across providers, then rerun.

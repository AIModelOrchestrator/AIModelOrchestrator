"""Build eval CSVs (id,query,answer,category,difficulty) from public benchmarks on GitHub.

Sources (answers are the benchmarks' own gold labels, nothing is generated):
  GSM8K test      https://github.com/openai/grade-school-math      (MIT)
  BIG-Bench Hard  https://github.com/suzgunmirac/BIG-Bench-Hard    (MIT)
  AQuA-RAT test   https://github.com/google-deepmind/AQuA          (Apache-2.0)
Run from anywhere with network access:  python build_benchmark_datasets.py OUT_DIR
Sampling is seeded, so the same files are produced every time.
"""
import csv, json, random, re, sys, urllib.request
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
RAW = "https://raw.githubusercontent.com"
rng = random.Random(2026)


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode("utf-8")


def write(name, rows):
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "query", "answer", "category", "difficulty"])
        w.writerows(rows)
    print(name, len(rows))


# 1. GSM8K: grade-school multi-step word problems, numeric answer
items = [json.loads(l) for l in get(f"{RAW}/openai/grade-school-math/master/grade_school_math/data/test.jsonl").splitlines()]
rng.shuffle(items)
rows = []
for i, it in enumerate(items[:300], 1):
    ans = it["answer"].split("####")[-1].strip().replace(",", "")
    rows.append((f"gsm-{i:03d}", it["question"].strip() + " Give only the final number.", ans, "gsm8k", "medium"))
write("gsm8k_300.csv", rows)

# 2. BIG-Bench Hard: 12 reasoning tasks x 25
TASKS = {  # task -> instruction
    "date_understanding": "letter", "logical_deduction_five_objects": "letter",
    "tracking_shuffled_objects_five_objects": "letter", "penguins_in_a_table": "letter",
    "reasoning_about_colored_objects": "letter", "disambiguation_qa": "letter",
    "web_of_lies": "Answer with only Yes or No.", "navigate": "Answer with only Yes or No.",
    "causal_judgement": "Answer with only Yes or No.", "sports_understanding": "Answer with only Yes or No.",
    "boolean_expressions": "Answer with only True or False.",
    "formal_fallacies": "Answer with only 'valid' or 'invalid'.",
}
rows, n = [], 0
for task, instr in TASKS.items():
    ex = json.loads(get(f"{RAW}/suzgunmirac/BIG-Bench-Hard/main/bbh/{task}.json"))["examples"]
    rng.shuffle(ex)
    for e in ex[:25]:
        n += 1
        gold = e["target"].strip()
        if instr == "letter":
            gold = gold.strip("()")
            q = e["input"].strip() + "\nAnswer with only the option letter."
        else:
            q = e["input"].strip() + "\n" + instr
        rows.append((f"bbh-{n:03d}", q, gold, task, "hard"))
write("bbh_mix_300.csv", rows)

# 3. AQuA-RAT test: algebra word problems, 5-way multiple choice
ex = [json.loads(l) for l in get(f"{RAW}/google-deepmind/AQuA/master/test.json").splitlines() if l.strip()]
rng.shuffle(ex)
rows = []
for i, e in enumerate(ex[:250], 1):
    q = e["question"].strip() + "\n" + "\n".join(e["options"]) + "\nAnswer with only the option letter."
    rows.append((f"aqua-{i:03d}", q, e["correct"].strip(), "aqua_rat", "hard"))
write("aqua_250.csv", rows)

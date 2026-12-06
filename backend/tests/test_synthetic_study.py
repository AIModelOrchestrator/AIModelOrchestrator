import importlib.util
from pathlib import Path


def test_quick_study_runs_and_respects_the_guarantee(tmp_path):
    path = Path(__file__).resolve().parents[2] / "research" / "synthetic_study.py"
    spec = importlib.util.spec_from_file_location("synthetic_study", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    s2 = mod.s2_guarantee(20000, [500], 20, seed=1)
    for per_n in s2.values():
        for modes in per_n.values():
            assert modes["labelled"]["violation_rate"] <= 0.25      # delta = 0.1 plus slack for 20 repeats
    s1 = mod.s1_main(2000, 1000, seed=1)
    assert set(s1) == {"cross-provider", "same-developer", "cross-provider, shared misconceptions", "weak third member"}

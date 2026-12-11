"""Lenient grading, using the real evaluation set that exposed the bug (every verbose answer was marked wrong)."""
import pytest

from app.experiments.grading import is_correct_lenient, judge

RIGHT = [  # (gold, a realistic way a chat model writes the correct answer)
    ("408", "17×24=408."), ("36", r"15 % of 240 is \(0.15 \times 240 = 36\)."), ("6", r"To solve \[ 3x + 7 = 25 \] subtract 7 to get 3x = 18, so x = 6."),
    ("2", "137 = 9 × 15 + 2, so the remainder is 2."), ("1024", r"\(2^{10} = 1024\)"), ("84", "The area is 12 × 7 = 84 square units."),
    ("3/4", "The GCD of 42 and 56 is 14. Dividing both gives 3/4."), ("3/4", r"The simplified fraction is \(\frac{3}{4}\)."),
    ("(7, 4)", "Adding the equations gives x = 7 and y = 4."), ("210", "The sum is n(n+1)/2 = 20*21/2 = 210."),
    ("1/3", "Numbers greater than 4 are 5 and 6, so the probability is 2/6 = 1/3."), ("900", "800 × 1.125 = 900"),
    ("60 km/h", "Speed = 150 / 2.5 = 60 km/h."), ("2, 3", "Factoring gives (x-2)(x-3)=0, so x = 2 or x = 3."),
    ("43", "a10 = 7 + 9×4 = 43"), ("5/14", r"$\frac{5}{8}\cdot\frac{4}{7}=\frac{5}{14}$"), ("486", "a6 = 2 * 3^5 = 486"),
    ("Central Processing Unit", "CPU stands for Central Processing Unit."), ("Stack", "A **stack** follows LIFO."),
    ("O(1)", "Accessing an element by index is O(1)."), ("GET", "The GET method."), ("Primary key", "A primary key."),
    ("Inorder traversal", "An in-order traversal returns ascending keys."), ("O(n log n)", "Merge sort is O(n log n) in the worst case."),
    ("Durability", "D stands for Durability."), ("true", "(true AND false) = false, then false OR true = true."),
    ("u appears before v", "For every edge u → v, u must appear before v in the ordering."), ("Leaf nodes", "In a B+ tree, records live in the leaf node level."),
    ("O((V + E) log V)", "The complexity is O((V + E) log V)."), ("12", "len('orchestrator') returns 12."), ("->", "Use the -> operator."),
    ("False", "bool([]) evaluates to False."), ("512", "2 ** 3 ** 2 = 2 ** 9 = 512"), ("cba", "It prints cba."),
    ("[0, 1, 4, 9]", "The expression gives [0, 1, 4, 9]."), ("[1, 2, 3]", "x becomes [1, 2, 3] and that is printed."),
    ("[1]\n[1, 2]", "First call prints [1]\nsecond call prints [1, 2]"), ("[(1, 'a'), (2, 'b')]", "It returns [(1, 'a'), (2, 'b')]."),
    ("O(n)", "Inserting at the beginning is O(n) because elements shift."), ("Yes", "Yes, all bloops are necessarily lazzies."),
    ("90 degrees", "The angle is 90°."), ("Friday", "Ten days after Tuesday is Friday."), ("25 units", "5 eggs cost 25."),
    ("5 minutes", "It takes 5 minutes."), ("9", "9 sheep remain."), ("Second place", "You are now in second place."),
    ("7", "Let n be the number: 2n + 6 = 20, so n = 7."), ("The box labeled MIXED", "Draw from the box labeled MIXED."), ("The goat", "Take the goat across first."),
]
WRONG = [
    ("408", "17 × 24 = 418."), ("6", "x = 7"), ("3/4", "The answer is 14/56 = 1/4."), ("(7, 4)", "x = 4 and y = 7"),
    ("2, 3", "The roots are 1 and 6."), ("O(1)", "It is O(n)."), ("O(n)", "It is O(n log n)."), ("Stack", "A queue."),
    ("Yes", "No, not necessarily."), ("False", "It evaluates to True."), ("1/3", "The probability is 1/2."),
    ("486", "a6 = 243"), ("Friday", "Saturday"), ("Second place", "First place."), ("The goat", "Take the wolf first."),
    ("[1, 2, 3]", "It prints [1, 2]."), ("84", "The perimeter is 38."), ("2", "The remainder is 3."),
]


@pytest.mark.parametrize("gold,pred", RIGHT)
def test_correct_verbose_answers_are_accepted(gold, pred):
    r = judge(pred, gold)
    assert r and r[0], (gold, pred, r)


@pytest.mark.parametrize("gold,pred", WRONG)
def test_wrong_answers_are_rejected(gold, pred):
    r = judge(pred, gold)
    assert r and not r[0], (gold, pred, r)


def test_nothing_to_compare_and_empty():
    assert judge(None, "5") is None and judge("5", None) is None and judge("5", " ") is None
    assert judge("   ", "5") == (False, "empty")


def test_decimal_equals_fraction_and_integer_float():
    assert judge("It is 0.75", "3/4")[0] and judge("408.0", "408")[0]


def test_runner_default_accepts_verbose_correct_answers_and_strict_mode_does_not():
    from app.experiments.runner import ExperimentConfig, is_correct
    cfg = ExperimentConfig(name="t", dataset_sha="0" * 64, strategy="direct")
    assert cfg.correctness == "lenient" and cfg.short_answers is True
    assert is_correct("17×24=408.", "408", cfg, None)
    strict = cfg.model_copy(update={"correctness": "exact"})
    assert not is_correct("17×24=408.", "408", strict, None)


@pytest.mark.parametrize("pred,gold,expected", [
    ("B", "B", True), ("(B)", "(B)", True), ("B)", "B", True), ("B. 42", "B", True),
    ("The answer is (B).", "B", True), ("Answer: B", "(B)", True), ("**Answer: C**", "C", True),
    ("A", "B", False), ("(A)", "(B)", False), ("B) because a is wrong", "A", False),
    ("The answer is A, not B", "B", False), ("A man walks into a bar", "B", False),
    ("I think the answer is (D)", "D", True), ("", "A", False),
])
def test_multiple_choice_letter(pred, gold, expected):
    assert is_correct_lenient(pred, gold) is expected

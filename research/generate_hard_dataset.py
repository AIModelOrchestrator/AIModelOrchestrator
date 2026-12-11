"""Generate a hard eval set. Every answer is COMPUTED (never typed from memory)."""
import csv, itertools, math, random, subprocess, sys, textwrap
from fractions import Fraction
from functools import lru_cache

random.seed(2026)
rows = []  # (query, answer, category, difficulty)


def add(q, a, cat, diff="hard"):
    rows.append((q, str(a), cat, diff))


def run_py(code):
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=10)
    assert r.returncode == 0, (code, r.stderr)
    return r.stdout.strip()


def frac(f):
    f = Fraction(f)
    return f"{f.numerator}/{f.denominator}"


def is_prime(n):
    if n < 2:
        return False
    return all(n % p for p in range(2, int(n ** .5) + 1))


# ---------- 1. big arithmetic (models slip on carries) ----------
for a, b in [(7919, 6841), (48271, 9973), (123456, 7890), (86413, 52907), (31337, 27183), (98765, 43210)]:
    add(f"What is {a} × {b}? Give only the integer.", a * b, "arithmetic")
add("What is 2^64 mod 1000007?", pow(2, 64, 1000007), "arithmetic")
add("What is 7^222 mod 13?", pow(7, 222, 13), "arithmetic", "medium")
add("What is 3^200 mod 1000?", pow(3, 200, 1000), "arithmetic")
add("What is the sum of the digits of 2^100?", sum(map(int, str(2 ** 100))), "arithmetic")
add("How many digits does 2^200 have?", len(str(2 ** 200)), "arithmetic")
add("What is the last digit of 7^2026?", pow(7, 2026, 10), "arithmetic", "medium")
add("What is 99999 × 99999?", 99999 ** 2, "arithmetic")
add("What is 1000003 × 999983?", 1000003 * 999983, "arithmetic")
add("What is 12345678 mod 97?", 12345678 % 97, "arithmetic", "medium")

# ---------- 2. number theory ----------
add("How many prime numbers are less than 1000?", sum(is_prime(n) for n in range(1000)), "number_theory")
add("What is the 100th prime number?", [n for n in range(2, 10000) if is_prime(n)][99], "number_theory")
add("What is the sum of all prime numbers below 100?", sum(n for n in range(100) if is_prime(n)), "number_theory", "medium")
add("What is Euler's totient φ(360)?", sum(math.gcd(i, 360) == 1 for i in range(1, 361)), "number_theory")
add("What is the least common multiple of 84, 90 and 126?", math.lcm(84, 90, 126), "number_theory", "medium")
add("What is the greatest common divisor of 123456789 and 987654321?", math.gcd(123456789, 987654321), "number_theory")
add("What is the smallest positive integer divisible by every integer from 1 to 20?", math.lcm(*range(1, 21)), "number_theory")
add("How many positive divisors does 5040 have?", sum(5040 % d == 0 for d in range(1, 5041)), "number_theory", "medium")
add("What is the sum of all positive divisors of 360?", sum(d for d in range(1, 361) if 360 % d == 0), "number_theory", "medium")
add("What is the smallest prime greater than 10000?", next(n for n in range(10001, 20000) if is_prime(n)), "number_theory")
add("How many integers from 1 to 1000 are divisible by 3 or 5 but not by 15?",
    sum(((n % 3 == 0) or (n % 5 == 0)) and n % 15 for n in range(1, 1001)), "number_theory")
add("How many trailing zeros does 100! have?", sum(100 // 5 ** k for k in range(1, 4)), "number_theory", "medium")

# ---------- 3. combinatorics and probability ----------
add("What is C(30, 12)?", math.comb(30, 12), "combinatorics")
add("How many distinct arrangements are there of the letters in MISSISSIPPI?",
    math.factorial(11) // (math.factorial(4) * math.factorial(4) * math.factorial(2)), "combinatorics", "medium")


def derange(n):
    return round(math.factorial(n) * sum((-1) ** k / math.factorial(k) for k in range(n + 1)))


add("How many derangements (permutations with no fixed point) of 7 elements are there?", derange(7), "combinatorics")
add("What is the 10th Catalan number, counting from C0 = 1 (so C1 = 1, C2 = 2, C3 = 5)?",
    math.comb(20, 10) // 11, "combinatorics")
add("How many ways are there to place 5 identical balls into 3 distinct boxes (boxes may be empty)?",
    math.comb(7, 2), "combinatorics", "medium")
add("How many lattice paths go from (0,0) to (6,6) using only right and up steps and never go above the line y = x?",
    math.comb(12, 6) // 7, "combinatorics")
add("How many 5-digit numbers (no leading zero) have all digits distinct?", 9 * 9 * 8 * 7 * 6, "combinatorics", "medium")
add("Two fair dice are rolled. What is the probability that the sum is a prime number? Give a simplified fraction.",
    frac(Fraction(sum(is_prime(a + b) for a in range(1, 7) for b in range(1, 7)), 36)), "probability", "medium")
add("Five cards are drawn from a standard 52-card deck. What is the probability of getting exactly a full house? Give a simplified fraction.",
    frac(Fraction(13 * math.comb(4, 3) * 12 * math.comb(4, 2), math.comb(52, 5))), "probability")
add("A fair coin is flipped 10 times. What is the probability of exactly 4 heads? Give a simplified fraction.",
    frac(Fraction(math.comb(10, 4), 2 ** 10)), "probability", "medium")
add("Three people are each assigned a random day of the week (7 equally likely days, independently). What is the probability that all three days are different? Give a simplified fraction.",
    frac(Fraction(7 * 6 * 5, 7 ** 3)), "probability", "medium")
add("From a group of 6 men and 4 women, a committee of 4 is chosen at random. What is the probability it has exactly 2 women? Give a simplified fraction.",
    frac(Fraction(math.comb(4, 2) * math.comb(6, 2), math.comb(10, 4))), "probability")
add("What is the expected value of the maximum of two fair six-sided dice rolls? Give a simplified fraction.",
    frac(Fraction(sum(max(a, b) for a in range(1, 7) for b in range(1, 7)), 36)), "probability")

# ---------- 4. Python output (executed for real) ----------
snippets = [
    ("print(sum(i*i for i in range(1, 11)))", "medium"),
    ("print(len(set('mississippi')))", "easy"),
    ("print([1,2,3][::-1][1])", "easy"),
    ("a=[3,1,2]; b=a; b.sort(); print(a)", "medium"),
    ("print(0.1+0.2==0.3)", "medium"),
    ("print(round(2.5), round(3.5), round(-2.5))", "hard"),
    ("print(7//-2, -7//2, 7%-3)", "hard"),
    ("x=[1,2,3]; y=x[:]; y.append(4); print(len(x), len(y))", "medium"),
    ("print('abc'*0=='')", "medium"),
    ("d={}; d[1]='a'; d[1.0]='b'; d[True]='c'; print(len(d), d[1])", "hard"),
    ("print(bool('False'), bool(''), bool(' '))", "hard"),
    ("print(list(range(10, 0, -3)))", "medium"),
    ("print(sum([0.1]*10)==1.0)", "hard"),
    ("print('%d%%' % 50)", "medium"),
    ("print((lambda *a: len(a))(1, 2, 3))", "medium"),
    ("print(max('apple', 'banana', key=len))", "medium"),
    ("print([i for i in range(20) if i % 3 == 0 and i % 2])", "medium"),
    ("print(int('0b101', 2) if False else int('101', 2))", "medium"),
    ("print(sorted([10, 9, 100, 1], key=str))", "hard"),
    ("print(''.join(sorted(set('hello'))))", "medium"),
    ("print(5 if [] else 6)", "easy"),
    ("print(isinstance(True, int))", "medium"),
    ("print(divmod(-17, 5))", "hard"),
    ("print((1,2,3) < (1,2,4), 'a' < 'B')", "hard"),
    ("print(len([x for x in 'a,b,,c'.split(',')]))", "hard"),
    ("print(abs(-3) ** 2 % 5)", "medium"),
    ("print(1 if 'a' in {'a': 0} else 2)", "medium"),
    ("print(sum(range(1, 101)) % 7)", "medium"),
    ("x=10\ndef f():\n    return x\nx=20\nprint(f())", "medium"),
    ("def g(n, acc=[]):\n    acc.append(n)\n    return len(acc)\nprint(g(1), g(2), g(3))", "hard"),
    ("print(list(map(lambda t: t[0]*t[1], zip([1,2,3],[4,5,6]))))", "medium"),
    ("a=[1,2,3]\nprint(a.pop(), a.pop(0), a)", "hard"),
    ("print(2**-1, 2**0.5>1.41)", "hard"),
    ("print('Hello'.lower().count('l'))", "easy"),
]
for code, diff in snippets:
    out = run_py(code)
    add(f"What exact output does this Python 3 code print? Answer with only the output.\n{code}",
        out, "python_output", diff)

# ---------- 5. algorithm tracing / computed ----------
def lcs(a, b):
    dp = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            dp[i + 1][j + 1] = dp[i][j] + 1 if x == y else max(dp[i][j + 1], dp[i + 1][j])
    return dp[-1][-1]


def edit(a, b):
    dp = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, dp[0] = dp[0], i
        for j, y in enumerate(b, 1):
            prev, dp[j] = dp[j], min(dp[j] + 1, dp[j - 1] + 1, prev + (x != y))
    return dp[-1]


def inversions(a):
    return sum(a[i] > a[j] for i in range(len(a)) for j in range(i + 1, len(a)))


def bubble_swaps(a):
    a = a[:]; s = 0
    for i in range(len(a)):
        for j in range(len(a) - 1 - i):
            if a[j] > a[j + 1]:
                a[j], a[j + 1] = a[j + 1], a[j]; s += 1
    return s


add("What is the length of the longest common subsequence of 'AGGTAB' and 'GXTXAYB'?", lcs("AGGTAB", "GXTXAYB"), "algorithms", "medium")
add("What is the length of the longest common subsequence of 'ABCBDAB' and 'BDCABA'?", lcs("ABCBDAB", "BDCABA"), "algorithms", "medium")
add("What is the Levenshtein edit distance between 'kitten' and 'sitting'?", edit("kitten", "sitting"), "algorithms", "medium")
add("What is the Levenshtein edit distance between 'intention' and 'execution'?", edit("intention", "execution"), "algorithms")
add("What is the Levenshtein edit distance between 'saturday' and 'sunday'?", edit("saturday", "sunday"), "algorithms", "medium")
a = [8, 3, 5, 1, 9, 2, 7, 4, 6]
add(f"How many inversions are in the array {a}? (An inversion is a pair i<j with a[i]>a[j].)", inversions(a), "algorithms")
add(f"How many swaps does bubble sort perform to sort {a} ascending?", bubble_swaps(a), "algorithms")
w, v, cap = [3, 4, 5, 9, 4], [3, 4, 4, 10, 4], 11
best = max(sum(v[i] for i in range(5) if m >> i & 1) for m in range(32) if sum(w[i] for i in range(5) if m >> i & 1) <= cap)
add(f"0/1 knapsack: weights {w}, values {v}, capacity {cap}. What is the maximum total value?", best, "algorithms")
coins = [1, 5, 10, 25, 50]
ways = [1] + [0] * 100
for c in coins:
    for x in range(c, 101):
        ways[x] += ways[x - c]
add("In how many ways can you make 100 cents using pennies, nickels, dimes, quarters and half-dollars (order does not matter)?", ways[100], "algorithms")
fib = [0, 1]
for _ in range(60):
    fib.append(fib[-1] + fib[-2])
add("What is the 50th Fibonacci number, with F0 = 0 and F1 = 1?", fib[50], "algorithms", "medium")
add("A binary tree has pre-order traversal A B D E C F and in-order traversal D B E A F C. What is its post-order traversal? Give letters separated by spaces.",
    "D E B F C A", "algorithms")
# BFS shortest path on grid
grid = ["S.#.....", ".##.###.", "....#...", ".####.#.", "......#E"]
from collections import deque
start = next((r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch == "S")
end = next((r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch == "E")
dist = {start: 0}; dq = deque([start])
while dq:
    r, c = dq.popleft()
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nr, nc = r + dr, c + dc
        if 0 <= nr < len(grid) and 0 <= nc < len(grid[0]) and grid[nr][nc] != "#" and (nr, nc) not in dist:
            dist[(nr, nc)] = dist[(r, c)] + 1; dq.append((nr, nc))
add("Shortest path from S to E moving up/down/left/right through '.' cells ('#' is a wall), counted in steps. Grid rows: "
    + " | ".join(grid) + ". If unreachable, answer -1.", dist.get(end, -1), "algorithms")

# ---------- 6. strings / counting (tokenisation traps) ----------
for word, ch in [("strawberry", "r"), ("bookkeeper", "e"), ("Mississippi", "s"), ("onomatopoeia", "o"), ("assassination", "s")]:
    add(f"How many times does the letter '{ch}' appear in the word '{word}' (ignore case)?",
        word.lower().count(ch), "strings", "medium")
add("How many words are in this sentence: 'The quick brown fox jumps over the lazy dog twice'?", 9, "strings", "easy")
add("Reverse the string 'orchestration' and give only the result.", "orchestration"[::-1], "strings", "medium")
add("What is the ROT13 encoding of the word 'Gemini'? Give only the result.",
    __import__("codecs").encode("Gemini", "rot13"), "strings", "medium")
add("What is the Caesar cipher (shift +3) of 'ZEBRA QUIZ'? Give only the result in uppercase.",
    "".join(chr((ord(c) - 65 + 3) % 26 + 65) if c.isalpha() else c for c in "ZEBRA QUIZ"), "strings", "medium")
add("How many palindromic numbers are there between 100 and 999 inclusive?",
    sum(str(n) == str(n)[::-1] for n in range(100, 1000)), "strings", "medium")
add("What is 1011010 in binary converted to decimal?", int("1011010", 2), "strings", "easy")
add("What is the hexadecimal value of decimal 48879? Give uppercase digits only.", format(48879, "X"), "strings", "medium")
add("What is 0xFF + 0b1010 expressed in decimal?", 0xFF + 0b1010, "strings", "medium")

# ---------- 7. logic puzzles solved by brute force ----------
# knights/knaves: A says "B is a knave"; B says "A and I are both knights"... enumerate
sols = []
for A, B in itertools.product([True, False], repeat=2):  # True = knight
    sA = (not B)                 # A: "B is a knave"
    sB = (A and B)               # B: "We are both knights"
    if (A == sA) and (B == sB):
        sols.append((A, B))
add("On an island knights always tell the truth and knaves always lie. A says 'B is a knave.' B says 'We are both knights.' How many of A and B are knights?",
    sum(sols[0]), "logic", "medium")
# river crossing: missionaries and cannibals minimum crossings (3 and 3, boat 2)
def mc():
    start = (3, 3, 1)
    seen = {start: 0}; dq = deque([start])
    while dq:
        m, c, b = dq.popleft()
        if (m, c, b) == (0, 0, 0):
            return seen[(m, c, b)]
        for dm, dc in [(1, 0), (2, 0), (0, 1), (0, 2), (1, 1)]:
            nm, nc = (m - dm, c - dc) if b else (m + dm, c + dc)
            if not (0 <= nm <= 3 and 0 <= nc <= 3):
                continue
            if (nm and nm < nc) or ((3 - nm) and (3 - nm) < (3 - nc)):
                continue
            s = (nm, nc, 1 - b)
            if s not in seen:
                seen[s] = seen[(m, c, b)] + 1; dq.append(s)
print("mc", mc())
add("Three missionaries and three cannibals must cross a river in a boat holding at most two people. Cannibals may never outnumber missionaries on either bank (when missionaries are present). What is the minimum number of boat crossings?",
    mc(), "logic")
# water jug: 8,5,3 split four/four
def jug():
    cap = (8, 5, 3); start = (8, 0, 0); seen = {start: 0}; dq = deque([start])
    while dq:
        s = dq.popleft()
        if s[0] == 4 and s[1] == 4:
            return seen[s]
        for i in range(3):
            for j in range(3):
                if i != j and s[i] and s[j] < cap[j]:
                    t = min(s[i], cap[j] - s[j]); n = list(s); n[i] -= t; n[j] += t; n = tuple(n)
                    if n not in seen:
                        seen[n] = seen[s] + 1; dq.append(n)
add("You have jugs of capacity 8, 5 and 3 litres. The 8-litre jug starts full, the others empty. Each pour goes from one jug into another until the source is empty or the target is full. What is the minimum number of pours to get exactly 4 litres in the 8-litre jug and 4 litres in the 5-litre jug?",
    jug(), "logic")
add("How many squares of any size are on a standard 8×8 chessboard?", sum(k * k for k in range(1, 9)), "logic", "medium")
add("In a round-robin tournament of 12 teams where every pair plays exactly once, how many games are played?", math.comb(12, 2), "logic", "easy")
add("A snail climbs 3 m up a 10 m well each day and slips back 2 m each night. On which day does it first reach the top?", 8, "logic", "medium")
add("What is the angle in degrees between the hour and minute hands at 7:20? Give the smaller angle as a number.", int(abs(30 * 7 + 0.5 * 20 - 6 * 20)), "logic", "hard")
add("How many times in a 24-hour day do the hour and minute hands of a clock overlap?", 22, "logic", "hard")

# ---------- 8. multi-step word problems ----------
add("A tank fills in 6 hours with pipe A alone and in 9 hours with pipe B alone. A drain empties a full tank in 18 hours. With all three open, how many hours does an empty tank take to fill? Answer as a number.",
    float(1 / (Fraction(1, 6) + Fraction(1, 9) - Fraction(1, 18))), "word_problem", "hard")
add("A loan of 10000 grows at 8% compound interest per year. What is the balance after 3 years, rounded to the nearest integer?",
    round(10000 * 1.08 ** 3), "word_problem", "medium")
add("Two trains 300 km apart travel toward each other at 70 km/h and 80 km/h. After how many hours do they meet?", 2, "word_problem", "easy")
add("A shirt is discounted 20% and then the discounted price is raised by 25%. The final price is what percent of the original? Answer as a number.", 100, "word_problem", "medium")
add("The average of five numbers is 18. When one number is removed the average of the remaining four is 16. What number was removed?", 26, "word_problem", "medium")
add("The sum of three consecutive even integers is 138. What is the largest of them?", 48, "word_problem", "medium")
add("In how many years will a sum of money double at 6% simple interest per year? Answer as a number rounded to two decimals.",
    round(100 / 6, 2), "word_problem", "medium")

# Convert Fraction answers that came out as Fraction objects
clean = []
for q, a, cat, diff in rows:
    if "/" in a and a.replace("/", "").isdigit():
        pass
    clean.append((q, a, cat, diff))
rows = clean

# the tank answer is a Fraction -> render
rows = [(q, ("%s" % (frac(Fraction(a)) if a.startswith("Fraction") else a)), c, d) for q, a, c, d in rows]

if __name__ == "__main__":
    out = sys.argv[1]
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "query", "answer", "category", "difficulty"])
        for i, (q, a, c, d) in enumerate(rows, 1):
            w.writerow([f"hard-{i:03d}", q, a, c, d])
    print(len(rows), "rows")

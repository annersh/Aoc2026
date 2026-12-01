from collections import Counter
import math


# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"


def solve(data):
    counts = Counter(data)
    return math.prod(int(v) for v, c in counts.most_common()[::-1][:3])

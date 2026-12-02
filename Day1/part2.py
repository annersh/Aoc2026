from collections import Counter
import math

INPUT = "lines"

def solve(data):
    counts = Counter(data)
    return math.prod(int(v) for v, c in counts.most_common()[::-1][:3])

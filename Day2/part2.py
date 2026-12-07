# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"

COLORS = "roygbv"
INDEX = {c: i for i, c in enumerate(COLORS)}
GREEDY_ORDER = "rvbgyo"  # backwards around the cycle, starting from red

def distance(frm, to):
    return (INDEX[to] - INDEX[frm]) % 6 or 6

def solve(data):
    program = "".join(data).strip()
    program = sorted(program, key=GREEDY_ORDER.index)
    pos = "r"
    total = 0
    for target in program:
        total += distance(pos, target)
        pos = target
    return total
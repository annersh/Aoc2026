# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "text"

COLORS = "roygbv"
INDEX = {c: i for i, c in enumerate(COLORS)}  # O(1) lookup

def distance(frm, to):
    return (INDEX[to] - INDEX[frm]) % 6 or 6  # 0 means "same color", i.e. a full lap

def solve(data):
    pos = "r"
    total = 0
    for target in data.strip():
        total += distance(pos, target)
        pos = target
    return total
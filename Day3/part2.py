from itertools import combinations
# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"


def solve(data):
    coordinates = []
    for i,line in enumerate(data):
       square_positions = [i for i, ch in enumerate(line) if ch == "#"]
       for pos in square_positions:
          coordinates.append((i,pos))

    return count_squares(coordinates)

def count_squares(points):
  point_set = set(points)
  square_count = 0

  # alle unike
  for (x1, y1), (x2, y2) in combinations(point_set, 2):
    dx = x2 - x1
    dy = y2 - y1

    # Rotere (dx, dy) 90 grader begge veier for å finne to mulige for de resterende
    p3_a, p4_a = (x1 - dy, y1 + dx), (x2 - dy, y2 + dx)
    p3_b, p4_b = (x1 + dy, y1 - dx), (x2 + dy, y2 - dx)

    if p3_a in point_set and p4_a in point_set:
      square_count += 1
    if p3_b in point_set and p4_b in point_set:
      square_count += 1

  # 4 sider, så må deles - og floor for å få bort desimal
  return square_count // 4

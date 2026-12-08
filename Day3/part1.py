from collections import Counter
from itertools import combinations

# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"

def solve(data):
    coordinates = []
    for i,line in enumerate(data):
       square_positions = [i for i, ch in enumerate(line) if ch == "#"]
       for pos in square_positions:
          coordinates.append((i,pos))

    return count_axis_aligned_squares(coordinates)


def count_axis_aligned_squares(points):
  point_set = set(points)
  square_count = 0

  # alle unike
  for (x1, y1), (x2, y2) in combinations(point_set, 2):
    # 1. kan ikke dele x eller y koordinat (ellers er side lengde 0)
    # 2. Bredde |x2 - x1| må være lik høyde |y2 - y1|
    if x1 != x2 and abs(x2 - x1) == abs(y2 - y1):
      # Sjekke om motsatt hjørne eksisterer
      if (x1, y2) in point_set and (x2, y1) in point_set:
        square_count += 1

  # Hver har 2 diagonale, så må deles på 2 (og gjøres til int, så vi bruker floor)
  return square_count // 2
from collections import Counter

# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"


def solve(data):
    coordinates = [()]
    for line in data:
        try:
            coordinates.append(get_coordinates(line))
        except:
            print("More than two stars")
    coordinates = [tup for sublist in coordinates if sublist for tup in sublist]

    counts: tuple = Counter(item for item in coordinates if item)
    pairs_per_tuple = {k: v // 2 for k, v in counts.items() if v >= 2}
    total_pairs = sum(pairs_per_tuple.values())
    return total_pairs

def get_coordinates(line: str) -> list[tuple[int, int]]:
  coordinates = []
  square_positions = [i for i, ch in enumerate(line) if ch == "#"]

  for indx, square in enumerate(square_positions):
    for next_square in square_positions[indx+1:]:
      coordinates.append((square, next_square))

  return coordinates
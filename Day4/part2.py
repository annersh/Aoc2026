# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "lines"
# Want to compare solutions? Add solve_2(data), solve_fast(data), ... next to solve().


# Each line of text in the list represents a single barcode. 
# Barcodes consist of an ordered list of any of six colors: 
# red (r), orange (o), yellow (y), green (g), blue (b), and violet (v).

# However, none of the barcodes are in good condition, 
# and parts of the barcodes can't be read at all; 
# whenever a color can't be determined, a question mark (?) is given instead.

# Example:
# rgbrgbrgbr
# ?rv
# o??v???y
# ??bg?v??
# ??b?????
# ???

# to produce the barcode rgbrgbrgbr, you could provide the printer with the instructions rgbrgbrgbr
# give it the shortest sequence of instructions possible (rgb) - it repeats

def solve(data):
    oneliner = ""
    for line in data:
        oneliner += line.strip()

    total = fewest_instructions(oneliner)
    #total = sum(fewest_instructions(line.strip()) for line in oneliner if line.strip())
    return total
    
def fewest_instructions(code):
    code_length = len(code)
    for p in range(1, code_length + 1):
        if all(len({code[i] for i in range(r, code_length, p) if code[i] != "?"}) <= 1
               for r in range(p)):
            return p

# "lines" -> list of lines (no trailing newlines), "text" -> whole input as one string
INPUT = "text"

def solve(data):
    initPattern = "roygbv"
    currentPattern = initPattern[1:] + initPattern
    initialPatternLen = len(initPattern)
    totalSteps = 0
    while True:
        steps = currentPattern.index(data[0])+1
        currentPattern = currentPattern[steps:]
        totalSteps += steps

        if len(currentPattern) < initialPatternLen:
            currentPattern = currentPattern + initPattern
        data = data[1:]
        if len(data) == 0:
            break
    return totalSteps
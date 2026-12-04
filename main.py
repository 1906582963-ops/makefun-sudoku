"""Solve one make.fun batch with bit masks and constraint propagation."""

import os


ALL_DIGITS = (1 << 9) - 1
ALL_UNITS = (1 << 27) - 1
ASCII_ZERO = ord("0")
ROWS = tuple(i // 9 for i in range(81))
COLUMNS = tuple(i % 9 for i in range(81))
BOXES = tuple(r // 3 * 3 + c // 3 for r, c in zip(ROWS, COLUMNS))
CELL_UNITS = tuple((r, 9 + c, 18 + b) for r, c, b in zip(ROWS, COLUMNS, BOXES))
UNIT_BITS = tuple(sum(1 << unit for unit in units) for units in CELL_UNITS)
UNITS = tuple(tuple(i for i, units in enumerate(CELL_UNITS) if u in units) for u in range(27))
PEERS = tuple(
    tuple(sorted({peer for unit in units for peer in UNITS[unit]} - {cell}))
    for cell, units in enumerate(CELL_UNITS)
)


def search(candidates, pending, unresolved, dirty):
    while True:
        # Applying a singleton only changes the 20 cells that share a unit.
        while pending:
            cell = pending.pop()
            bit = candidates[cell]
            for peer in PEERS[cell]:
                mask = candidates[peer]
                if mask & bit:
                    remaining = mask ^ bit
                    if not remaining:
                        return None
                    candidates[peer] = remaining
                    dirty |= UNIT_BITS[peer]
                    if remaining & (remaining - 1) == 0:
                        unresolved -= 1
                        pending.append(peer)

        if not unresolved:
            return candidates

        # Only units with a candidate change can have new forced digits.
        to_check, dirty = dirty, 0
        while to_check:
            unit_bit = to_check & -to_check
            to_check ^= unit_bit
            unit = UNITS[unit_bit.bit_length() - 1]
            seen = repeated = 0
            for cell in unit:
                mask = candidates[cell]
                repeated |= seen & mask
                seen |= mask
            if seen != ALL_DIGITS:
                return None
            unique = seen ^ repeated
            if unique:
                for cell in unit:
                    mask = candidates[cell]
                    required = unique & mask
                    if required:
                        if required & (required - 1):
                            return None
                        if required != mask:
                            candidates[cell] = required
                            dirty |= UNIT_BITS[cell]
                            unresolved -= 1
                            pending.append(cell)
        if not pending:
            break

    best = 10
    branch_cell = -1
    for cell, mask in enumerate(candidates):
        count = mask.bit_count()
        if 1 < count < best:
            best = count
            branch_cell = cell
            if count == 2:
                break
    choices = candidates[branch_cell]
    while choices:
        bit = choices & -choices
        choices ^= bit
        branch = candidates.copy()
        branch[branch_cell] = bit
        solved = search(branch, [branch_cell], unresolved - 1, UNIT_BITS[branch_cell])
        if solved is not None:
            return solved
    return None


def solve(puzzle):
    used = [0] * 27
    candidates = [0] * 81
    empty = []
    for cell, digit in enumerate(puzzle):
        if digit == ASCII_ZERO:
            empty.append(cell)
        else:
            bit = 1 << (digit - ASCII_ZERO - 1)
            candidates[cell] = bit
            row, column, box = CELL_UNITS[cell]
            used[row] |= bit
            used[column] |= bit
            used[box] |= bit
    pending = []
    for cell in empty:
        row, column, box = CELL_UNITS[cell]
        mask = ALL_DIGITS ^ (used[row] | used[column] | used[box])
        if not mask:
            raise ValueError("Sudoku has no solution")
        candidates[cell] = mask
        if mask & (mask - 1) == 0:
            pending.append(cell)

    solved = search(candidates, pending, len(empty) - len(pending), ALL_UNITS)
    if solved is None:
        raise ValueError("Sudoku has no solution")
    return bytes(ASCII_ZERO + mask.bit_length() for mask in solved)


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    with os.scandir(input_dir) as entries:
        entry = next(entry for entry in entries if entry.name.endswith(".in"))
    with open(entry.path, "rb") as source:
        count = int(source.readline())
        answers = [solve(source.readline().rstrip(b"\r\n")) for _ in range(count)]
    with open(os.path.join(output_dir, entry.name[:-3] + ".out"), "wb") as target:
        target.write(b"\n".join(answers) + b"\n")


if __name__ == "__main__":
    main()

"""Solve a Sudoku batch by propagating packed exact-cover domains."""

import os


# A domain has nine options and one guard. Its position breaks branch ties.
WIDTH = 10
GUARD_OFFSET = WIDTH - 1
ROW_OFFSET = 81
BOX_OFFSET = 162
CELL_OFFSET = 243
DOMAIN_STARTS = tuple(1 << (group * WIDTH) for group in range(324))
STARTS = sum(DOMAIN_STARTS)
GUARDS = STARTS << GUARD_OFFSET
INITIAL = (GUARDS << 1) - STARTS
CELL_OPTIONS = DOMAIN_STARTS[CELL_OFFSET:]
CELL_STARTS = sum(CELL_OPTIONS)
CELL_GUARDS = CELL_STARTS << GUARD_OFFSET
CELL_DOMAINS = CELL_GUARDS - CELL_STARTS
ZERO_BLANKS = bytes.maketrans(b"0", b"\0")
UNIT_DIGITS = sum(1 << (digit * WIDTH) for digit in range(9))


def build_tables():
    # Build peer masks for digit one. The cell copy advances one bit per
    # digit, and each of the three unit copies advances one domain per digit.
    geometry = []
    cell_units = [0] * 27
    digit_units = [0] * 27
    for cell, start in enumerate(CELL_OPTIONS):
        row, column = divmod(cell, 9)
        box = row // 3 * 3 + column // 3
        box_index = row % 3 * 3 + column % 3
        column_base = column * 9 * WIDTH
        row_base = (ROW_OFFSET + row * 9) * WIDTH
        box_base = (BOX_OFFSET + box * 9) * WIDTH
        slots = column_base + row, row_base + column, box_base + box_index
        copies = sum(1 << slot for slot in slots)
        unit_guards = ((1 << column_base) | (1 << row_base) | (1 << box_base)) << GUARD_OFFSET
        units = row, 9 + column, 18 + box
        geometry.append((slots, copies, unit_guards, units))
        for unit in units:
            cell_units[unit] |= start
            digit_units[unit] |= copies

    moves = [None] * (324 * WIDTH)
    clues = []
    for cell, (slots, copies, unit_guards, units) in enumerate(geometry):
        start = CELL_OPTIONS[cell]
        cell_slot = (CELL_OFFSET + cell) * WIDTH
        column_slot, row_slot, box_slot = slots
        row, column, box = units
        peers_in_cells = cell_units[row] | cell_units[column] | cell_units[box]
        peers_in_units = digit_units[row] | digit_units[column] | digit_units[box]
        same_cell = (start * 511) | (copies * UNIT_DIGITS)
        cell_guard = start << GUARD_OFFSET
        cell_clues = []
        for digit in range(9):
            offset = digit * WIDTH
            conflicts = same_cell | (peers_in_cells << digit) | (peers_in_units << offset)
            covered = cell_guard | (unit_guards << offset)
            allowed = INITIAL ^ (conflicts | covered)
            affected = ((conflicts | GUARDS) - STARTS) & GUARDS
            entry = allowed, (49 + digit) << (8 * cell), affected
            cell_clues.append(allowed)
            moves[cell_slot + digit] = entry
            moves[column_slot + offset] = entry
            moves[row_slot + offset] = entry
            moves[box_slot + offset] = entry
        clues.append(cell_clues)
    return moves, clues


MOVES, CLUES = build_tables()


def solve(puzzle):
    # An active guard marks a constraint that still needs a placement.
    # Applying a move clears its four guards together with its conflicts.
    state = INITIAL
    answer = int.from_bytes(puzzle.translate(ZERO_BLANKS), "little")
    moves = MOVES
    for byte, clues in zip(puzzle, CLUES):
        if byte != 48:
            state &= clues[byte - 49]
    if (state & GUARDS).bit_count() != 4 * puzzle.count(48):
        raise ValueError("Sudoku has no solution")

    pending = 0
    dirty = GUARDS
    trail = []
    while True:
        while pending:
            allowed, digit, affected = moves[pending.bit_length() - 1]
            # A conflicting forced move leaves an affected active domain
            # empty, which the next propagation check detects.
            pending &= allowed
            state &= allowed
            answer |= digit
            dirty |= affected
        active = state & GUARDS
        if not active:
            return answer.to_bytes(81, "little")

        # The guard keeps the decrement inside its domain. In a nonempty
        # domain, AND with the original removes exactly its lowest option.
        touched = dirty & active
        dirty = 0
        active_starts = active >> GUARD_OFFSET
        first = state - active_starts
        if not touched & ~first:
            remaining = state & first
            second = remaining - active_starts
            singles = touched & ~second
            if singles:
                # If every cell is forced and every active unit-digit
                # domain is nonempty, the forced cells form a solution.
                if not second & active & CELL_GUARDS:
                    rest = state & CELL_DOMAINS
                    while rest:
                        choice = 1 << (rest.bit_length() - 1)
                        rest ^= choice
                        answer |= moves[choice.bit_length() - 1][1]
                    return answer.to_bytes(81, "little")
                pending = state & (singles - (singles >> GUARD_OFFSET))
                continue

            # Peel one option per domain until a smallest domain empties.
            remaining &= second
            while True:
                lower = remaining - active_starts
                smallest = active & ~lower
                if smallest:
                    break
                remaining &= lower
            domain = smallest & -smallest
            options = state & (domain - (domain >> GUARD_OFFSET))
            pending = 1 << (options.bit_length() - 1)
            trail.append((state, answer, options ^ pending))
            continue

        if not trail:
            raise ValueError("Sudoku has no solution")
        state, answer, options = trail.pop()
        pending = 1 << (options.bit_length() - 1)
        if options != pending:
            trail.append((state, answer, options ^ pending))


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

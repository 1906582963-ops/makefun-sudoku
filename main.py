"""Solve a Sudoku batch by propagating packed exact-cover domains."""

import os


# A domain has nine options and one guard. Its position breaks branch ties.
WIDTH = 10
GUARD_OFFSET = WIDTH - 1
ROW_OFFSET = 81
CELL_OFFSET = 162
INITIAL = (1 << (243 * WIDTH)) - 1
STARTS = INITIAL // ((1 << WIDTH) - 1)
GUARDS = STARTS << GUARD_OFFSET
CELL_STARTS = STARTS & ~((1 << (CELL_OFFSET * WIDTH)) - 1)
CELL_GUARDS = CELL_STARTS << GUARD_OFFSET
CELL_SHIFT = CELL_OFFSET * WIDTH
ANSWER_STARTS = CELL_STARTS >> CELL_SHIFT
ANSWER_FOURTH = sum(15 << (30 + 40 * group) for group in range(20))
ANSWER_BYTES = tuple(bytes(49 + ((byte >> shift) & 15) for byte in range(256)) for shift in (0, 2, 4))
BOX_CORNERS = sum(511 << (WIDTH * (9 * row + column)) for row in (0, 3, 6) for column in (0, 3, 6))
UNIT_DIGITS = ((1 << (9 * WIDTH)) - 1) // ((1 << WIDTH) - 1)


def build_tables():
    # Build peer masks for digit one. The cell copy advances one bit per
    # digit, and the row and column copies advance one domain per digit.
    step = 9 * WIDTH
    band = 3 * step
    row_origin = ROW_OFFSET * WIDTH
    cell_origin = CELL_OFFSET * WIDTH
    three_units = 1 | (1 << step) | (1 << (2 * step))
    three_bands = 1 | (1 << band) | (1 << (2 * band))
    nine_units = three_units * three_bands
    three_cells = 1 | (1 << WIDTH) | (1 << (2 * WIDTH))
    box_cells = three_cells * three_units
    row_units, column_units, box_units = [], [], []
    for index in range(9):
        major, minor = divmod(index, 3)
        row_units.append((
            UNIT_DIGITS << (cell_origin + index * step),
            (nine_units << index) | (511 << (row_origin + index * step)),
        ))
        column_units.append((
            nine_units << (cell_origin + index * WIDTH),
            (511 << (index * step)) | (nine_units << (row_origin + index)),
        ))
        box_units.append((
            box_cells << (cell_origin + major * band + minor * 3 * WIDTH),
            ((7 * three_units) << (minor * band + major * 3))
            | ((7 * three_units) << (row_origin + major * band + minor * 3)),
        ))

    moves = [None] * (243 * WIDTH)
    clues = []
    for cell in range(81):
        row, column = divmod(cell, 9)
        box = row // 3 * 3 + column // 3
        cell_slot = cell_origin + cell * WIDTH
        start = 1 << cell_slot
        column_base = column * step
        row_base = row_origin + row * step
        column_slot = column_base + row
        row_slot = row_base + column
        copies = (1 << column_slot) | (1 << row_slot)
        unit_guards = ((1 << column_base) | (1 << row_base)) << GUARD_OFFSET
        row_cells, row_options = row_units[row]
        column_cells, column_options = column_units[column]
        box_cells, box_options = box_units[box]
        peers_in_cells = row_cells | column_cells | box_cells
        peers_in_units = row_options | column_options | box_options
        same_cell = (start * 511) | (copies * UNIT_DIGITS)
        cell_guard = start << GUARD_OFFSET
        cell_clues = []
        for digit in range(9):
            offset = digit * WIDTH
            conflicts = same_cell | (peers_in_cells << digit) | (peers_in_units << offset)
            covered = cell_guard | (unit_guards << offset)
            pending_allowed = INITIAL ^ (conflicts | covered)
            allowed = pending_allowed | (1 << (cell_slot + digit))
            entry = allowed, pending_allowed
            cell_clues.append(allowed)
            moves[cell_slot + digit] = entry
            moves[column_slot + offset] = entry
            moves[row_slot + offset] = entry
        clues.append(cell_clues)
    return moves, clues


MOVES, CLUES = build_tables()


def decode(state):
    # Read each one-hot cell as a decimal nibble. Four ten-bit cells occupy
    # five bytes. Shift the fourth nibble to keep it inside the last byte.
    cells = state >> CELL_SHIFT
    pairs = cells | (cells >> 1)
    quads = pairs | (pairs >> 2)
    odd = (cells >> 1) | (cells >> 3) | (cells >> 5) | (cells >> 7)
    tens = (pairs >> 2) | (pairs >> 6)
    values = (odd & ANSWER_STARTS) | ((tens & ANSWER_STARTS) << 1)
    values |= (((quads >> 4) & ANSWER_STARTS) << 2) | (((cells >> 8) & ANSWER_STARTS) << 3)
    fourth = values & ANSWER_FOURTH
    packed = ((values ^ fourth) | (fourth << 2)).to_bytes(102, "little")
    low, middle, high = ANSWER_BYTES
    answer = bytearray(81)
    answer[::4] = packed[::5].translate(low)
    answer[1::4] = packed[1:100:5].translate(middle)
    answer[2::4] = packed[2::5].translate(high)
    answer[3::4] = packed[4::5].translate(low)
    return bytes(answer)


def solve(puzzle):
    # An active guard marks a constraint that still needs a placement.
    # Applying a move clears three guards and all conflicts, including boxes.
    state = INITIAL
    moves = MOVES
    for byte, clues in zip(puzzle, CLUES):
        if byte != 48:
            state &= clues[byte - 49]
    if (state & GUARDS).bit_count() != 3 * puzzle.count(48):
        raise ValueError("Sudoku has no solution")
    # Two clues in the same box can share a digit without sharing a guard.
    # A removed clue has no surviving candidate in its completed cell.
    completed = CELL_GUARDS & ~state
    cell_options = state & (completed - (completed >> GUARD_OFFSET))
    if cell_options.bit_count() != 81 - puzzle.count(48):
        raise ValueError("Sudoku has no solution")

    pending = 0
    trail = []
    while True:
        while pending:
            allowed, pending_allowed = moves[pending.bit_length() - 1]
            # A conflicting forced move leaves its active domain empty.
            pending &= pending_allowed
            state &= allowed
        active = state & GUARDS
        if not active:
            return decode(state)

        # The guard keeps the decrement inside its domain. In a nonempty
        # domain, AND with the original removes exactly its lowest option.
        active_starts = active >> GUARD_OFFSET
        first = state - active_starts
        if first & active == active:
            remaining = state & first
            second = remaining - active_starts
            singles = active & ~second
            if singles:
                # Every row and column is valid if each cell is forced and
                # the remaining domains are nonempty. Check the boxes too.
                if not second & CELL_GUARDS:
                    cells = state >> CELL_SHIFT
                    across = cells | (cells >> WIDTH) | (cells >> (2 * WIDTH))
                    boxes = across | (across >> (9 * WIDTH)) | (across >> (18 * WIDTH))
                    if boxes & BOX_CORNERS == BOX_CORNERS:
                        return decode(state)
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
            domain = 1 << (smallest.bit_length() - 1)
            options = state & (domain - (domain >> GUARD_OFFSET))
            pending = 1 << (options.bit_length() - 1)
            trail.append((state, options ^ pending))
            continue

        if not trail:
            raise ValueError("Sudoku has no solution")
        state, options = trail.pop()
        pending = 1 << (options.bit_length() - 1)
        if options != pending:
            trail.append((state, options ^ pending))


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

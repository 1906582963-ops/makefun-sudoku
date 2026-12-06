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
ANSWER_GUARDS = ANSWER_STARTS << GUARD_OFFSET
EVEN_OPTIONS = sum(511 << (WIDTH * cell) for cell in range(0, 81, 2))
ODD_OPTIONS = sum(511 << (WIDTH * cell) for cell in range(1, 81, 2))
# The nine four-bit windows of this word uniquely label the nine choices.
DIGIT_WORD = 0b000010011010
DIGIT_NIBBLES = {(DIGIT_WORD >> (8 - digit)) & 15: 49 + digit for digit in range(9)}
DIGIT_BYTES = bytes(DIGIT_NIBBLES.get(index, 0) for index in range(16))
LOW_BYTES = DIGIT_BYTES * 16
HIGH_BYTES = b"".join(bytes((digit,)) * 16 for digit in DIGIT_BYTES)
BOX_CORNERS = sum(511 << (WIDTH * (9 * row + column)) for row in (0, 3, 6) for column in (0, 3, 6))
UNIT_DIGITS = ((1 << (9 * WIDTH)) - 1) // ((1 << WIDTH) - 1)
LINE_STARTS = STARTS ^ CELL_STARTS
LINE_THIRDS = LINE_STARTS * 73
BOX_THIRDS = sum(UNIT_DIGITS * 73 << (90 * line) for line in (0, 3, 6, 9, 12, 15))
BOX_LINE_SPREAD = 1 | (1 << 90) | (1 << 180)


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

    # A row or column confined to one third of its length claims that digit
    # in the box. Keep just the masks for the other two thirds of that box.
    claim_masks = [0] * CELL_SHIFT
    for line in range(18):
        if line < 9:
            cells, options = column_units[line]
            boxes = range(line // 3, 9, 3)
        else:
            row = line - 9
            cells, options = row_units[row]
            boxes = range(row // 3 * 3, row // 3 * 3 + 3)
        for third, box in enumerate(boxes):
            box_cells, box_options = box_units[box]
            others = box_cells & ~cells
            unit_others = box_options & ~options
            start = line * step + third * 3
            claim_masks[start:start + step:WIDTH] = [
                INITIAL ^ ((others << digit) | (unit_others << offset))
                for digit, offset in enumerate(range(0, step, WIDTH))
            ]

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
        peers_in_units = row_options | column_options | box_options | unit_guards
        same_cell = (start * 1023) | (copies * UNIT_DIGITS)
        pending_masks = [
            INITIAL ^ (same_cell | (peers_in_cells << digit) | (peers_in_units << offset))
            for digit, offset in enumerate(range(0, step, WIDTH))
        ]
        cell_clues = [mask | (start << digit) for digit, mask in enumerate(pending_masks)]
        entries = list(zip(cell_clues, pending_masks))
        moves[cell_slot:cell_slot + 9] = entries
        moves[column_slot:column_slot + step:WIDTH] = entries
        moves[row_slot:row_slot + step:WIDTH] = entries
        clues.append(cell_clues)
    return moves, clues, claim_masks


MOVES, CLUES, CLAIM_MASKS = build_tables()


def decode(cells):
    # Each one-hot choice shifts the word by its digit index. Processing
    # alternate cells separately keeps the shifted words from overlapping.
    even = ((cells & EVEN_OPTIONS) * DIGIT_WORD).to_bytes(102, "little")
    odd = (((cells & ODD_OPTIONS) >> 2) * DIGIT_WORD).to_bytes(101, "little")
    answer = bytearray(81)
    answer[::4] = even[1::5].translate(LOW_BYTES)
    answer[1::4] = odd[2::5].translate(LOW_BYTES)
    answer[2::4] = even[3::5].translate(HIGH_BYTES)
    answer[3::4] = odd[4::5].translate(HIGH_BYTES)
    return bytes(answer)


def solve(puzzle):
    # An active guard marks a constraint that still needs a placement.
    # Applying a move clears three guards and all conflicts, including boxes.
    state = INITIAL
    moves = MOVES
    for byte, clues in zip(puzzle, CLUES):
        if byte != 48:
            state &= clues[byte - 49]
    # Check all cells, including completed ones. Conflicting givens leave
    # at least one of their cells with no surviving candidate.
    initial_cells = (state >> CELL_SHIFT) | ANSWER_GUARDS
    if (initial_cells - ANSWER_STARTS) & ANSWER_GUARDS != ANSWER_GUARDS:
        raise ValueError("Sudoku has no solution")

    pending = 0
    root = True
    trail = []
    while True:
        while pending:
            allowed, pending_allowed = moves[pending.bit_length() - 1]
            # A conflicting forced move leaves its active domain empty.
            pending &= pending_allowed
            state &= allowed
        active = state & GUARDS
        if not active:
            return decode(state >> CELL_SHIFT)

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
                        return decode(cells)
                pending = state & (singles - (singles >> GUARD_OFFSET))
                continue

            first_guess = root
            if root:
                # The bits for the three thirds sit at offsets 0, 3 and 6.
                # Their sum at each domain start fits in two bits.
                thirds = (state | (state >> 1) | (state >> 2)) & LINE_THIRDS
                counts = (thirds * 73) >> 6
                confined = counts & ~(counts >> 1) & LINE_STARTS
                claims = thirds & (confined * 73)
                if claims:
                    # Only apply claims that still have a candidate in
                    # another third of the box.
                    box_counts = thirds + (thirds >> 90) + (thirds >> 180)
                    claims &= ((box_counts >> 1) & BOX_THIRDS) * BOX_LINE_SPREAD
                    if claims:
                        while claims:
                            index = claims.bit_length() - 1
                            claims ^= 1 << index
                            state &= CLAIM_MASKS[index]
                        continue
                root = False

            # Peel one option per domain until a smallest domain empties.
            remaining &= second
            while True:
                lower = remaining - active_starts
                smallest = active & ~lower
                if smallest:
                    break
                remaining &= lower
            slot = smallest.bit_length() - WIDTH
            options = (state >> slot) & 511
            choice = options.bit_length() - 1
            if first_guess and options.bit_count() == 2:
                alternate = (options & -options).bit_length() - 1
                if (state & moves[slot + alternate][0]).bit_count() > (state & moves[slot + choice][0]).bit_count():
                    choice = alternate
            trail.append((state, slot, options ^ (1 << choice)))
            state &= moves[slot + choice][0]
            continue

        if not trail:
            raise ValueError("Sudoku has no solution")
        state, slot, options = trail.pop()
        choice = options.bit_length() - 1
        alternatives = options ^ (1 << choice)
        if alternatives:
            trail.append((state, slot, alternatives))
        state &= moves[slot + choice][0]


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

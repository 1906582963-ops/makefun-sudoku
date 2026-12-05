"""Solve one make.fun batch with packed exact-cover constraints."""

import os


# Each candidate occupies one four-bit slot, enough for a count of nine.
DIGIT_STEP = 4
CELL_STEP = 9 * DIGIT_STEP
ROW_STEP = 9 * CELL_STEP
DIGITS = sum(1 << (d * DIGIT_STEP) for d in range(9))
CELLS = tuple(1 << (cell * CELL_STEP) for cell in range(81))
CELL_ANCHORS = sum(CELLS)
CELL_TOP = CELL_STEP - 1
CELL_GUARDS = CELL_ANCHORS << CELL_TOP
ALL_CHOICES = CELL_ANCHORS * DIGITS
EVEN_CHOICES = sum(CELLS[::2]) * DIGITS
ODD_CHOICES = ALL_CHOICES ^ EVEN_CHOICES
DECIMAL_WEIGHTS = 0x123456789
ASCII_LOW_DIGIT = bytes(48 + (value & 15) for value in range(256))
CLUE_HEX = {
    48 + digit: f"{1 << ((digit - 1) * DIGIT_STEP) if digit else 0:09x}".encode("ascii")
    for digit in range(10)
}
ROW_ANCHORS = sum(DIGITS << (r * ROW_STEP) for r in range(9))
COLUMN_ANCHORS = sum(DIGITS << (c * CELL_STEP) for c in range(9))
BOX_ANCHORS = sum(DIGITS << (r * ROW_STEP + c * CELL_STEP)
                  for r in (0, 3, 6) for c in (0, 3, 6))
MINIROW_ANCHORS = sum(DIGITS << (r * ROW_STEP + c * CELL_STEP)
                      for r in range(9) for c in (0, 3, 6))
MINICOLUMN_ANCHORS = sum(DIGITS << (r * ROW_STEP + c * CELL_STEP)
                         for r in (0, 3, 6) for c in range(9))

ROW_SPREAD = sum(1 << (c * CELL_STEP) for c in range(9))
COLUMN_SPREAD = sum(1 << (r * ROW_STEP) for r in range(9))
BOX_SPREAD = sum(1 << (r * ROW_STEP + c * CELL_STEP)
                 for r in range(3) for c in range(3))
ROW_CELLS = tuple(ROW_SPREAD << (r * ROW_STEP) for r in range(9))
COLUMN_CELLS = tuple(COLUMN_SPREAD << (c * CELL_STEP) for c in range(9))
BOX_CELLS = tuple(BOX_SPREAD << (r * ROW_STEP + c * CELL_STEP)
                  for r in (0, 3, 6) for c in (0, 3, 6))

MOVES = {}
for cell, base in enumerate(CELLS):
    row, column = divmod(cell, 9)
    box = row // 3 * 3 + column // 3
    related = ROW_CELLS[row] | COLUMN_CELLS[column] | BOX_CELLS[box]
    cell_choices = base * DIGITS
    row_base = 1 << (row * ROW_STEP)
    column_base = 1 << (column * CELL_STEP)
    box_base = 1 << ((row // 3 * 3) * ROW_STEP + (column // 3 * 3) * CELL_STEP)
    for digit in range(0, CELL_STEP, DIGIT_STEP):
        move = base << digit
        conflicts = cell_choices | (related << digit)
        MOVES[move] = (
            ALL_CHOICES ^ conflicts,
            base,
            row_base << digit,
            column_base << digit,
            box_base << digit,
        )


def count_three(choices, step):
    return choices + (choices >> step) + (choices >> (2 * step))


def count_nine(choices, step):
    triple = count_three(choices, step)
    return triple + (triple >> (3 * step)) + (triple >> (6 * step))


def single_choices(choices, totals, anchors, spread):
    # The guard prevents borrowing across packed counts. Its resulting high
    # bit is clear for counts below two, unless the count was already 8 or 9.
    guarded = (totals | (anchors << 3)) - (anchors << 1)
    small = anchors & ~((guarded | totals) >> 3)
    if not small:
        return 0
    singles = small & totals
    if singles != small:
        return None
    return choices & (singles * spread)


def confined_parts(parts, anchors, step):
    a = parts & anchors
    b = (parts >> step) & anchors
    c = (parts >> (2 * step)) & anchors
    return (a & ~(b | c)) | ((b & ~(a | c)) << step) | ((c & ~(a | b)) << (2 * step))


def other_parts(parts, anchors, step):
    a = parts & anchors
    b = (parts >> step) & anchors
    c = (parts >> (2 * step)) & anchors
    return (b | c) | ((a | c) << step) | ((a | b) << (2 * step))


def locked_choices(choices, across, down):
    # A digit confined to one box-line intersection rules out the rest of
    # that line (from the box) or the rest of that box (from the line).
    minirows = (across | (across >> 1)) & MINIROW_ANCHORS
    minicolumns = (down | (down >> 1)) & MINICOLUMN_ANCHORS
    bad_rows = other_parts(confined_parts(minirows, BOX_ANCHORS, ROW_STEP), ROW_ANCHORS, 3 * CELL_STEP)
    bad_rows |= other_parts(confined_parts(minirows, ROW_ANCHORS, 3 * CELL_STEP), BOX_ANCHORS, ROW_STEP)
    bad_columns = other_parts(confined_parts(minicolumns, BOX_ANCHORS, CELL_STEP), COLUMN_ANCHORS, 3 * ROW_STEP)
    bad_columns |= other_parts(confined_parts(minicolumns, COLUMN_ANCHORS, 3 * ROW_STEP), BOX_ANCHORS, CELL_STEP)
    excluded = bad_rows | (bad_rows << CELL_STEP) | (bad_rows << (2 * CELL_STEP))
    excluded |= bad_columns | (bad_columns << ROW_STEP) | (bad_columns << (2 * ROW_STEP))
    return choices & ~excluded


def search(choices, placed, active, forced):
    cells, rows, columns, boxes = active
    while True:
        placed |= forced
        while forced:
            move = forced & -forced
            forced ^= move
            if not choices & move:
                return 0
            allowed, cell, row, column, box = MOVES[move]
            choices &= allowed
            cells ^= cell
            rows ^= row
            columns ^= column
            boxes ^= box
        if not cells:
            return placed

        # Subtract one independently from each cell's guarded candidate
        # field. The guard clears for an empty field, and AND with the
        # original candidates clears its lowest bit.
        previous = (choices | CELL_GUARDS) - CELL_ANCHORS
        if cells & ~(previous >> CELL_TOP):
            return 0
        others = choices & previous
        forced = choices
        if others:
            multi = ((others | CELL_GUARDS) - CELL_ANCHORS) & CELL_GUARDS
            forced &= ~(multi - (multi >> CELL_TOP))
        if not forced:
            across = count_three(choices, CELL_STEP)
            down = count_three(choices, ROW_STEP)
            groups = (
                (count_three(across, ROW_STEP), boxes, BOX_SPREAD),
                (count_three(across, 3 * CELL_STEP), rows, ROW_SPREAD),
                (count_three(down, 3 * ROW_STEP), columns, COLUMN_SPREAD),
            )
            for totals, anchors, spread in groups:
                singles = single_choices(choices, totals, anchors, spread)
                if singles is None:
                    return 0
                forced |= singles
            if not forced:
                reduced = locked_choices(choices, across, down)
                if reduced != choices:
                    choices = reduced
                    continue
                break

    # Branch on the smallest unsatisfied cell or unit-digit constraint.
    cell_counts = count_nine(choices, DIGIT_STEP)
    box, row, column = groups
    groups = column, (cell_counts, cells, DIGITS), row, box
    active = cells, rows, columns, boxes
    for count in range(2, 10):
        for totals, anchors, spread in groups:
            difference = totals ^ (anchors * count)
            different = difference | (difference >> 1) | (difference >> 2) | (difference >> 3)
            matching = anchors & ~different
            if matching:
                moves = choices & ((matching & -matching) * spread)
                while moves:
                    move = 1 << (moves.bit_length() - 1)
                    moves ^= move
                    solved = search(choices, placed, active, move)
                    if solved:
                        return solved
                return 0
    return 0


def solve(puzzle):
    # Cell zero occupies the least significant slots of the integer.
    givens = int(b"".join(map(CLUE_HEX.__getitem__, reversed(puzzle))), 16)
    across = count_three(givens, CELL_STEP)
    cells = count_nine(givens, DIGIT_STEP) & CELL_ANCHORS
    rows = count_three(across, 3 * CELL_STEP) & ROW_ANCHORS
    columns = count_nine(givens, ROW_STEP) & COLUMN_ANCHORS
    boxes = count_three(across, ROW_STEP) & BOX_ANCHORS
    if not (cells.bit_count() == rows.bit_count() == columns.bit_count() == boxes.bit_count()):
        raise ValueError("Sudoku has no solution")
    blocked = cells * DIGITS | rows * ROW_SPREAD | columns * COLUMN_SPREAD | boxes * BOX_SPREAD
    active = CELL_ANCHORS ^ cells, ROW_ANCHORS ^ rows, COLUMN_ANCHORS ^ columns, BOX_ANCHORS ^ boxes
    solved = search(ALL_CHOICES ^ blocked, givens, active, 0)
    if not solved:
        raise ValueError("Sudoku has no solution")
    # Separate alternate cells so the digit weights never overlap. Each
    # selected nibble then gives the decimal digit for that cell's bit.
    even = (solved & EVEN_CHOICES) * DECIMAL_WEIGHTS
    odd = ((solved & ODD_CHOICES) >> 4) * DECIMAL_WEIGHTS
    answer = bytearray(81)
    answer[::2] = even.to_bytes(369, "little")[4:365:9].translate(ASCII_LOW_DIGIT)
    answer[1::2] = odd.to_bytes(365, "little")[8::9].translate(ASCII_LOW_DIGIT)
    return bytes(answer)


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

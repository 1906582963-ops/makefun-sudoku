# The 64-Grid Sudoku Sprint

`main.py` solves a batch of up to 64 standard 9×9 Sudoku grids with Python 3.13
and the standard library. It reads the single `*.in` file in `/input` and writes
`/output/<id>.out`. Set `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR` to run it
with other directories. Both directories must already exist.

Each cell's candidates are stored in a nine-bit mask. The solver eliminates
known digits from peers and checks affected rows, columns and boxes for
digits that have only one possible position. When propagation stops, it
branches on the cell with the fewest candidates. It tries digits in ascending
order and emits one ASCII line per grid in input order.

Run the public checks with the downloaded kit directory:

```text
python tests/check_public.py <kit-directory> --runs 5
```

The checker starts a fresh Python process for each run with standard input
closed. It checks the SHA-256 digest and compares the complete output bytes
with the kit's references. It reports median wall and CPU times and the
maximum wall time for each batch. The CPU timer runs inside the child process
and is read immediately after the solver returns.

Distributed under the MIT License.

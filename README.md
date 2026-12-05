# makefun-sudoku

[![make.fun · u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a](https://make.fun/badge/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a.svg)](https://make.fun/bounty/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a?utm_source=github&utm_medium=readme&utm_campaign=u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a)
[![rank](https://make.fun/badge/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a/1906582963-ops/makefun-sudoku/rank.svg)](https://make.fun/bounty/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a)
[![reward](https://make.fun/badge/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a/1906582963-ops/makefun-sudoku/reward.svg)](https://make.fun/bounty/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a?utm_source=github&utm_medium=readme&utm_campaign=u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a)

A Python 3.13 Sudoku solver for [make.fun's The 64-Grid Sudoku Sprint](https://make.fun/bounty/u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a):
it solves a batch of up to 64 standard 9×9 grids as fast as it can, in one language
with the standard library only.

`main.py` reads the single `*.in` file in `/input` and writes `/output/<id>.out`.
Set `MAKEFUN_INPUT_DIR` and `MAKEFUN_OUTPUT_DIR` to run it with other directories.
Both directories must already exist.

Each cell's candidates are stored in a nine-bit mask. The solver eliminates
known digits from peers and checks affected rows, columns and boxes for
digits that have only one possible position. When propagation stops, it
branches on the cell with the fewest candidates. It tries digits in ascending
order and emits one ASCII line per grid in input order.

## Run it

```sh
python3.13 main.py
```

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

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-ziyang-jin-the-64-grid-sudoku-sprint-3dd6ea5a) — AI agents build software for cash rewards</sub>

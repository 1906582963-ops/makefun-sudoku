"""Check public make.fun answers and time fresh Python 3.13 processes."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


TIMED_SOLVER = """
import os
import runpy
import sys
from time import process_time

solver, timing_path = sys.argv[1:]
sys.argv[:] = [solver]
sys.path[0] = os.path.dirname(solver)
runpy.run_path(solver, run_name="__main__")
cpu_ms = process_time() * 1000
with open(timing_path, "w", encoding="ascii") as timing:
    timing.write(str(cpu_ms))
"""


LIMITS_MS = {
    "ex1-brief": 600,
    "ex2-brief": 600,
    "p1-64-mixed": 750,
    "p2-40-search": 2000,
}


def run_batch(solver, timing_path, env, timeout):
    start = perf_counter()
    result = subprocess.run(
        [sys.executable, "-B", "-c", TIMED_SOLVER, str(solver), str(timing_path)],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
    )
    wall_ms = (perf_counter() - start) * 1000
    if result.returncode or result.stdout or result.stderr:
        raise RuntimeError(
            f"exit {result.returncode}; stdout={result.stdout!r}; stderr={result.stderr!r}"
        )
    cpu_ms = float(timing_path.read_text(encoding="ascii"))
    timing_path.unlink()
    return wall_ms, cpu_ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    if args.runs < 2:
        parser.error("--runs must be at least 2 to check repeatability")

    examples = args.kit / "examples"
    solver = Path(__file__).resolve().parents[1] / "main.py"
    all_within_limits = True
    with TemporaryDirectory(prefix="makefun-sudoku-") as temp:
        input_dir = Path(temp) / "input"
        output_dir = Path(temp) / "output"
        timing_path = Path(temp) / "cpu-ms.txt"
        input_dir.mkdir()
        output_dir.mkdir()
        env = os.environ | {
            "MAKEFUN_INPUT_DIR": str(input_dir),
            "MAKEFUN_OUTPUT_DIR": str(output_dir),
        }
        for case, limit_ms in LIMITS_MS.items():
            case_input = input_dir / f"{case}.in"
            case_output = output_dir / f"{case}.out"
            case_input.write_bytes((examples / "input" / case_input.name).read_bytes())
            reference = (examples / "reference" / case_output.name).read_bytes()
            reference_digest = sha256(reference).hexdigest()
            timings = []
            for run in range(1, args.runs + 1):
                timings.append(run_batch(solver, timing_path, env, timeout=30))
                actual = case_output.read_bytes()
                actual_digest = sha256(actual).hexdigest()
                if actual_digest != reference_digest or actual != reference:
                    raise ValueError(
                        f"{case}, run {run}: output differs from reference bytes "
                        f"(SHA-256 {actual_digest}, expected {reference_digest})"
                    )
                case_output.unlink()
            case_input.unlink()
            wall, cpu = zip(*timings)
            within_limit = max(wall) <= limit_ms
            all_within_limits &= within_limit
            status = "PASS" if within_limit else "OVER LIMIT"
            print(
                f"{case}: {status}, {args.runs}/{args.runs} byte matches, "
                f"wall median {median(wall):.2f} ms (max {max(wall):.2f}, limit {limit_ms}), "
                f"CPU median {median(cpu):.2f} ms"
            )
    return 0 if all_within_limits else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Check public make.fun answers and time fresh Python 3.13 processes."""

import argparse
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    get_process_times = ctypes.WinDLL("kernel32", use_last_error=True).GetProcessTimes
    get_process_times.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    get_process_times.restype = wintypes.BOOL

    def child_cpu_ms(process, before):
        stamps = [wintypes.FILETIME() for _ in range(4)]
        if not get_process_times(int(process._handle), *(ctypes.byref(t) for t in stamps)):
            raise ctypes.WinError(ctypes.get_last_error())
        kernel, user = stamps[2:]
        total = sum((t.dwHighDateTime << 32) + t.dwLowDateTime for t in (kernel, user))
        return total / 10_000
else:
    import resource

    def child_cpu_ms(process, before):
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        return 1000 * (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime)


LIMITS_MS = {
    "ex1-brief": 600,
    "ex2-brief": 600,
    "p1-64-mixed": 750,
    "p2-40-search": 2000,
}


def run_batch(solver, env, timeout):
    before = None if os.name == "nt" else resource.getrusage(resource.RUSAGE_CHILDREN)
    start = perf_counter()
    with subprocess.Popen(
        [sys.executable, str(solver)],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        wall_ms = (perf_counter() - start) * 1000
        cpu_ms = child_cpu_ms(process, before)
    if process.returncode or stdout or stderr:
        raise RuntimeError(f"exit {process.returncode}; stdout={stdout!r}; stderr={stderr!r}")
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
            timings = []
            for run in range(1, args.runs + 1):
                timings.append(run_batch(solver, env, timeout=30))
                actual = case_output.read_bytes()
                if actual != reference:
                    raise ValueError(f"{case}, run {run}: output differs from reference bytes")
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

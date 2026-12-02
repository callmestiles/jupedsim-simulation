"""Runs the experiment: every scenario x seed x run, one CSV row per trip.

Runs: A, B, C (fixed route), replan (informed robot that may switch once) and
aware_replan (bottleneck-aware robot that may switch once). The informed and aware
robots that never switch need no run of their own: with the same seed the crowd is
the same, so their trip is the fixed-route run of the route they chose ("choice",
"aware_choice").

Rerunning skips trips already in the CSV, so an interrupted night can be resumed.
"""

import argparse
import csv
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

FIELDS = [
    "scenario",
    "door",
    "scale",
    "seed",
    "run",
    "time",
    "choice",  # informed robot's route at departure
    "aware_choice",  # bottleneck-aware robot's route at departure
    "route",
    "switched_to",
    "switch_at",
    "robot_id",
    "max_stop_s",  # robot's longest stop (slower than 0.2 m/s), s
    "max_stop_at",  # segment where that stop started
    "est_A",  # informed robot's estimates at departure, s
    "est_B",
    "est_C",
    "aware_A",  # bottleneck-aware robot's estimates (est + waits), s
    "aware_B",
    "aware_C",
    "wall_s",
]
RUNS = ["A", "B", "C", "replan", "aware_replan"]

_area = None  # built once per worker process


def one_trip(scenario, seed, run):
    global _area
    # imported here, not at the top, so B7_WIDTH is already set when layout_data loads
    from routes import build_layout
    from sim import run_trip

    if _area is None:
        _area, _ = build_layout()
    t0 = time.time()
    if run == "replan":
        res = run_trip(_area, scenario, "informed", seed, replan=True)
    elif run == "aware_replan":
        res = run_trip(_area, scenario, "aware", seed, replan=True, aware=True)
    else:
        res = run_trip(_area, scenario, run, seed)
    res["wall_s"] = round(time.time() - t0, 1)  # real seconds this trip took
    return res


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--door",
        default="measured",
        help="'measured' = porch doors as measured (both 0.98 m); a number sets both doors",
    )
    p.add_argument("--scale", default="0.2")
    p.add_argument("--scenarios", nargs="+", default=["S1", "S2", "S3", "S4"])
    p.add_argument("--seeds", type=int, nargs=2, default=[6, 25], help="first last")
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    p.add_argument("--out", default="results.csv")
    p.add_argument("--runs", nargs="+", default=RUNS)
    p.add_argument("--decision-b", default="B1")
    p.add_argument("--model", default="CFSM")  # NEW

    a = p.parse_args()

    if a.door != "measured":
        os.environ["B7_WIDTH"] = a.door
    os.environ["DECISION_B"] = a.decision_b
    os.environ["CROWD_SCALE"] = a.scale
    os.environ["CROWD_MODEL"] = a.model

    out = Path(a.out)
    done = set()
    if out.exists():
        with out.open(newline="") as f:
            for row in csv.DictReader(f):
                done.add(
                    (
                        row["scenario"],
                        row["door"],
                        row["scale"],
                        int(row["seed"]),
                        row["run"],
                    )
                )

    jobs = [
        (s, seed, r)
        for s in a.scenarios
        for seed in range(a.seeds[0], a.seeds[1] + 1)
        for r in a.runs
        if (s, a.door, a.scale, seed, r) not in done
    ]
    print(f"{len(done)} trips already done, {len(jobs)} to run on {a.workers} workers")

    new_file = not out.exists()
    with (
        out.open("a", newline="") as f,
        ProcessPoolExecutor(max_workers=a.workers) as pool,
    ):
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        futures = {pool.submit(one_trip, *job): job for job in jobs}
        for i, fut in enumerate(as_completed(futures), 1):
            s, seed, r = futures[fut]
            try:
                res = fut.result()
            except Exception as e:  # noqa: BLE001 - one bad trip shouldn't stop the night
                print(f"[{i}/{len(jobs)}] {s} seed {seed} {r}: FAILED ({e})")
                continue
            writer.writerow(
                {
                    "scenario": s,
                    "door": a.door,
                    "scale": a.scale,
                    "seed": seed,
                    "run": r,
                    **res,
                }
            )
            f.flush()  # on disk immediately, in case of a crash
            print(
                f"[{i}/{len(jobs)}] {s} seed {seed} {r}: {res['time']}  ({res['wall_s']} s)"
            )


if __name__ == "__main__":
    main()

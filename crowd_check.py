"""Check the v2 crowd on its own, with no robot.

Answers two questions before any experiment is rerun:
  1. Does everyone get where they are going? (spawned vs arrived per direction, anyone stuck)
  2. How busy is each segment? People per minute crossing its middle (the same thing as
     the field counts and the Segment Load tab), plus the average number of people on it.
     Measured from MEASURE_FROM on, once the campus has filled up (S4: after the build-up).

Each case is one simulation; several cases run at the same time on separate cores
(one simulation can't be split across cores). Run from the project folder:
    python crowd_check.py                           # lunch (S3), k = 0.2
    python crowd_check.py S3:0.4 S3:0.6 S3:0.5      # three cases in parallel
    python crowd_check.py S2:1.0 --model AVM        # another crowd model
    python crowd_check.py S2 1.0                    # old style still works
Each report is printed when its case finishes and saved as crowd_check_<case>.txt.
"""

import argparse
import multiprocessing as mp
import os
from concurrent.futures import ProcessPoolExecutor, as_completed

DURATION = 900  # s of crowd
SEED = 6
MEASURE_FROM = 300  # s: the campus starts empty, so measure only after it has filled up
SAMPLE_EVERY = 10.0  # s between counts of people on each segment
STUCK_AFTER = 400  # s: nobody needs this long for any trip here


def run_case(scenario, k, model):
    """One crowd-only simulation; returns the report as text."""
    # Settings first: crowds.py and models.py read them when they are imported,
    # and each case runs in its own fresh process.
    os.environ["CROWD_SCALE"] = str(k)
    os.environ["CROWD_MODEL"] = model

    import math

    import jupedsim as jps
    import numpy as np
    from shapely.geometry import LineString, Point

    from controller import SpeedController
    from crowds import crowd_step, setup_crowd
    from layout_data import (
        LAB_FRONT,
        ROUTE_A_ONLY,
        ROUTE_B_ONLY,
        ROUTE_C_ONLY,
        SHARED_BC,
    )
    from models import make_model
    from routes import build_layout, build_stairs

    area, _ = build_layout()
    sim = jps.Simulation(model=make_model(), geometry=area, dt=0.05)
    controller = SpeedController(build_stairs())
    rng_arrivals = np.random.default_rng(SEED)
    rng_place = np.random.default_rng(SEED + 100_000)
    rng_split = np.random.default_rng(SEED + 200_000)
    directions = setup_crowd(
        sim, scenario, controller, rng_split, ramp_start=0
    )  # S4 builds up from t = 0

    label_of = {d.journey_id: d.label for d in directions}
    all_segments = [
        s
        for lst in (ROUTE_A_ONLY, ROUTE_B_ONLY, ROUTE_C_ONLY, SHARED_BC, LAB_FRONT)
        for s in lst
    ]
    segments = {
        name: LineString([a, b]).buffer(w / 2, cap_style="flat")
        for name, a, b, w in all_segments
    }

    # Crossing lines: a line across the middle of every segment.
    mids, along, across, half_w = [], [], [], []
    for name, (x0, y0), (x1, y1), w in all_segments:
        L = math.hypot(x1 - x0, y1 - y0)
        mids.append(((x0 + x1) / 2, (y0 + y1) / 2))
        along.append(((x1 - x0) / L, (y1 - y0) / L))
        across.append((-(y1 - y0) / L, (x1 - x0) / L))
        half_w.append(w / 2)
    mids, along, across, half_w = map(np.array, (mids, along, across, half_w))
    n_lines = len(all_segments)
    crossings = np.zeros(n_lines, dtype=int)
    prev_side = {}  # agent id -> its signed distance past every middle line
    counted = {}  # agent id -> lines it has been counted at (once each, even if it jostles in a jam)

    def sides(position):
        d = np.asarray(position) - mids  # (segments, 2)
        return (d * along).sum(axis=1), np.abs((d * across).sum(axis=1))

    born = {}  # agent id -> (direction label, time it appeared)
    spawned = {d.label: 0 for d in directions}
    arrived = {d.label: 0 for d in directions}
    totals = {name: 0 for name in segments}
    samples = 0
    next_sample = MEASURE_FROM

    while sim.elapsed_time() < DURATION:
        crowd_step(sim, directions, rng_arrivals, rng_place, controller)
        t = sim.elapsed_time()
        for a in sim.agents():
            if a.id not in born:
                born[a.id] = (label_of[a.journey_id], t)
                spawned[born[a.id][0]] += 1
        controller.update(sim)
        sim.iterate()

        measuring = sim.elapsed_time() >= MEASURE_FROM
        for a in sim.agents():
            s_now, off = sides(a.position)
            s_old = prev_side.get(a.id)
            if s_old is not None and measuring:
                # crossed a middle line this step, inside the path (not round a nearby bend)
                crossed = (
                    (np.sign(s_old) != np.sign(s_now))
                    & (off <= half_w + 0.2)
                    & (np.abs(s_now - s_old) < 1.0)
                )
                done = counted.setdefault(a.id, np.zeros(n_lines, dtype=bool))
                new = crossed & ~done
                crossings += new
                done |= new
            prev_side[a.id] = s_now

        alive = {a.id for a in sim.agents()}
        for aid in [aid for aid in prev_side if aid not in alive]:
            del prev_side[aid]
            counted.pop(aid, None)
        for aid in [aid for aid in born if aid not in alive]:
            arrived[born.pop(aid)[0]] += 1

        if measuring and sim.elapsed_time() >= next_sample:
            positions = [Point(a.position) for a in sim.agents()]
            for name, poly in segments.items():
                totals[name] += sum(poly.contains(p) for p in positions)
            samples += 1
            next_sample += SAMPLE_EVERY

    out = [
        f"\n{scenario}, k = {k}, model {model}, {DURATION} s\n",
        "1. Does everyone get there?",
    ]
    out.append(f"   {'direction':72} {'spawned':>8} {'arrived':>8}")
    for label in (
        spawned
    ):  # one line per direction (the terrace's seat spots are added together)
        out.append(f"   {label:72} {spawned[label]:8} {arrived[label]:8}")
    stuck = [
        (lab, t0) for lab, t0 in born.values() if sim.elapsed_time() - t0 > STUCK_AFTER
    ]
    out.append(
        f"   still walking at the end: {len(born)}; walking for more than {STUCK_AFTER} s: {len(stuck)}"
    )
    for lab, t0 in stuck[:10]:
        out.append(f"      since {t0:6.0f} s: {lab}")

    minutes = (DURATION - MEASURE_FROM) / 60
    out.append(
        f"\n2. How busy is each segment? (from {MEASURE_FROM} s to {DURATION} s)"
    )
    out.append(
        f"   {'segment':12} {'crossing per min':>17} {'people on it':>13} {'per m2':>7}"
    )
    for i, (name, poly) in enumerate(segments.items()):
        mean = totals[name] / max(samples, 1)
        out.append(
            f"   {name:12} {crossings[i] / minutes:17.1f} {mean:13.1f} {mean / poly.area:7.3f}"
        )
    return "\n".join(out)


def parse_cases(args):
    """'S3:0.4' style; the old 'S2 1.0' style also works; nothing = S3 at k = 0.2."""
    if not args:
        return [("S3", 0.2)]
    if len(args) == 2 and ":" not in args[0] and ":" not in args[1]:
        return [(args[0], float(args[1]))]
    cases = []
    for a in args:
        scenario, _, k = a.partition(":")
        cases.append((scenario, float(k) if k else 0.2))
    return cases


def main():
    p = argparse.ArgumentParser(
        description="Crowd-only check, several cases in parallel."
    )
    p.add_argument("cases", nargs="*", help="e.g. S3:0.4 S3:0.6 (scenario:k)")
    p.add_argument(
        "--model",
        default=os.environ.get("CROWD_MODEL", "CFSM"),
        help="CFSM, AVM or SFM",
    )
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = p.parse_args()

    cases = parse_cases(a.cases)
    workers = min(a.workers, len(cases))
    print(
        f"{len(cases)} case(s) on {workers} core(s): "
        + ", ".join(f"{s} k={k}" for s, k in cases)
    )

    # "spawn" = every case starts a fresh Python, so its own k and model are read on import
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=mp.get_context("spawn")
    ) as pool:
        futures = {pool.submit(run_case, s, k, a.model): (s, k) for s, k in cases}
        for fut in as_completed(futures):
            s, k = futures[fut]
            try:
                report = fut.result()
            # Broad on purpose: one failed case (any simulation error, or a crashed
            # worker) is reported and skipped so the other cases still finish.
            except Exception as e:  # noqa: BLE001
                print(f"\n{s} k={k}: FAILED ({type(e).__name__}: {e})")
                continue
            print(report)
            name = f"crowd_check_{s}_k{k}_{a.model}.txt"
            with open(name, "w") as f:
                f.write(report + "\n")
            print(f"   (saved to {name})")


if __name__ == "__main__":
    main()

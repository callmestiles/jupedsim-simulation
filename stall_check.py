"""Where did the robot lose time on one trip?

Reruns ONE trip exactly as run_experiment.py does (same seed = same crowd), saves its
trajectory, then prints:
  1. time the robot spent on each segment of its route, next to the free-walk time;
  2. every stall: a stretch of 3 s or more where the robot moved slower than 0.2 m/s,
     with where it was and how many people were within 1.5 m;
  3. a close-up picture at the middle of the longest stall
     (robot red, people blue, line = the way each one is facing).

Run from the project folder, one trip at a time:
    python stall_check.py S1 0.2 7 B
    python stall_check.py S3 0.2 7 C
Output: stall_<scenario>_k<k>_s<seed>_<route>.txt and .png in figures/,
        plus the trajectory in traj/ (delete it when done).
"""

import math
import os
import sqlite3
import sys

STALL_SPEED = 0.2  # m/s: slower than this counts as stalled
STALL_MIN = 3.0  # s: only report stalls at least this long
NEAR = 1.5  # m: "people near the robot"
LOOK_BACK = 10.0  # s: how far back to look to see which way someone was walking
FREE_SPEED = 1.2  # m/s: robot's desired speed (STAIRS is slower, so its free time is a lower bound)


def route_segments(route):
    import layout_data as L

    return {
        "A": L.ROUTE_A_ONLY + L.LAB_FRONT,
        "B": L.ROUTE_B_ONLY + L.SHARED_BC + L.LAB_FRONT,
        "C": L.ROUTE_C_ONLY + L.SHARED_BC + L.LAB_FRONT,
    }[route]


def segment_at(segments, x, y):
    """Name of the first segment (in route order) whose rectangle contains (x, y)."""
    for name, (x0, y0), (x1, y1), w in segments:
        length = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        along = (x - x0) * ux + (y - y0) * uy
        side = -(x - x0) * uy + (y - y0) * ux
        if -0.01 <= along <= length + 0.01 and abs(side) <= w / 2 + 0.01:
            return name
    return "off-route"


def analyse(traj_file, robot_id, route, title):
    con = sqlite3.connect(traj_file)
    meta = dict(con.execute("SELECT key, value FROM metadata").fetchall())
    fps = float(meta.get("fps", 2))
    robot = con.execute(
        "SELECT frame, pos_x, pos_y FROM trajectory_data WHERE id = ? ORDER BY frame",
        (robot_id,),
    ).fetchall()
    if not robot:
        con.close()
        return f"{title}\nrobot {robot_id} not found in the trajectory", None
    f0 = robot[0][0]
    dt = 1 / fps
    segments = route_segments(route)

    def people_near(frame, x, y):
        rows = con.execute(
            "SELECT pos_x, pos_y FROM trajectory_data WHERE frame = ? AND id != ?",
            (frame, robot_id),
        ).fetchall()
        return sum(1 for px, py in rows if math.hypot(px - x, py - y) <= NEAR)

    # 1. time per segment, in the order the robot reached them
    spent, order = {}, []
    for frame, x, y in robot[1:]:
        name = segment_at(segments, x, y)
        if name not in spent:
            spent[name] = 0.0
            order.append(name)
        spent[name] += dt
    lengths = {
        name: math.hypot(x1 - x0, y1 - y0) for name, (x0, y0), (x1, y1), w in segments
    }

    lines = [title, f"robot {robot_id}, {len(robot) * dt:.1f} s on the trajectory", ""]
    lines.append(f"{'segment':12s} {'spent':>7s} {'free':>7s} {'extra':>7s}")
    for name in order:
        free = lengths.get(name, 0) / FREE_SPEED
        extra = spent[name] - free
        flag = "  <--" if extra > 10 else ""
        lines.append(
            f"{name:12s} {spent[name]:6.1f}s {free:6.1f}s {extra:+6.1f}s{flag}"
        )

    # 2. stalls
    stalls, run = [], []
    for (fa, xa, ya), (fb, xb, yb) in zip(robot, robot[1:]):
        speed = math.hypot(xb - xa, yb - ya) / ((fb - fa) * dt)
        if speed < STALL_SPEED:
            run.append((fb, xb, yb))
        else:
            if len(run) * dt >= STALL_MIN:
                stalls.append(run)
            run = []
    if len(run) * dt >= STALL_MIN:
        stalls.append(run)

    def who_was_near(frame, x, y):
        """For each person near the robot at `frame`: which way they walked in the
        LOOK_BACK seconds before, compared with the way the robot walked."""
        back = max(f0, frame - int(LOOK_BACK * fps))
        robot_then = dict((f, (rx, ry)) for f, rx, ry in robot)
        rx0, ry0 = robot_then.get(back, robot[0][1:])
        rdx, rdy = x - rx0, y - ry0
        now = con.execute(
            "SELECT id, pos_x, pos_y FROM trajectory_data WHERE frame = ? AND id != ?",
            (frame, robot_id),
        ).fetchall()
        out = []
        for pid, px, py in now:
            if math.hypot(px - x, py - y) > NEAR:
                continue
            then = con.execute(
                "SELECT pos_x, pos_y FROM trajectory_data WHERE frame = ? AND id = ?",
                (back, pid),
            ).fetchone()
            if then is None:
                out.append(
                    f"      person {pid}: appeared less than {LOOK_BACK:.0f} s ago"
                )
                continue
            dx, dy = px - then[0], py - then[1]
            moved = math.hypot(dx, dy)
            if moved < 0.5 or math.hypot(rdx, rdy) < 0.5:
                way = "hardly moving"
            else:
                c = (dx * rdx + dy * rdy) / (moved * math.hypot(rdx, rdy))
                way = (
                    "TOWARDS the robot (head-on)"
                    if c < -0.5
                    else "the same way as the robot"
                    if c > 0.5
                    else "across the robot's path"
                )
            out.append(
                f"      person {pid}: {math.hypot(px - x, py - y):.2f} m away, walked"
                f" {moved:.1f} m in the last {LOOK_BACK:.0f} s, {way}"
            )
        return out

    lines += [
        "",
        f"stalls (slower than {STALL_SPEED} m/s for {STALL_MIN:.0f} s or more):",
    ]
    if not stalls:
        lines.append("  none")
    for s in stalls:
        fs, xs, ys = s[0]
        fm, xm, ym = s[len(s) // 2]
        lines.append(
            f"  from {(fs - f0) * dt:6.1f} s for {len(s) * dt:5.1f} s"
            f"  on {segment_at(segments, xs, ys):12s} at ({xs:.1f}, {ys:.1f})"
            f"  people within {NEAR} m: {people_near(fs, xs, ys)} at start,"
            f" {people_near(fm, xm, ym)} in the middle"
        )
        lines.append("    who, at the start of the stall:")
        lines += who_was_near(fs, xs, ys)
    con.close()

    longest = max(stalls, key=len) if stalls else None
    return "\n".join(lines), longest[len(longest) // 2] if longest else None


def snapshot(traj_file, robot_id, frame, x, y, out_png, title):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle

    from crowds import RADIUS
    from plotting import plot_layout
    from routes import build_layout
    from sim import ROBOT_RADIUS

    con = sqlite3.connect(traj_file)
    rows = con.execute(
        "SELECT id, pos_x, pos_y, ori_x, ori_y FROM trajectory_data WHERE frame = ?",
        (frame,),
    ).fetchall()
    con.close()
    area, _ = build_layout()
    fig, ax = plt.subplots(figsize=(7, 6))
    plot_layout(area, ax=ax)
    if ax.get_legend():
        ax.get_legend().remove()
    for i, px, py, ox, oy in rows:
        r = ROBOT_RADIUS if i == robot_id else RADIUS
        colour = "red" if i == robot_id else "tab:blue"
        ax.add_patch(Circle((px, py), r, color=colour, alpha=0.8, zorder=5))
        ax.plot([px, px + ox * 0.5], [py, py + oy * 0.5], color="k", lw=0.8, zorder=6)
    ax.set_xlim(x - 6, x + 6)
    ax.set_ylim(y - 5, y + 5)
    ax.set_title(title, fontsize=9)
    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)


def main():
    scenario, k, seed, route = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    os.environ["CROWD_SCALE"] = k  # before importing sim / crowds
    os.environ.setdefault("CROWD_MODEL", "CFSM")

    from routes import build_layout
    from sim import run_trip

    os.makedirs("traj", exist_ok=True)
    os.makedirs("figures", exist_ok=True)
    tag = f"{scenario}_k{k}_s{seed}_{route}"
    traj = os.path.join("traj", f"stall_{tag}.sqlite")
    if os.path.exists(traj):
        os.remove(traj)

    area, _ = build_layout()
    res = run_trip(area, scenario, route, seed, traj_file=traj)
    title = f"{scenario}, k = {k}, seed {seed}, route {route}: trip time {res['time']}"
    print(title)

    report, mid = analyse(traj, res["robot_id"], route, title)
    print(report)
    with open(os.path.join("figures", f"stall_{tag}.txt"), "w") as f:
        f.write(report + "\n")
    if mid:
        frame, x, y = mid
        png = os.path.join("figures", f"stall_{tag}.png")
        snapshot(
            traj,
            res["robot_id"],
            frame,
            x,
            y,
            png,
            f"{title}\nmiddle of the longest stall",
        )
        print("saved", png)


if __name__ == "__main__":
    main()

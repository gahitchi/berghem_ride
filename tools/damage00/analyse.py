# SPDX-License-Identifier: GPL-3.0-only
"""Independent static, modal, event and ODE references plus regression checks."""
import csv
import math
from pathlib import Path
import sys
import numpy as np
from scipy.integrate import solve_ivp

root = Path(sys.argv[1])


def table(name):
    with (root / f"{name}.csv").open() as f:
        for row in csv.DictReader(f):
            yield {k: v if k in ("test", "method") else float(v or "nan")
                   for k, v in row.items()}


def truss():
    # Build members independently by adjacency and square coordinates.
    xyz = np.array([(x, y, z) for x in np.linspace(0, .6, 5)
                    for y in (-.05, .05) for z in (-.05, .05)])
    K = np.zeros((60, 60))
    for j, p in enumerate(xyz):
        for i, q in enumerate(xyz[:j]):
            d = p - q
            if d[0] > .151 or np.count_nonzero(d) == 3:
                continue
            row = np.zeros_like(xyz)
            row[i], row[j] = -d, d
            K += 240000 * np.outer(row, row) / (d @ d)
    K = K[12:, 12:]
    load = np.zeros((48, 2))
    load[-11::3, 0] = -1
    load[-11::3, 1] = -20 * xyz[-4:, 2]
    load[-10::3, 1] = 20 * xyz[-4:, 1]
    result = np.diag(load.T @ np.linalg.solve(K, load)) / [4, .4]
    omega = math.sqrt(np.linalg.eigvalsh(K)[-1] / .35)
    return *result, omega


def snap():
    a, L = .2, math.hypot(.2, .05)
    ycrit = math.sqrt((a*a*L)**(2/3) - a*a)

    def resist(y):
        return 2e5 * y * (L/math.hypot(a, y) - 1)

    sol = solve_ivp(lambda t, q: [q[1], resist(q[0])-75*t-40*q[1]],
                    (0, 2.5), [.05, 0], events=lambda t, q: q[0]-ycrit,
                    method="DOP853", rtol=1e-11, atol=1e-13)
    if not sol.success:
        raise RuntimeError(sol.message)
    return resist(ycrit), 75*sol.t_events[0][0]


def port():
    # Independent planar Lagrange coordinates in the sphere COM frame.
    # q = relative x,y, sphere angle and their time derivatives.
    def rhs(t, q):
        x, y, angle, vx, vy, spin = q
        rx, ry = -.1*math.sin(angle), .1*math.cos(angle)
        dx, dy = x-rx, y-ry
        k = 20000*(1-.25/math.hypot(dx, dy))
        return vx, vy, spin, -1.25*k*dx, -1.25*k*dy, k*(rx*dy-ry*dx)/.025

    sol = solve_ivp(rhs, (0, .2), [.25, .1, 0, -2, 0, 0],
                    method="DOP853", rtol=1e-11, atol=1e-13)
    if not sol.success:
        raise RuntimeError(sol.message)
    return sol.y[-1, -1]


def impacts(limit, speed=3.2, hits=6):
    # Exact oscillator between alternating kicks. Once yielding, relative
    # acceleration is constant until reversal or fracture, then either
    # elastic motion at yield amplitude or free flight. No time stepping.
    w, y, accel = 200., .01, 400.
    e = v = travel = 0.
    for i in range(hits):
        v += (-1)**i * speed
        amp = math.hypot(e, v/w)
        dt = .1
        if amp > y*(1+1e-12):
            phase = math.atan2(e, v/w)
            alpha = math.asin(y/amp)
            enter, sign = min((((a-phase) % (2*math.pi))/w, s)
                              for a, s in [(alpha, 1), (math.pi+alpha, -1)])
            u = w*math.sqrt(amp*amp-y*y)
            flow = .5*u*u/accel
            if travel+flow >= limit:
                b = math.sqrt(u*u - 2*accel*(limit-travel))
                return limit, .1*i + enter + (u-b)/accel
            dt -= enter + u/accel
            if dt < 0:
                raise ValueError("kick spacing shorter than plastic excursion")
            travel += flow
            e, v = sign*y, 0
        c, s = math.cos(w*dt), math.sin(w*dt)
        e, v = e*c+v*s/w, v*c-e*w*s
    return travel, -1


def index(r):
    return r["test"], r["method"], int(r["sub"]), int(r["iterations"])


rows = {index(r): r for r in table("trials")}
cost = {index(r): r for r in table("cost")}
bend, twist, omega = truss()
static, dynamic = snap()
spin = port()
travel, no_break = impacts(.018)
_, failure = impacts(.009)
_, extreme = impacts(.018, 45, 1)
plastic = impacts(1, hits=1)[0]
lines = [
    f"{len(rows)} combinations, {sum(not r['completed'] for r in rows.values())} guard stops",
    f"Linear truss  {bend*1000:.7f} mm, {twist*1000:.7f} mrad, omega_max {omega:.3f} rad/s",
    f"Explicit linear stability needs sub > {omega/480:.3f} (100x k > {omega/48:.3f})",
    f"Snap-through  static {static:.5f} N, ramp {dynamic:.5f} N",
    f"Port at 0.2 s  {spin:.6f} rad/s",
    f"Plastic set {plastic*1000:.6f} mm, accumulated {travel*1000:.6f} mm, strong break {no_break:g}",
    f"Weak break {failure*1000:.6f} ms, extreme break {extreme*1000:.6f} ms",
    "",
    "method sub it    bend%  twist%   set%    osc%    port%   frame_J  cuts  frame_p95_us",
]
for key, timing in cost.items():
    test, method, sub, it = key
    if test != "frame":
        continue

    def error(test, col, ref):
        r = rows[test, method, sub, it]
        return 100*(r[col]/ref-1) if r["completed"] else float("nan")

    osc = 100*(rows["elastic", method, sub, it]["E1_J"]-.5)/.25
    lines.append(f"{method:6} {sub:3} {it:2} {error('bend','at_1s',bend):8.3f} "
                 f"{error('twist','at_1s',twist):7.3f} {error('plastic','max_set_m',plastic):7.2f} "
                 f"{osc:7.2f} {error('port','final',spin):8.2f} {rows[key]['max_dE_J']:8.3f} "
                 f"{rows['crush',method,sub,it]['cuts']:5g} {timing['p95_us']:12.2f}")

# Smoke checks for the recommended solver. These do not qualify real materials.
def sample(test, field, sub=16):
    r = rows[test, "verlet", sub, 1]
    if not r["completed"]:
        raise RuntimeError(f"{test} incomplete")
    return r[field]


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


check(len(rows) == 13*46 and len(cost) == 66, "incomplete sweep")
for test, field, ref, sub, tol in [
    ("bend", "at_1s", bend, 16, .001), ("twist", "at_1s", twist, 16, .001),
    ("stiff", "at_1s", bend/100, 64, .001), ("snap", "limit_N", dynamic, 16, .001),
    ("port", "final", spin, 16, .002), ("plastic", "max_set_m", plastic, 16, .002),
    ("repeat", "travel_m", travel, 16, .01), ("weak", "break_s", failure, 16, .003),
    ("extreme", "break_s", extreme, 64, .11)
]:
    check(abs(sample(test, field, sub)/ref-1) < tol, test)
for test in ["bend", "twist"]:
    check(abs(sample(test, "final")) < 1e-7, "elastic recovery")
check(sample("repeat", "break_s") == no_break == -1, "spurious failure")
check(sample("fold", "overlap_m") < 1e-6 and abs(sample("fold", "minimum")) < 1e-6, "fold")
for test in ["frame", "crush", "port", "elastic"]:
    check(sample(test, "max_dE_J")/sample(test, "E0_J") < .005, f"{test} energy")
    check(max(sample(test, "max_dP_Ns"), sample(test, "max_dL_Nms")) < .0001, f"{test} momentum")
check(sample("frame", "islands") == 1 and sample("crush", "islands") == 2, "component graph")
check(sample("crush", "cuts") == sample("crush", "cuts", 64) == 12, "cut count")
lines += ["", "sled sub   impulse_Ns  last_contact_s   final_dx_m  rider_px_Ns   max_dPx_Ns"]
sled = list(table("sled"))
for sub in [1, 4, 8, 16]:
    for j in [0, -600]:
        run = [r for r in sled if r["sub"] == sub and r["impulse_Ns"] == j]
        final = run[-1]
        last = max(r["t_s"] for r in run if r["contact"])
        lines.append(f"{sub:8} {j:12} {last:15.6f} {final['relative_x_m']:12.6f} "
                     f"{final['rider_px_Ns']:12.5f} {final['max_dPx_Ns']:12.6g}")
        check(len(run) == 144 and final["max_dPx_Ns"] < .01, "sled momentum")
        if j:
            check(0 < last < .1 and final["relative_x_m"] > 2 and final["rider_px_Ns"] < -1, "release")
        else:
            check(last == .4 and abs(final["relative_x_m"]) < .001, "seat")
lines += ["", "Numerical regression checks passed. Synthetic fixtures only."]
report = "\n".join(lines)+"\n"
print(report)
(root/"summary.txt").write_text(report)


"""Variable sweep -> dataset.csv for the AI model (rubric item 4, L3). Half the cases near the passing band.

Each case = one set of design variables -> the same engine the screen uses:
layout + interference checks (engine/layout.py) and the frame beam FEM + automatic reinforcement
(engine/frame_fem.py). The FEM inputs (FFU / robot / LPM mass, robot reaction force, profile) are swept too,
otherwise every case would get the same reinforcement.
Columns: in_* = inputs, out_* = engine results (targets), t_* = calculation time.
"""
import csv, os, random, time
from concurrent.futures import ProcessPoolExecutor, as_completed

# variable ranges for the sweep (same limits as the screen)
SWEEP = {
    "reach":      {"type": "int", "min": 900, "max": 1100, "step": 5},
    "z_stroke":   {"type": "int", "min": 250, "max": 600, "step": 10},
    "twin_chuck": {"type": "choice", "values": [True, False]},
    "pedestal_h": {"type": "int", "min": 0, "max": 300, "step": 10},
    "lpm_layout": {"type": "choice", "values": ["left", "right", "split"]},
    "lp_height":  {"type": "int", "min": 850, "max": 950, "step": 5},
    "aligner_pos": {"type": "choice", "values": ["auto", "left", "right"]},
    # structural inputs (stage ② 하중 card)
    "ffu_kg":      {"type": "int", "min": 50, "max": 100, "step": 5},
    "robot_kg":    {"type": "int", "min": 40, "max": 120, "step": 5},
    "robot_force": {"type": "int", "min": 50, "max": 300, "step": 10},
    "lpm_kg":      {"type": "int", "min": 0, "max": 60, "step": 5},
    "profile":     {"type": "choice", "values": ["30x30", "40x40"]},
}
FEM_DEFAULT = {"ffu_kg": 70, "robot_kg": 70, "robot_force": 100, "lpm_kg": 0, "profile": "30x30"}
# half of the cases come from this narrower band around the passing designs (else ~4 % pass)
NEAR = {"reach": {"type": "int", "min": 1045, "max": 1100, "step": 5},
        "z_stroke": {"type": "int", "min": 320, "max": 400, "step": 10},
        "pedestal_h": {"type": "int", "min": 120, "max": 180, "step": 10},
        "lp_height": {"type": "int", "min": 885, "max": 915, "step": 5},
        "lpm_layout": {"type": "choice", "values": ["left", "right"]},
        "aligner_pos": {"type": "choice", "values": ["auto", "auto", "left", "right"]}}
RF_KEYS = ["robot_foot", "robot_grid", "upgrade", "post_4080", "front_top", "side_knee", "rear_brace", "ffu_ring"]
IN_COLS = ["in_reach_mm", "in_z_stroke_mm", "in_twin_chuck", "in_pedestal_mm", "in_lpm_layout", "in_lp_height_mm", "in_aligner_pos",
           "in_ffu_kg", "in_robot_kg", "in_robot_force_n", "in_lpm_kg", "in_profile"]
OUT_COLS = ["out_ok", "out_n_fail", "out_interference", "out_min_clear_mm", "out_efem_D_mm", "out_robot_x_mm",
            "out_swing_r_mm", "out_t_cycle_s", "out_fem_dmax_mm", "out_fem_d_ffu_mm", "out_fem_d_robot_mm",
            "out_fem_smax_mpa", "out_fem_f1_hz", "out_fem_frame_kg", "out_fem_ok",
            # after the automatic reinforcement (same engine as the 자동 보강 button)
            "out_rf_n", "out_rf_dmax_mm", "out_rf_d_ffu_mm", "out_rf_d_robot_mm", "out_rf_smax_mpa", "out_rf_f1_hz",
            "out_rf_frame_kg", "out_rf_ok"] + [f"out_rf_{k}" for k in RF_KEYS] + ["out_rf_applied"]
T_COLS = ["t_layout_s", "t_fem_s", "t_total_s"]
COLS = ["case"] + IN_COLS + OUT_COLS + T_COLS + ["fail_items"]


def sample(n, seed=1, ranges=None, near=0.5):
    R0 = dict(SWEEP, **(ranges or {}))
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        R = dict(R0, **NEAR) if rnd.random() < near else R0
        p = {}
        for k, r in R.items():
            if r["type"] == "choice":
                p[k] = rnd.choice(r["values"])
            else:
                k_steps = int((r["max"] - r["min"]) // r["step"])
                p[k] = r["min"] + r["step"] * rnd.randint(0, k_steps)
        out.append(p)
    return out


def evaluate(p):
    """one case -> row dict (also used by the screen for 'engine value' next to the AI prediction)"""
    from . import layout as L, frame_fem as FF
    fe = {k: p.get(k, v) if p.get(k) is not None else v for k, v in FEM_DEFAULT.items()}
    opts = {"profile": str(fe["profile"]), "loads": {k: float(fe[k]) for k in ("ffu_kg", "robot_kg", "robot_force", "lpm_kg")}}
    t0 = time.time()
    lay = L.build_layout(L.norm_params(p))
    t1 = time.time()
    ck = lay["checks"]
    t_cycle = lay["plan"]["frames"][-1]["t"] if lay["plan"]["frames"] else 0.0
    row = {"in_reach_mm": p["reach"], "in_z_stroke_mm": p["z_stroke"], "in_twin_chuck": int(bool(p["twin_chuck"])),
           "in_pedestal_mm": p["pedestal_h"], "in_lpm_layout": p["lpm_layout"], "in_lp_height_mm": p["lp_height"],
           "in_aligner_pos": p.get("aligner_pos", "auto"),
           "in_ffu_kg": fe["ffu_kg"], "in_robot_kg": fe["robot_kg"], "in_robot_force_n": fe["robot_force"],
           "in_lpm_kg": fe["lpm_kg"], "in_profile": fe["profile"],
           "out_ok": int(ck["n_fail"] == 0), "out_n_fail": ck["n_fail"], "out_interference": ck["interference"],
           "out_min_clear_mm": ck["min_clear"], "out_efem_D_mm": lay["frame"]["D"],
           "out_robot_x_mm": round(lay["robot"]["base"][0], 1), "out_swing_r_mm": round(lay["robot"].get("swing_r", 0), 1),
           "out_t_cycle_s": round(t_cycle, 2),
           "fail_items": " / ".join(c["name"] for c in ck["items"] if not c["ok"])}
    try:
        out, _, _ = FF.run(lay, dict(opts, mode="analyze"))
        h = out["history"][-1]
        row.update({"out_fem_dmax_mm": h["dmax"], "out_fem_d_ffu_mm": h["d_ffu"], "out_fem_d_robot_mm": h["d_robot"],
                    "out_fem_smax_mpa": h["smax"], "out_fem_f1_hz": h["f"][0] if h["f"] else "",
                    "out_fem_frame_kg": h["frame_kg"], "out_fem_ok": int(h["ok"])})
        out, _, _ = FF.run(lay, dict(opts, mode="reinforce"))
        h = out["history"][-1]; ap = list(h["applied"])
        row.update({"out_rf_n": len(ap), "out_rf_dmax_mm": h["dmax"], "out_rf_d_ffu_mm": h["d_ffu"], "out_rf_d_robot_mm": h["d_robot"],
                    "out_rf_smax_mpa": h["smax"], "out_rf_f1_hz": h["f"][0] if h["f"] else "", "out_rf_frame_kg": h["frame_kg"],
                    "out_rf_ok": int(h["ok"]), "out_rf_applied": "+".join(ap)})
        row.update({f"out_rf_{k}": int(k in ap) for k in RF_KEYS})
    except Exception as e:                      # keep the case, mark FEM as missing
        row["fail_items"] += f" / FEM 오류: {e}"
    t2 = time.time()
    row.update({"t_layout_s": round(t1 - t0, 3), "t_fem_s": round(t2 - t1, 3), "t_total_s": round(t2 - t0, 3)})
    return row


def _eval_i(args):
    i, p = args
    r = evaluate(p); r["case"] = i
    return r


def run(n, out_csv, seed=1, ranges=None, workers=None, progress=None, stop=None):
    """sweep n cases into out_csv. progress(done, n, last_row); stop() -> True to cancel. Returns summary dict."""
    cases = sample(n, seed, ranges)
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    os.makedirs(os.path.dirname(out_csv) or ".", exist_ok=True)
    t0 = time.time(); done = 0; n_ok = 0
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        if workers == 1:
            it = (_eval_i(a) for a in enumerate(cases, 1))
            ex = None
        else:
            import multiprocessing as mp
            for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):   # 1 BLAS thread per worker (else they fight)
                os.environ.setdefault(v, "1")
            ex = ProcessPoolExecutor(workers, mp_context=mp.get_context("spawn"))
            futs = [ex.submit(_eval_i, a) for a in enumerate(cases, 1)]
            it = (fu.result() for fu in as_completed(futs))
        try:
            for r in it:
                w.writerow(r); done += 1; n_ok += r["out_ok"]
                if done % 10 == 0:
                    f.flush()
                if progress:
                    progress(done, n, r)
                if stop and stop():
                    break
        finally:
            if ex is not None:
                ex.shutdown(wait=False, cancel_futures=True)
    return {"n": done, "n_ok": n_ok, "elapsed_s": round(time.time() - t0, 1), "workers": workers, "file": out_csv}


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    out = sys.argv[2] if len(sys.argv) > 2 else "output/dataset.csv"
    s = run(n, out, seed=int(sys.argv[3]) if len(sys.argv) > 3 else 1,
            progress=lambda d, n, r: print(f"\r{d}/{n}", end="", flush=True) if d % 25 == 0 or d == n else None)
    print("\n", s)

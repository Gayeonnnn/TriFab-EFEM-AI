"""AI model of the configurator (rubric item 4, L3/L4): loads a model trained on dataset.csv (train_elice.ipynb on the
Elice GPU) and predicts the engine results instantly from the design variables.

Model file: models/efem_ai_model.json, written by the notebook. Plain numpy forward pass, so the program needs no
PyTorch. Format:
  {"info": {...}, "features": {"num": [...], "cat": {col: [values]}}, "x_mean": [...], "x_std": [...],
   "reg": {"targets": [...], "y_mean": [...], "y_std": [...], "layers": [{"W": [[...]], "b": [...]}, ...]},
   "cls": {"targets": ["out_ok", "out_rf_ok"], "layers": [...]},   (older models: "target": "out_ok", 1 output)
   "search": {"ranges": {col: [lo, hi, step]}, "min_prob": 0.9, "min_clear": 3, "weights": {...}}}
  hidden layers ReLU, last layer linear / sigmoid.
"""
import glob, json, os
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS = os.path.join(ROOT, "models")
LABELS = {"out_min_clear_mm": ("최소 여유", "mm"), "out_efem_D_mm": ("EFEM 깊이 (자동)", "mm"),
          "out_t_cycle_s": ("ATM 1장 왕복", "s"), "out_fem_dmax_mm": ("프레임 최대 변위", "mm"),
          "out_fem_d_ffu_mm": ("FFU 장착부 변위", "mm"), "out_fem_d_robot_mm": ("로봇 장착부 변위", "mm"),
          "out_fem_smax_mpa": ("최대 응력", "MPa"), "out_fem_f1_hz": ("1차 고유진동수", "Hz"),
          "out_n_fail": ("불합격 항목 수", "건"), "out_rf_n": ("보강 부재 수", "개"),
          "out_rf_dmax_mm": ("최대 변위 (보강 후)", "mm"), "out_rf_d_ffu_mm": ("FFU 장착부 변위 (보강 후)", "mm"),
          "out_rf_d_robot_mm": ("로봇 장착부 변위 (보강 후)", "mm"), "out_rf_smax_mpa": ("최대 응력 (보강 후)", "MPa"),
          "out_rf_f1_hz": ("1차 고유진동수 (보강 후)", "Hz"), "out_rf_frame_kg": ("프레임 질량 (보강 후)", "kg"), "out_interference": ("간섭 수", "건"), "out_swing_r_mm": ("로봇 선회 반경", "mm")}
# screen params -> dataset input columns
IN_MAP = {"in_reach_mm": "reach", "in_z_stroke_mm": "z_stroke", "in_twin_chuck": "twin_chuck", "in_pedestal_mm": "pedestal_h",
          "in_lpm_layout": "lpm_layout", "in_lp_height_mm": "lp_height", "in_aligner_pos": "aligner_pos",
          # structural inputs (stage ② 하중 card; defaults = program defaults)
          "in_ffu_kg": "ffu_kg", "in_robot_kg": "robot_kg", "in_robot_force_n": "robot_force", "in_lpm_kg": "lpm_kg",
          "in_profile": "profile"}
FEM_DEFAULT = {"ffu_kg": 70, "robot_kg": 70, "robot_force": 100, "lpm_kg": 0, "profile": "30x30"}
DESIGN_KEYS = {"reach": "리치", "z_stroke": "Z 스트로크", "pedestal_h": "받침대 높이", "lp_height": "로드포트 높이",
               "profile": "프로파일"}
_cache = {}


def model_path():
    fs = sorted(glob.glob(os.path.join(MODELS, "*.json")), key=os.path.getmtime)
    return fs[-1] if fs else None


def load():
    p = model_path()
    if not p:
        return None
    mt = os.path.getmtime(p)
    if _cache.get("key") != (p, mt):
        with open(p, encoding="utf-8") as f:
            _cache.update(key=(p, mt), m=json.load(f))
    return _cache["m"]


def info():
    m = load()
    if not m:
        return {"loaded": False, "folder": MODELS}
    return {"loaded": True, "file": os.path.basename(model_path()), "info": m.get("info", {}),
            "targets": [{"key": t, "label": LABELS.get(t, (t, ""))[0], "unit": LABELS.get(t, ("", ""))[1]} for t in m["reg"]["targets"]],
            "has_cls": "cls" in m, "cls_targets": cls_targets(m), "can_search": True}


def cls_targets(m):
    c = m.get("cls")
    if not c:
        return []
    return list(c.get("targets") or [c.get("target", "out_ok")])


def row_from_params(p):
    v = {}
    for col, k in IN_MAP.items():
        x = p.get(k)
        if x is None and k in FEM_DEFAULT:
            x = FEM_DEFAULT[k]
        if col == "in_twin_chuck":
            x = int(bool(x))
        if col == "in_aligner_pos" and x in (None, "none"):
            x = "auto" if x is None else x
        v[col] = x
    return v


def features(m, row):
    f = m["features"]
    x = [float(row[c]) for c in f["num"]]
    for c, vals in f["cat"].items():
        x += [1.0 if str(row[c]) == str(v) else 0.0 for v in vals]
    x = np.asarray(x, float)
    return (x - np.asarray(m["x_mean"])) / np.asarray(m["x_std"])


def _forward(layers, x, last="linear"):
    h = x
    for i, L in enumerate(layers):
        h = h @ np.asarray(L["W"]).T + np.asarray(L["b"])
        if i < len(layers) - 1:
            h = np.maximum(h, 0.0)
    if last == "sigmoid":
        h = 1.0 / (1.0 + np.exp(-h))
    return h


def predict(params):
    m = load()
    if not m:
        return None
    row = row_from_params(params)
    x = features(m, row)
    r = m["reg"]
    y = _forward(r["layers"], x) * np.asarray(r["y_std"]) + np.asarray(r["y_mean"])
    out = {t: float(v) for t, v in zip(r["targets"], y)}
    if "cls" in m:
        pc = np.atleast_1d(_forward(m["cls"]["layers"], x, "sigmoid").ravel())
        for t, v in zip(cls_targets(m), pc):
            out[t + "_prob"] = float(v)
    return out


# ---------------------------------------------------------------- AI design search ('추천' button)
DEF_SEARCH = {"ranges": {"in_reach_mm": [900, 1100, 5], "in_z_stroke_mm": [250, 600, 10],
                         "in_pedestal_mm": [0, 300, 10], "in_lp_height_mm": [850, 950, 5]},
              "min_prob": 0.9, "min_clear": 3.0, "weights": {"reach": 0.4, "clear": 0.3, "rf_dmax": 0.3}}


def _batch(m, rows):
    """rows: dict col -> np.array (n,) -> (reg matrix (n, k), {cls target: prob (n,)})"""
    f = m["features"]; n = len(next(iter(rows.values())))
    cols = [np.asarray(rows[c], float) for c in f["num"]]
    for c, vals in f["cat"].items():
        a = np.asarray(rows[c]).astype(str)
        cols += [(a == str(v)).astype(float) for v in vals]
    X = (np.column_stack(cols) - np.asarray(m["x_mean"])) / np.asarray(m["x_std"])
    r = m["reg"]
    Y = _forward(r["layers"], X) * np.asarray(r["y_std"]) + np.asarray(r["y_mean"])
    P = {}
    if "cls" in m:
        pc = _forward(m["cls"]["layers"], X, "sigmoid").reshape(n, -1)
        P = {t: pc[:, j] for j, t in enumerate(cls_targets(m))}
    return Y, P


def search(params, n=20000, seed=0, verify=15):
    """AI asks n design combinations at once, keeps the user's LPM layout / twin chuck / aligner choice,
    filters (pass prob, after-reinforcement pass prob, predicted clearance), scores and verifies the best
    few with the real engine. Returns a recommend dict or None (no model / nothing verified)."""
    import time
    from . import layout as L
    m = load()
    if not m or "cls" not in m:
        return None
    S = dict(DEF_SEARCH); S.update(m.get("search") or {})
    W = dict(DEF_SEARCH["weights"]); W.update(S.get("weights") or {})
    t0 = time.time()
    rng = np.random.default_rng(seed)
    base = row_from_params(params)
    rows = {}
    # most candidates change only 1 or 2 variables (a small change to the current design is easier to adopt)
    keys = list(S["ranges"])
    k_chg = rng.choice([1, 2, len(keys)], n, p=[0.4, 0.3, 0.3])
    order = np.argsort(rng.random((n, len(keys))), axis=1)
    for j, c in enumerate(keys):
        lo, hi, st = S["ranges"][c]
        v = lo + st * rng.integers(0, int(round((hi - lo) / st)) + 1, n)
        keep = np.argwhere(order == j)[:, 1] >= k_chg            # this variable's rank >= number to change -> unchanged
        rows[c] = np.where(keep, float(base[c]), v).astype(float)
    free = S.get("free_cat") or {}
    for c in m["features"]["cat"]:
        if c in free and c not in ("in_lpm_layout", "in_profile"):   # profile is decided in stage 2 (structure), not by the layout search
            rows[c] = np.where(rng.random(n) < 0.3, rng.choice(np.asarray(free[c], dtype=object), n), base[c]).astype(object)
    for c in ("in_twin_chuck", "in_lpm_layout", "in_aligner_pos", "in_profile"):
        if c not in rows:
            rows[c] = np.full(n, base[c], dtype=object)
    for c in m["features"]["num"]:
        if c not in rows:
            rows[c] = np.full(n, float(base[c]))
    rows["in_reach_mm"][0] = base["in_reach_mm"]          # current design is candidate 0
    Y, P = _batch(m, rows)
    tg = m["reg"]["targets"]
    col = lambda t: Y[:, tg.index(t)] if t in tg else np.zeros(n)
    clear, rfd = col("out_min_clear_mm"), col("out_rf_dmax_mm")
    ok = clear >= min(0.0, S["min_clear"])        # engine verification below decides; keep near-zero designs
    for t in ("out_ok", "out_rf_ok"):            # out_rf_upgrade etc. are information, not a filter
        if t in P:
            ok &= P[t] >= S["min_prob"]
    idx = np.flatnonzero(ok)
    t_ai = time.time() - t0
    if not len(idx):
        return {"ai": True, "found": False, "n": n, "t_ai_s": round(t_ai, 3)}
    nz = lambda a: (a - a.min()) / (a.max() - a.min() + 1e-9)
    reach = rows["in_reach_mm"][idx].astype(float)
    score = W["reach"] * nz(reach) + W["clear"] * (1 - nz(clear[idx])) + W["rf_dmax"] * nz(rfd[idx])
    # the screen recommends a change to the CURRENT design: prefer the fewest / smallest changes
    chg = np.zeros(len(idx))
    for c, (lo, hi, st) in S["ranges"].items():
        chg += np.abs(rows[c][idx].astype(float) - float(base[c])) / (hi - lo)
        chg += 0.15 * (rows[c][idx].astype(float) != float(base[c]))
    if "in_profile" in rows:
        chg += 0.3 * (rows["in_profile"][idx].astype(str) != str(base["in_profile"]))
    score = score + 1.5 * chg
    order = idx[np.argsort(score)]
    seen, tried = set(), []
    for i in order:
        cand = {IN_MAP[c]: rows[c][i] for c in rows if c in IN_MAP}
        key = tuple(sorted((k, str(v)) for k, v in cand.items()))
        if key in seen:
            continue
        seen.add(key)
        p2 = dict(params)
        p2.update(reach=int(cand["reach"]), z_stroke=int(cand["z_stroke"]), pedestal_h=int(cand["pedestal_h"]),
                  lp_height=int(cand["lp_height"]), profile=str(cand.get("profile", base["in_profile"])))
        params = dict(params, profile=params.get("profile") or base["in_profile"])
        lay = L.build_layout(p2)
        tried.append(lay["checks"]["n_fail"])
        if lay["checks"]["n_fail"] == 0:
            # engine-checked: put back any changed variable that is not needed (smallest change that still passes)
            for k in DESIGN_KEYS:
                if k in params and str(p2[k]) != str(params[k]):
                    p3 = dict(p2); p3[k] = params[k]
                    l3 = L.build_layout(p3); tried.append(l3["checks"]["n_fail"])
                    if l3["checks"]["n_fail"] == 0:
                        p2, lay = p3, l3
            same = lambda a, b: (abs(float(a) - float(b)) < 1e-6) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else str(a) == str(b)
            changed = {k: p2[k] for k in DESIGN_KEYS if not same(p2[k], params.get(k))}
            fmt = lambda v: f"{float(v):g}" if isinstance(v, (int, float)) else str(v)
            txt = ", ".join(f"{DESIGN_KEYS[k]} {fmt(params.get(k))}→{fmt(v)}" + ("" if k == "profile" else " mm") for k, v in changed.items())
            return {"ai": True, "found": True, "reach": p2["reach"], "D": lay["frame"]["D"], "set": changed,
                    "pred": {"min_clear": round(float(clear[i]), 1), "rf_dmax": round(float(rfd[i]), 3),
                             **{t: round(float(P[t][i]), 3) for t in P}},
                    "min_clear": lay["checks"]["min_clear"], "n": n, "n_ok": int(len(idx)), "n_verify": len(tried),
                    "t_ai_s": round(t_ai, 3), "t_s": round(time.time() - t0, 2),
                    "text": f"AI가 설계 {n:,}개를 {t_ai:.2f}초에 평가해 조건 만족 {len(idx):,}개 중 최적안을 골랐고, 엔진으로 다시 계산해 통과를 확인했습니다: {txt} (EFEM 깊이 {lay['frame']['D']:.0f} mm, 최소 여유 {lay['checks']['min_clear']:.1f} mm)."}
        if len(tried) >= verify:
            break
    return {"ai": True, "found": False, "n": n, "n_ok": int(len(idx)), "n_verify": len(tried), "t_ai_s": round(t_ai, 3)}

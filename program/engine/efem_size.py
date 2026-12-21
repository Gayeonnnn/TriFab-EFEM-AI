"""AI 추천 EFEM 규격 (가로 x 깊이 x 높이) - train_elice.ipynb 5-2/5-3 셀과 같은 계산을 프로그램 안에서 실행.

1) AI 모델로 설계 조합 N개를 한 번에 평가 -> 조건 만족(배치 통과·보강 후 통과 확률 0.9 이상, 최소 여유 5 mm 이상)
2) 프로파일(30x30 / 40x40)마다 상위 N_EACH개를 엔진(배치 검증 + 구조해석·자동 보강)으로 다시 계산해 1개씩 고름
   30x30은 '30x30 그대로' 비교하려고 자동 보강에서 단면 상향(upgrade)을 뺌
3) 고른 설계의 EFEM 규격을 장비 크기 + 근거 있는 여유(MARGIN)로 다시 계산 (가로는 10 mm씩 줄여 보며 최소값,
   높이는 로봇 최고점·SEMI E63 장착면·LPM 창·뒷면 슬릿 중 가장 높은 것 + FFU), 그 크기로 구조를 다시 확인
프로그램의 기본 프레임(팀 모델 1380 x 850 x 1900)은 바꾸지 않습니다 (계산 중에만 잠깐 바꾸고 되돌림).
"""
import copy, math, threading, time
import numpy as np
from . import layout as EL, frame_fem as EFF, ai_model

MARGIN = {
    "SWING": 30.0,       # 로봇 선회 반경·최고점·링크 하면 여유 [mm] - Kawasaki 특허 USRE45772E1: 링크-뒷벽 간격 Q = 30 mm
    "CLR": 10.0,         # 그 밖의 장비-벽·가로재 조립 여유 [mm] - 공차 누적 약 5 mm x 안전율 2
    "LP_PITCH": 505.0,   # 로드포트 1대 정면 폭 [mm] - SEMI E63 (BOLTS)
    "BOLTS_TOP": 1386.0, # 로드포트 장착면 높이 [mm, 바닥 기준] - SEMI E63 BOLTS
    "WAFER_R": 150.0,    # 300 mm 웨이퍼 반지름
}
MARGIN_WHY = {
    "SWING": "Kawasaki 특허 USRE45772E1 - 로봇 링크와 뒷벽 간격 30 mm",
    "CLR": "공차 누적 약 5 mm × 안전율 2 (프로파일 절단·조립 직각도·FFU 처짐)",
    "LP_PITCH": "SEMI E63 (BOLTS) 로드포트 1대당 정면 폭 약 505 mm",
    "BOLTS_TOP": "SEMI E63 BOLTS 장착면 바닥~1386 mm → FFU 받침 가로재는 그 위",
    "WAFER_R": "300 mm 웨이퍼 반지름 (얼라이너 위 웨이퍼가 옆벽에 닿지 않게)",
}
REF = "참고 상용 2포트 EFEM: Hirata 정면 폭 1290 mm · Hine DLP-300 1377 × 760 × 2034.5 mm (팀 모델 1380 × 850 × 1900)"
RANGES = {"in_reach_mm": (900, 1100, 5), "in_z_stroke_mm": (250, 600, 10), "in_pedestal_mm": (0, 300, 10),
          "in_lp_height_mm": (850, 950, 5)}
MIN_PROB, MIN_CLEAR = 0.9, 5.0
AI_CLEAR_SAFE = 5.0      # AI 여유 예측 오차(시험 MAE 약 4 mm)만큼 더 여유 있는 후보만 엔진으로 확인 → 배치 불합격으로 버리는 계산을 줄임
W_PICK = {"frame_kg": 0.4, "rf_dmax": 0.3, "min_clear": 0.3}
NAMES = {"d_ffu": ("FFU 변위", "crit_ffu", ">"), "d_robot": ("로봇 변위", "crit_robot", ">"),
         "smax": ("응력", "crit_stress", ">"), "f1": ("1차 진동수", "crit_f1", "<")}
PROF_MM = {"30x30": 30.0, "40x40": 40.0}
LOCK = threading.Lock()          # EL.FRAME을 잠깐 바꾸므로 동시에 두 번 돌지 않게
ceil10 = lambda v: int(math.ceil(v / 10.0) * 10)


def _cands(prof):
    return [c for c in EFF.DEFAULT_CANDIDATES if not (prof == "30x30" and c == "upgrade")]


def _fem(lay, prof, loads, crit):
    out, _, _ = EFF.run(lay, {"profile": prof, "loads": loads, "mode": "reinforce", "candidates": _cands(prof)})
    h = out["history"][-1]
    v = {"d_ffu": h["d_ffu"], "d_robot": h["d_robot"], "smax": h["smax"], "f1": h["f"][0] if h["f"] else 0.0}
    fails = [f"{NAMES[k][0]} {v[k]:.3g}" for k in v
             if (v[k] > crit[NAMES[k][1]] if NAMES[k][2] == ">" else v[k] < crit[NAMES[k][1]])]
    return h, v, fails


def _eng_check(p, prof, loads, crit):
    lay = EL.build_layout(EL.norm_params(p)); ck = lay["checks"]
    h, v, fails = _fem(lay, prof, loads, crit)
    lay_fail = [c["name"] for c in ck["items"] if not c["ok"]]
    return {"ok": int(ck["n_fail"] == 0 and not fails), "D": lay["frame"]["D"], "min_clear": ck["min_clear"],
            "rf_n": len(h["applied"]), "d_ffu": v["d_ffu"], "d_robot": v["d_robot"], "smax": v["smax"], "f1": v["f1"],
            "frame_kg": h["frame_kg"], "reinforce": h["applied"], "fail": " / ".join(lay_fail + fails) or "-"}


def _extra_ok(lay):
    fr, al = lay["frame"], lay["aligner"]
    if max(abs(x) for x in fr["lpm_x"]) + MARGIN["LP_PITCH"] / 2 > fr["W"] / 2:
        return False, "로드포트 장착 폭 (505 mm/대)"
    if fr["W_in"] < EL.FFU["w"] + 2 * MARGIN["CLR"]:
        return False, "FFU 폭 1175 mm"
    if al.get("enabled", True) and abs(al["wafer"][0]) + MARGIN["WAFER_R"] + MARGIN["CLR"] > fr["W_in"] / 2:
        return False, "얼라이너 (웨이퍼 지름 300 mm)"
    return True, ""


def size_efem(p, prof, loads, crit):
    """설계 p를 근거 있는 여유로 감싸는 최소 EFEM 규격. EL.FRAME은 끝나면 원래대로."""
    F0 = copy.deepcopy(EL.FRAME)
    FFU_H = EL.FFU["z_hi"] - EL.FFU["z_lo"]
    TOP_ALLOW = F0["H"] - F0["ffu_bar_z"] - FFU_H
    p = dict(p, clear=MARGIN["SWING"])
    LOCK.acquire()
    try:
        best_W, why = None, ""
        def fits(W):
            EL.FRAME.update(F0); EL.FRAME["W"] = float(W)
            lay = EL.build_layout(EL.norm_params(p))
            ok, why2 = _extra_ok(lay)
            if lay["checks"]["n_fail"] or not ok:
                return False, why2 or [c["name"] for c in lay["checks"]["items"] if not c["ok"]][0]
            return True, ""
        # 50 mm 간격으로 먼저 줄여 보고, 처음 안 맞는 곳에서 10 mm 간격으로 다시 확인 (계산 횟수 약 1/3)
        for W in range(int(F0["W"]) + 100, 1099, -50):
            ok, w2 = fits(W)
            if ok:
                best_W = W
            else:
                why = w2
                if best_W is not None:
                    break
        if best_W is not None:
            for W in range(best_W - 10, best_W - 50, -10):
                ok, w2 = fits(W)
                if not ok:
                    why = w2; break
                best_W = W
        if best_W is None:
            return {"found": False, "fail": "이 여유로는 배치 불가: " + why}
        EL.FRAME.update(F0); EL.FRAME["W"] = float(best_W)
        lay = EL.build_layout(EL.norm_params(p)); fr = lay["frame"]
        m_top = next(float(c["value"].split()[0]) for c in lay["checks"]["items"] if c["name"] == "로봇 최고점 vs FFU 하면")
        robot_top = fr["ffu_bar_z"] - m_top
        need = {"로봇 최고점 + 30": robot_top + MARGIN["SWING"],
                "로드포트 장착면 (SEMI E63)": MARGIN["BOLTS_TOP"] - fr["z"] + PROF_MM[prof],
                "정면 LPM 창": fr["front_win"]["z1"] + PROF_MM[prof] + MARGIN["CLR"],
                "뒷면 슬릿": fr["rear_win"]["z1"] + PROF_MM[prof] + MARGIN["CLR"]}
        h_by = max(need, key=need.get)
        bar = ceil10(need[h_by])
        H = ceil10(bar + FFU_H + TOP_ALLOW)
        EL.FRAME["ffu_bar_z"] = float(bar); EL.FRAME["H"] = float(H)
        lay = EL.build_layout(EL.norm_params(p))
        h, v, fails = _fem(lay, prof, loads, crit)
        lay_f = [c["name"] for c in lay["checks"]["items"] if not c["ok"]]
        return {"found": True, "W": best_W, "D": round(lay["frame"]["D"]), "H": H, "H_floor": round(H + lay["frame"]["z"]),
                "W_limit": why, "H_limit": h_by, "ffu_bottom": bar,
                "ok": int(not lay_f and not fails), "fail": " / ".join(lay_f + fails) or "-",
                "rf_n": len(h["applied"]), "reinforce": h["applied"], "d_ffu": round(v["d_ffu"], 3),
                "d_robot": round(v["d_robot"], 4), "smax": round(v["smax"], 1), "f1": round(v["f1"], 2),
                "frame_kg": round(h["frame_kg"], 1)}
    finally:
        EL.FRAME.clear(); EL.FRAME.update(F0)
        LOCK.release()


def current(params, fem=None, crit=None):
    """지금 화면 설계(②단계 프로파일·하중)를 근거 있는 여유로 감싼 EFEM 규격."""
    fem = dict(ai_model.FEM_DEFAULT, **{k: v for k, v in (fem or {}).items() if v is not None})
    prof = str(fem.pop("profile", "30x30"))
    crit = dict(EFF.CRIT_DEFAULT, **(crit or {}))
    t0 = time.time()
    keys = ("reach", "z_stroke", "twin_chuck", "pedestal_h", "lpm_layout", "lp_height", "aligner_pos")
    p = {k: params[k] for k in keys if k in params}
    sz = size_efem(p, prof, fem, crit)
    return {"ok": True, "mode": "current", "margin": MARGIN, "margin_why": MARGIN_WHY, "ref": REF, "loads": fem,
            "profiles": [{"profile": prof, "found": True, "design": dict(EL.norm_params(p)), "size": sz}],
            "t_s": round(time.time() - t0, 1)}


def _p_from_row(r):
    return {"reach": int(r["in_reach_mm"]), "z_stroke": int(r["in_z_stroke_mm"]), "twin_chuck": bool(int(r["in_twin_chuck"])),
            "pedestal_h": int(r["in_pedestal_mm"]), "lpm_layout": str(r["in_lpm_layout"]), "lp_height": int(r["in_lp_height_mm"]),
            "aligner_pos": str(r["in_aligner_pos"])}


def recommend(loads=None, crit=None, n=200_000, n_each=5, seed=0, progress=None):
    """AI 탐색 -> 프로파일별 1개 추천 -> 추천 EFEM 규격. progress(text)로 진행 상황을 알림."""
    say = progress or (lambda s: None)
    m = ai_model.load()
    if not m or "cls" not in m:
        return {"ok": False, "error": "AI 모델이 없습니다 (models 폴더에 efem_ai_model.json을 넣어 주세요)."}
    loads = dict(ai_model.FEM_DEFAULT, **(loads or {})); loads.pop("profile", None)
    crit = dict(EFF.CRIT_DEFAULT, **(crit or {}))
    t0 = time.time()
    rng = np.random.default_rng(seed)
    rows = {k: (lo + st * rng.integers(0, int((hi - lo) // st) + 1, n)).astype(float) for k, (lo, hi, st) in RANGES.items()}
    rows["in_twin_chuck"] = rng.integers(0, 2, n).astype(float)
    rows["in_lpm_layout"] = rng.choice(np.array(["left", "right", "split"], dtype=object), n)
    rows["in_aligner_pos"] = rng.choice(np.array(["auto", "left", "right"], dtype=object), n)
    rows["in_profile"] = rng.choice(np.array(["30x30", "40x40"], dtype=object), n)
    for col, k in (("in_ffu_kg", "ffu_kg"), ("in_robot_kg", "robot_kg"), ("in_robot_force_n", "robot_force"), ("in_lpm_kg", "lpm_kg")):
        rows[col] = np.full(n, float(loads[k]))
    for c in m["features"]["num"]:
        rows.setdefault(c, np.zeros(n))
    Y, P = ai_model._batch(m, rows)
    t_ai = time.time() - t0
    tg = m["reg"]["targets"]
    col = lambda t: Y[:, tg.index(t)] if t in tg else np.zeros(n)
    clear, rfd = col("out_min_clear_mm"), col("out_rf_dmax_mm")
    ok = clear >= MIN_CLEAR + AI_CLEAR_SAFE
    for t in ("out_ok", "out_rf_ok"):
        if t in P:
            ok &= P[t] >= MIN_PROB
    idx = np.flatnonzero(ok)
    say(f"AI가 설계 {n:,}개를 {t_ai:.2f}초에 평가 → 조건 만족 {len(idx):,}개")
    if not len(idx):
        return {"ok": False, "error": "AI 조건을 만족하는 설계가 없습니다.", "n": n, "t_ai_s": round(t_ai, 3)}
    nz = lambda a: (a - a.min()) / (a.max() - a.min() + 1e-9)
    score = 0.4 * nz(rows["in_reach_mm"][idx]) + 0.3 * (1 - nz(clear[idx])) + 0.3 * nz(rfd[idx])
    keys = list(RANGES) + ["in_twin_chuck", "in_lpm_layout", "in_aligner_pos"]
    result = {"ok": True, "n": n, "n_ok": int(len(idx)), "t_ai_s": round(t_ai, 3), "margin": MARGIN, "margin_why": MARGIN_WHY,
              "ref": REF, "loads": loads, "profiles": []}
    if True:
        up = P.get("out_rf_upgrade")
        for prof in ("30x30", "40x40"):
            sel = idx[np.argsort(score)]
            sel = [i for i in sel if rows["in_profile"][i] == prof]
            if prof == "30x30" and up is not None:          # 30x30은 단면 상향을 못 씀: AI가 40x40 승급이 필요 없다고 본 설계만
                sel = [i for i in sel if up[i] < 0.5]
                if not sel:
                    say("AI 판단: 30×30 프레임은 모두 40×40 승급 필요 → 30×30 계산 생략")
                    result["profiles"].append({"profile": prof, "n_ok": 0, "found": False, "skip": "AI: 40×40 승급 필요"}); continue
            seen, chk, n_lay = set(), [], 0
            for i in sel:
                r = {k: rows[k][i] for k in keys}
                key = tuple(str(r[k]) for k in keys)
                if key in seen:
                    continue
                seen.add(key)
                p = _p_from_row(r)
                n_lay += 1
                if EL.build_layout(EL.norm_params(p))["checks"]["n_fail"]:     # 배치 검증(빠름)에서 떨어지면 구조해석은 생략
                    if n_lay >= 300:
                        break
                    continue
                say(f"{prof} 후보 {len(chk) + 1}/{n_each} 구조해석·자동 보강 확인 중…")
                e = _eng_check(p, prof, loads, crit)
                chk.append(dict(p, **e, ai_clear=round(float(clear[i]), 1), ai_rf_dmax=round(float(rfd[i]), 3)))
                if len(chk) >= n_each:          # 후보 5개를 모두 엔진으로 확인한 뒤 그중 최적을 고름
                    break
            n_prof = int(sum(rows["in_profile"][i] == prof for i in idx))
            if not chk:
                result["profiles"].append({"profile": prof, "n_ok": n_prof, "found": False}); continue
            kg = np.array([c["frame_kg"] for c in chk]); dm = np.array([max(c["d_ffu"], c["d_robot"]) for c in chk])
            mc = np.array([c["min_clear"] for c in chk], float)
            ps = W_PICK["frame_kg"] * nz(kg) + W_PICK["rf_dmax"] * nz(dm) + W_PICK["min_clear"] * (1 - nz(mc))
            best = sorted(range(len(chk)), key=lambda j: (-chk[j]["ok"], ps[j]))[0]
            pick = chk[best]
            say(f"{prof} 추천 설계의 EFEM 규격 계산 중…")
            sz = size_efem({k: pick[k] for k in ("reach", "z_stroke", "twin_chuck", "pedestal_h", "lpm_layout", "lp_height", "aligner_pos")},
                           prof, loads, crit)
            result["profiles"].append({"profile": prof, "found": True, "n_ok": n_prof, "n_check": len(chk), "n_layout": n_lay,
                                       "n_pass": int(sum(c["ok"] for c in chk)), "design": pick, "size": sz,
                                       "candidates": chk})
    passing = [x for x in result["profiles"] if x.get("found") and x["size"].get("found") and x["size"]["ok"]]
    if passing:
        b = min(passing, key=lambda x: x["size"]["frame_kg"])
        result["best"] = b["profile"]
    result["t_s"] = round(time.time() - t0, 1)
    result["mode"] = "ai"
    return result


def to_csv(res, path):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["프로파일", "리치", "Z 스트로크", "받침대", "로드포트 높이", "트윈척", "LPM", "얼라이너",
                    "가로 W", "깊이 D", "높이 H", "바닥부터 높이", "가로 한계", "높이 결정", "FFU 아래면",
                    "기준", "미달 항목", "보강 수", "보강", "FFU 변위", "1차 진동수", "프레임 kg"])
        for x in res.get("profiles", []):
            d, s = x.get("design", {}), x.get("size", {})
            w.writerow([x["profile"], d.get("reach"), d.get("z_stroke"), d.get("pedestal_h"), d.get("lp_height"),
                        int(bool(d.get("twin_chuck"))), d.get("lpm_layout"), d.get("aligner_pos"),
                        s.get("W"), s.get("D"), s.get("H"), s.get("H_floor"), s.get("W_limit"), s.get("H_limit"),
                        s.get("ffu_bottom"), "통과" if s.get("ok") else "미달", s.get("fail"), s.get("rf_n"),
                        "+".join(s.get("reinforce") or []), s.get("d_ffu"), s.get("f1"), s.get("frame_kg")])
        w.writerow([])
        for k, v in MARGIN.items():
            w.writerow(["여유 " + k, v, MARGIN_WHY[k]])
        w.writerow([REF])

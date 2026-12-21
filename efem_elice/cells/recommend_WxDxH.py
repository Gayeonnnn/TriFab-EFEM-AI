# 5-2. 프로파일별 추천 (30x30 1개, 40x40 1개) + 추천 EFEM 규격 (가로 × 깊이 × 높이, 근거 있는 여유)
# 프로파일마다 AI 상위 후보 N_EACH개를 엔진으로 다시 계산하고, 그중 가장 좋은 1개씩 추천합니다.
# 30x30은 '30x30 그대로' 비교하려고 자동 보강에서 단면 상향(30x30 -> 40x40)을 빼고 계산합니다.
N_EACH = 5
W = {"frame_kg": 0.4, "rf_dmax": 0.3, "min_clear": 0.3}   # 같은 프로파일 안에서 고르는 기준: 프레임 무게(가볍게) · 보강 후 최대 변위(작게) · 최소 여유(크게)
sys.path.insert(0, os.getcwd())
from engine import layout as EL, frame_fem as EFF
CRIT_E = EFF.CRIT_DEFAULT
LOADS_E = {"ffu_kg": 70, "robot_kg": 70, "robot_force": 100, "lpm_kg": 0}   # 프로그램 기본 하중
NAMES_E = {"d_ffu": ("FFU 변위", "crit_ffu", ">"), "d_robot": ("로봇 변위", "crit_robot", ">"),
           "smax": ("응력", "crit_stress", ">"), "f1": ("1차 진동수", "crit_f1", "<")}

def eng_check(p, prof):
    lay = EL.build_layout(EL.norm_params(p)); ck = lay["checks"]
    cands = [c for c in EFF.DEFAULT_CANDIDATES if not (prof == "30x30" and c == "upgrade")]
    out, _, _ = EFF.run(lay, {"profile": prof, "loads": LOADS_E, "mode": "reinforce", "candidates": cands})
    h = out["history"][-1]
    v = {"d_ffu": h["d_ffu"], "d_robot": h["d_robot"], "smax": h["smax"], "f1": h["f"][0] if h["f"] else 0.0}
    fails = [f"{NAMES_E[k][0]} {v[k]:.3g}" for k in v
             if (v[k] > CRIT_E[NAMES_E[k][1]] if NAMES_E[k][2] == ">" else v[k] < CRIT_E[NAMES_E[k][1]])]
    lay_fail = [c["name"] for c in ck["items"] if not c["ok"]]
    return {"ok": int(ck["n_fail"] == 0 and not fails), "efem_D_mm": lay["frame"]["D"], "min_clear_mm": ck["min_clear"],
            "cycle_s": lay["plan"]["frames"][-1]["t"] if lay["plan"]["frames"] else 0.0,
            "rf_n": len(h["applied"]), "rf_d_ffu_mm": v["d_ffu"], "rf_d_robot_mm": v["d_robot"], "rf_smax_mpa": v["smax"],
            "rf_f1_hz": v["f1"], "frame_kg": h["frame_kg"], "reinforce": "+".join(h["applied"]),
            "fail": " / ".join(lay_fail + fails) if (lay_fail or fails) else "-"}

KEYS = list(RANGES) + ["in_twin_chuck", "in_lpm_layout", "in_aligner_pos"]
nzp = lambda s: (s - s.min()) / (s.max() - s.min() + 1e-9)
allc, picks = [], []
for prof in ["30x30", "40x40"]:
    g = f[f.in_profile == prof].sort_values("score").drop_duplicates(subset=KEYS).head(N_EACH)
    chk = []
    for r in g.itertuples():
        p = {"reach": int(r.in_reach_mm), "z_stroke": int(r.in_z_stroke_mm), "twin_chuck": bool(r.in_twin_chuck),
             "pedestal_h": int(r.in_pedestal_mm), "lpm_layout": r.in_lpm_layout, "lp_height": int(r.in_lp_height_mm),
             "aligner_pos": r.in_aligner_pos}
        chk.append(dict({"profile": prof, "reach": p["reach"], "z_stroke": p["z_stroke"], "pedestal": p["pedestal_h"],
                         "lp_height": p["lp_height"], "twin_chuck": int(p["twin_chuck"]), "lpm": p["lpm_layout"],
                         "aligner": p["aligner_pos"]}, **eng_check(p, prof)))
    c = pd.DataFrame(chk); allc.append(c)
    c["pick_score"] = (W["frame_kg"] * nzp(c.frame_kg) + W["rf_dmax"] * nzp(c[["rf_d_ffu_mm", "rf_d_robot_mm"]].max(axis=1))
                       + W["min_clear"] * (1 - nzp(c.min_clear_mm)))
    pick = c.sort_values(["ok", "pick_score"], ascending=[False, True]).iloc[0]   # 통과한 것 우선, 그다음 점수
    picks.append(pick)
    print(f"{prof}: AI 조건 만족 {int((f.in_profile == prof).sum()):,}건 → 상위 {len(c)}개 엔진 확인 → 기준 통과 {int(c.ok.sum())}개")
pd.concat(allc).to_csv(f"{OUT}/profile_candidates.csv", index=False, encoding="utf-8-sig")
rec = pd.DataFrame(picks)
rec.to_csv(f"{OUT}/recommend_by_profile.csv", index=False, encoding="utf-8-sig")
print()
for _, w in rec.iterrows():
    print(f"[{w.profile} 추천] 리치 {w.reach} · Z {w.z_stroke} · 받침대 {w.pedestal} · 로드포트 {w.lp_height} · 트윈척 {w.twin_chuck} · "
          f"LPM {w.lpm} · 얼라이너 {w.aligner}\n   → {'기준 통과' if w.ok else '기준 미달: ' + w.fail} · 깊이 {w.efem_D_mm:.0f} mm · 최소 여유 {w.min_clear_mm} mm · "
          f"보강 {w.rf_n}개 · FFU {w.rf_d_ffu_mm:.3f} mm · 로봇 {w.rf_d_robot_mm:.3f} mm · 응력 {w.rf_smax_mpa:.1f} MPa · "
          f"1차 {w.rf_f1_hz:.1f} Hz · 프레임 {w.frame_kg:.1f} kg")

# ---- 5-3. 추천 설계의 EFEM 규격 (가로 × 깊이 × 높이) - 근거 있는 여유 적용 ------------------------------
# 프로그램은 가로 1380·높이 1900을 팀 모델 값으로 고정해 두므로, 여기서 장비 규격 + 아래 여유로 규격을 다시 계산합니다.
import math, copy
MARGIN = {
    "SWING": 30.0,        # 로봇 선회 반경·로봇 최고점·링크 하면 ↔ 벽·FFU·바닥 여유 [mm]
                          #   근거: Kawasaki 특허 USRE45772E1 실시예 - 로봇 링크와 뒷벽 간격 Q = 30 mm ("간섭을 막기에 충분")
    "CLR": 10.0,          # 그 밖의 장비↔벽·가로재 조립 여유 [mm]: 공차 누적 약 5 mm × 안전율 2 (팀 계산값)
                          #   (알루미늄 프로파일 절단 ±0.5, 프레임 조립 직각도 약 ±1 mm/m × 1.4 m, FFU 처짐 허용 1 mm, 로봇 반복정밀도 ±0.05)
    "LP_PITCH": 505.0,    # 로드포트 1대가 차지하는 정면 폭 [mm]: SEMI E63(BOLTS) 로드포트 1대당 약 505 mm
    "BOLTS_TOP": 1386.0,  # 로드포트 장착면 높이 [mm, 바닥 기준]: SEMI E63 BOLTS 장착면은 바닥~1386 mm → FFU 받침 가로재는 그 위
    "WAFER_R": 150.0,     # 300 mm 웨이퍼 반지름 (얼라이너 위 웨이퍼가 옆벽에 닿지 않게)
}
# 참고(비교용, 상용 300 mm 2포트 EFEM): Hirata 2포트 정면 폭 1290 mm(3포트 1795) · Hine DLP-300 폭 1377 × 깊이 760 × 높이 2034.5 mm
REF = {"Hirata 2포트 폭": 1290, "Hine DLP-300": (1377, 760, 2034.5)}

F0 = copy.deepcopy(EL.FRAME)
FFU_H = EL.FFU["z_hi"] - EL.FFU["z_lo"]
TOP_ALLOW = F0["H"] - F0["ffu_bar_z"] - FFU_H            # FFU 위 프레임 여유 (팀 모델 그대로 36.6 mm)
PROF_MM = {"30x30": 30.0, "40x40": 40.0}
ceil10 = lambda v: int(math.ceil(v / 10.0) * 10)

def _extra_ok(lay):
    fr, al = lay["frame"], lay["aligner"]
    if max(abs(x) for x in fr["lpm_x"]) + MARGIN["LP_PITCH"] / 2 > fr["W"] / 2:
        return False, "로드포트 장착 폭(505 mm/대)"
    if fr["W_in"] < EL.FFU["w"] + 2 * MARGIN["CLR"]:
        return False, "FFU 폭 1175"
    if al.get("enabled", True) and abs(al["wafer"][0]) + MARGIN["WAFER_R"] + MARGIN["CLR"] > fr["W_in"] / 2:
        return False, "얼라이너(웨이퍼 지름 300)"
    return True, ""

def size_efem(p, prof):
    p = dict(p, clear=MARGIN["SWING"])                                   # 프로그램의 로봇 여유 검사(선회 반경·최고점·링크 하면)에 30 mm 적용
    try:
        best_W, why = None, ""
        for W in range(int(F0["W"]) + 100, 1099, -10):                   # 1480부터 10 mm씩 줄여 봄
            EL.FRAME.update(F0); EL.FRAME["W"] = float(W)
            lay = EL.build_layout(EL.norm_params(p))
            ok, why2 = _extra_ok(lay)
            if lay["checks"]["n_fail"] or not ok:
                why = why2 or [c["name"] for c in lay["checks"]["items"] if not c["ok"]][0]
                if best_W is None:
                    continue
                break
            best_W = W
        if best_W is None:
            return {"W_mm": None, "D_mm": None, "H_mm": None, "W_limit": why, "size_ok": 0, "size_fail": "이 여유로는 배치 불가: " + why}
        EL.FRAME.update(F0); EL.FRAME["W"] = float(best_W)
        lay = EL.build_layout(EL.norm_params(p)); fr = lay["frame"]
        m_top = next(float(c["value"].split()[0]) for c in lay["checks"]["items"] if c["name"] == "로봇 최고점 vs FFU 하면")
        robot_top = fr["ffu_bar_z"] - m_top                                            # 프레임 바닥 기준
        need = {"로봇 최고점": robot_top + MARGIN["SWING"],
                "로드포트 장착면(SEMI E63)": MARGIN["BOLTS_TOP"] - fr["z"] + PROF_MM[prof],
                "정면 LPM 창": fr["front_win"]["z1"] + PROF_MM[prof] + MARGIN["CLR"],
                "뒷면 슬릿": fr["rear_win"]["z1"] + PROF_MM[prof] + MARGIN["CLR"]}
        h_by = max(need, key=need.get)
        bar = ceil10(need[h_by])
        H = ceil10(bar + FFU_H + TOP_ALLOW)
        EL.FRAME["ffu_bar_z"] = float(bar); EL.FRAME["H"] = float(H)
        lay = EL.build_layout(EL.norm_params(p))
        cands = [c for c in EFF.DEFAULT_CANDIDATES if not (prof == "30x30" and c == "upgrade")]
        out, _, _ = EFF.run(lay, {"profile": prof, "loads": LOADS_E, "mode": "reinforce", "candidates": cands})
        h = out["history"][-1]
        v = {"d_ffu": h["d_ffu"], "d_robot": h["d_robot"], "smax": h["smax"], "f1": h["f"][0] if h["f"] else 0.0}
        fails = [NAMES_E[k][0] for k in v if (v[k] > CRIT_E[NAMES_E[k][1]] if NAMES_E[k][2] == ">" else v[k] < CRIT_E[NAMES_E[k][1]])]
        lay_f = [c["name"] for c in lay["checks"]["items"] if not c["ok"]]
        return {"W_mm": best_W, "D_mm": lay["frame"]["D"], "H_mm": H, "H_floor_mm": round(H + lay["frame"]["z"]),
                "W_limit": why, "H_limit": h_by, "ffu_bottom_mm": bar,
                "size_ok": int(not lay_f and not fails), "size_fail": " / ".join(lay_f + fails) or "-",
                "size_rf_n": len(h["applied"]), "size_d_ffu_mm": round(v["d_ffu"], 3), "size_f1_hz": round(v["f1"], 2),
                "size_frame_kg": round(h["frame_kg"], 1), "size_reinforce": "+".join(h["applied"])}
    finally:
        EL.FRAME.update(F0)                                                            # 프로그램 기본값으로 되돌림

print("적용 여유:", {k: v for k, v in MARGIN.items()})
sz_rows = []
for _, w in rec.iterrows():
    p = {"reach": int(w.reach), "z_stroke": int(w.z_stroke), "twin_chuck": bool(w.twin_chuck), "pedestal_h": int(w.pedestal),
         "lpm_layout": w.lpm, "lp_height": int(w.lp_height), "aligner_pos": w.aligner}
    s = size_efem(p, w.profile)
    sz_rows.append(dict({"profile": w.profile}, **s))
    if s["W_mm"] is None:
        print(f"[{w.profile}] {s['size_fail']}"); continue
    print(f"\n[{w.profile} 추천 규격] 가로 {s['W_mm']} × 깊이 {s['D_mm']:.0f} × 높이 {s['H_mm']} mm (프레임, 바닥부터 {s['H_floor_mm']} mm)")
    print(f"   가로 한계: {s['W_limit']} · 높이 결정: {s['H_limit']} (FFU 아래면 {s['ffu_bottom_mm']} mm)")
    print(f"   이 크기로 구조 재계산: {'기준 통과' if s['size_ok'] else '기준 미달: ' + s['size_fail']} · 보강 {s['size_rf_n']}개 · "
          f"FFU 변위 {s['size_d_ffu_mm']} mm · 1차 {s['size_f1_hz']} Hz · 프레임 {s['size_frame_kg']} kg")
print(f"\n참고 상용 2포트 EFEM: Hirata 정면 폭 1290 mm · Hine DLP-300 1377 × 760 × 2034.5 mm (팀 모델 1380 × 850 × 1900)")
size_df = pd.DataFrame(sz_rows)
rec = rec.reset_index(drop=True).join(size_df.drop(columns="profile"))
rec.to_csv(f"{OUT}/recommend_by_profile.csv", index=False, encoding="utf-8-sig")
display(rec[["profile", "reach", "z_stroke", "pedestal", "lp_height", "twin_chuck", "lpm", "aligner",
             "W_mm", "D_mm", "H_mm", "H_floor_mm", "W_limit", "H_limit", "size_ok", "size_fail", "size_rf_n",
             "size_d_ffu_mm", "size_f1_hz", "size_frame_kg"]])

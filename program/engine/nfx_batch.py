"""NFX batch pack: many cases for people to run in MIDAS NFX by hand, a result workbook to fill in, and the
import that turns the filled workbook into the NFX cross-check table + a training file.

Why: the program's frame model is a quick beam FEM. NFX is the reference. Two people run ~50 cases in NFX,
type five numbers per case into one Excel, and the program reads it back (error table, R2/MAE, nfx_dataset.csv).

Each case = the INITIAL frame (before reinforcement) of one design, exactly the model the program solves:
same nodes, members, section, nodal loads (self weight + panels + FFU + robot + LPM already lumped to nodes),
6 casters pinned (translations fixed, rotations free). Files per case:
  CASEnn_static.bdf  Nastran bulk data, linear static (SOL 101)  -> displacement, bar stress
  CASEnn_modal.bdf   Nastran bulk data, modal (SOL 103)          -> 1st natural frequency
  CASEnn_nodes.csv / CASEnn_elements.csv / CASEnn_case_info.csv  (same format as the 'NFX 검증용 CSV' export)
Cases come in a few geometry groups (same frame size inside a group) so that, if the Nastran import is not
available, a person can build one NFX model per group and only change loads / section per case.
"""
import csv, json, math, os, random, time
from pathlib import Path

from . import layout as L, frame_fem as FF

LOAD_RANGES = {"ffu_kg": (50, 100, 5), "robot_kg": (40, 120, 5), "robot_force": (50, 300, 10), "lpm_kg": (0, 60, 5)}
G = 9.81
RESULT_COLS = [("dmax", "최대 변위 (mm)"), ("d_ffu", "FFU 장착부 변위 (mm)"), ("d_robot", "로봇 장착부 변위 (mm)"),
               ("smax", "최대 응력 (MPa)"), ("f1", "1차 고유진동수 (Hz)")]
SHEET = "결과 기입"
# NFX shows bar axial force and bending moments (not stress) by default -> the person reads N, My, Mz of the
# element where the program finds the largest stress; the import turns them into the same combined stress
# the program uses: |N|/A + (|My| + |Mz|) * c / I  (square profile, c = half width)
FORCE_COLS = [("N", "축력 N (N)"), ("My", "굽힘 My (N·mm)"), ("Mz", "굽힘 Mz (N·mm)")]


def stress_elem(a):
    """1-based element id with the program's max combined stress + its two node ids"""
    st = a["res"]["stress"]
    k = max(range(len(st)), key=lambda i: st[i])
    i, j = a["frame"].members[k][:2]
    return k + 1, i + 1, j + 1


def combined_stress(profile, N, My, Mz):
    S = FF.SECTIONS[profile]
    return abs(N) / S["A"] + (abs(My) + abs(Mz)) * S["c"] / S["I"]


# ------------------------------------------------------------------ case selection
def _layout_variants(n_groups, rnd):
    """layouts with clearly different frame depths (D): half near the passing band, half from the full range"""
    from .dataset import NEAR, SWEEP
    got, tries = {}, 0
    while len(got) < n_groups and tries < 80:
        tries += 1
        p = {}
        R = dict(SWEEP, **NEAR) if tries % 2 else SWEEP
        for k in ("reach", "z_stroke", "twin_chuck", "pedestal_h", "lpm_layout", "lp_height", "aligner_pos"):
            r = R[k]
            p[k] = rnd.choice(r["values"]) if r["type"] == "choice" else r["min"] + r["step"] * rnd.randint(0, int((r["max"] - r["min"]) // r["step"]))
        lay = L.build_layout(L.norm_params(p))
        D = round(lay["frame"]["D"])
        if D not in got and all(abs(D - d) >= 10 for d in got):
            got[D] = (lay["params"], lay)
    return [got[d] for d in sorted(got)]


def plan(n=50, n_groups=5, seed=None):
    rnd = random.Random(seed if seed is not None else int(time.time()))
    groups = _layout_variants(n_groups, rnd)
    cases = []
    for i in range(n):
        gi = i % len(groups)
        P, lay = groups[gi]
        loads = {k: lo + st * rnd.randint(0, (hi - lo) // st) for k, (lo, hi, st) in LOAD_RANGES.items()}
        if i < len(groups):                                   # first case of each group = program defaults
            loads = {"ffu_kg": 70, "robot_kg": 70, "robot_force": 100, "lpm_kg": 0}
        prof = "30x30" if (i < len(groups) or rnd.random() < 0.6) else "40x40"
        cases.append({"case": i + 1, "group": chr(65 + gi), "params": P, "loads": loads, "profile": prof,
                      "owner": "담당 1" if i < n / 2 else "담당 2"})
    cases.sort(key=lambda c: (c["owner"], c["group"], c["case"]))   # each person works group by group
    for k, c in enumerate(cases, 1):
        c["case"] = k
    return cases


def solve_case(c):
    """program (beam FEM) result + the frame object for one case (initial frame)"""
    lay = L.build_layout(c["params"])
    out, sz, hist = FF.run(lay, {"mode": "analyze", "profile": c["profile"], "loads": c["loads"]})
    h, a = out["history"][0], hist[0]["a"]
    prog = {"dmax": h["dmax"], "d_ffu": h["d_ffu"], "d_robot": h["d_robot"], "smax": h["smax"], "f1": (h["f"] or [None])[0]}
    return lay, sz, out, a, prog


# ------------------------------------------------------------------ Nastran bulk data (same style as the team's .mec)
def _f(v):
    s = f"{v:.6g}"
    return s if any(ch in s for ch in ".eE") else s + "."


def write_nas(fr, path, kind, title):
    """kind 'static' (SOL 101) or 'modal' (SOL 103). Free-field, mm-N-sec, mass in kg with WTMASS 0.001."""
    sec = FF.SECTIONS[fr.meta["sec"]]
    c = sec["c"]
    L_ = []
    w = L_.append
    w(f"$ TriFab EFEM Configurator - NFX batch case: {title}")
    w("$ units mm, N, MPa; CONM2 mass kg (PARAM,WTMASS,0.001 -> t). Self weight and panel weight are already")
    w("$ lumped into the nodal FORCE cards: do NOT add GRAV / self weight in NFX (it would be counted twice).")
    w("SOL 101" if kind == "static" else "SOL 103")
    w("CEND")
    w(f"TITLE = {title}")
    w("SUBCASE 1")
    w("  SPC = 100")
    if kind == "static":
        w("  LOAD = 2")
        w("  DISPLACEMENT = ALL")
        w("  STRESS = ALL")
        w("  SPCFORCES = ALL")
    else:
        w("  METHOD = 1")
        w("  DISPLACEMENT = ALL")
    w("BEGIN BULK")
    w("PARAM, UNITS, MM-N-J-SEC")
    w("PARAM, WTMASS, 0.001")
    w("PARAM, AUTOSPC, YES")
    w(f"MAT1, 2, {_f(FF.MAT['E'])}, {_f(FF.MAT['G'])}, , 0.")
    w(f"PBAR, 1, 2, {_f(sec['A'])}, {_f(sec['I'])}, {_f(sec['I'])}, {_f(sec['J'])}")
    w(f", {_f(c)}, {_f(c)}, {_f(c)}, {_f(-c)}, {_f(-c)}, {_f(-c)}, {_f(-c)}, {_f(c)}")
    for i, (x, y, z) in enumerate(fr.nodes):
        w(f"GRID, {i + 1}, , {_f(x)}, {_f(y)}, {_f(z)}")
    for k, (i, j, tag, s) in enumerate(fr.members):
        (x1, y1, z1), (x2, y2, z2) = fr.nodes[i], fr.nodes[j]
        Ln = math.dist((x1, y1, z1), (x2, y2, z2))
        v = (1., 0., 0.) if abs((z2 - z1) / Ln) > 0.9 else (0., 0., 1.)      # same local axes as the program
        w(f"CBAR, {k + 1}, 1, {i + 1}, {j + 1}, {_f(v[0])}, {_f(v[1])}, {_f(v[2])}")
    for s in sorted(fr.supports):
        w(f"SPC1, 100, 123, {s + 1}")
    if kind == "static":
        for n, (fx, fy, fz) in sorted(fr.loads.items()):
            mag = math.sqrt(fx * fx + fy * fy + fz * fz)
            if mag > 1e-9:
                w(f"FORCE, 2, {n + 1}, 0, 1., {_f(round(fx, 4))}, {_f(round(fy, 4))}, {_f(round(fz, 4))}")
    else:
        # lumped mass = downward nodal load / g (as the program's modal analysis), rotary inertia m*(50 mm)^2
        eid = 10001
        free = {n for n in range(len(fr.nodes)) if n not in fr.supports}
        for n, (fx, fy, fz) in sorted(fr.loads.items()):
            if fz < 0 and n in free:
                m = -fz / G
                I = m * 2500.0
                w(f"CONM2, {eid}, {n + 1}, 0, {_f(round(m, 5))}, 0., 0., 0.")
                w(f", {_f(round(I, 3))}, 0., {_f(round(I, 3))}, 0., 0., {_f(round(I, 3))}")
                eid += 1
        w("EIGRL, 1, , , 10")
    w("ENDDATA")
    Path(path).write_text("\n".join(L_) + "\n", encoding="ascii")
    return path


# ------------------------------------------------------------------ the pack
def make(out_dir, n=50, n_groups=5, seed=None, progress=None):
    stamp = time.strftime("%m%d_%H%M")
    root = Path(out_dir) / f"NFX_BATCH_{stamp}"
    root.mkdir(parents=True, exist_ok=True)
    cases = plan(n, n_groups, seed)
    rows = []
    for k, c in enumerate(cases, 1):
        lay, sz, out, a, prog = solve_case(c)
        fr = a["frame"]
        cid = f"CASE{c['case']:02d}"
        d = root / cid
        d.mkdir(exist_ok=True)
        title = f"{cid} group {c['group']} {sz['W']:.0f}x{sz['D']:.0f}x{sz['H']:.0f} {c['profile']}"
        write_nas(fr, d / f"{cid}_static.bdf", "static", title)
        write_nas(fr, d / f"{cid}_modal.bdf", "modal", title)
        for p in FF.export_nfx(fr, d, cid):
            pass
        FF.case_info(a, sz, d, cid)
        (d / f"{cid}_NFX_result_fill.csv").unlink(missing_ok=True)       # one workbook for all cases instead
        c.update({"id": cid, "W": round(sz["W"]), "D": round(sz["D"]), "H": round(sz["H"]),
                  "ffu_node": fr.meta["ffu_node"] + 1, "robot_node": fr.meta["robot_node"] + 1,
                  "n_nodes": len(fr.nodes), "n_elems": len(fr.members), "prog": prog,
                  "fz_sum": round(sum(l[2] for l in fr.loads.values()), 1), "smax_elem": stress_elem(a),
                  "supports": [s + 1 for s in sorted(fr.supports)]})
        rows.append(c)
        if progress:
            progress(k, len(cases))
    (root / "cases.json").write_text(json.dumps({"stamp": stamp, "version": L.VERSION, "cases": rows}, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    wb = workbook(rows, stamp)
    xl = root / f"NFX_results_{stamp}.xlsx"
    wb.save(xl)
    (root / "README.txt").write_text(README.format(n=len(rows), stamp=stamp), encoding="utf-8")
    return {"folder": str(root), "xlsx": str(xl), "n": len(rows), "groups": sorted({c["group"] for c in rows})}


README = """TriFab EFEM Configurator - NFX batch pack {stamp}

{n} cases. Each CASEnn folder:
  CASEnn_static.bdf  - Nastran bulk data, linear static (import into NFX, run, read displacement / bar stress)
  CASEnn_modal.bdf   - Nastran bulk data, modal (read the 1st natural frequency)
  CASEnn_nodes.csv, CASEnn_elements.csv, CASEnn_case_info.csv - same model as tables (manual build)
NFX_results_{stamp}.xlsx - type the 5 NFX numbers per case on sheet 1, then load it in the program
  (stage 2 > NFX 대조 > 'NFX 결과 엑셀 불러오기').
Procedure: NFX_batch_guide.docx (Korean).
Units mm, N, MPa, Hz. Self weight is already in the nodal forces: do not add gravity in NFX.
"""


def workbook(rows, stamp):
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = SHEET
    navy, band, line = "0C2340", "F3F7FB", "BFC7D5"
    thin = Side(style="thin", color=line)
    B = Border(left=thin, right=thin, top=thin, bottom=thin)
    F = lambda **k: Font(name="Malgun Gothic", **k)
    ws["A1"] = "NFX 배치 해석 결과 기입표"
    ws["A1"].font = F(size=16, bold=True, color=navy)
    ws["A2"] = (f"묶음 {stamp} · 노란 칸에 NFX 값을 적고 저장 → 프로그램 ② 구조해석 > NFX 대조 > 'NFX 결과 엑셀 불러오기'. "
                "단위 mm · MPa · Hz. 절차는 NFX_batch_guide.docx")
    ws["A2"].font = F(size=9, color="666666")
    head = (["케이스", "그룹", "담당", "EFEM W×D×H (mm)", "프로파일", "FFU (kg)", "로봇 (kg)", "로봇 반력 (N)", "LPM (kg/대)",
             "FFU 절점", "로봇 절점", "절점 수", "요소 수", "하중 합계 Fz (N)"] + [t for _, t in RESULT_COLS]
            + ["응력 볼 요소 (절점)"] + [t for _, t in FORCE_COLS] + ["해석자", "해석 일자", "비고"])
    c0 = head.index(RESULT_COLS[0][1]) + 1        # first fill-in column
    hr = 4
    for j, h in enumerate(head, 1):
        cl = ws.cell(hr, j, h)
        cl.font = F(size=10, bold=True, color="FFFFFF")
        cl.fill = PatternFill("solid", fgColor=navy)
        cl.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cl.border = B
    ws.row_dimensions[hr].height = 34
    fill_in = PatternFill("solid", fgColor="FFF7D6")
    r0 = hr + 1
    for i, c in enumerate(rows):
        r = r0 + i
        L_ = c["loads"]
        vals = ([c["id"], c["group"], c["owner"], f'{c["W"]}×{c["D"]}×{c["H"]}', c["profile"], L_["ffu_kg"], L_["robot_kg"],
                L_["robot_force"], L_["lpm_kg"], c["ffu_node"], c["robot_node"], c["n_nodes"], c["n_elems"], c["fz_sum"]]
                + [None] * len(RESULT_COLS) + ["{} ({}–{})".format(*c["smax_elem"])] + [None] * len(FORCE_COLS) + [None, None, None])
        for j, v in enumerate(vals, 1):
            cl = ws.cell(r, j, v)
            cl.font = F(size=10)
            cl.border = B
            cl.alignment = Alignment(horizontal="center")
            if c0 <= j < c0 + len(RESULT_COLS) or c0 + len(RESULT_COLS) + 1 <= j < c0 + len(RESULT_COLS) + 1 + len(FORCE_COLS):
                cl.fill = fill_in
                cl.number_format = "0.0000"
            elif i % 2:
                cl.fill = PatternFill("solid", fgColor=band)
        ws.cell(r, c0 + len(RESULT_COLS) + 1 + len(FORCE_COLS) + 1).number_format = "yyyy-mm-dd"
        for q in range(len(FORCE_COLS)):
            ws.cell(r, c0 + len(RESULT_COLS) + 1 + q).number_format = "0.0"
    dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True,
                        error="0 이상의 숫자를 넣어 주세요 (변위는 절대값).")
    ws.add_data_validation(dv)
    dv.add(f"{get_column_letter(c0)}{r0}:{get_column_letter(c0 + len(RESULT_COLS) - 1)}{r0 + len(rows) - 1}")
    widths = [9, 6, 8, 16, 8, 8, 8, 10, 9, 8, 8, 7, 7, 11, 11, 13, 13, 11, 12, 14, 11, 12, 12, 9, 11, 22]
    for j, wv in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(j)].width = wv
    ws.freeze_panes = ws.cell(r0, 4)
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{hr}:{hr}"

    # where to read each value (short)
    g = wb.create_sheet("읽는 위치")
    g["A1"] = "결과 읽는 위치 (자세한 절차는 NFX_batch_guide.docx)"
    g["A1"].font = F(size=14, bold=True, color=navy)
    tips = [("최대 변위", "선형정적 결과 > 변위 > 합성 변위 (TXYZ / Total) 의 최대값", "mm"),
            ("FFU 장착부 변위", "표의 'FFU 절점' 번호에서 Z 방향 변위 (T3 / TZ) 의 절대값", "mm"),
            ("로봇 장착부 변위", "표의 '로봇 절점' 번호에서 합성 변위 (TXYZ / Total)", "mm"),
            ("최대 응력", "결과 트리에 응력이 없으면 비워 두고, 표의 '응력 볼 요소' 번호의 바요소 축력 · Y방향 굽힘 모멘트 · Z방향 굽힘 모멘트를 "
             "‘축력 N’ ‘굽힘 My’ ‘굽힘 Mz’ 칸에 적기 (양 끝 중 절대값이 큰 쪽). 불러올 때 프로그램이 |N|/A + (|My|+|Mz|)·c/I 로 응력을 계산", "N, N·mm"),
            ("1차 고유진동수", "모드해석 결과 > 고유치 표 (진동수) 의 1번 모드", "Hz")]
    for j, h in enumerate(["항목", "읽는 곳", "단위"], 1):
        cl = g.cell(3, j, h); cl.font = F(size=10, bold=True, color="FFFFFF"); cl.fill = PatternFill("solid", fgColor=navy)
    for i, t in enumerate(tips):
        for j, v in enumerate(t, 1):
            cl = g.cell(4 + i, j, v); cl.font = F(size=10); cl.alignment = Alignment(wrap_text=True, vertical="top")
    g.column_dimensions["A"].width = 16; g.column_dimensions["B"].width = 90; g.column_dimensions["C"].width = 8
    g.sheet_view.showGridLines = False

    # program values (hidden; used by the import, not shown while typing so it does not bias the reading)
    h = wb.create_sheet("_program")
    cols = ["id", "group", "profile", "params_json", "loads_json"] + [f"prog_{k}" for k, _ in RESULT_COLS]
    h.append(cols)
    for c in rows:
        h.append([c["id"], c["group"], c["profile"], json.dumps(c["params"], ensure_ascii=False), json.dumps(c["loads"])]
                 + [None if c["prog"][k] is None else round(c["prog"][k], 5) for k, _ in RESULT_COLS])
    h.sheet_state = "hidden"
    return wb


# ------------------------------------------------------------------ import of the filled workbook
def _num(v):
    if v in (None, ""):
        return None
    try:
        return abs(float(str(v).replace(",", "").strip()))
    except ValueError:
        return None


def import_results(path, nfx_csv, train_csv):
    """read the filled workbook -> append to nfx_compare.csv (program vs NFX) + nfx_dataset.csv (training rows).
    Rows already imported (same batch + case) are replaced. Returns summary."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    if SHEET not in wb.sheetnames or "_program" not in wb.sheetnames:
        raise ValueError("NFX 배치 팩의 결과 엑셀이 아닙니다 ('결과 기입' / '_program' 시트 없음).")
    ws = wb[SHEET]
    stamp = (str(ws["A2"].value or "").split("묶음 ")[-1].split(" ")[0]) or "batch"
    prog = {}
    hs = wb["_program"]
    hd = [c.value for c in hs[1]]
    for r in hs.iter_rows(min_row=2, values_only=True):
        if r[0]:
            prog[r[0]] = dict(zip(hd, r))
    head = [c.value for c in ws[4]]
    col = {h: i for i, h in enumerate(head)}
    got, skipped = [], []
    for r in ws.iter_rows(min_row=5, values_only=True):
        cid = r[0]
        if not cid or cid not in prog:
            continue
        nfx = {k: _num(r[col[t]]) for k, t in RESULT_COLS}
        fz = {k: _num(r[col[t]]) if t in col else None for k, t in FORCE_COLS}
        if nfx["smax"] is None and any(v is not None for v in fz.values()):
            nfx["smax"] = round(combined_stress(prog[cid]["profile"], *(fz[k] or 0.0 for k, _ in FORCE_COLS)), 4)
        if all(v is None for v in nfx.values()):
            skipped.append(cid)
            continue
        p = prog[cid]
        P = json.loads(p["params_json"]); Ld = json.loads(p["loads_json"])
        row = {"datetime": time.strftime("%Y-%m-%d %H:%M:%S"), "version": L.VERSION, "case": f"B{stamp}-{cid}",
               "stage": "보강 전", "applied": "", "efem_WxDxH": r[col["EFEM W×D×H (mm)"]], "profile": p["profile"],
               "reach_mm": P.get("reach"), "lpm_layout": P.get("lpm_layout"), "ffu_kg": Ld["ffu_kg"],
               "robot_kg": Ld["robot_kg"], "robot_force_N": Ld["robot_force"], "lpm_kg": Ld["lpm_kg"]}
        for k, _ in RESULT_COLS:
            pv = p.get(f"prog_{k}")
            row[f"prog_{k}"] = "" if pv is None else pv
            row[f"nfx_{k}"] = "" if nfx[k] is None else nfx[k]
            row[f"err_{k}_pct"] = round((pv - nfx[k]) / nfx[k] * 100, 2) if (pv is not None and nfx[k]) else ""
        row["owner"] = r[col["담당"]] or ""
        row["analyst"] = r[col["해석자"]] or ""
        row["note"] = r[col["비고"]] or ""
        got.append((row, P, Ld, p))
    _merge_csv(nfx_csv, [g[0] for g in got], key="case")
    # training rows: inputs + program value + NFX value (correction model / error study)
    tr = []
    for row, P, Ld, p in got:
        t = {"batch": stamp, "case": row["case"], "in_reach_mm": P.get("reach"), "in_z_stroke_mm": P.get("z_stroke"),
             "in_twin_chuck": int(bool(P.get("twin_chuck"))), "in_pedestal_mm": P.get("pedestal_h"),
             "in_lpm_layout": P.get("lpm_layout"), "in_lp_height_mm": P.get("lp_height"), "in_aligner_pos": P.get("aligner_pos"),
             "in_ffu_kg": Ld["ffu_kg"], "in_robot_kg": Ld["robot_kg"], "in_robot_force_n": Ld["robot_force"],
             "in_lpm_kg": Ld["lpm_kg"], "in_profile": p["profile"], "efem_WxDxH": row["efem_WxDxH"]}
        for k, _ in RESULT_COLS:
            t[f"prog_{k}"] = row[f"prog_{k}"]; t[f"nfx_{k}"] = row[f"nfx_{k}"]
        tr.append(t)
    _merge_csv(train_csv, tr, key="case")
    return {"batch": stamp, "imported": len(got), "empty": len(skipped), "cases": [g[0]["case"] for g in got]}


def rebuild_workbook(folder):
    """rewrite the result workbook of an existing pack with the current layout (same cases, same stamp)"""
    folder = Path(folder)
    meta = json.loads((folder / "cases.json").read_text(encoding="utf-8"))
    rows = meta["cases"]
    for c in rows:
        if "smax_elem" not in c:
            c["smax_elem"] = stress_elem(solve_case(c)[3])
    (folder / "cases.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    xl = folder / f"NFX_results_{meta['stamp']}.xlsx"
    workbook(rows, meta["stamp"]).save(xl)
    return xl


def _merge_csv(path, new_rows, key):
    if not new_rows:
        return
    old = []
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            old = list(csv.DictReader(f))
    keys = {r[key] for r in new_rows}
    rows = [r for r in old if r.get(key) not in keys] + new_rows
    fields = list(new_rows[0].keys())
    for r in old:
        for k in r:
            if k not in fields:
                fields.append(k)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

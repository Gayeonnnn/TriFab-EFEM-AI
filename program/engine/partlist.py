"""Part list for the current configuration, from the team BOM (assets/bom/EFEM_BOM.xlsx).

Each equipment has a _가공 (machined) and a _구매 (purchased) tab. The list takes the rows of every tab and multiplies
the per-unit quantity by the number of units in the current configuration (LPM 2, aligner 0/1, ...).
Prices: purchased rows use the tab's Price (VAT excl., reference values); machined rows have formula prices in the
workbook that are only computed in Excel/Sheets, so they are left blank here.
"""
import csv, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOM = os.path.join(ROOT, "assets", "bom", "EFEM_BOM.xlsx")
EQUIP = [("EFEM 하우징", "housing"), ("LPM", "lpm"), ("웨이퍼 얼라이너", "aligner"), ("FFU", "ffu"), ("ATM 로봇", "atm")]
COLS = ["장비", "구분", "No", "도번 / 모델", "품명", "사양", "재질", "메이커", "수량 (대당)", "대수", "총 수량", "단가 (원)", "금액 (원)"]
_cache = {}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _read():
    st = os.stat(BOM).st_mtime
    if _cache.get("mtime") == st:
        return _cache["tabs"]
    import openpyxl
    wb = openpyxl.load_workbook(BOM, data_only=True, read_only=True)
    tabs = {}
    for name, _ in EQUIP:
        for kind in ("가공", "구매"):
            t = f"{name}_{kind}"
            if t not in wb.sheetnames:
                continue
            rows = list(wb[t].iter_rows(values_only=True))
            hi = next((i for i, r in enumerate(rows) if r and r[0] == "No"), None)
            if hi is None:
                continue
            head = [str(h).strip() if h is not None else "" for h in rows[hi]]
            items = []
            for r in rows[hi + 1:]:
                if not r or r[0] is None or not str(r[0]).strip().isdigit():
                    if items and (not r or all(v is None for v in r)):
                        break
                    continue
                items.append({head[i]: r[i] for i in range(min(len(head), len(r))) if head[i]})
            tabs[t] = items
    wb.close()
    _cache.update(mtime=st, tabs=tabs)
    return tabs


def units(lay):
    """units of each equipment in the current configuration"""
    return {"housing": 1, "lpm": len(lay.get("lpms", [])) or 2,
            "aligner": 1 if lay.get("aligner", {}).get("enabled", True) else 0, "ffu": 1, "atm": 1}


def build(lay):
    tabs = _read()
    u = units(lay)
    rows, summary = [], []
    for name, key in EQUIP:
        n_units = u[key]
        cnt = {"가공": 0, "구매": 0}; amount = 0.0
        for kind in ("가공", "구매"):
            for it in tabs.get(f"{name}_{kind}", []):
                q = _num(it.get("수량") if kind == "가공" else it.get("Sets")) or 0
                if kind == "가공":
                    code, nm = it.get("도면번호"), it.get("품명")
                    dims = " × ".join(str(it[k]) for k in ("가로 (mm)", "세로 (mm)", "T (mm)") if it.get(k) not in (None, "", "-"))
                    spec = " · ".join(x for x in (dims, it.get("표면처리"), it.get("가공 방법")) if x and x != "-")
                    mat, maker, price = it.get("재질"), "", _num(it.get("단가 (원)"))
                else:
                    code, nm = it.get("모델명"), it.get("ITEM")
                    spec = it.get("Size / 규격") or it.get("Size (mm)") or ""
                    mat, maker, price = it.get("Material", ""), it.get("Maker", ""), _num(it.get("Price (원)"))
                q = int(q) if float(q).is_integer() else q
                tot = q * n_units
                amt = price * tot if price is not None else None
                if amt:
                    amount += amt
                cnt[kind] += 1
                rows.append({"장비": name, "구분": kind, "No": it.get("No"), "도번 / 모델": code or "", "품명": nm or "",
                             "사양": spec or "", "재질": mat or "", "메이커": maker or "", "수량 (대당)": q, "대수": n_units,
                             "총 수량": tot, "단가 (원)": price if price is not None else "", "금액 (원)": round(amt) if amt else ""})
        summary.append({"장비": name, "대수": n_units, "가공 품목": cnt["가공"], "구매 품목": cnt["구매"],
                        "구매품 금액 (원)": round(amount)})
    return {"rows": rows, "summary": summary, "units": u, "source": os.path.basename(BOM),
            "note": "수량 = BOM 대당 수량 × 현재 구성 대수. 구매품 금액은 BOM 참고 단가(VAT 별도), 가공품 단가는 BOM 엑셀 수식으로 계산되므로 여기서는 비움."}


def export(lay, out_dir, stamp, fmt="xlsx"):
    """xlsx = the team BOM workbook itself (same TriFab look, tabs, columns, formulas, A3 print), with the unit
    counts on the 요약 tab set to the current configuration; Excel recalculates every total when the file opens."""
    os.makedirs(out_dir, exist_ok=True)
    if fmt != "xlsx":
        d = build(lay)
        path = os.path.join(out_dir, f"EFEM_partlist_{stamp}.csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=COLS); w.writeheader(); w.writerows(d["rows"])
        return path
    import openpyxl, datetime
    from openpyxl.drawing.image import Image as XLImage
    wb = openpyxl.load_workbook(BOM)
    u = units(lay)
    ws = wb["요약"]
    rows = {ws.cell(r, 1).value: r for r in range(7, 12)}
    for name, key in EQUIP:
        if name in rows:
            ws.cell(rows[name], 3).value = u[key]
    P = lay.get("params", {})
    lay_txt = {"left": "LPM 왼쪽", "right": "LPM 오른쪽", "split": "LPM 양끝"}.get(P.get("lpm_layout"), "")
    al = "얼라이너 없음" if not u["aligner"] else "얼라이너 1대"
    c2 = ws["C2"]
    c2.value = (str(c2.value or "") + f" · 자동화 프로그램 출력 {datetime.date.today():%Y-%m-%d}: 리치 {P.get('reach', 0):.0f} mm · "
                f"{lay_txt} {u['lpm']}대 · {al} · EFEM {lay['frame']['W']:.0f}×{lay['frame']['D']:.0f}×{lay['frame']['H']:.0f}")
    logo = os.path.join(ROOT, "assets", "bom", "trifab_logo_small.png")
    if os.path.exists(logo):                 # older openpyxl drops pictures on load: put the TriFab logo back where it is missing
        for sh in wb.worksheets:
            if sh.sheet_state == "visible" and not sh._images:
                im = XLImage(logo); im.width, im.height = 111, 26
                sh.add_image(im, "A1")
    wb.calculation.fullCalcOnLoad = True
    path = os.path.join(out_dir, f"EP01_BOM_config_{stamp}.xlsx")
    wb.save(path)
    return path

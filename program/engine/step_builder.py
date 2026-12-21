"""Assemble the EFEM STEP: team STEP files (robot, LPM, FOUP, aligner, FFU, ISSG) + parametric parts.

Uses OCP (OpenCASCADE, comes with `pip install cadquery`). Names and colours of the source STEPs are kept.
The ATM robot is rebuilt part by part so that link lengths (reach), the lift housing (Z stroke)
and the second hand (twin chuck) follow the inputs.
"""
import math, os, time, threading
from OCP.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool, XCAFDoc_Editor, XCAFDoc_ColorType
from OCP.TDF import TDF_LabelSequence, TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.TopLoc import TopLoc_Location
from OCP.gp import gp_Trsf, gp_Vec, gp_Ax1, gp_Ax2, gp_Pnt, gp_Dir, gp_GTrsf, gp_Mat, gp_XYZ
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform, BRepBuilderAPI_GTransform
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB, Quantity_TOC_sRGB, Quantity_ColorRGBA
from OCP.IFSelect import IFSelect_RetDone
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.Interface import Interface_Static
from .colors import FOUP_COLORS
from OCP.APIHeaderSection import APIHeaderSection_MakeHeader
from OCP.TCollection import TCollection_HAsciiString

PROJECT_EN = "Advanced AX Semiconductor Equipment CATIA Design-Analysis AI Camp, Cohort 1, Project 1, Team 3 TriFab"

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STEP_DIR = os.path.join(ROOT, "assets", "step")
SOURCES = {
    "atm": "ATM_R9_ASSY_v3.stp",
    "lpm": "EP01-LPM-000-LPM.stp",
    "foup": "FOUP_300mm_25wafers.step",
    "aligner": "wafer_aligner_assy_final.stp",
    "ffu": "EP01-FFU-000_FFU_1175x650.step",
    "issg": "ISSG_Cluster_Full_24_SEMI1100_fix4.stp",
    "housing": "EFEM_parts_added.step",
}
ROBOT_COLORS = {"210": (0.94, 0.94, 0.92), "379": (0.78, 0.80, 0.83), "452": (0.95, 0.95, 0.93),
                "511": (0.95, 0.95, 0.93), "537": (0.28, 0.30, 0.33), "559": (0.36, 0.38, 0.42)}
WAFER_LEAVES = ("512", "538")
LPM_COLOR = (0.84, 0.86, 0.88)

_DOCS = {}
_LOCK = threading.Lock()


def _name(lab):
    a = TDataStd_Name()
    return a.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), a) else ""


def _get_name(lab):
    n = TDataStd_Name()
    return n.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), n) else ""


def _set_name(lab, n):
    TDataStd_Name.Set_s(lab, TCollection_ExtendedString(n))


def load(key, log=print):
    """read a source STEP once per program run (kept in memory)"""
    with _LOCK:
        if key in _DOCS:
            return _DOCS[key]
        path = os.path.join(STEP_DIR, SOURCES[key])
        t = time.time()
        tmp = None
        if not os.path.exists(path) and os.path.exists(path + ".gz"):      # 용량 절약: .stp.gz로 저장된 원본은 임시로 풀어서 읽음
            import gzip, shutil, tempfile
            fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(SOURCES[key])[1])
            with gzip.open(path + ".gz", "rb") as src, os.fdopen(fd, "wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            path = tmp
        elif not os.path.exists(path):
            raise RuntimeError(f"STEP 원본이 없습니다: assets/step/{SOURCES[key]} (경량판에는 STEP 원본이 없어 STEP 생성을 할 수 없습니다)")
        doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
        r = STEPCAFControl_Reader()
        r.SetColorMode(True); r.SetNameMode(True); r.SetLayerMode(True)
        try:
            if r.ReadFile(path) != IFSelect_RetDone:
                raise RuntimeError(f"STEP 읽기 실패: {path}")
        finally:
            if tmp:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        r.Transfer(doc)
        _DOCS[key] = doc
        log(f"  읽음 {SOURCES[key]} ({time.time() - t:.0f} s)")
        return doc


def _st(doc):
    return XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())


def _ct(doc):
    return XCAFDoc_DocumentTool.ColorTool_s(doc.Main())


def _rgba(c):
    return Quantity_ColorRGBA(Quantity_Color(c[0], c[1], c[2], Quantity_TOC_RGB), c[3] if len(c) > 3 else 1.0)


def _trsf(x=0, y=0, z=0, rz=0.0, about=(0, 0)):
    t = gp_Trsf()
    if rz:
        t.SetRotation(gp_Ax1(gp_Pnt(about[0], about[1], 0), gp_Dir(0, 0, 1)), math.radians(rz))
    m = gp_Trsf(); m.SetTranslation(gp_Vec(x, y, z))
    return m.Multiplied(t)


class Builder:
    def __init__(self, log=print):
        self.log = log
        self.doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
        self.st = _st(self.doc)
        self.ct = _ct(self.doc)
        self.root = self.st.NewShape()
        _set_name(self.root, "EFEM_CONFIGURATOR_ASSY")
        self._proto = {}

    # ------------------------------------------------ team STEP as prototype + instances
    def proto(self, key):
        if key in self._proto:
            return self._proto[key]
        src = load(key, self.log)
        sst = _st(src)
        roots = TDF_LabelSequence(); sst.GetFreeShapes(roots)
        tmp = self.st.NewShape()
        XCAFDoc_Editor.Extract_s(roots, tmp, False)
        comps = TDF_LabelSequence(); self.st.GetComponents_s(tmp, comps)
        protos = []
        for i in range(1, comps.Length() + 1):
            ref = TDF_Label(); self.st.GetReferredShape_s(comps.Value(i), ref)
            protos.append(ref)
        self._tmp = getattr(self, "_tmp", []) + [tmp]
        p = protos[0]
        if key == "lpm":
            self.ct.SetColor(p, _rgba(LPM_COLOR), XCAFDoc_ColorType.XCAFDoc_ColorGen)
        if key == "foup":
            self._color_foup(p)
        self._proto[key] = p
        return p

    def _color_foup(self, asm):
        """real-FOUP look: colour every part by its name (engine/colors.py)"""
        comps = TDF_LabelSequence(); self.st.GetComponents_s(asm, comps)
        for i in range(1, comps.Length() + 1):
            c = comps.Value(i); ref = TDF_Label(); self.st.GetReferredShape_s(c, ref)
            nm = _get_name(ref) or _get_name(c)
            col = FOUP_COLORS.get(nm)
            if not col:
                continue
            for lab in (ref, c):
                for t in (XCAFDoc_ColorType.XCAFDoc_ColorGen, XCAFDoc_ColorType.XCAFDoc_ColorSurf):
                    self.ct.UnSetColor(lab, t)
            self.ct.SetColor(ref, Quantity_ColorRGBA(Quantity_Color(col[0], col[1], col[2], Quantity_TOC_sRGB), col[3]), XCAFDoc_ColorType.XCAFDoc_ColorSurf)
            subs = TDF_LabelSequence(); self.st.GetSubShapes_s(ref, subs)   # drop face colours that would win
            for j in range(1, subs.Length() + 1):
                for t in (XCAFDoc_ColorType.XCAFDoc_ColorGen, XCAFDoc_ColorType.XCAFDoc_ColorSurf):
                    self.ct.UnSetColor(subs.Value(j), t)

    def place(self, key, name, trsf, parent=None):
        p = self.proto(key)
        lab = self.st.AddComponent(parent or self.root, p, TopLoc_Location(trsf))
        _set_name(lab, name)
        return lab

    # ------------------------------------------------ generated parts
    def add_group(self, name, items, parent=None):
        asm = self.st.NewShape()
        _set_name(asm, name)
        for n, shape, col in items:
            lab = self.st.AddShape(shape.wrapped if hasattr(shape, "wrapped") else shape, False)
            _set_name(lab, n)
            self.ct.SetColor(lab, _rgba(col), XCAFDoc_ColorType.XCAFDoc_ColorSurf)
            c = self.st.AddComponent(asm, lab, TopLoc_Location())
            _set_name(c, n)
        c = self.st.AddComponent(parent or self.root, asm, TopLoc_Location())
        _set_name(c, name)
        return asm

    # ------------------------------------------------ ATM robot, rebuilt from the R9 STEP
    def robot(self, lay, q, dz):
        R = lay["robot"]
        src = load("atm", self.log)
        sst = _st(src)
        sct = _ct(src)
        roots = TDF_LabelSequence(); sst.GetFreeShapes(roots)
        top = roots.Value(1)
        groups = TDF_LabelSequence(); sst.GetComponents_s(top, groups)
        k, dS = R["k"], R["dS"]
        a1, a2, a3 = q
        L1, L2 = R["L1"], R["L2"]
        e0, w0 = R["elbow0"], R["wrist0"]
        E = (L1 * math.cos(math.radians(a1)), L1 * math.sin(math.radians(a1)))
        Wp = (E[0] + L2 * math.cos(math.radians(a2)), E[1] + L2 * math.sin(math.radians(a2)))
        bx, by, bz = R["base"]
        asm = self.st.NewShape(); _set_name(asm, "ATM_ROBOT_R9")
        n_leaf = 0
        for i in range(1, groups.Length() + 1):
            g = groups.Value(i)
            gname = _name(g)
            ref = TDF_Label(); sst.GetReferredShape_s(g, ref)
            gname = gname or _name(ref)
            gkey = gname.split(".")[0]
            if gkey == "559" and not R["twin"]:
                continue
            gloc = sst.GetLocation_s(g)
            # stretch (axis, about, factor) in robot coords, then rigid placement
            st_ax = None
            if gkey == "452":
                st_ax = ((0.0, 1.0), (0.0, 0.0), k, R["L1_0"])
                rig = _trsf(0, 0, dS + dz).Multiplied(_trsf(rz=a1 - R["a1_0"]))
            elif gkey == "511":
                st_ax = ((-1.0, 0.0), e0, k, R["L2_0"])
                rig = _trsf(E[0] - e0[0], E[1] - e0[1], dS + dz).Multiplied(_trsf(rz=a2 - R["a2_0"], about=e0))
            elif gkey in ("537", "559"):
                h0 = math.radians(R["a3_0"][gkey])
                st_ax = ((math.cos(h0), math.sin(h0)), w0, k, R["H"] / k)
                rig = _trsf(Wp[0] - w0[0], Wp[1] - w0[1], dS + dz).Multiplied(_trsf(rz=a3 - R["a3_0"][gkey], about=w0))
            elif gkey == "379":
                rig = _trsf(0, 0, dS + dz)
            else:
                rig = gp_Trsf()
            place = _trsf(bx, by, bz).Multiplied(rig)
            gasm = self.st.NewShape(); _set_name(gasm, f"ATM_{gkey}")
            col = ROBOT_COLORS.get(gkey, (0.8, 0.8, 0.8))
            for leaf_name, shape, lcol in self._leaves(sst, sct, ref, gloc):
                if any(leaf_name.startswith(w) for w in WAFER_LEAVES):
                    continue
                s = shape
                if gkey == "210" and abs(dS) > 0.01:
                    kz = (R["housing_h"] + dS) / R["housing_h"]
                    s = _gscale(s, (0, 0, 1), (0, 0, R["housing_z0"]), kz)
                elif st_ax and abs(st_ax[2] - 1) > 1e-4:
                    s = _stretch(s, st_ax)
                s = BRepBuilderAPI_Transform(s, place, True).Shape()
                lab = self.st.AddShape(s, False)
                _set_name(lab, leaf_name)
                self.ct.SetColor(lab, _rgba(lcol or col), XCAFDoc_ColorType.XCAFDoc_ColorSurf)
                c = self.st.AddComponent(gasm, lab, TopLoc_Location()); _set_name(c, leaf_name)
                n_leaf += 1
            c = self.st.AddComponent(asm, gasm, TopLoc_Location()); _set_name(c, f"ATM_{gkey}")
        c = self.st.AddComponent(self.root, asm, TopLoc_Location()); _set_name(c, "ATM_ROBOT_R9")
        self.log(f"  ATM 로봇 부품 {n_leaf}개 재배치 (리치 x{k:.3f}, 하우징 {dS:+.0f} mm)")

    def _leaves(self, sst, sct, lab, loc):
        """(name, located shape, colour) for every leaf under lab"""
        ref = lab
        if sst.IsReference_s(lab):
            ref = TDF_Label(); sst.GetReferredShape_s(lab, ref)
        if sst.IsAssembly_s(ref):
            ch = TDF_LabelSequence(); sst.GetComponents_s(ref, ch)
            for i in range(1, ch.Length() + 1):
                c = ch.Value(i)
                yield from self._leaves(sst, sct, c, loc.Multiplied(sst.GetLocation_s(c)))
        else:
            s = sst.GetShape_s(ref)
            col = None
            qc = Quantity_Color()
            for typ in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
                if type(sct).GetColor_s(ref, typ, qc):
                    col = (qc.Red(), qc.Green(), qc.Blue())
                    break
            yield (_name(lab) or _name(ref), s.Moved(loc), col)

    def save(self, path):
        for t in getattr(self, "_tmp", []):
            self.st.RemoveShape(t, False)
        self.st.UpdateAssemblies()
        Interface_Static.SetCVal_s("write.step.schema", "AP214IS")
        Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)
        Interface_Static.SetCVal_s("write.step.product.name", "EFEM_CONFIGURATOR_ASSY")
        w = STEPCAFControl_Writer()
        w.SetColorMode(True); w.SetNameMode(True)
        w.Transfer(self.doc, STEPControl_AsIs)
        h = APIHeaderSection_MakeHeader(w.ChangeWriter().Model())   # STEP header: who made it (ASCII only)
        h.SetOrganizationValue(1, TCollection_HAsciiString("TriFab (Team 3)"))
        h.SetAuthorValue(1, TCollection_HAsciiString("TriFab EFEM Configurator"))
        h.SetDescriptionValue(1, TCollection_HAsciiString(PROJECT_EN))
        if w.Write(path) != IFSelect_RetDone:
            raise RuntimeError("STEP 저장 실패")


def _gscale(shape, axis, about, k):
    a = axis
    m = gp_Mat(1 + (k - 1) * a[0] * a[0], (k - 1) * a[0] * a[1], (k - 1) * a[0] * a[2],
               (k - 1) * a[1] * a[0], 1 + (k - 1) * a[1] * a[1], (k - 1) * a[1] * a[2],
               (k - 1) * a[2] * a[0], (k - 1) * a[2] * a[1], 1 + (k - 1) * a[2] * a[2])
    p = gp_XYZ(*about)
    mp = gp_XYZ(p.X(), p.Y(), p.Z()); mp.Multiply(m)
    g = gp_GTrsf(); g.SetVectorialPart(m); g.SetTranslationPart(p.Subtracted(mp))
    return BRepBuilderAPI_GTransform(shape, g, True).Shape()


def _stretch(shape, st_ax):
    """small parts near a joint are moved, long parts are stretched along the link axis"""
    (ux, uy), (px, py), k, L = st_ax
    b = Bnd_Box(); BRepBndLib.Add_s(shape, b, True)
    x0, y0, z0, x1, y1, z1 = b.Get()
    corners = [(x, y) for x in (x0, x1) for y in (y0, y1)]
    proj = [(cx - px) * ux + (cy - py) * uy for cx, cy in corners]
    lo, hi = min(proj), max(proj)
    if hi - lo < 0.4 * L:
        d = (k - 1) * (lo + hi) / 2
        t = gp_Trsf(); t.SetTranslation(gp_Vec(ux * d, uy * d, 0))
        return BRepBuilderAPI_Transform(shape, t, True).Shape()
    return _gscale(shape, (ux, uy, 0.0), (px, py, 0.0), k)


def _leaf_color(ct, labs):
    c = Quantity_Color()
    for lab in labs:
        for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
            if type(ct).GetColor_s(lab, t, c):
                return (c.Red(), c.Green(), c.Blue())
    return (0.80, 0.82, 0.85)


def housing_items(lay, log=print):
    """team EFEM housing leaves, moved / stretched / mirrored by engine/housing.py rules"""
    from .housing import classify, split_front, split_path
    H = lay["housing"]
    src = load("housing", log)
    sst, sct = _st(src), _ct(src)
    ox, oy, oz = H["origin"]
    W = gp_Trsf(); W.SetTranslation(gp_Vec(ox, oy, oz))
    if H["mirror"]:
        Mi = gp_Trsf(); Mi.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0))); W = W.Multiplied(Mi)
    out = {}

    def walk(lab, loc, path, comp):
        if sst.IsAssembly_s(lab):
            cs = TDF_LabelSequence(); sst.GetComponents_s(lab, cs)
            for i in range(1, cs.Length() + 1):
                c = cs.Value(i); ref = TDF_Label(); sst.GetReferredShape_s(c, ref)
                walk(ref, loc.Multiplied(sst.GetLocation_s(c)), path + [_get_name(c) or _get_name(ref)], c)
            return
        grp, inst = split_path(path)
        sh = sst.GetShape_s(lab).Moved(loc)
        bb = Bnd_Box(); BRepBndLib.Add_s(sh, bb, True)
        tag = classify(grp, inst, bb.Get())
        if H["split"] and tag in ("LP", "LPF"):
            return
        if H.get("no_aligner") and tag == "AL":
            return
        if tag == "S":
            g = gp_GTrsf(); g.SetValue(2, 2, H["sy"])
            sh = BRepBuilderAPI_GTransform(sh, g, True).Shape()
            T = gp_Trsf()
        else:
            v = {"F": (0, -H["dD"] / 2, 0), "LP": (0, -H["dD"] / 2, 0), "LPF": (0, -H["dD"] / 2, 0),
                 "R": (0, H["dD"] / 2, 0), "LPR": (H["lpr"], -H["dD"] / 2, 0), "RB": tuple(H["rb"]), "AL": tuple(H["al"])}.get(tag, (0, 0, 0))
            T = gp_Trsf(); T.SetTranslation(gp_Vec(*v))
        sh = BRepBuilderAPI_Transform(sh, W.Multiplied(T), True).Shape()
        nm = "_".join(p for p in path[1:] if p and p not in ("EFEM-LPM", grp)) or inst
        out.setdefault(grp, []).append((nm, sh, _leaf_color(sct, [comp, lab])))

    roots = TDF_LabelSequence(); sst.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), TopLoc_Location(), [_get_name(roots.Value(i))], roots.Value(i))
    if H["split"]:                       # front LPM panel + posts rebuilt at the new LPM windows
        import cadquery as cq
        from .parts import profile
        for nm, kind, d in split_front(H):
            if kind == "panel":
                x0, x1, z0, z1, t, wins = d
                y0 = H["y_front"] - H["dD"] / 2 - t
                w = cq.Workplane("XY").box(x1 - x0, t, z1 - z0, centered=False).translate((x0, y0, z0))
                for a, b2, c0, c1 in wins:
                    w = w.cut(cq.Workplane("XY").box(b2 - a, t + 2, c1 - c0, centered=False).translate((a, y0 - 1, c0)))
                sh = w.val().wrapped
                col = (0.86, 0.88, 0.90)
            else:
                px, z0, z1 = d
                sh = profile(z1 - z0, "z", px - 15, H["y_front"] - H["dD"] / 2, z0).wrapped
                col = (0.79, 0.81, 0.84)
            sh = BRepBuilderAPI_Transform(sh, W, True).Shape()
            out.setdefault("FRAME" if kind == "post" else "PANEL", []).append((nm, sh, col))
    return out


# part groups the user can pick on export (key -> (label, housing groups or team STEP key))
PART_GROUPS = {
    "frame": ("알루미늄 프로파일", ["FRAME"]),
    "fastener": ("프레임 브라켓·체결", ["FASTENER"]),
    "panel": ("패널·도어·로봇 플레이트", ["PANEL", "DOOR"]),
    "base": ("캐스터·얼라이너 테이블", ["CASTER", "ALIGNER_TABLE"]),
    "acc": ("부속 (신호등·HMI·라이트커튼)", ["ACC"]),
    "robot": ("ATM 로봇", "atm"), "lpm": ("LPM", "lpm"), "foup": ("FOUP", "foup"),
    "aligner": ("얼라이너", "aligner"), "ffu": ("FFU", "ffu"),
}
ALL_PARTS = list(PART_GROUPS)
HOUSING_PARTS = [k for k, v in PART_GROUPS.items() if isinstance(v[1], list)]


def norm_parts(parts):
    """list of part keys (unknown keys dropped); None / empty = everything"""
    ps = [k for k in (parts or []) if k in PART_GROUPS]
    return ps or list(ALL_PARTS)


def step_keys(parts, include_cluster=False):
    """team STEP files that must be read for these parts"""
    ps = norm_parts(parts)
    keys = (["housing"] if any(k in HOUSING_PARTS for k in ps) else []) + \
        [PART_GROUPS[k][1] for k in ps if not isinstance(PART_GROUPS[k][1], list)]
    return keys + (["issg"] if include_cluster else [])


def build_step(lay, out_path, include_cluster=False, log=print, parts=None):
    t0 = time.time()
    ps = norm_parts(parts)
    b = Builder(log)
    log("팀 EFEM 하우징 배치 (EFEM_부품추가: 깊이·LPM 배치·로봇 플레이트·얼라이너 테이블 반영)")
    hg = {g for k in ps if k in HOUSING_PARTS for g in PART_GROUPS[k][1]}
    if hg:
        for grp, items in housing_items(lay, log).items():
            if grp in hg or (grp not in sum((PART_GROUPS[k][1] for k in HOUSING_PARTS), []) and "panel" in ps):
                b.add_group(f"EFEM_HOUSING_{grp}", items)
    log("팀 STEP 배치")
    if "robot" in ps:
        fr = lay["plan"]["frames"][0]
        b.robot(lay, fr["q"], fr["z"] - lay["robot"]["z_range"][1])
    if "lpm" in ps:
        for l in lay["lpms"]:
            b.place("lpm", l["id"], _trsf(l["x"], l["y"], l["z"], l["rot"]))
    if "foup" in ps:
        for f in lay["foups"]:
            b.place("foup", f["id"], _trsf(f["x"], f["y"], f["z"], f["rot"]))
    a = lay["aligner"]
    if "aligner" in ps and a.get("enabled", True):
        b.place("aligner", "ALIGNER", _trsf(a["x"], a["y"], a["z"], a["rot"]))
    f = lay["ffu"]
    if "ffu" in ps:
        b.place("ffu", "FFU_1175x650", _trsf(f["x"], f["y"], f["z"], f["rot"]))
    if include_cluster:
        b.place("issg", "ISSG_CLUSTER_v24_fix4", gp_Trsf())
    log("STEP 저장")
    b.save(out_path)
    log(f"완료 {os.path.basename(out_path)} ({os.path.getsize(out_path) / 1e6:.1f} MB, {time.time() - t0:.0f} s)")
    return out_path

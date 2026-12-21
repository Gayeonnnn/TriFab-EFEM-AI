"""Developer tool: STEP -> light GLB meshes for the 3D view (web/assets/glb).

Needs: pip install cadquery trimesh ; optional: npm i -g gltfpack (compression).
Run:  python tools/prepare_meshes.py
The program itself does not need this; the GLB files are shipped in web/assets/glb.
"""
import os, sys, subprocess, tempfile, shutil
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString, TCollection_AsciiString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDF import TDF_LabelSequence
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.RWGltf import RWGltf_CafWriter
from OCP.TColStd import TColStd_IndexedDataMapOfStringString
from OCP.Message import Message_ProgressRange

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STEP = os.path.join(ROOT, "assets", "step")
OUT = os.path.join(ROOT, "web", "assets", "glb")


def step_to_glb(src, dst, defl):
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    r = STEPCAFControl_Reader(); r.SetColorMode(True); r.SetNameMode(True)
    r.ReadFile(src); r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    roots = TDF_LabelSequence(); st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        BRepMesh_IncrementalMesh(st.GetShape_s(roots.Value(i)), defl, False, 0.5, True)
    w = RWGltf_CafWriter(TCollection_AsciiString(dst), True)
    w.Perform(doc, TColStd_IndexedDataMapOfStringString(), Message_ProgressRange())


def regroup(src, dst, keyfn, colorfn=None):
    sc = trimesh.load(src, force="scene"); g = sc.graph
    par = g.transforms.parents
    buckets = {}
    for nn in g.nodes_geometry:
        chain = [nn]; p = nn
        while p in par:
            p = par[p]; chain.append(p)
        chain = chain[::-1]
        key = keyfn(chain)
        if key is None:
            continue
        T, gn = g[nn]
        m = sc.geometry[gn]
        if not hasattr(m, "faces") or len(m.faces) == 0:
            continue
        mm = trimesh.Trimesh(m.vertices.copy(), m.faces.copy(), process=False)
        mm.apply_transform(T)
        mat = getattr(m.visual, "material", None)
        col = None
        if mat is not None and getattr(mat, "baseColorFactor", None) is not None:
            c = np.array(mat.baseColorFactor, dtype=float)
            col = tuple(int(x) for x in (c if c.max() > 1 else c * 255))
        if colorfn:
            col = colorfn(chain, mm, col)
        col = col or (205, 208, 212, 255)
        buckets.setdefault(key, {}).setdefault(col, []).append(mm)
    out = trimesh.Scene()
    for key, cols in buckets.items():
        for i, (col, ms) in enumerate(cols.items()):
            mm = trimesh.util.concatenate(ms)
            a = col[3] / 255 if len(col) > 3 else 1
            mm.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(
                baseColorFactor=[col[0] / 255, col[1] / 255, col[2] / 255, a], metallicFactor=0.25,
                roughnessFactor=0.55, doubleSided=True, alphaMode="BLEND" if a < 0.99 else "OPAQUE"))
            out.add_geometry(mm, node_name=f"{key}__{i}", geom_name=f"{key}__{i}")
    out.export(dst)
    return {k: len(v) for k, v in buckets.items()}


def pack(src, dst, simplify=None):
    gp = shutil.which("gltfpack")
    if not gp:
        shutil.copy(src, dst); return
    cmd = [gp, "-i", src, "-o", dst, "-cc", "-kn", "-km"]
    if simplify:
        cmd += ["-si", str(simplify)]
    subprocess.run(cmd, check=True)


# ------------------------------------------------------------------ grouping rules
def k_atm(chain):
    names = chain[2:]
    if any(n.startswith(("512", "538")) for n in names):
        return "atm_wafer"
    return "atm_" + chain[2].split(".")[0] if len(chain) > 2 else "atm_misc"


def c_atm(chain, m, col):
    g = chain[2].split(".")[0] if len(chain) > 2 else ""
    return {"210": (236, 236, 232, 255), "379": (196, 201, 208, 255), "452": (242, 242, 238, 255),
            "511": (242, 242, 238, 255), "537": (70, 75, 82, 255), "559": (90, 96, 104, 255)}.get(g, col)


sys.path.insert(0, ROOT)
from engine.colors import FOUP_COLORS  # noqa: E402


from engine.housing import TEAM as HZ_TEAM, classify as hz_classify, split_path as hz_split  # noqa: E402


def regroup_housing(src, dst):
    """team EFEM housing: one node per part (fasteners bucketed), node name = hz_<tag>_<group>_<part>"""
    sc = trimesh.load(src, force="scene"); g = sc.graph
    par = g.transforms.parents
    parts = {}
    for nn in g.nodes_geometry:
        chain = [nn]; p = nn
        while p in par:
            p = par[p]; chain.append(p)
        chain = chain[::-1]
        T, gn = g[nn]
        m = sc.geometry[gn]
        if not hasattr(m, "faces") or len(m.faces) == 0:
            continue
        mm = trimesh.Trimesh(m.vertices.copy(), m.faces.copy(), process=False); mm.apply_transform(T)
        grp, inst = hz_split(chain)
        parts.setdefault((grp, inst), []).append((mm, m))
    buckets = {}
    for (grp, inst), lst in parts.items():
        allm = trimesh.util.concatenate([a for a, _ in lst])
        b = allm.bounds * 1000.0
        tag = hz_classify(grp, inst, (*b[0], *b[1]))
        if grp == "FASTENER":
            continue                       # ~1000 bolts/nuts: kept in the STEP, left out of the 3D view
        if inst in ("RF_01", "RF_02", "BOTTOM_01"):  # perforated plates (2000+ holes): a plain plate here,
            box = trimesh.creation.box(extents=b[1] - b[0] + 1e-3)     # the viewer draws the holes as a texture
            box.apply_translation((b[0] + b[1]) / 2); box.apply_scale(0.001)
            lst = [(box, lst[0][1])]
            inst = inst + "_PERF"
        key = f"hz_{tag}_FASTENER" if grp == "FASTENER" else f"hz_{tag}_{grp}_{inst}".replace(" ", "_").replace("__", "_")
        for mm, m in lst:
            mat = getattr(m.visual, "material", None); col = (200, 204, 210, 255)
            if mat is not None and getattr(mat, "baseColorFactor", None) is not None:
                c = np.array(mat.baseColorFactor, dtype=float); col = tuple(int(x) for x in (c if c.max() > 1 else c * 255))
            buckets.setdefault(key, {}).setdefault(col, []).append(mm)
    out = trimesh.Scene()
    for key, cols in buckets.items():
        for i, (col, ms) in enumerate(cols.items()):
            mm = trimesh.util.concatenate(ms); a = col[3] / 255 if len(col) > 3 else 1
            mm.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(
                baseColorFactor=[col[0] / 255, col[1] / 255, col[2] / 255, a], metallicFactor=0.3,
                roughnessFactor=0.5, doubleSided=True, alphaMode="BLEND" if a < 0.99 else "OPAQUE"))
            out.add_geometry(mm, node_name=f"{key}__{i}", geom_name=f"{key}__{i}")
    out.export(dst)
    return len(buckets)


def k_foup(chain):
    return "foup_wafers" if any("Wafers" in n for n in chain) else "foup_" + (chain[2] if len(chain) > 2 else "misc")


def c_foup(chain, m, col):
    c = FOUP_COLORS.get(chain[2] if len(chain) > 2 else "")
    return tuple(int(round(v * 255)) for v in c) if c else col


def c_lpm(chain, m, col):
    ext = m.extents
    if max(ext) < 0.035:
        return (70, 72, 78, 255)
    return (214, 218, 222, 255)


CL_KEYS = ("F_COVER", "06_VTM_LID", "06_VTM_VIEWPORT", "A_LL1_LID", "A_LL2_LID", "A_LL1_VIEWPORT", "A_LL2_VIEWPORT",
           "23_VACUUM_ROBOT", "A_LL1_WAFER", "A_LL2_WAFER", "14_WAFER", "07_LAMP", "C_ISSG1", "C_ISSG2", "C_ISSG3",
           "D_COOLING", "A_LOADLOCK", "B_VTM", "18C_EFEM_BULKHEAD", "I_CONTROL")


def k_cluster(chain):
    names = [n for n in chain if n not in ("world",)][1:]
    for key in ("23_VACUUM_ROBOT", "A_LL1_WAFER", "A_LL2_WAFER", "14_WAFER", "F_COVER", "06_VTM_LID",
                "06_VTM_VIEWPORT", "A_LL1_LID", "A_LL2_LID", "A_LL1_VIEWPORT", "A_LL2_VIEWPORT", "18C_EFEM_BULKHEAD"):
        if any(n.startswith(key) for n in names):
            if key in ("A_LL1_WAFER", "A_LL2_WAFER", "14_WAFER", "23_VACUUM_ROBOT"):
                return None            # replaced by animated parts in the viewer
            return "cl_" + key
    mod = next((m[6] for m in names if m.startswith("C_ISSG")), "")
    if any(n.startswith("01_LAMPHEAD") for n in names):
        return "cl_LAMPHEAD_" + mod
    if any(n.startswith("02_QUARTZ_WINDOW") for n in names):
        return "cl_QWIN_" + mod
    if any(n.startswith("F_ISSG_CHAMBER_COVER") for n in names):
        return "cl_F_COVER_ISSG_" + mod
    if any(n.startswith("D_COOL_LID") for n in names):
        return "cl_D_COOL_LID"
    top = names[0] if names else "misc"
    return "cl_" + top


JOBS = [  # key, step file, deflection(mm), keyfn, colorfn, simplify
    ("atm", "ATM_R9_ASSY_v3.stp", 1.0, k_atm, c_atm, None),
    ("lpm", "EP01-LPM-000-LPM.stp", 1.5, lambda c: "lpm", c_lpm, 0.5),
    ("foup", "FOUP_300mm_25wafers.step", 1.0, k_foup, c_foup, None),
    ("aligner", "wafer_aligner_assy_final.stp", 1.0, lambda c: "aligner_wafer" if any(n.startswith("wafer") for n in c) else "aligner", None, 0.6),
    ("ffu", "EP01-FFU-000_FFU_1175x650.step", 2.0, lambda c: "ffu", None, 0.6),
    ("issg", "ISSG_Cluster_Full_24_SEMI1100_fix4.stp", 6.0, k_cluster, None, 0.35),
]

def prepare_housing(tmp):
    a = os.path.join(tmp, "housing_raw.glb"); b = os.path.join(tmp, "housing_grp.glb")
    step_to_glb(os.path.join(STEP, HZ_TEAM["file"]), a, 1.0)
    print("housing parts", regroup_housing(a, b))
    pack(b, os.path.join(OUT, "housing.glb"), 0.6)


if __name__ == "__main__":
    only = sys.argv[1:]
    os.makedirs(OUT, exist_ok=True)
    tmp = tempfile.mkdtemp()
    if not only or "housing" in only:
        prepare_housing(tmp)
    for key, f, defl, kf, cf, si in JOBS:
        if only and key not in only:
            continue
        print("==", key)
        a = os.path.join(tmp, key + "_raw.glb"); b = os.path.join(tmp, key + "_grp.glb")
        step_to_glb(os.path.join(STEP, f), a, defl)
        print(regroup(a, b, kf, cf))
        pack(b, os.path.join(OUT, key + ".glb"), si)
        print(os.path.getsize(os.path.join(OUT, key + ".glb")) / 1e6, "MB")

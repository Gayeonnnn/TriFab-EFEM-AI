"""Developer tool: team vacuum robot (ISSG v24 fix4, 23_VACUUM_ROBOT_DD_FROGLEG_300MM) -> web/assets/glb/vtm.glb

The arm/blade body of the team model is one compound of shells. It is split here into the frog-leg links so the
viewer can drive them joint by joint:
  drive (static: drive body + hub), uaR / uaL (upper arms, pivot = robot centre),
  faAR / faAL / faBR / faBL (forearms, pivot = their elbow bearing), wA / wB (wrist + blade, slide along Y).
Every node's mesh is moved so that its pivot is the node origin (home pose = as modelled, blades on +Y / -Y).
Run: python tools/prepare_vtm.py
"""
import os, sys
import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDF import TDF_LabelSequence, TDF_Label
from OCP.TDataStd import TDataStd_Name
from OCP.TopLoc import TopLoc_Location
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_REVERSED
from OCP.BRep import BRep_Tool
from OCP.TopoDS import TopoDS
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "step", "ISSG_Cluster_Full_24_SEMI1100_fix4.stp")
OUT = os.path.join(ROOT, "web", "assets", "glb", "vtm.glb")

# kinematics of the team model (cluster coordinates, mm) - also in web/app.js VTM
EL = (393.5, 33.0)       # elbow bearings of the right upper arm at home: (x, +y) forearm A, (x, -y) forearm B
WR = (43.5, 201.0)       # wrist bearings at home: (+-x, +y) blade A, (+-x, -y) blade B
PIV = {"uaR": (0, 0), "uaL": (0, 0), "drive": (0, 0),
       "faAR": (EL[0], EL[1]), "faAL": (-EL[0], EL[1]), "faBR": (EL[0], -EL[1]), "faBL": (-EL[0], -EL[1]),
       "wA": (0, WR[1]), "wB": (0, -WR[1])}
COL = {"drive": (88, 94, 102), "ua": (196, 201, 207), "fa": (176, 182, 190), "w": (214, 218, 224), "blade": (236, 234, 226)}


def name(st, l):
    a = TDataStd_Name()
    return a.Get().ToExtString() if l.FindAttribute(TDataStd_Name.GetID_s(), a) else "?"


def load():
    doc = TDocStd_Document(TCollection_ExtendedString("x"))
    r = STEPCAFControl_Reader(); r.SetNameMode(True); r.ReadFile(SRC); r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    got = {}

    def walk(l, loc):
        ref = TDF_Label(); tgt = l
        if st.IsReference_s(l):
            st.GetReferredShape_s(l, ref); loc = loc.Multiplied(st.GetLocation_s(l)); tgt = ref
        n = name(st, l)
        if n.startswith(("ARMS_BLADES", "DRIVE_BODY")):
            got[n.split("_")[0]] = st.GetShape_s(tgt).Moved(loc); return
        ch = TDF_LabelSequence(); st.GetComponents_s(tgt, ch)
        for i in range(1, ch.Length() + 1):
            walk(ch.Value(i), loc)
    roots = TDF_LabelSequence(); st.GetFreeShapes(roots)
    for i in range(1, roots.Length() + 1):
        walk(roots.Value(i), TopLoc_Location())
    return got["DRIVE"], got["ARMS"]


def mesh(shape, defl):
    BRepMesh_IncrementalMesh(shape, defl, False, 0.5, True)
    V, F = [], []
    e = TopExp_Explorer(shape, TopAbs_FACE)
    while e.More():
        f = TopoDS.Face_s(e.Current()); L = TopLoc_Location(); t = BRep_Tool.Triangulation_s(f, L)
        if t is not None:
            tr = L.Transformation(); o = len(V)
            for i in range(1, t.NbNodes() + 1):
                p = t.Node(i).Transformed(tr); V.append((p.X(), p.Y(), p.Z()))
            rev = f.Orientation() == TopAbs_REVERSED
            for i in range(1, t.NbTriangles() + 1):
                a, b, c = t.Triangle(i).Get()
                F.append((o + a - 1, o + c - 1, o + b - 1) if rev else (o + a - 1, o + b - 1, o + c - 1))
        e.Next()
    return trimesh.Trimesh(np.array(V, float), np.array(F, int), process=False) if F else None


def classify(b):
    x0, y0, z0, x1, y1, z1 = b
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if z1 <= 1080.5:
        if abs(cx) < 60 and abs(cy) < 60:
            return "drive", "drive"
        return ("uaR" if cx > 0 else "uaL"), "ua"
    if abs(cy) >= 140:
        part = "blade" if abs(cy) > 280 and (z1 - z0) < 8 else "w"
        return ("wA" if cy > 0 else "wB"), part
    return "fa" + ("A" if cy > 0 else "B") + ("R" if cx > 0 else "L"), "fa"


def main():
    drive, arms = load()
    groups = {}
    groups.setdefault(("drive", "drive"), []).append(mesh(drive, 1.2))
    e = TopExp_Explorer(arms, TopAbs_SHELL)
    while e.More():
        s = e.Current(); bb = Bnd_Box(); BRepBndLib.Add_s(s, bb)
        key = classify(bb.Get())
        m = mesh(s, 0.4)
        if m is not None:
            groups.setdefault(key, []).append(m)
        e.Next()
    sc = trimesh.Scene()
    for (node, part), ms in groups.items():
        m = trimesh.util.concatenate([x for x in ms if x is not None])
        px, py = PIV[node]
        m.apply_translation((-px, -py, 0))
        m.apply_scale(0.001)                       # GLB in metres like the other viewer meshes
        c = COL[part]
        m.visual = trimesh.visual.TextureVisuals(material=PBRMaterial(
            baseColorFactor=[c[0] / 255, c[1] / 255, c[2] / 255, 1], metallicFactor=0.35, roughnessFactor=0.45, doubleSided=True))
        sc.add_geometry(m, node_name=f"{node}__{part}", geom_name=f"{node}__{part}")
        print(node, part, len(m.faces))
    sc.export(OUT)
    print("->", OUT, os.path.getsize(OUT) // 1024, "KB")


if __name__ == "__main__":
    main()

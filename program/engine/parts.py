"""Parametric parts made by the program (CadQuery): EFEM frame, panels, robot pedestal, aligner stand.
Everything is returned as [(name, TopoDS_Shape, (r,g,b,a)), ...] in WORLD coordinates (mm)."""
import math
import cadquery as cq

AL = (0.78, 0.80, 0.83, 1.0)        # anodised aluminium profile
PANEL = (0.90, 0.91, 0.92, 1.0)
FRONT = (0.86, 0.88, 0.90, 1.0)
WINDOW = (0.70, 0.82, 0.92, 0.35)
STEEL = (0.35, 0.37, 0.40, 1.0)
PAINT = (0.93, 0.93, 0.91, 1.0)


_PROF_CACHE = {}


def profile(length, axis, x, y, z, size=30.0):
    """profile along axis ('x','y','z') starting at (x,y,z) = min corner"""
    key = (round(length, 2), size)
    if key not in _PROF_CACHE:
        s = size / 2
        w = (cq.Workplane("XY").rect(size, size).extrude(length))
        for ang in (0, 90, 180, 270):
            c, si = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            # slot neck + cavity, cut along the whole length
            for (dx, dy, wx, wy) in ((0, s - 1.5, 8.2, 3.05), (0, s - 6.0, 16.5, 6.0)):
                px, py = dx * c - dy * si, dx * si + dy * c
                bx, by = (wx, wy) if ang in (0, 180) else (wy, wx)
                w = w.cut(cq.Workplane("XY").center(px, py).rect(bx, by).extrude(length))
        w = w.cut(cq.Workplane("XY").circle(3.4).extrude(length))
        _PROF_CACHE[key] = w.val()
    sh = _PROF_CACHE[key]
    if axis == "z":
        loc = cq.Location(cq.Vector(x + size / 2, y + size / 2, z))
    elif axis == "x":
        loc = cq.Location(cq.Vector(x, y + size / 2, z + size / 2), cq.Vector(0, 1, 0), 90)
    else:
        loc = cq.Location(cq.Vector(x + size / 2, y, z + size / 2), cq.Vector(1, 0, 0), -90)
    return sh.moved(loc)


def frame_parts(lay):
    from .layout import frame_members
    p = lay["frame"]["prof"]
    return [(n, profile(L, ax, x, y, z, p), AL) for n, ax, (x, y, z), L in frame_members(lay)]


def panel_parts(lay):
    fr = lay["frame"]
    W, D, p = fr["W"], fr["D"], fr["prof"]
    ox, oy, oz = fr["x"], fr["y"], fr["z"]
    zb = fr["ffu_bar_z"]
    t, tf = fr["panel_t"], fr["front_panel_t"]
    out = []
    # front plate (10 mm) with LPM windows; the empty slot stays closed = blank cover
    fw = fr["front_win"]
    front = cq.Workplane("XZ").center(ox, oz + zb / 2).rect(W, zb).extrude(tf).translate((0, oy - D / 2, 0))
    for xc in fr["lpm_x"]:
        cut = (cq.Workplane("XZ").center(xc, oz + (fw["z0"] + fw["z1"]) / 2)
               .rect(2 * fw["half_w"] - 40, fw["z1"] - fw["z0"] - 40).extrude(tf + 2)
               .translate((0, oy - D / 2 + 1, 0)))
        front = front.cut(cut)
    out.append(("FRONT_PLATE_t10", front.val(), FRONT))
    # blank cover marker for the empty slot (bolted plate with handle)
    bay = fr["bay"]
    if bay[1] - bay[0] > 150:
        bx = (bay[0] + bay[1]) / 2
        bw = min(bay[1] - bay[0] - 40, 460)
        cov = (cq.Workplane("XZ").center(bx, oz + (fw["z0"] + fw["z1"]) / 2).rect(bw, fw["z1"] - fw["z0"] - 20)
               .extrude(3).translate((0, oy - D / 2 - tf, 0)).edges("|Y").fillet(8))
        out.append(("BLANK_COVER_t3", cov.val(), PAINT))
    # rear plate with LL windows
    rw = fr["rear_win"]
    rear = cq.Workplane("XZ").center(ox, oz + zb / 2).rect(W, zb).extrude(-t).translate((0, oy + D / 2, 0))
    for xl in fr["ll_x"]:
        rear = rear.cut(cq.Workplane("XZ").center(xl, oz + (rw["z0"] + rw["z1"]) / 2)
                        .rect(2 * rw["half_w"], rw["z1"] - rw["z0"]).extrude(-t - 2).translate((0, oy + D / 2 - 1, 0)))
    out.append(("REAR_PANEL_t3", rear.val(), PANEL))
    # side panels with a viewing window
    for side, sx in (("LEFT", -1), ("RIGHT", 1)):
        pl = cq.Workplane("YZ").center(oy, oz + zb / 2).rect(D, zb).extrude(t).translate((ox + sx * W / 2 - (t if sx < 0 else 0), 0, 0))
        win = cq.Workplane("YZ").center(oy, oz + 1050).rect(D - 200, 600).extrude(t + 2).translate((ox + sx * W / 2 - (t + 1 if sx < 0 else 1), 0, 0))
        out.append((f"{side}_PANEL_t3", pl.cut(win).val(), PANEL))
        out.append((f"{side}_WINDOW_PC_t5", win.val(), WINDOW))
    # floor plate with robot hole
    rb = lay["robot"]["base"]
    fl = (cq.Workplane("XY").center(ox, oy).rect(W - 2 * p, D - 2 * p).extrude(3).translate((0, 0, oz + p))
          .cut(cq.Workplane("XY").center(rb[0], rb[1]).circle(175).extrude(10).translate((0, 0, oz))))
    out.append(("FLOOR_PLATE_PERF_t3", fl.val(), PANEL))
    return out


def pedestal_parts(lay):
    x, y, h = lay["pedestal"]["x"], lay["pedestal"]["y"], lay["pedestal"]["h"]
    out = []
    if h < 1:
        return out
    if h < 60:
        out.append(("ROBOT_PEDESTAL_PLATE", cq.Workplane("XY").center(x, y).rect(380, 380).extrude(h).val(), STEEL))
        return out
    base = cq.Workplane("XY").center(x, y).rect(420, 420).extrude(16).edges("|Z").fillet(10)
    for dx in (-170, 170):
        for dy in (-170, 170):
            base = base.cut(cq.Workplane("XY").center(x + dx, y + dy).circle(9).extrude(20))
    col = (cq.Workplane("XY").center(x, y).rect(220, 220).rect(196, 196).extrude(h - 36).translate((0, 0, 16)))
    top = cq.Workplane("XY").center(x, y).rect(360, 360).extrude(20).translate((0, 0, h - 20)).edges("|Z").fillet(10)
    top = top.cut(cq.Workplane("XY").center(x, y).circle(60).extrude(30).translate((0, 0, h - 25)))
    out += [("ROBOT_PEDESTAL_BASE_t16", base.val(), STEEL), ("ROBOT_PEDESTAL_COLUMN_220", col.val(), PAINT),
            ("ROBOT_PEDESTAL_TOP_t20", top.val(), STEEL)]
    return out


def aligner_stand_parts(lay):
    al = lay["aligner"]
    fr = lay["frame"]
    z_top = al["z"]
    z_floor = fr["z"] + fr["prof"] + 3
    h = z_top - z_floor
    if h < 20:
        return []
    rot = al["rot"]
    shelf = cq.Workplane("XY").rect(260, 340).extrude(12).edges("|Z").fillet(6).translate((0, 0, z_top - 12))
    col = cq.Workplane("XY").rect(100, 100).rect(88, 88).extrude(h - 12 - 10).translate((0, 0, z_floor + 10))
    foot = cq.Workplane("XY").rect(200, 200).extrude(10).edges("|Z").fillet(6).translate((0, 0, z_floor))
    out = []
    for name, wp in (("ALIGNER_SHELF_t12", shelf), ("ALIGNER_STAND_100", col), ("ALIGNER_STAND_FOOT_t10", foot)):
        s = wp.val().rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), rot).translate(cq.Vector(al["x"], al["y"], 0))
        out.append((name, s, STEEL if "FOOT" in name or "SHELF" in name else PAINT))
    return out


def all_parts(lay):
    groups = {
        "EFEM_FRAME": frame_parts(lay),
        "EFEM_PANELS": panel_parts(lay),
        "ROBOT_PEDESTAL": pedestal_parts(lay),
        "ALIGNER_STAND": aligner_stand_parts(lay),
    }
    return groups

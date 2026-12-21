"""Team EFEM housing (EFEM_부품추가.step, 12/16: EFEM-LPM frame + signal tower, light curtains, HMI pendant,
EMO, door switches, handles, grommets) and how it follows the inputs.

Team frame coordinates: x = width centre, y = depth centre (-y = LPM front), z = 0 at the frame bottom
(casters below). Built for: 2 LPMs on the left, aligner table on the right, depth 790.

Only three things change with the inputs:
  * depth  -> parts that run front-to-back are stretched in Y, front parts / rear parts move out
  * LPM layout 'right' -> the whole housing is mirrored left-right
  * LPM layout 'split' -> front LPM panels/posts are rebuilt with the windows at the new LPM positions
  * robot mounting plate follows the robot (x, y, pedestal height), aligner table follows the aligner
Everything else is the team model as drawn.
"""

TEAM = {
    "file": "EFEM_parts_added.step",
    "W": 1380.0, "D": 790.0, "H": 1900.0, "prof": 30.0,
    "y_front": -395.0,                            # outer face of the front profiles (front panel sits in front)
    "lpm_x": (-392.5, 187.5),                    # LPM window centres (FRONT_03 / FRONT_05)
    "front_win": {"half_w": 223.5, "z0": 260.0, "z1": 1115.0},   # 447 x 855 window, frame z
    "front_panel_z1": 1410.0, "front_panel_t": 10.0,
    "rear_win": {"half_w": 168.0, "z0": 940.0, "z1": 991.0},     # 336 x 51 wafer slit, frame z
    "raised_floor_z": 500.0,                      # perforated raised floor top (RF_01 / RF_02)
    "aligner_table": {"x": 534.0, "y": 0.0, "top": 775.5},       # AL_TABLE centre / top
    "robot_plate": {"x": -50.0, "y": 0.0, "top": -18.0},         # RB_PLATE (hangs under the frame)
}

FRONT_LP = ("FRONT_03", "FRONT_04", "FRONT_05", "FRONT_06", "F_POST_1", "F_POST_2", "F_POST_3", "BRX_F_D")


def split_path(names):
    """(group, part) of one leaf from its assembly path (root first).
    EFEM_ASSY > EFEM-LPM > group > part for the frame, EFEM_ASSY > <accessory> for the added parts
    (signal tower, light curtains, HMI pendant, EMO, door switches, handles, grommets ...)"""
    n = [x for x in names if x and x != "world"]
    if n and n[0] == "EFEM_ASSY":
        n = n[1:]
    if n and n[0].startswith("EFEM-LPM"):
        return (n[1] if len(n) > 1 else "MISC"), (n[2] if len(n) > 2 else n[-1])
    return "ACC", (n[0] if n else "ACC")


def classify(group, name, bb):
    """tag of one leaf part. bb = (x0, y0, z0, x1, y1, z1) in team coordinates.
    S stretch in Y | F front (moves -dD/2) | R rear (+dD/2) | C centre | RB robot plate | AL aligner table
    LP front LPM-zone part (front, rebuilt for 'split') | LPF fastener on the LPM-zone front panel
    LPR accessory beside LPM2 (light-curtain receiver + arms, HMI pendant): follows LPM2 in 'split'"""
    x0, y0, z0, x1, y1, z1 = bb
    cy, ys = (y0 + y1) / 2, y1 - y0
    yf = TEAM["y_front"]
    if group == "ACC":
        if x0 > 440 and y1 < yf - 5:
            return "LPR"
        return "F" if cy < -100 else ("R" if cy > 100 else "C")
    if name.startswith("RB_"):
        return "RB"
    if name in FRONT_LP:
        return "LP"
    if group == "ALIGNER_TABLE" and ys < 400:
        return "AL"
    if ys > 300:
        return "S"
    if cy < -100:
        if group == "FASTENER" and y1 < yf + 7 and z1 < TEAM["front_panel_z1"] and -680 < x0 and x1 < 660:
            return "LPF"
        return "F"
    if cy > 100:
        return "R"
    return "C"


def transform(lay):
    """numbers the viewer and the STEP builder use to place the team housing"""
    fr, P = lay["frame"], lay["params"]
    m = -1.0 if P["lpm_layout"] == "right" else 1.0
    rb = lay["robot"]["base"]
    al = lay["aligner"]
    t = TEAM
    return {
        "origin": (fr["x"], fr["y"], fr["z"]),        # team (0,0,0) in world
        "mirror": m < 0,
        "sy": fr["D"] / t["D"], "dD": fr["D"] - t["D"],
        # front LPM panel is rebuilt when the LPM windows are not where the team panel has them
        "split": P["lpm_layout"] == "split" or P.get("lpm_pitch") is not None,
        "no_aligner": P.get("aligner_pos") == "none",
        # shifts in team (un-mirrored) coordinates
        "rb": ((rb[0] - fr["x"]) * m - t["robot_plate"]["x"], rb[1] - fr["y"] - t["robot_plate"]["y"],
               rb[2] - (fr["z"] + t["robot_plate"]["top"])),
        "al": ((al["table"][0] - fr["x"]) * m - t["aligner_table"]["x"], al["table"][1] - fr["y"] - t["aligner_table"]["y"], 0.0),
        "lpm_x": sorted((x - fr["x"]) * m for x in lay["frame"]["lpm_x"]),       # team (un-mirrored) coords
        "lpr": (max((x - fr["x"]) * m for x in lay["frame"]["lpm_x"]) - t["lpm_x"][1])
               if (P["lpm_layout"] == "split" or P.get("lpm_pitch") is not None) else 0.0,
        "y_front": t["y_front"],
        "front_win": t["front_win"], "front_panel_z1": t["front_panel_z1"], "W": t["W"],
    }


def split_front(tr):
    """front panel + posts for the 'split' layout (team coords, before the world move): list of
    (name, kind, dims) where kind 'panel' -> (x0, x1, z0, z1, t, windows[(x0,x1,z0,z1)]) and 'post' -> (x, z0, z1)"""
    fw = tr["front_win"]
    wins = [(x - fw["half_w"], x + fw["half_w"], fw["z0"], fw["z1"]) for x in tr["lpm_x"]]
    out = [("FRONT_LPM_PANEL_SPLIT", "panel", (-692.0, 692.0, 0.0, tr["front_panel_z1"], 10.0, wins))]
    k = 1
    for x in tr["lpm_x"]:
        for px in (x - fw["half_w"] - 41.5, x + fw["half_w"] + 41.5):
            if -645 < px < 645:
                out.append((f"F_POST_S{k}", "post", (px, 30.0, 1386.0))); k += 1
    return out

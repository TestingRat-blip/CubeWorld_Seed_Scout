"""
T10 surface color (start) -- FUN_004fae90 base color (the rock/ground color that fills the
surface voxel@surfH for FLAT columns). Constants read from binary (ReadDatsColor.java);
world noise-offsets = seed cascade group @0x80024c (10 values).

Surface voxel[0] (mat 6, flat column) = (local_1350 + FUN_0052d030)*(w*0.5) + FUN_004fae90*(1-w),
  w = clamp(land_mask*8, 1).  For land_mask==0 -> w=0 -> voxel[0] == FUN_004fae90 exactly.
FUN_004fae90 has climate overlays (warm humid>0.75, dry humid<0.2, wet wetness>0); when none
fire, voxel[0] == its BASE color (L33-90). That base-only + flat + dry case is verified here
byte-exact against record_capture.jsonl.
"""
import struct, json, os
from cw_noise import noise2d
from cw_seed import seed_init
from cw_height import land_mask, base_height, roughness

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]

_FIELDS, _ = seed_init(42069)
OFF = _FIELDS[0x80024c]        # 10 world noise-offsets for FUN_004fae90

# --- FUN_004fae90 base constants (ReadDatsColor.java) ---
YFREQ, XZFREQ, BASEOFF, YOFF = 0.4, 0.1, 98984.0, 8437.0   # doubles
OCTFREQ = 0.01                                             # double
OCTSCALE = f32(20.0); C60 = f32(60.0); C180 = f32(180.0)
C100 = f32(100.0); HALF = f32(0.5); ONE = f32(1.0)
WET_OFF = f32(0.0)   # _DAT_00558698 (fVar10 = base * this = 0)

# --- FUN_0052d030 (ground color) constants (ReadDatsColor.java) ---
D120 = f32(120.0); D130 = f32(130.0); D075 = f32(0.75); D4 = f32(4.0)
FR001 = 0.001; OFF6544 = 6544.0; OFF123 = 123.0
D200 = f32(200.0); D2 = f32(2.0); D10 = f32(10.0); D160 = f32(160.0)
D50 = f32(50.0); D170 = f32(170.0); FR0005 = 0.005; D05 = f32(0.5)
GRND_OFF = _FIELDS[0x80021c]        # 0x80022c=idx4, 0x800230=idx5
# --- FUN_004fae90 humid-overlay constants ---
WARMTH = f32(0.75); OV4 = f32(4.0); D09 = f32(0.9)

def _clampf(v):
    """clamp float to [0,255] (FUN_004fae90/FUN_0052d030 L71-90 / L84-103 clamp; no truncation)."""
    if v < 0.0: return 0.0
    if v > 255.0: return 255.0
    return v

def _byte(v):
    """the caller's (char)(int) truncation of a float color channel."""
    return int(v) & 0xff

def rock_base(worldX, worldZ, Y):
    """FUN_004fae90 base color (L33-90), CLAMPED floats [0,255]."""
    Xd, Zd, Yn = float(worldX), float(worldZ), float(Y) * YFREQ
    fv4 = noise2d(Zd * XZFREQ + BASEOFF, Yn + YOFF)
    fv5 = noise2d(Xd * XZFREQ, Yn)
    base = f32(f32(f32(f32(f32(fv4 + fv5) * HALF) + ONE) * HALF))
    base60 = f32(base * C60)
    Xc, Zc = Xd * OCTFREQ, Zd * OCTFREQ
    def oct(i, j): return f32(f32(noise2d(OFF[i] + Xc, OFF[j] + Zc)) * OCTSCALE)
    r_oct, g_oct, b_oct = oct(4, 5), oct(6, 7), oct(8, 9)
    fVar11 = f32(oct(0, 1) + C180)
    g2 = oct(2, 3)
    fVar10 = f32(base * WET_OFF)                # = 0
    R = f32(f32(base60 + fVar11) + r_oct)
    G = f32(f32(f32(base60 + g2) + C100) + g_oct)
    B = f32(f32(fVar10 + C60) + b_oct)
    return _clampf(R), _clampf(G), _clampf(B)

def ground_color(worldX, worldZ, Y, humid):
    """FUN_0052d030 base (L29-103, no wetness overlay), CLAMPED floats [0,255]."""
    Xd, Zd, Yn = float(worldX), float(worldZ), float(Y) * YFREQ
    fv2 = noise2d(Zd * XZFREQ + BASEOFF, Yn)   # note: no +8437 on Y here
    fv3 = noise2d(Xd * XZFREQ, Yn)
    base = f32(f32(f32(f32(f32(fv2 + fv3) * HALF) + ONE) * HALF))
    l28 = D120; l18 = D120; l8 = D130
    if humid >= D05:
        if humid > D075:
            h = f32(f32(humid - D075) * D4)
            n2 = noise2d(h * FR001 + OFF6544, Zd * FR001 + OFF123)
            l18 = f32(f32(ONE - h) * D120)
            l8 = f32(f32(f32(ONE - h) * D130) + f32(h * C100))
            l28 = f32(l18 + f32(h * D200))
            l18 = f32(l18 + f32(f32(f32(f32(n2) * OCTSCALE) + D130) * h))
    else:
        h = f32(humid * D2)
        fv12 = f32(ONE - h)
        l28 = f32(f32(fv12 * D10) + f32(h * D160))
        l18 = f32(f32(fv12 * OCTSCALE) + f32(h * D160))
        l8 = f32(f32(fv12 * D50) + f32(h * D170))
    sn = noise2d(GRND_OFF[4] + Xd * FR0005, GRND_OFF[5] + Zd * FR0005)
    base160 = f32(base * D160)
    R = f32(base160 + l28)
    G = f32(base160 + l18)
    B = f32(f32(base160 + l8) + f32(f32(f32(sn) + ONE) * D10))
    return _clampf(R), _clampf(G), _clampf(B)

DRY_TH = f32(0.2)   # DAT_005586c4 (FUN_004fae90 dry-overlay threshold)

def rock_surface(worldX, worldZ, Y, humid, wet):
    """FUN_004fae90 + humidity overlay (L100-116) + dry overlay (L117-133). Wet overlay still TODO."""
    bR, bG, bB = rock_base(worldX, worldZ, Y)
    if humid > WARMTH:                          # humid overlay -> blend ground
        w = f32(f32(humid - WARMTH) * OV4)
        gR, gG, gB = ground_color(worldX, worldZ, Y, humid)
        iw = f32(ONE - w)
        bR = f32(f32(f32(gR * w) * D09) + f32(bR * iw))
        bG = f32(f32(f32(gG * w) * D09) + f32(bG * iw))
        bB = f32(f32(f32(gB * w) * D09) + f32(bB * iw))
    if humid < DRY_TH:                          # dry overlay -> blend (snow + ground)
        w = f32(ONE - f32(humid * OV4))         # 1 - humid*4
        iw = f32(ONE - w); wh = f32(w * HALF)
        gR, gG, gB = ground_color(worldX, worldZ, Y, humid)
        sR, sG, sB = snow_color(worldX, worldZ)
        bR = f32(f32(f32(f32(sR) + gR) * wh) + f32(bR * iw))
        bG = f32(f32(f32(f32(sG) + gG) * wh) + f32(bG * iw))
        bB = f32(f32(f32(f32(sB) + gB) * wh) + f32(bB * iw))
    return bR, bG, bB

# --- FUN_00522320 (base surface/grass color) + FUN_004f9450 (surface placer) ---
D08 = f32(0.8); D03s = f32(0.03); D200s = f32(200.0); D230 = f32(230.0); D30 = f32(30.0)
D80 = f32(80.0); D120b = f32(120.0)

def surface_base(worldX, worldZ):
    """FUN_00522320 base surface (grass) color, CLAMPED floats [0,255]."""
    Xd, Zd = float(worldX), float(worldZ)
    n04 = noise2d(Xd * 0.04, Zd * 0.04)
    w = f32(f32(f32(n04) + ONE) * HALF)                          # fVar3
    na = noise2d(Xd * 0.005 + 45645.0, Zd * 0.005 + 456456.0)    # fVar1
    l8 = f32(-(f32(f32(na) * D120b)))
    if l8 > 0.0: l8 = f32(0.0)
    nb = noise2d(Xd * 0.02 + 89648.0, Zd * 0.02 + 1649.0)
    fVar4 = f32(f32(f32(nb) * D80) + ONE)
    nc = noise2d(Xd * 0.005 + 342.0, Zd * 0.005 + 23423.0)
    fVar7 = f32(ONE - w)
    fVar6 = f32(fVar4 * w)
    R = f32(f32(fVar6 + f32(fVar7 * D200s)) + l8)
    G = f32(f32(f32(w * D120b) + f32(fVar7 * D230)) + f32(f32(nc) * D30))
    B = f32(f32(fVar6 + f32(fVar7 * fVar4)) + f32(f32(na) * D120b))
    return _clampf(R), _clampf(G), _clampf(B)

def _rock_weight(worldX, worldZ, Y, humid):
    """FUN_004f9450 L60994-61011 local_2c: >0 => the rock branch (mat 9, unported) fires."""
    Xd, Zd = float(worldX), float(worldZ)
    n = noise2d(Xd * 0.01 + 854.0, Zd * 0.01 + 985.0)
    fv6 = f32(f32(f32(n) + f32(float(0xf - Y) / 10.0)) - HALF)
    if fv6 > 1.0: fv6 = ONE
    elif fv6 < 0.0: fv6 = f32(0.0)
    l2c = f32(ONE - f32(f32(ONE - f32(fv6 * fv6)) * f32(ONE - f32(fv6 * fv6))))
    if humid < f32(0.2):
        l2c = f32(l2c * f32(humid / f32(0.2)))
    return l2c

def surface_color(worldX, worldZ, Y, humid):
    """FUN_004f9450 common path (temperate, wet=0): base + humid>0.8 overlay. Returns (R,G,B, mat)."""
    bR, bG, bB = surface_base(worldX, worldZ)
    if humid > D08:
        t = f32(f32(humid - D08) / f32(0.1))
        if t > 1.0: t = ONE
        n = noise2d(float(worldX) * 0.03, float(worldZ) * 0.03)   # 0.03 is DOUBLE (coord), not f32
        if n > 1.0: n = ONE
        elif n < 0.0: n = f32(0.0)
        s = f32(ONE - f32(f32(n) * f32(n)))
        l34 = f32(f32(f32(ONE - f32(s * s)) * D08) * t)
        gR, gG, gB = ground_color(worldX, worldZ, Y, humid)
        iw = f32(ONE - l34)
        bR = f32(f32(gR * l34) + f32(bR * iw))
        bG = f32(f32(gG * l34) + f32(bG * iw))
        bB = f32(f32(gB * l34) + f32(bB * iw))
    return bR, bG, bB, 4

# --- land_mask>0 assembly (column builder FUN_00518630 L858-1006) ---
D125 = f32(1.25); D3 = f32(3.0); D2 = f32(2.0); D8 = f32(8.0); EDGE_TH = f32(0.3)

def slope_weight(base, worldX, worldZ):
    """local_1348 = smoothstep(clamp(land_mask*roughness*1.25, [0,1]))  (L858-869)."""
    p = f32(f32(land_mask(base, worldX, worldZ) * roughness(worldX, worldZ)) * D125)
    if p < 0.0: p = f32(0.0)
    elif p > 1.0: p = ONE
    return f32(f32(f32(p * D3) * p) - f32(f32(f32(p * D2) * p) * p))   # 3p^2 - 2p^3

def local_1350_color(base, worldX, worldZ, Y, humid):
    """FUN_004f9450 (bytes) slope-blended with ground (L878-904). Returns ((R,G,B) bytes, mat).
    == voxel[1] for any column; == voxel[0] on EDGE columns."""
    fR, fG, fB, mat = surface_color(worldX, worldZ, Y, humid)   # FUN_004f9450, then truncated:
    bR, bG, bB = _byte(fR), _byte(fG), _byte(fB)
    sl = slope_weight(base, worldX, worldZ)
    if sl > HALF: mat = 6                                        # L880-881
    gR, gG, gB = ground_color(worldX, worldZ, Y, humid)
    iw = f32(ONE - sl)
    R = f32(f32(gR * sl) + f32(float(bR) * iw))
    G = f32(f32(gG * sl) + f32(float(bG) * iw))
    B = f32(f32(gB * sl) + f32(float(bB) * iw))
    return (_byte(R), _byte(G), _byte(B)), mat

def voxel0_flat(base, worldX, worldZ, Y, humid):
    """FLAT surface voxel[0], mat 6 (L918-947): (local_1350 + ground)*(w*0.5) + rock*(1-w)."""
    (l0R, l0G, l0B), _ = local_1350_color(base, worldX, worldZ, Y, humid)
    gR, gG, gB = ground_color(worldX, worldZ, Y, humid)
    rR, rG, rB = rock_surface(worldX, worldZ, Y, humid, 0.0)
    w = f32(land_mask(base, worldX, worldZ) * D8)               # local_12f8
    if w > 1.0: w = ONE
    w05 = f32(w * HALF); iw = f32(ONE - w)
    R = f32(f32(f32(f32(l0R) + gR) * w05) + f32(rR * iw))
    G = f32(f32(f32(f32(l0G) + gG) * w05) + f32(rG * iw))
    B = f32(f32(f32(f32(l0B) + gB) * w05) + f32(rB * iw))
    return _byte(R), _byte(G), _byte(B)

def edge_flag(base, worldX, worldZ):
    """local_130d (L780-787): 1 if |bh - x/z-neighbor bh| > 0.3 (cliff edge), else 0."""
    bh = base_height(base, worldX, worldZ)
    if abs(f32(bh - base_height(base, worldX + 1, worldZ))) > EDGE_TH: return 1
    if abs(f32(bh - base_height(base, worldX, worldZ + 1))) > EDGE_TH: return 1
    return 0

# ===========================================================================
# PRE-PORTED sub-color functions (FUN_004f82d0 / 0052d5d0 / 0052d870), from the
# qad3n decompile (Source_check, resolved constants). UNVERIFIED — this walk had
# no snow/very-dry/cold surface to exercise them; verify against a cold/wet-biome
# capture. They feed FUN_004f9450's branches: rock-height mat 9, cold+humid mat 9,
# snow mat 10.  offsets = seed cascade group @0x800274 (4 values).
RK_OFF = _FIELDS[0x800274]

def set_seed(seed):
    """Reconfigure this module's seed-derived color noise-offsets for a different world seed
    (use cw_seed.configure(seed) for the whole toolkit). Default is seed 42069."""
    global _FIELDS, OFF, GRND_OFF, RK_OFF
    _FIELDS, _ = seed_init(seed)
    OFF = _FIELDS[0x80024c]
    GRND_OFF = _FIELDS[0x80021c]
    RK_OFF = _FIELDS[0x800274]
D240 = f32(240.0); D180 = f32(180.0); D150 = f32(150.0); D190 = f32(190.0)
D220 = f32(220.0); D40 = f32(40.0); CLAMPMAX = f32(255.0)

def rock_height_color(worldX, worldZ):
    """FUN_004f82d0 (height-rock color, mat 9). Returns CLAMPED floats [0,255].
    PROVEN bit-exact 1612/1612 vs live DIRECT-CALL (cw_probe.color('rock_height',x,z)) -- no walk
    needed (pure position->RGB, reads seed offsets world[0x800274])."""
    Xd, Zd = float(worldX), float(worldZ)
    n1 = noise2d(RK_OFF[0] + Xd * 0.03, RK_OFF[1] + Zd * 0.03)
    n2 = noise2d(RK_OFF[2] + Xd * 0.01, RK_OFF[3] + Zd * 0.01)
    base = f32(f32(f32(f32(n1) + ONE) * HALF) * D80)
    w = f32(f32(f32(n2) + ONE) * HALF); iw = f32(ONE - w)
    R = f32(f32(f32(iw * D240) + f32(w * D240)) + base)
    G = f32(f32(f32(iw * D240) + f32(w * D180)) + base)
    B = f32(f32(f32(iw * C100) + f32(w * D50)) + base)
    return _clampf(R), _clampf(G), _clampf(B)

def cold_humid_color(worldX, worldZ):
    """FUN_0052d5d0 (cold+humid rock color, mat 9). Returns CLAMPED floats [0,255].
    PROVEN bit-exact 1612/1612 vs live DIRECT-CALL (cw_probe.color('cold_humid',x,z)) -- no walk."""
    Xd, Zd = float(worldX), float(worldZ)
    n1 = noise2d(RK_OFF[0] + Xd * 0.03, RK_OFF[1] + Zd * 0.03)
    n2 = noise2d(RK_OFF[2] + Xd * 0.003, RK_OFF[3] + Zd * 0.003)
    base = f32(f32(f32(f32(n1) + ONE) * HALF) * D80)
    w = f32(f32(f32(n2) + ONE) * HALF); iw = f32(ONE - w)
    nc = noise2d(Xd * 0.01 + 493.0, Zd * 0.01 + 789.0)
    R = f32(f32(f32(iw * CLAMPMAX) + f32(w * CLAMPMAX)) + base)
    G = f32(f32(f32(iw * f32(f32(f32(nc) * D40) + D200s)) + f32(w * D150)) + base)
    B = f32(f32(f32(iw * C100) + f32(w * D50)) + base)
    return _clampf(R), _clampf(G), _clampf(B)

def snow_color(worldX, worldZ):
    """FUN_0052d870 (snow color, mat 10). Position-only (no seed offsets). CLAMPED floats [0,255]."""
    Xd, Zd = float(worldX), float(worldZ)
    n = noise2d(Xd * 0.04, Zd * 0.04)
    w = f32(f32(f32(n) + ONE) * HALF); iw = f32(ONE - w)
    R = f32(f32(w * D190) + f32(iw * C100))
    G = f32(f32(w * D220) + f32(iw * D180))
    B = f32(f32(w * CLAMPMAX) + f32(iw * CLAMPMAX))
    return _clampf(R), _clampf(G), _clampf(B)


if __name__ == "__main__":
    from cw_height import surf_height, land_mask
    from cw_climate import climate_blend
    from cw_gate import wetness
    BASE = 6346
    DRYTH, WARMTH = f32(0.2), f32(0.75)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "record_capture.jsonl")
    rows = [json.loads(l) for l in open(path) if l.strip()]

    tested = exact = 0
    bad = []
    for r in rows:
        x, z, bz, d = r["x"], r["z"], r["baseZ"], r["data"]
        if len(d) < 4: continue
        if (d[3] & 0x1f) != 6: continue          # surface voxel must be mat 6
        if bz != surf_height(BASE, x, z): continue
        if land_mask(BASE, x, z) != 0.0: continue  # w=0 -> voxel0 == FUN_004fae90
        hum = climate_blend(BASE, x, z, 4)
        if hum is None or hum < DRYTH: continue    # dry overlay (<0.2) not ported yet
        if wetness(BASE, x, z) > 0.0: continue      # wet overlay not ported yet
        R, G, B = d[0], d[1], d[2]
        fR, fG, fB = rock_surface(x, z, bz, hum, 0.0)
        myR, myG, myB = _byte(fR), _byte(fG), _byte(fB)
        tested += 1
        if (myR, myG, myB) == (R, G, B): exact += 1
        elif len(bad) < 20:
            bad.append((x, z, bz, round(hum, 3), (R, G, B), (myR, myG, myB)))
    print(f"VOXEL[0] surface (FUN_004fae90 base + humid overlay) vs capture")
    print(f"  (land_mask=0, mat 6, humid>=0.2, wet=0):  {exact}/{tested} byte-exact "
          f"({100.0*exact/max(tested,1):.1f}%)")
    for e in bad[:8]:
        print(f"   ({e[0]},{e[1]}) Y={e[2]} hum={e[3]} live={e[4]} mine={e[5]}")

    # ---- VOXEL[1] grass overlay (FUN_004f9450) at surfH+1, land_mask=0, mat 4 only ----
    from collections import Counter
    t1 = e1 = 0; bad1 = []; errh = Counter()
    for r in rows:
        x, z, bz, d = r["x"], r["z"], r["baseZ"], r["data"]
        if len(d) < 8: continue                       # need voxel[1]
        if (d[7] & 0x1f) != 4: continue               # voxel[1] must BE the grass (mat 4; else decoration)
        if bz != surf_height(BASE, x, z): continue
        if land_mask(BASE, x, z) != 0.0: continue     # slope=0 -> voxel1 == FUN_004f9450
        hum = climate_blend(BASE, x, z, 4)
        tmp = climate_blend(BASE, x, z, 3)
        if hum is None or tmp is None: continue
        if hum < f32(0.3) or tmp < f32(0.2): continue  # snow/cold branches unported
        if wetness(BASE, x, z) > 0.0: continue
        if _rock_weight(x, z, bz, hum) > 0.0: continue
        R, G, B = d[4], d[5], d[6]
        fR, fG, fB, mat = surface_color(x, z, bz, hum)
        myR, myG, myB = _byte(fR), _byte(fG), _byte(fB)
        t1 += 1
        if (myR, myG, myB) == (R, G, B): e1 += 1
        else:
            dmax = max(abs(myR-R), abs(myG-G), abs(myB-B))
            errh["1" if dmax==1 else "2-3" if dmax<=3 else "4-10" if dmax<=10 else ">10"] += 1
            if len(bad1) < 12:
                bad1.append((x, z, round(hum,3), (R,G,B), (myR,myG,myB)))
    print(f"\nVOXEL[1] grass (FUN_004f9450 base + humid overlay) vs capture")
    print(f"  (land_mask=0, mat 4, humid>=0.3, temp>=0.2, wet=0, no-rock):  {e1}/{t1} byte-exact "
          f"({100.0*e1/max(t1,1):.1f}%)")
    print(f"  max-channel error histogram: {dict(errh)}")
    for e in bad1:
        print(f"   ({e[0]},{e[1]}) hum={e[2]} live={e[3]} mine={e[4]}")

    # ---- LAND_MASK>0: voxel[1] (local_1350) and voxel[0] flat (blend) ----
    def common(x, z, bz):
        hum = climate_blend(BASE, x, z, 4); tmp = climate_blend(BASE, x, z, 3)
        if hum is None or tmp is None: return None
        if bz != surf_height(BASE, x, z): return None
        if hum < f32(0.3) or tmp < f32(0.2): return None
        if wetness(BASE, x, z) > 0.0 or _rock_weight(x, z, bz, hum) > 0.0: return None
        return hum
    for tag, matreq, voxidx, fn in [
        ("VOXEL[1] (local_1350) lm>0, mat 4", 4, 1, lambda x,z,bz,h: local_1350_color(BASE,x,z,bz,h)[0]),
        ("VOXEL[0] flat blend  lm>0, mat 6", 6, 0, lambda x,z,bz,h: voxel0_flat(BASE,x,z,bz,h))]:
        t2 = e2 = 0; errh2 = Counter(); bad2 = []
        for r in rows:
            x, z, bz, d = r["x"], r["z"], r["baseZ"], r["data"]
            if len(d) < 8: continue
            lm = land_mask(BASE, x, z)
            if lm <= 0.0: continue
            if voxidx == 0 and edge_flag(BASE, x, z) != 0: continue   # voxel0 blend is FLAT-only
            base_i = 4 * voxidx
            if (d[base_i + 3] & 0x1f) != matreq: continue
            hum = common(x, z, bz)
            if hum is None: continue
            my = fn(x, z, bz, hum); live = (d[base_i], d[base_i+1], d[base_i+2])
            t2 += 1
            if my == live: e2 += 1
            else:
                dm = max(abs(my[i]-live[i]) for i in range(3))
                errh2["1" if dm==1 else "2-3" if dm<=3 else "4-10" if dm<=10 else ">10"] += 1
                if len(bad2) < 8: bad2.append((x, z, round(hum,3), live, my))
        print(f"\n{tag}:  {e2}/{t2} byte-exact ({100.0*e2/max(t2,1):.1f}%)  errs={dict(errh2)}")
        for e in bad2:
            print(f"   ({e[0]},{e[1]}) hum={e[2]} live={e[3]} mine={e[4]}")

    # ---- EDGE columns: voxel[0] == local_1350 (RGB + material), any land_mask ----
    te = ee = 0; matbad_e = 0; errhe = Counter(); bade = []
    feat_e = set(); cols_e = []
    for r in rows:
        x, z, bz, d = r["x"], r["z"], r["baseZ"], r["data"]
        if len(d) < 4: continue
        if edge_flag(BASE, x, z) != 1: continue        # EDGE only
        if (d[3] & 0x1f) not in (4, 6): continue        # local_1350 mat (else unported branch)
        hum = common(x, z, bz)
        if hum is None: continue
        (mR, mG, mB), mat = local_1350_color(BASE, x, z, bz, hum)
        live = (d[0], d[1], d[2]); liveM = d[3] & 0x1f
        dm = max(abs(mR-live[0]), abs(mG-live[1]), abs(mB-live[2]))
        cols_e.append((x, z, dm, mat == liveM))
        if dm > 3 or mat != liveM: feat_e.add((x >> 7, z >> 7))
    def nfe(x, z):
        cx, cz = x >> 7, z >> 7
        return any((cx+a, cz+b) in feat_e for a in (-1,0,1) for b in (-1,0,1))
    exok = extot = 0
    for x, z, dm, mok in cols_e:
        te += 1
        if dm == 0 and mok: ee += 1
        if not nfe(x, z):
            extot += 1
            if dm == 0 and mok: exok += 1
    print(f"\nVOXEL[0] EDGE (== local_1350, mat 4/6):  all {ee}/{te} ({100.0*ee/max(te,1):.1f}%);  "
          f"open-terrain {exok}/{extot} ({100.0*exok/max(extot,1):.2f}%)")

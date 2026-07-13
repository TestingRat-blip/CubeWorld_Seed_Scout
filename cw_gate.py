"""
T7 mask cluster (start) -- the river/climate GATE and its parts.

wetness() -- port of FUN_00522e20 (the gate's "humidity"/wetness input). NOT the humidity
value blend (that is FUN_004f8b40, a weighted AVERAGE). This is: over the 3x3 region window,
if ANY site has the wet flag (site+8 bit0), do the domain-warped nearest-relative falloff and
return the raw SUM of weights (no division, no value term). Else bail (undefined).
Same warp/distance machinery as the climate blend.
"""
import struct
from cw_noise import noise2d
from cw_region import region_site
from cw_seed import seed_init

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]

WARP_FREQ = 0.0005
NARG_X, NARG_Z = 3423.0, 23421.0
WS1, WS2 = 3.0, 256.0
FIX2F = f32(1.0 / 65536.0)
DIST_SCALE = f32(5e-7)
ONE = 1.0

# T1 seed cascade offsets (world seed 42069): the 8-group @0x8001fc used by the biome-border warp
_SEED = 42069
_FIELDS, _ = seed_init(_SEED)
OFF8 = _FIELDS[0x8001fc]   # [0x8001fc][0..7] = world offsets 0x8001fc..0x800218

# biome-border (FUN_00522840 / FUN_004febd0 / FUN_00523380) constants
BB_WARPA_FREQ, BB_WARPA_SCALE = 0.01, 0.1
BB_WARPB_FREQ, BB_WARPB_SCALE = 0.0005, 500.0
SEG_DEGEN = 9.9999996826552250e-21
BB_FINAL_SCALE = f32(0.0002)   # DAT_00573950 = 0.000199999995 (final *; the decompile OMITTED it)

def _rblk(coord, off):
    v = coord + off
    v = v + ((v >> 31) & 0x3fff)
    return v >> 14

def _warp(worldX, worldZ):
    wX = f32(f32(f32(noise2d(worldZ * WARP_FREQ, NARG_X)) * f32(WS1)) * f32(WS2))
    wZ = f32(f32(f32(noise2d(worldX * WARP_FREQ, NARG_Z)) * f32(WS1)) * f32(WS2))
    return int(f32(float(worldX) + wX)), int(f32(float(worldZ) + wZ))   # (uint)((float)coord + warp)

def _d2(s, qx, qz):
    dxf = f32(float((s['x'] << 16) - (qx << 16)) * FIX2F)
    dzf = f32(float((s['z'] << 16) - (qz << 16)) * FIX2F)
    return int(f32(f32(dxf * dxf) + f32(dzf * dzf)))

def _window(base, worldX, worldZ):
    rx_lo, rz_lo = _rblk(worldX, -0x4000), _rblk(worldZ, -0x4000)
    rx_hi, rz_hi = _rblk(worldX, +0x4000), _rblk(worldZ, +0x4000)
    sites = []
    for rx in range(rx_lo, rx_hi + 1):
        for rz in range(rz_lo, rz_hi + 1):
            if rx < 0 or rz < 0 or rx > 0x3ff or rz > 0x3ff:
                return None
            sites.append(region_site(base, rx, rz))
    return sites

def wetness(base, worldX, worldZ):
    """FUN_00522e20 (from DISASSEMBLY -- the decompile mis-rendered the tail).
    Weighted AVERAGE of the wet flag over the 3x3 warped window:
       Sum(weight over WET sites) / Sum(weight over ALL sites), else 0.0 (FLDZ bail)."""
    sites = _window(base, worldX, worldZ)
    if sites is None:
        return 0.0                        # OOB -> FLDZ
    if not any(s['wet'] == 1 for s in sites):
        return 0.0                        # no wet site -> FLDZ
    qx, qz = _warp(worldX, worldZ)
    minD = min(_d2(s, qx, qz) for s in sites)
    wsum = 0.0     # XMM4: total weight
    wetsum = 0.0   # XMM3: weight over wet sites
    for s in sites:
        reldist = f32(float(_d2(s, qx, qz) - minD) * DIST_SCALE)
        if reldist > ONE:
            reldist = ONE
        w = f32(ONE - reldist)
        wsum = f32(wsum + w)
        if s['wet'] == 1:
            wetsum = f32(wetsum + w)
    return f32(wetsum / wsum) if wsum > 0.0 else 0.0


# ---- biome-border (FUN_00522840): Voronoi min point-to-segment distance ----

def chunk_to_region(base, worldX, worldZ):
    """FUN_004febd0: region (regX,regZ) whose site is nearest the x768-warped query."""
    rx_lo, rz_lo = _rblk(worldX, -0x4000), _rblk(worldZ, -0x4000)
    rx_hi, rz_hi = _rblk(worldX, +0x4000), _rblk(worldZ, +0x4000)
    qx, qz = _warp(worldX, worldZ)
    bestD = None; best = None
    for rx in range(rx_lo, rx_hi + 1):
        for rz in range(rz_lo, rz_hi + 1):
            if rx < 0 or rz < 0 or rx > 0x3ff or rz > 0x3ff:
                continue                      # skip OOB (no bail)
            d = _d2(region_site(base, rx, rz), qx, qz)
            if bestD is None or d < bestD:
                bestD = d; best = (rx, rz)
    return best

def _pt_seg_dist2(A, B, P):
    """FUN_00523380: squared distance (double math, f32 result) from point P to segment A-B."""
    d3 = P[0] - A[0]; d4 = B[0] - A[0]; d5 = B[1] - A[1]; d2 = P[1] - A[1]
    d1 = d4 * d4 + d5 * d5
    if d1 < SEG_DEGEN:
        return f32(d2 * d2 + d3 * d3)
    t = (d2 * d5 + d3 * d4) / d1
    if t <= 0.0:
        return f32(d2 * d2 + d3 * d3)
    if 1.0 <= t:
        b1 = P[1] - B[1]; b2 = P[0] - B[0]
        return f32(b1 * b1 + b2 * b2)
    d3 -= d4 * t; d2 -= d5 * t
    return f32(d2 * d2 + d3 * d3)

def _bb_warp(worldX, worldZ):
    # noise widened to double, ops in double; offsets from OFF8
    nA  = noise2d(OFF8[2] + worldX * BB_WARPA_FREQ, OFF8[3] + worldZ * BB_WARPA_FREQ)
    l38 = nA * BB_WARPA_SCALE
    nB  = noise2d(OFF8[0] + worldX * BB_WARPB_FREQ, OFF8[1] + worldZ * BB_WARPB_FREQ)
    qx  = (l38 + nB) * BB_WARPB_SCALE + float(worldX)
    nA2 = noise2d(OFF8[6] + worldX * BB_WARPA_FREQ, OFF8[7] + worldZ * BB_WARPA_FREQ)
    l10 = nA2 * BB_WARPA_SCALE
    nB2 = noise2d(OFF8[4] + worldX * BB_WARPB_FREQ, OFF8[5] + worldZ * BB_WARPB_FREQ)
    qz  = (l10 + nB2) * BB_WARPB_SCALE + float(worldZ)
    return qx, qz

def biome_border(base, worldX, worldZ):
    reg = chunk_to_region(base, worldX, worldZ)
    if reg is None:
        return 1.0                                     # FLD1 bail
    regX, regZ = reg
    if not (0 <= regX <= 0x3ff and 0 <= regZ <= 0x3ff):
        return 1.0
    cur = region_site(base, regX, regZ)
    A = (float(cur['x']), float(cur['z']))
    P = _bb_warp(worldX, worldZ)
    best = None                                        # local_48 init -1.0
    for (nrx, nrz) in [(regX - 1, regZ), (regX + 1, regZ), (regX, regZ - 1), (regX, regZ + 1)]:
        if not (0 <= nrx <= 0x3ff and 0 <= nrz <= 0x3ff):
            continue
        nb = region_site(base, nrx, nrz)
        B = (float(nb['x']), float(nb['z']))
        d = _pt_seg_dist2(A, B, P)
        if best is None or d < best:
            best = d
    return f32(best * BB_FINAL_SCALE) if (best is not None and best >= 0.0) else 1.0  # final scale (asm 0x522c79)


# ---- the river/climate GATE (FUN_0052cd50), open-terrain form ----
# gate = temp_core + biome_border_ridge + humidity(=wetness fallback at startup).
# (feature-cell repulsion via FUN_004286f0/FUN_0052c820 skipped -- fires only near feature cells.)
GOFF = _FIELDS[0x800168]              # 4-group offsets [16795,14987,20158,18830]
G_FREQ_A, G_FREQ_B = 0.01, 0.001
G_P1, G_C08 = f32(0.1), f32(0.8)
BB_RIDGE_MUL = f32(0.75)             # DAT_005586d4
RIDGE_SCALE = f32(0.05)              # DAT_005586b8

def set_seed(seed):
    """Reconfigure this module's seed-derived noise-octave offsets for a different world seed.
    (region_site/generate_region are already base-parameterized; use cw_seed.configure(seed) to
    set the WHOLE toolkit at once.) Default is seed 42069."""
    global _SEED, _FIELDS, OFF8, GOFF
    _SEED = seed
    _FIELDS, _ = seed_init(seed)
    OFF8 = _FIELDS[0x8001fc]
    GOFF = _FIELDS[0x800168]

def _temp_core(worldX, worldZ):
    n1 = noise2d(GOFF[2] + worldX * G_FREQ_A, GOFF[3] + worldZ * G_FREQ_A)
    v8 = f32(n1 * G_P1)
    n2 = noise2d(GOFF[0] + worldX * G_FREQ_B, GOFF[1] + worldZ * G_FREQ_B)
    d9 = abs(f32(v8 + n2))                                   # |n1*0.1 + n2|
    n3 = noise2d(worldX * G_FREQ_B, worldZ * G_FREQ_B)
    factor = f32(f32(f32(n3 + 1.0) * G_P1) + G_C08)          # (n3+1)*0.1 + 0.8
    return f32(d9 * factor)

# Feature-cell repulsion (FUN_0052cd50 World.cpp:3843-3875): the REAL gate reads the column's
# own tile cell and adds +(1-w)^2 for types {1,2,4,0xd}, +0.5(1-w)^2 for {6,7}, to `y` (the
# ridge) BEFORE the humidity add. Off by default so the open-terrain proofs stay intact; enable
# it (with captured cells loaded) to make the gate -- and thus land_mask/base_height -- feature-aware.
FEATURES_ON = False

def set_features(on=True):
    global FEATURES_ON
    FEATURES_ON = on

def _gate_repulsion(base, worldX, worldZ):
    if not FEATURES_ON:
        return 0.0
    from cw_featuregrid import cell_for_column        # lazy (avoid import cycle)
    from cw_feature import falloff_weight
    cell = cell_for_column(worldX, worldZ)
    if cell is None:
        return 0.0
    t = cell["type"]
    if t in (1, 2, 4, 0xd) or t in (6, 7):
        w = falloff_weight(cell["cx"], cell["cz"], cell["radius"], t, worldX << 16, worldZ << 16)
        a = f32(1.0 - w)
        e = f32(a * a) if a > 0.0 else 0.0
        return f32(e * f32(0.5)) if t in (6, 7) else e
    return 0.0

def gate(base, worldX, worldZ):
    tc = _temp_core(worldX, worldZ)
    bb = biome_border(base, worldX, worldZ)
    f10 = f32(1.0 - f32(bb * BB_RIDGE_MUL))
    ridge = f32(f32(f32(f10 * f10) * RIDGE_SCALE) + tc) if f10 > 0.0 else tc
    ridge = f32(ridge + _gate_repulsion(base, worldX, worldZ))   # y += repulsion (before hum)
    hum = wetness(base, worldX, worldZ)                      # FUN_00406100 -> 0 at startup -> wetness
    return f32(hum + ridge)


if __name__ == "__main__":
    base = 6346
    for rr in range(509, 514):
        for cc in range(509, 514):
            x = rr * 0x4000 + 0x2000; z = cc * 0x4000 + 0x2000
            print(f"({rr},{cc}) wetness={wetness(base, x, z)}")

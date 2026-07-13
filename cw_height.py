"""
T5 base height -- FUN_004f9b70 (open-terrain form; feature-cell deforms omitted).
All inputs proven bit-exact: noise(T2), seed offsets(T1), site elevations(T4),
gate FUN_0052cd50(T7), water-depth=biome_border(T7), road=0. This assembles them.

height = hillA + hillB + hillC + continental, where (mask = ((n+1)*0.5)^2):
  gate2  = smoothstep(clamp(gate*4,1))^2                       # damps hill octaves
  wd     = biome_border ; wf = 1 - (1 - clamp(max(wd,0.02)*2,1))^4
  wa = wf*0.1+0.9 ; wb = wf*0.5+0.5
  continental = ((octA+1)*100*mask2 + (octB+1)*100*mask1) * landfrac + baseline
  hillA = (octC+1)*50 * (wa*gate2*mask4)
  hillB = (octD+1)*50 * (wa*gate2*mask3)
  hillC = (octE+1)*20 * (wb*gate2*mask5)
baseline/landfrac = 3x3 site-elevation weighted avg (weight=(1-reldist)^2, x768 warp, 16.16 query).
"""
import struct, math
from cw_noise import noise2d
from cw_region import region_site
from cw_seed import seed_init
from cw_gate import gate as climate_gate, biome_border, f32, _rblk, chunk_to_region
from cw_feature import falloff_weight

_FIELDS, _ = seed_init(42069)
OFF = _FIELDS[0x80018c]                 # 20 octave offsets [0..19]
OFF8 = _FIELDS[0x8001fc]                # 8 warp offsets [0..7] (biome-border / terrain-gradient)

FIX2F = f32(1.0 / 65536.0)
BASE_DIST = f32(5e-8)                   # _DAT_00573948
GATE_SCALE = f32(4.0)                   # DAT_00558728
WATER_MIN = f32(0.02)                   # DAT_005586b0
F1, F2, F3, F4, FA = 0.0001, 0.001, 0.002, 0.0002, 0.01

def _n(i, worldX, worldZ, freq):
    return noise2d(OFF[i] + worldX * freq, OFF[i + 1] + worldZ * freq)

def _mask2(n):                          # ((n+1)*0.5)^2
    m = f32(f32(n + 1.0) * f32(0.5))
    return f32(m * m)

def _smooth2(x):                        # (3x^2 - 2x^3)^2  == smoothstep(x)^2
    a = f32(f32(x * f32(3.0)) * x)
    b = f32(f32(f32(x * f32(2.0)) * x) * x)
    s = f32(a - b)
    return f32(s * s)

def _baseline(base, worldX, worldZ):
    rx_lo, rz_lo = _rblk(worldX, -0x4000), _rblk(worldZ, -0x4000)
    rx_hi, rz_hi = _rblk(worldX, +0x4000), _rblk(worldZ, +0x4000)
    wX = f32(f32(f32(noise2d(worldZ * 0.0005, 3423.0)) * f32(3.0)) * f32(256.0))
    wZ = f32(f32(f32(noise2d(worldX * 0.0005, 23421.0)) * f32(3.0)) * f32(256.0))
    qx = (worldX << 16) + int(wX * 65536.0)          # worldX<<16 + trunc(warpX*65536)
    qz = (worldZ << 16) + int(wZ * 65536.0)
    sites = []
    for rx in range(rx_lo, rx_hi + 1):
        for rz in range(rz_lo, rz_hi + 1):
            if 0 <= rx <= 0x3ff and 0 <= rz <= 0x3ff:
                sites.append(region_site(base, rx, rz))
    def d2(s):
        # FUN_004f9b70: (float)local_a0 * DAT_0055869c -- the 16.16 int64 delta is cast DIRECTLY to
        # float32 (rounding low bits for large deltas), then *2^-16; the squared distance stays a
        # FLOAT throughout (fVar12 = dz_f*dz_f + dx_f*dx_f). The old int() truncated the fractional
        # part -- a 1-ULP error that tips base_height on some near-site columns (live keeps float).
        dx = f32(f32(float((s['x'] << 16) - qx)) * FIX2F)
        dz = f32(f32(float((s['z'] << 16) - qz)) * FIX2F)
        return f32(f32(dz * dz) + f32(dx * dx))
    minD = min(d2(s) for s in sites)
    num = 0.0; den = 0.0; lf = 0.0
    for s in sites:
        rd = f32(f32(d2(s) - minD) * BASE_DIST)   # (dist^2 - minD) rounded to f32 (SSE) then *scale
        if rd > 1.0: rd = 1.0
        w = f32(f32(1.0 - rd) * f32(1.0 - rd))
        den = f32(den + w)
        num = f32(num + f32(float(s['elev']) * w))
        if s['elev'] > 0: lf = f32(lf + w)
    return f32(num / den), f32(lf / den)

LM_OFF = _FIELDS[0x8001dc]              # [25880, 24008]

def set_seed(seed):
    """Reconfigure this module's seed-derived octave offsets for a different world seed
    (use cw_seed.configure(seed) to set the whole toolkit). Default is seed 42069."""
    global _FIELDS, OFF, OFF8, LM_OFF
    _FIELDS, _ = seed_init(seed)
    OFF = _FIELDS[0x80018c]
    OFF8 = _FIELDS[0x8001fc]
    LM_OFF = _FIELDS[0x8001dc]
LM_S1, LM_C, P4 = f32(1.3), f32(0.6), f32(0.4)

def _smoothstep(x):                     # 3x^2 - 2x^3
    return f32(f32(f32(x * f32(3.0)) * x) - f32(f32(f32(x * f32(2.0)) * x) * x))

def _land_mask_raw(worldX, worldZ):
    """FUN_00523d80 lines 83089-83104: the raw ridged land value local_88 BEFORE the tile
    type-6/7 pre-deform and the gate-combine."""
    ln1 = noise2d(worldX * 0.01, worldZ * 0.01)
    l8c = f32(1.0 - f32(ln1 * ln1))
    ln2 = noise2d(LM_OFF[0] + worldX * 0.01 + 843.0, LM_OFF[1] + worldZ * 0.01 + 984.0)
    l80 = f32(ln2 * f32(0.1))
    ln3 = noise2d(worldX * 0.0025 + LM_OFF[0], worldZ * 0.0025 + LM_OFF[1])
    absv = abs(f32(l80 + ln3))
    inner = f32(f32(f32(1.0 - f32(l8c * l8c)) * LM_S1) + f32(2.0))
    l88 = f32(1.0 - f32(absv * inner))
    ln4 = noise2d(worldX * 0.005 + 94.0, worldZ * 0.005 + 874.0)
    return f32(l88 * f32(f32(ln4 * P4) + LM_C))

def _land_mask_combine(base, worldX, worldZ, l88, wd=None):
    """FUN_00523d80 lines 83140-83163: the gate/climate/noise smoothstep combine of local_88.
    Factor 2 is smoothstep(WATER_DEPTH=FUN_0052d990), NOT plain biome_border -- they are equal on
    open terrain (=> the open proofs hold) but water_depth gains +2*(1-w)^2 for cell types {2,4}
    (World.cpp:3928-3943); pass `wd` to inject that feature term. Factor 3 (road=FUN_004d19f0) is
    0 except for villages -> (1-smoothstep(0))^3 = 1."""
    if l88 >= 0.0:
        g = climate_gate(base, worldX, worldZ)
        g2 = f32(g * f32(2.0))
        if g2 > 1.0: g2 = 1.0
        l80 = f32(_smoothstep(g2) * l88)
        if wd is None:
            wd = biome_border(base, worldX, worldZ)
        w1 = wd if wd <= 1.0 else 1.0
        return f32(_smoothstep(w1) * l80)
    return 0.0

def land_mask_l88(base, worldX, worldZ, raw_l88=None):
    """FUN_00523d80 up to (but NOT incl.) the final smoothstep -- returns local_88 after the
    gate-combine, the value the POST deforms (type 2/4/5/10) modify. Pass raw_l88 to inject the
    type-6/7 PRE-deform (which modifies the raw value before the combine)."""
    if raw_l88 is None:
        raw_l88 = _land_mask_raw(worldX, worldZ)
    return _land_mask_combine(base, worldX, worldZ, raw_l88)

def land_mask(base, worldX, worldZ):
    """FUN_00523d80 (open-terrain): ridged land base gated by smoothstep(gate*2)*smoothstep(wd), final smoothstep."""
    return _smoothstep(land_mask_l88(base, worldX, worldZ))

# --- village-path helpers (fire only when a village tile cell governs the column) ------------
INV16384 = 6.103515625e-05             # 1/16384 = 2^-14 (DAT_0055878c)

def _terrain_gradient(worldX, worldZ):
    """FUN_004d5a80 World_sampleTerrainGradient -> (out0, out1) doubles. The biome-border warp
    (OFF8 offsets) scaled by 1/16384 -- used by water_depth's cos groove. All-double math except
    the two noise values (f32)."""
    xs  = float(worldX) * 0.01;   xs2 = float(worldX) * 0.0005
    ys2 = float(worldZ) * 0.01;   ys  = float(worldZ) * 0.0005
    n_hi0 = float(f32(noise2d(OFF8[2] + xs,  OFF8[3] + ys2)))
    n_lo0 = float(f32(noise2d(OFF8[0] + xs2, OFF8[1] + ys)))
    out0  = (n_hi0 * 0.1 + n_lo0) * 500.0 * INV16384 + float(worldX) * INV16384
    n_hi1 = float(f32(noise2d(OFF8[6] + xs,  OFF8[7] + ys2)))
    n_lo1 = float(f32(noise2d(OFF8[4] + xs2, OFF8[5] + ys)))
    out1  = (n_hi1 * 0.1 + n_lo1) * 500.0 * INV16384 + float(worldZ) * INV16384
    return out0, out1

def water_depth(base, worldX, worldZ, road, cell=None):
    """FUN_0052d990 (World.cpp:3897-3964). = biome_border, then (a) if road>0, a cos GROOVE that
    takes min(bb, cos(grad*360)*falloff+1) per axis; (b) if road>0.65, a DRY-OUT scale; (c) if the
    tile cell is type 2/4, +2*(1-w)^2. `road` = the FUN_004d19f0 value (>0 only for village tile
    cells). On open terrain (road=0, non-2/4 cell) this == biome_border, so the open base_height
    path (which uses biome_border directly) is unaffected."""
    temp = biome_border(base, worldX, worldZ)
    if road > 0.0:                                        # cos groove (World.cpp:3920-3939)
        g0, g1 = _terrain_gradient(worldX, worldZ)
        r3 = f32(road * f32(3.0))
        if r3 > 1.0: r3 = 1.0
        a = f32(1.0 - f32(r3 * r3))
        falloff = f32(1.0 - f32(a * a))                   # 1 - (1 - min(road*3,1)^2)^2
        c0 = f32(math.cos(g0 * 360.0) * float(falloff) + 1.0)
        if c0 < temp: temp = c0
        c1 = f32(math.cos(g1 * 360.0) * float(falloff) + 1.0)
        if c1 < temp: temp = c1
    if road > 0.65:                                       # dry-out (World.cpp:3940-3945)
        d = (0.7 - float(road)) / 0.05
        if d <= 0.0: d = 0.0
        temp = f32(f32(d) * temp)
    if cell is not None and cell["type"] in (2, 4):       # +2*(1-w)^2 (World.cpp:3949-3961)
        w = falloff_weight(cell["cx"], cell["cz"], cell["radius"], cell["type"], worldX << 16, worldZ << 16)
        fv5 = f32(1.0 - w)
        fv4 = f32(fv5 * fv5) if fv5 > 0.0 else 0.0
        temp = f32(f32(fv4 * f32(2.0)) + temp)
    return temp

K16 = FIX2F                            # 2^-16 (== DAT_0055869c)

def _ocean_repulsion(base, worldX, worldZ, cell, h):
    """Ocean-site repulsion (FUN_004f9b70, World.cpp:3565-3603). For ANY feature cell (type != 0,
    != 0xb): if the region site NEAREST the cell centre is OCEAN (elevation < 0), RAISE the base
    height by smoothstep(f)*(-elevation), where f = min((1-fall)*1.1, 1), fall = warp-100 falloff
    over (radius+256)^2. `entity[0x18]` = the region-SITE ELEVATION; the guard `< 0` = ocean site.
    Inactive on land (elev >= 0) -- which is why it read as "inactive" near spawn (all land). Uses
    the PROVEN chunk_to_region + region_site. Distinct from the falloff warp (own offsets, +worldZ
    baked into the Z warp)."""
    t = cell["type"]
    if t == 0 or t == 0xb:
        return h
    reg = chunk_to_region(base, cell["cx"] >> 16, cell["cz"] >> 16)   # nearest site to cell centre
    if reg is None:
        return h
    elev = region_site(base, reg[0], reg[1])["elev"]
    if elev >= 0:                                                     # (int)entity[0x18] < 0 -> ocean
        return h
    qxc = float(worldX) * 0.0025                                      # local_118 * 0.0025
    qzc = float(worldZ) * 0.0025                                      # local_110 * 0.0025
    # X displacement: warp1 = ftol(f32(n1)*100*65536); dX = (warp1 - cellX) + colX
    n1 = noise2d(qxc + 8432984.0, qzc + 90493.0)
    warp1 = int(f32(f32(f32(n1) * f32(100.0)) * f32(65536.0)))        # ftol = truncate
    dX = (warp1 - cell["cx"]) + (worldX << 16)
    dxf = f32(f32(float(dX)) * K16)                                   # local_a8
    # Z displacement: warp2 = ftol((f32(n2)*100 + worldZ)*65536); dZ = warp2 - cellZ (worldZ baked in)
    n2 = noise2d(qxc + 3423.0, qzc + 112.0)
    warp2 = int(f32(f32(f32(f32(n2) * f32(100.0)) + f32(float(worldZ))) * f32(65536.0)))
    dZ = warp2 - cell["cz"]
    dZf = f32(float(dZ))                                              # local_174
    # fall = (dZf*K16*dZf*K16 + dxf*dxf) / (radius+256)^2  -- Z term left-assoc, X term = dxf^2
    z_term = f32(f32(f32(dZf * K16) * dZf) * K16)
    x_term = f32(dxf * dxf)
    r256 = f32(f32(cell["radius"]) + f32(256.0))
    fall = f32(f32(z_term + x_term) / f32(r256 * r256))
    if fall > 1.0: fall = 1.0
    if f32(1.0 - fall) > 0.0:
        f = f32(f32(1.0 - fall) * f32(1.1))
        if f > 1.0: f = 1.0
        h = f32(h - f32(_smoothstep(f) * f32(float(elev))))          # elev < 0 -> raises h
    return h

def base_height(base, worldX, worldZ, cell=None):
    """Open-terrain base height (FUN_004f9b70). Pass the governing feature `cell` (from
    cw_featuregrid.cell_for_column) to enable the ONLY in-function feature deform: the
    village (type-1) hill-amplitude damp (World.cpp:3525-3542). All other per-type deforms
    (4/6/7/0xd) are post-hoc adds applied by cw_featuregrid.deform_base_height. The open path
    (cell is None, or a non-village cell) is byte-identical to before."""
    m1 = _mask2(_n(0, worldX, worldZ, F1))   # continental A
    m2 = _mask2(_n(2, worldX, worldZ, F1))   # continental B
    m3 = _mask2(_n(4, worldX, worldZ, F2))   # hill A
    m4 = _mask2(_n(6, worldX, worldZ, F2))   # hill B
    m5 = _mask2(_n(8, worldX, worldZ, F3))   # hill C
    g = climate_gate(base, worldX, worldZ)
    gc = f32(g * GATE_SCALE)
    if gc > 1.0: gc = 1.0
    gate2 = _smooth2(gc)
    ge3 = f32(gate2 * m3); ge4 = f32(gate2 * m4); ge5 = f32(gate2 * m5)

    baseline, landfrac = _baseline(base, worldX, worldZ)
    octA = _n(12, worldX, worldZ, F4); octB = _n(10, worldX, worldZ, F4)
    cont = f32(f32(f32(octA + 1.0) * f32(100.0)) * m2)
    cont = f32(f32(cont + f32(f32(f32(octB + 1.0) * f32(100.0)) * m1)) * landfrac)
    cont = f32(cont + baseline)

    # --- village (type-1) feature terms (FUN_004f9b70 lines 275-338) ------------------------
    # A village TILE cell gives a non-zero ROAD = World_falloffSquared = (max(0,1-w))^2
    # (FUN_004d19f0 -> FUN_0052dee0); open terrain / non-village cells have road=0, so the open
    # path (cell None or non-village) is byte-identical. This single road value keys THREE effects:
    # (1) it selects the feature-aware WATER_DEPTH (groove/dry-out) that feeds wf below; (2) it
    # damps the mask5 hill term ge5 when road>0.5 (World.cpp:277-284 -- roads flatten the village
    # floor), applied BEFORE the wb multiply; (3) the hill-amplitude damp f = 1 - 0.5*road on all
    # three terms (World.cpp:335-338). road == (1-w)^2 == the amplitude damp's own (1-w)^2, so the
    # falloff w is computed once.
    village_f = None
    road = 0.0
    if cell is not None and cell["type"] == 1:
        w = falloff_weight(cell["cx"], cell["cz"], cell["radius"], 1, worldX << 16, worldZ << 16)
        onemw = f32(1.0 - w)
        road = f32(onemw * onemw) if onemw > 0.0 else 0.0      # FUN_004d19f0 road value
        if road > 0.5:                                         # World.cpp:277-284 (DAT 0.5/2.0)
            rf = f32(f32(road - f32(0.5)) * f32(2.0))
            if rf > 1.0: rf = 1.0
            ge5 = f32(f32(1.0 - _smoothstep(rf)) * ge5)        # ge5 *= 1 - smoothstep((road-0.5)*2)
        village_f = f32(1.0 - f32(road * f32(0.5)))            # amplitude damp f (World.cpp:335)

    # water-depth (World.cpp:286): biome_border on open terrain; villages (road>0) add the cos
    # groove + dry-out via the full FUN_0052d990. road==0 -> water_depth == biome_border, so the
    # open path stays byte-identical to the proven 100/100 form.
    wd = water_depth(base, worldX, worldZ, road, cell) if road > 0.0 else biome_border(base, worldX, worldZ)
    fv = wd if wd >= WATER_MIN else WATER_MIN
    fv2 = f32(fv * f32(2.0))
    if fv2 > 1.0: fv2 = 1.0
    fv2 = f32(1.0 - fv2)
    # wf = 1 - fv2^4, LEFT-associative (((fv2*fv2)*fv2)*fv2) as the binary does -- NOT pairwise
    # (fv2^2)*(fv2^2): they differ by 1 ULP for some fv2, which tips the final base_height on dry
    # (wd<0.02) village columns. Live-proven left-assoc (f0_villagedamp_diag).
    _p4 = f32(f32(f32(fv2 * fv2) * fv2) * fv2)
    wf = f32(1.0 - _p4)
    wa = f32(f32(wf * f32(0.1)) + f32(0.9))
    wb = f32(f32(wf * f32(0.5)) + f32(0.5))

    b150 = f32(wb * ge5)      # water_b * gate2 * mask5   (local_150; ge5 possibly road-damped)
    b148 = f32(wa * ge3)      # water_a * gate2 * mask3   (local_148)
    b14c = f32(wa * ge4)      # water_a * gate2 * mask4   (local_14c)

    if village_f is not None:                                 # World.cpp:336-338 (amplitude damp)
        b148 = f32(village_f * b148)
        b14c = f32(village_f * b14c)
        b150 = f32(village_f * b150)

    octC = _n(16, worldX, worldZ, F3); octD = _n(14, worldX, worldZ, F3); octE = _n(18, worldX, worldZ, FA)
    h = f32(f32(f32(octC + 1.0) * f32(50.0)) * b14c)
    h = f32(h + f32(f32(f32(octD + 1.0) * f32(50.0)) * b148))
    h = f32(h + f32(f32(f32(octE + 1.0) * f32(20.0)) * b150))
    h = f32(h + cont)

    # ocean-site repulsion (World.cpp:3565-3603): applied to the hill-sum result for any feature
    # cell (type != 0), BEFORE the type-4/6/7/0xd deforms (which run in deform_base_height). Only
    # fires when the cell centre's nearest region site is ocean (elev < 0); a no-op on land.
    if cell is not None and cell["type"] != 0:
        h = _ocean_repulsion(base, worldX, worldZ, cell, h)
    return h


# ---------------------------------------------------------------------------
# surfH combine -- inline in the column builder FUN_00518630 (L794-877).
#   surfH = (int)[ ((noise_e0 + C1)*C2) * land_mask
#                + (land_mask * roughness) * C3
#                + base_height ]
# roughness = ridged1^2 + ridged2^2 + ROUGH_ADD,  ridged = 1 - (1 - |a + b*k|)^3.
# Constants read from binary (ReadDatsSurfH.java):
SURF_C1  = 1.5           # DAT_00558820 (double; added to noise_e0)
SURF_C2  = 60.0          # _DAT_00573a40 (double; scale)
SURF_C3  = f32(8.0)      # DAT_00558738 (float; land_mask*roughness scale)
ROUGH_K  = 0.05          # DAT_00573770 (double; ridged inner-noise weight)
ROUGH_ADD = 0.0          # _DAT_00558698 (float32 @0x558698 = 0.0; effectively no-op)
# noise frequencies (double) and additive offsets (double):
FR_OCT1  = 0.04          # DAT_005739e8
FR_OCT2  = 0.08          # _DAT_005739f8  (oct1 nB, oct2 nA)
FR_E0    = 0.01          # DAT_00573758   (noise_e0; also base of ROUGH_K coords)
OFF_432, OFF_4234, OFF_234 = 432.0, 4234.0, 234.0
OFF_423432, OFF_54352, OFF_34432, OFF_8992 = 423432.0, 54352.0, 34432.0, 8992.0

def _ridged(inner):                         # 1 - (1 - |inner|)^3 , inner is a double
    t = f32(1.0 - abs(inner))               # (float)(one_a - |..|)  (one_a = double 1.0)
    cube = f32(f32(f32(t * t)) * t)         # t^3 in float32
    return f32(f32(1.0) - cube)             # one_b (=1.0f) - t^3

def roughness(worldX, worldZ):
    """The 2-octave ridged roughness (local_1314 in the column builder). Pure fn of (x,z)."""
    Xd = float(worldX); Zd = float(worldZ)
    nA1 = noise2d(Xd * FR_OCT1 + OFF_432, Zd * FR_OCT1 + OFF_432)
    nB1 = noise2d(Xd * FR_OCT2 + OFF_432, Zd * FR_OCT2 + OFF_432)
    r1  = _ridged(float(nA1) + float(nB1) * ROUGH_K)
    r_acc = f32(f32(r1 * r1) + ROUGH_ADD)
    nA2 = noise2d(Xd * FR_OCT2 + OFF_4234, Zd * FR_OCT2 + OFF_234)
    nB2 = noise2d(Xd * ROUGH_K + OFF_423432, Zd * ROUGH_K + OFF_54352)
    r2  = _ridged(float(nA2) * ROUGH_K + float(nB2))
    return f32(f32(r2 * r2) + r_acc)

def surf_height_f(base, worldX, worldZ):
    """surfH as the FLOAT (local_1320), before the (int) cast (needed by the T9 water carve)."""
    bh = float(base_height(base, worldX, worldZ))   # local_1300 (precomputed FUN_004f9b70)
    lm = float(land_mask(base, worldX, worldZ))     # local_12dc / local_12f8 (open terrain)
    Xd = float(worldX); Zd = float(worldZ)
    lm_rough = f32(lm * roughness(worldX, worldZ))  # local_12f4
    ne0 = noise2d(Xd * FR_E0 + OFF_34432, Zd * FR_E0 + OFF_8992)
    term_a = f32((float(ne0) + SURF_C1) * SURF_C2)  # (float)(((double)ne0 + 1.5) * 60.0)
    return f32(f32(f32(term_a * lm) + f32(lm_rough * SURF_C3)) + bh)

def surf_height(base, worldX, worldZ):
    """surfH at column (worldX, worldZ) — (int)(float) truncation toward zero (open terrain)."""
    return int(surf_height_f(base, worldX, worldZ))


if __name__ == "__main__":
    base = 6346
    for (rr, cc) in [(509, 509), (510, 510), (512, 512)]:
        x = rr * 0x4000 + 0x2000; z = cc * 0x4000 + 0x2000
        print(f"({rr},{cc}) base_height={base_height(base, x, z)}  "
              f"land_mask={land_mask(base, x, z):.6f}  surfH={surf_height(base, x, z)}")

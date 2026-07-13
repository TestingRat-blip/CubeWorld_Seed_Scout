"""
T9 water carve -- two systems in the Phase-2 pass of the column builder FUN_00518630.

(A) river_carve()  -- the TERRACED gate-driven RIVER pass (the PRODUCER of every captured
    mat-2 water / mat-3 riverbed column). Ported from the qad3n body crt_stl.cpp:79570-79688
    (the Z loop; the X loop @79416 is the separate mat-0xb LAKE-surface pass, un-captured here).
    Geometry PROVEN byte-exact vs the captures (see __main__): open-flat water 301/301, riverbed
    796/796, all-band water 1053/1061 -- every residual is the 0x40-flag interaction (a
    pre-existing multi-voxel surface / materialized riverbank / tree trunk occupies the carve
    range and is skipped by the fill loop's `flag & 0x40 == 0` guard; a full-column T8 effect).
    WATER COLOR PROVEN byte-exact too (392/392) -- via DISASSEMBLY (disasm_river_color.txt,
    0x51be00-0x51bf9a): the generator writes RGB = (0, 0, (int)((1-w)*255)), material 2. The
    qad3n `*0.0` terms are REAL ZEROS (literal `MOV [mem],0x0`), NOT SSE-drops -- so R=G=0 and
    only B carries the (1-w)*255 ramp. Verified vs the WRITER-hook capture
    (column_capture_decoration_water.jsonl), which records FUN_0041ff00's data arg at write time
    (pre-lighting): all 392 mat-2 voxels are (0,0,B). (The record-capture RGB for water is
    grayscale because a later skylight pass overwrites transparent voxels -- that is NOT the
    generator color, so don't diff color against record_capture*.jsonl.)

(B) water_carve()  -- the MAIN-LOOP DEPRESSION water = LAKE system (FUN_00518630 L1010-1210 /
    qad3n crt_stl.cpp:78688-78868). GEOMETRY RECONCILED byte-for-byte vs the qad3n resolved body
    (2026-07-12): l132c = (noise+1)*20 + base_height; fires iff l132c < surfH_f; then the water
    SURFACE l12f8 = ((lm*20+4)*l12f4 + l132c)*(1-om^7) + (surfH+2)*om^7 and BOTTOM l1318 =
    (1-l133c)*surfH + l133c*(rough*lm*6 + l132c) + 2; water fills Y in [(int)l1318 .. (int)l12f8)
    (guarded by l12f8 > l1318, qad3n 78791); riverbed floor voxel at (int)l1318-1. Fixed the ONE
    transcribe bug found in the reconciliation: l133c = 1 - a^4 is LEFT-assoc (((a*a)*a)*a) not
    pairwise (a^2)*(a^2) (1-ULP class). **STILL UNVERIFIED -- a PHYSICAL-ACCESS gap (C10):** the
    flat grassland/desert captures contain NO lake columns (0 mat-0xb, only 8 non-river mat-2 that
    don't satisfy the condition); water_carve fires only in HIGH-UPLIFT terrain (lm>=~0.3). VERIFY
    by a full-RECORD walk to the type-7 MOUNTAIN region (512,512) SPAWN-region mtn, ~(8394500,8398500) -- water_carve
    fires there for 25+/1225 columns (bed~156-210, surf~160-213, below surfH~192-255). The fill/
    color loop (78734-78868) + the water template DAT_005842c0 material are un-pinned (need the walk
    capture; the record water color is post-lighting skylight -- diff vs a writer-hook capture).

Materials: 2 = river water, 3 = riverbed.  Gate band: climate gate <= 0.02 (== 1-gate*50 >= 0).
"""
import struct, json, os
from cw_noise import noise2d
from cw_seed import seed_init
from cw_height import base_height, land_mask, roughness, surf_height_f
from cw_gate import gate as climate_gate
from cw_climate import climate_blend
from cw_color import ground_color

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]
ONE = f32(1.0); C20 = f32(20.0); C4 = f32(4.0); C6 = f32(6.0); C2 = f32(2.0); C10 = f32(10.0)
C5 = f32(5.0); C50 = f32(50.0); C05 = f32(0.5); C255 = f32(255.0)
_F, _ = seed_init(42069)
OFF178 = _F[0x800178]            # world[0x800178]/[0x80017c] = lake water-noise seed offsets

def set_seed(seed):
    """Reconfigure the lake water-noise offsets for a different world seed (default 42069)."""
    global _F, OFF178
    _F, _ = seed_init(seed)
    OFF178 = _F[0x800178]


# ---------------------------------------------------------------------------
# (A) Phase-2 terraced RIVER pass  (crt_stl.cpp:79570-79688)
# ---------------------------------------------------------------------------
def river_carve(base, worldX, worldZ, road=0.0):
    """Terraced river carve at (worldX, worldZ). Returns None where the gate band fails,
    else a dict describing the geometry the pass WOULD write on open ground (before the
    0x40-flag interaction with any pre-existing solid):
      terrace     -- base_height snapped down to a 5-block step (local_12d4)
      w           -- the fractional-position curve (local_12f0), in (-inf, 1]
      water_bot   -- carve_top (local_12dc); water fills [water_bot .. terrace] (mat 2),
                     or None when carve_top > terrace (no water this column)
      water_top   -- terrace (top of the water fill)
      bed_y       -- local_12fc; riverbed (mat 3) is written here IFF no water covers it
                     (i.e. only when water_bot is None)
      water_rgb   -- the generator water color (R,G,B) = (0, 0, (int)((1-w)*255)), material 2
                     (0x51be00-0x51bf9a; byte-exact vs the writer-hook capture, pre-lighting)
      bed_rgb     -- riverbed (mat 3) color = (char)(int) of ground_color(x, z, bed_y, humid)
                     (qad3n lib_fn_52d030 @79643; humid = the stored per-column climate humid).
                     byte-exact 62/62 vs the writer-hook capture.
    """
    g = climate_gate(base, worldX, worldZ)                 # World_sampleTerrainHeight (=gate)
    if not (0.0 <= f32(ONE - f32(f32(g) * C50))):          # 1 - gate*50 >= 0  <=>  gate <= 0.02
        return None
    if not (road <= 0.95):                                 # road/noise field, = 0 on open terrain
        return None
    bh_val = base_height(base, worldX, worldZ)             # World_generateBiomeSample (= FULL FUN_004f9b70)
    import cw_gate
    if cw_gate.FEATURES_ON:                                # FUN_004f9b70 includes the per-type deforms
        from cw_featuregrid import cell_for_column, deform_base_height
        cell = cell_for_column(worldX, worldZ)
        if cell is not None:
            bh_val = deform_base_height(float(bh_val), cell, worldX, worldZ)
    bh = f32(bh_val)
    l1308 = bh if bh >= 0.0 else f32(0.0)                  # clamp >= 0
    terrace = (int(l1308) // 5) * 5                         # local_12d4  ((int)/5)*5
    fV39 = f32(float(terrace))                              # (float)(int)terrace
    fV38 = f32(f32(l1308 - fV39) / C5)                      # fractional position in [0,1)
    if C05 <= fV38:
        w = f32(ONE - f32(f32(fV38 - C05) * C4))           # 1 - (frac-0.5)*4
        if w < 0.0:
            w = f32(f32(f32(w + ONE) * f32(w + ONE)) - ONE)  # (w+1)^2 - 1
    else:
        w = f32(fV38 * C2)                                  # frac*2
    bed_y = terrace                                         # local_12fc
    if w < 0.0:
        bed_y = int(f32(fV39 - f32(w * C5)))
    carve_top = int(f32(f32(fV39 - f32(w * C5)) + C2))      # local_12dc = (int)((terrace - w*5) + 2)
    water_bot = carve_top if carve_top <= terrace else None
    water_b = int(f32(f32(ONE - w) * C255))                 # B = (int)((1-w)*255); R=G=0
    humid = climate_blend(base, worldX, worldZ, 4)          # stored per-column humidity
    gr, gg, gb = ground_color(worldX, worldZ, bed_y, humid) # FUN_0052d030 (clamped floats)
    bed_rgb = (int(gr) & 0xff, int(gg) & 0xff, int(gb) & 0xff)   # caller's (char)(int)
    return {"terrace": terrace, "w": w,
            "water_bot": water_bot, "water_top": terrace, "bed_y": bed_y,
            "water_rgb": (0, 0, water_b), "bed_rgb": bed_rgb}


# ---------------------------------------------------------------------------
# (B) Main-loop depression LAKE  (FUN_00518630 L1010-1151 / qad3n @78688) -- UNVERIFIED
# ---------------------------------------------------------------------------
def water_carve(base, worldX, worldZ):
    """Depression water at (worldX,worldZ). Returns dict(bed,surf,sh,l132c) or None if dry.
    Water fills Y in [ (int)bed .. up to < surf ]. Fires only in high-uplift terrain; no
    captured column exercises it -> faithful transcribe, not proven."""
    Xd, Zd = float(worldX), float(worldZ)
    bh = f32(base_height(base, worldX, worldZ))     # local_1300
    sh = surf_height_f(base, worldX, worldZ)        # local_1320 (float surfH)
    lm = land_mask(base, worldX, worldZ)            # local_12dc
    rg = roughness(worldX, worldZ)                  # local_1314
    n = noise2d(Xd * 0.01 + 435.0, Zd * 0.01 + 847.0)
    l132c = f32(f32(f32(f32(n) + ONE) * C20) + bh)
    if not (l132c < sh):
        return None
    o178, o17c = OFF178[0], OFF178[1]
    nA = noise2d(o178 + Xd * 0.005, o17c + Zd * 0.005)
    nB = noise2d(o178 + Xd * 0.01,  o17c + Zd * 0.01)
    f38 = f32(ONE - f32(abs(f32(f32(nA) + f32(nB))) * C4))
    if f38 < 0.0:
        return None
    a = f32(ONE - f32(f38 * f38))
    l12f4 = f32(ONE - f32(a * a))
    l133c = f32(ONE - f32(f32(f32(a * a) * a) * a))   # 1 - a^4 LEFT-assoc (((a*a)*a)*a) per qad3n
                                                       # 78706; NOT pairwise (a^2)*(a^2) (1-ULP class,
                                                       # same as the proven wf/volcano fixes)
    nC = noise2d(Xd * 0.03 + 7635.0, Zd * 0.03 + 123847.0)
    fc = f32(f32(f32(f32(nC) * C10) + f32(f32(sh - l132c) - C20)) / C10)
    if fc < 0.0: fc = f32(0.0)
    elif fc > 1.0: fc = ONE
    om = f32(ONE - fc)
    f7 = f32(f32(f32(f32(f32(f32(om * om) * om) * om) * om) * om) * om)
    inner = f32(f32(f32(f32(lm * C20) + C4) * l12f4) + l132c)
    surf = f32(f32(inner * f32(ONE - f7)) + f32(f32(sh + C2) * f7))
    fb = f32(f32(f32(rg * lm) * C6) + l132c)
    bed = f32(f32(f32(f32(ONE - l133c) * sh) + f32(l133c * fb)) + C2)
    if surf <= bed:
        return None
    return {'l132c': l132c, 'surf': surf, 'bed': bed, 'sh': sh}


# ---------------------------------------------------------------------------
# Offline byte-exact verification of (A) vs the captures.
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    BASE = 6346
    rows = []
    for fn in ("record_capture.jsonl", "record_capture_biome.jsonl"):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), fn)
        if os.path.exists(p):
            rows += [json.loads(l) for l in open(p) if l.strip()]

    def mats(r):
        d = r["data"]; return [d[4*i+3] & 0x1f for i in range(len(d)//4)]

    # WATER span
    wtot = wok = 0; wflat_t = wflat_ok = 0; bztot = bzok = 0
    for r in rows:
        ms = mats(r)
        if 2 not in ms: continue
        x, z, bz = r["x"], r["z"], r["baseZ"]
        wy = [bz+i for i, m in enumerate(ms) if m == 2]
        wbot, wtop = min(wy), max(wy)
        rc = river_carve(BASE, x, z)
        if rc is None or rc["water_bot"] is None: continue
        wtot += 1
        ok = (rc["water_bot"] == wbot and rc["water_top"] == wtop)
        wok += ok
        bztot += 1; bzok += (rc["water_bot"] == bz)
        below_solid = any((bz+i) < wbot and m not in (0, 2) for i, m in enumerate(ms))
        if land_mask(BASE, x, z) == 0.0 and not below_solid:
            wflat_t += 1; wflat_ok += ok

    # RIVERBED placement
    btot = bok = 0; bflat_t = bflat_ok = 0
    for r in rows:
        ms = mats(r)
        if 3 not in ms: continue
        x, z, bz = r["x"], r["z"], r["baseZ"]
        rc = river_carve(BASE, x, z)
        if rc is None: continue
        bed_top_live = max(bz+i for i, m in enumerate(ms) if m == 3)
        pred_bed = rc["bed_y"] if rc["water_bot"] is None else None
        btot += 1; ok = (pred_bed is not None and pred_bed == bed_top_live); bok += ok
        below_solid = any((bz+i) < bed_top_live and m not in (0, 2, 3) for i, m in enumerate(ms))
        if land_mask(BASE, x, z) == 0.0 and not below_solid:
            bflat_t += 1; bflat_ok += ok

    # WATER + RIVERBED COLOR vs the WRITER-hook capture (pre-lighting generator color)
    ctot = cok = 0; btot_c = bok_c = 0
    wp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "column_capture_decoration_water.jsonl")
    if os.path.exists(wp):
        for line in open(wp):
            r = json.loads(line)
            for e in (r.get("v") or []):
                Y, p = e
                mat = (p >> 24) & 0x1f
                live_rgb = (p & 0xff, (p >> 8) & 0xff, (p >> 16) & 0xff)
                if mat == 2:                                # water
                    rc = river_carve(BASE, r["x"], r["z"])
                    if rc is None: continue
                    ctot += 1; cok += (rc["water_rgb"] == live_rgb)
                elif mat == 3:                              # riverbed
                    rc = river_carve(BASE, r["x"], r["z"])
                    if rc is None: continue
                    btot_c += 1; bok_c += (rc["bed_rgb"] == live_rgb)

    print("T9 terraced river carve vs capture (mat 2 water / mat 3 riverbed):")
    print(f"  WATER span [carve_top..terrace] exact:")
    print(f"     all-band          : {wok}/{wtot} ({100.0*wok/max(wtot,1):.2f}%)")
    print(f"     open-flat (lm=0)  : {wflat_ok}/{wflat_t} ({100.0*wflat_ok/max(wflat_t,1):.2f}%)")
    print(f"     baseZ == carve_top: {bzok}/{bztot} ({100.0*bzok/max(bztot,1):.2f}%)")
    print(f"  RIVERBED voxel Y == local_12fc:")
    print(f"     all-band          : {bok}/{btot} ({100.0*bok/max(btot,1):.2f}%)")
    print(f"     open-flat (lm=0)  : {bflat_ok}/{bflat_t} ({100.0*bflat_ok/max(bflat_t,1):.2f}%)")
    print(f"  COLOR vs writer-hook capture (pre-lighting generator color):")
    print(f"     water (0,0,(int)((1-w)*255)): {cok}/{ctot} ({100.0*cok/max(ctot,1):.2f}%)")
    print(f"     riverbed = ground_color(x,z,bed_y,humid): {bok_c}/{btot_c} ({100.0*bok_c/max(btot_c,1):.2f}%)")
    print("  (residuals = 0x40-flag interaction: a pre-existing multi-voxel surface/bank/tree")
    print("   fills the carve range and is skipped by the fill loop -- a full-column T8 effect.)")

"""
Port of FUN_0050e080 (the feature-grid GENERATOR) -- reproduce the 64 feature cells of a region
from the rand sequence, removing the offline-captured-cell dependency (`featuregrid_capture.jsonl`).

STATUS: COMPLETE for the deform-relevant fields (2026-07-11). The generator is a ~1300-line
multi-pass function (qad3n crt_stl.cpp:72357, mislabeled `basic_stringbuf::ctor_1`). Ported
pass-by-pass and verified against the 52-region capture (the ARBITER):
  * RAND STREAM (passes 1-4): 52/52 regions bit-exact (passes 5-7 rand-free).
  * CELL FIELDS: type/position(16.16)/radius/height ALL 3328/3328 (100%) across 52 regions.
`generate_region(base, regX, regZ, with_cells=True)` reproduces the 64 cells with NO captured-cell
dependency -> the terrain feature deforms can now run without featuregrid_capture.jsonl.
(The per-cell SUBTYPE + the flag uints [8,9,10,16,23,24,25] feed structures/decoration/color, not
terrain height, and are not yet reproduced.)

Passes (crt_stl.cpp line offsets):
  0  site pre-gen 3x3 (lib_fn_50b870) -- sites already PROVEN (cw_region); we just supply them.
  --  srand(base + regZ*0x400 + regX)  [feature seed, PROVEN 52/52]
  1  region-level fields: tier (lib_fn_4d7870) -> Region[3]; Region[4] (if tier>4, +1 rand);
     Region[5] = rand()&3 (+4 if site.humid>0.81, +1 rand); local_2ac = rand()%10000.  [DONE]
  2  candidate-list builder (8x8 tiles) -> candidate vec; then sort (lib_fn_4f5cc0, no rand).
     [DONE -- rand-exact through Pass 2 on ALL 52 captured regions (my draws are the exact
      prefix of each region's captured feature-rand sequence; e.g. (512,512)189/307, (509,509)221/343). FUN_0042e090 (nearest entity) ==
      cw_gate.chunk_to_region (PROVEN; warp FUN_00522d80=_warp, dist FUN_00522cc0=_d2, both proven
      -- confirmed by disasm). EXACT 16.16 jitter (disasm 0x50e657-0x50e801): candidate pos =
      (tilebase<<16) + ftol(radius*65536) + 0x1000000 + ftol(jitter*65536), jitter =
      rand*(2048-(radius+256)*2)/32767 blocks. TWO fixes: (1) the +radius term (approx omitted it);
      (2) the jitter rands are CROSSED -- 1st jitter rand -> cz(Z), 2nd -> cx(X) (disasm store order
      @0x50e808). Both gate the re-check chunk_to_region(pos) -> the append -> the CANDIDATE COUNT ->
      the whole rand stream (one LCG). **With both: RAND STREAM FULL-match 52/52 (100%) -- passes 1-4
      bit-exact on every captured region. Track A DONE.** (Bonus: candidate POSITIONS now match the
      capture too -- Track B / cell fields.)
     STRUCTURE (crt_stl.cpp:72609-72777; decompile loop-reconstruction is UNRELIABLE -- reads as
     32 outer iters which would overflow the 64-cell array; the rand budget PROVES 8x8=64 tiles):
       for each of the 8x8 tiles (world coords tileX=regX*0x4000 + tx*0x800 + 0x800, etc.):
         branch @72616: COMPUTE path unless (region[0xa4]!=0 AND tile==own-site-tile) -> COPY path.
         COMPUTE (63 tiles): rand()&0xff (+0x200 jitter) [1]; rand() jitter [1]; rand() jitter [1];
            biome=World_generateBiomeSample(=base_height); if World_findNearestEntityInRegion==own
            site -> rand() [1] + lib_fn_5286a0(append candidate). => 3 or 4 rands/tile.
         COPY (1 tile, the region's own site): rand()%200 [1] + copy site pos, clamp to region.
       so Pass 2 ~ 220 rands (63*~3.5 + 1); passes 3-7 ~ 85 rands (of the 307 total for reg 512,512).
     DEPS TO RE/port: World_findNearestEntityInRegion (FUN_0042e090), lib_fn_5286a0 (list append),
       lib_fn_4f5cc0 (sort), the ftol2_round 16.16 jitter. World_generateBiomeSample = cw_height.base_height.
  3  candidate-processing loop (crt_stl.cpp:72781+): iterate SORTED candidates, process EVEN
     indices only (odd skipped @72785) with list compaction; cellIdx = row + col*8. Per processed
     candidate a feature TYPE is chosen: a DUNGEON branch (type 0xe) when `(idx>>1)&1` (@72810) --
     draws ~4-5 rands (72846/62/67 + a stateful sub-switch on cell[0x1403c] count = local_2ac which
     increments by 1+rand%0x32) + climate (lib_fn_4f8b40 humid / lib_fn_4f8570 temp); ELSE a
     `switch(rand()&7)` (@72915) sets type 2/3/4/5/6/7 with per-case sub-draws. `formula_inverse`
     (@00411090) + `lib_fn_54a910` (round->int, no rand) set cell+0x24 = sub-count(idx). This is
     where cx/cz/type land. ~118 rands (draws 189-307 for reg 512,512).
     [DONE (rand stream) -- 51/52 captured regions rand-exact through Pass 3. The rand DRAWS depend
      only on (idx parity, the rand&7 switch, and sub-count(idx)) NOT candidate identity, so the sort
      is irrelevant to the stream. climate = subtype only (no draw). KNOWN EDGE: region (514,509)
      over-draws by 1 at the final candidate (idx=62, dungeon, cum 265 vs cap total 264) -- cause
      unresolved (structure is region-independent yet 512,512 with the same idx=62 is exact); likely
      a Pass3/Pass4 boundary interaction to pin once Pass 4 is ported. NOTE: the cell FIELDS (cx/cz/
      type/radius/height) are NOT yet verified -- only the rand stream; that needs the jitter/sort/
      climate made exact + a cell-field diff vs the capture.]
  4  lake placement (crt_stl.cpp:73081-73119): up to 5 iters, each rand()%listlen + rand()%1e7,
     removing the picked leftover candidate; break when the list empties. 2 rands/iter, type 10.
     [DONE -- confirmed EXACT by disasm (0x50f28a-0x50f3c8): while(local_310<5){ if empty break;
      rand%listlen; rand%1e7; remove; } -- 2 rands/iter, leftover = ncand-32 (Pass 3 pops exactly 32
      even-index candidates, `SUB ESI,0xc` per pop, disasm-confirmed). With the EXACT + CROSSED
      Pass-2 jitter, **the RAND STREAM (passes 1-4) is FULL-match 52/52 (100%)** -- passes 5-7 are
      rand-free, so the whole feature-grid control flow is now bit-exact on every captured region.]
  5  grid-marker writes (crt_stl.cpp:73121-73215): 8-iteration loop, NO rand draws.  [DONE (0 rands)]
  6  biome-grid / spatial vector (crt_stl.cpp:73225-73302): 64x64 loop, 4 World_generateBiomeSample
     per cell (rand-FREE), pushes points where (idx%0xd==0) into a vector (lib_fn_4e25e0 = vector
     realloc, NOT rand). Does NOT touch cell cx/cz/type/radius/height.  [DONE (0 rands, no cell fields)]
  7  village setup (crt_stl.cpp:73309+): loops cells with type==1 (village), builds aux structures
     via lib_fn_4f7ef0. rand-FREE. Does NOT touch the cell fields we care about.  [DONE (0 rands)]
  => CONFIRMED: the feature-grid RAND STREAM is entirely passes 1-4 (disasm: 0 rand calls after
     Pass 4). Cell fields (cx/cz/type/radius/height) are fully set by passes 2-4.

The harness (verify_featuregen.py) injects an LCG that RECORDS every draw so we can diff against
the capture's post-feature-seed rand list and localize the first divergence.
"""
import math, struct
from cw_region import region_site

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]


class LCG:
    """MSVCR110 rand LCG (PROVEN). Records every draw for rand-by-rand verification."""
    def __init__(self, seed):
        self.st = seed & 0xffffffff
        self.draws = []
    def rand(self):
        self.st = (self.st * 214013 + 2531011) & 0xffffffff
        v = (self.st >> 16) & 0x7fff
        self.draws.append(v)
        return v


def _ftol(x):
    """ftol @0x54a946 -- TRUNCATE toward zero (proven: gives 303/303 exact 16.16 candidate positions
    vs the capture; round-modes give only ~half). int() truncates toward zero for both signs."""
    return int(x)


def _snap(block):
    """Snap a block coord to the 256-grid center: (block & ~0xff) + 0x80 (positive coords)."""
    return (block & ~0xFF) + 0x80

def _reposition(cell, col, row, regX, regZ, new_radius, rng):
    """Type-5 re-jitter (crt_stl.cpp:72945-72994): draws 2 jitter rands (CROSSED: 1st->Z, 2nd->X)
    and recomputes the candidate position + radius with the new radius. Same 16.16 form as Pass 2."""
    rbX, rbZ = regX * 0x4000, regZ * 0x4000
    free = f32(f32(2048.0) - f32(f32(f32(new_radius) + f32(256.0)) * f32(2.0)))
    rad16 = _ftol(f32(f32(new_radius) * f32(65536.0)))
    rj1 = rng.rand()                                          # 1st jitter -> Z
    jz16 = _ftol(f32(f32(f32(f32(rj1) * free) / f32(32767.0)) * f32(65536.0)))
    Z16 = ((rbZ + row * 0x800) << 16) + rad16 + 0x1000000 + jz16
    rj2 = rng.rand()                                          # 2nd jitter -> X
    jx16 = _ftol(f32(f32(f32(f32(rj2) * free) / f32(32767.0)) * f32(65536.0)))
    X16 = ((rbX + col * 0x800) << 16) + rad16 + 0x1000000 + jx16
    cell["cx16"] = X16; cell["cz16"] = Z16; cell["radius"] = f32(float(new_radius))


def feature_seed(base, regX, regZ):
    return (base + regZ * 0x400 + regX) & 0xffffffff


def tier(regX, regZ):
    """lib_fn_4d7870 @004d7870 (pure): distance-from-spawn-region feature tier."""
    if regX == 0x200 and regZ == 0x200:
        return 1
    d = f32(f32(f32(0x200 - regZ) * f32(0x200 - regZ)) + f32(f32(0x200 - regX) * f32(0x200 - regX)))
    d = f32(math.sqrt(d))
    return 2 - int(f32(d * f32(-0.75)))


def _smod(v, mask):
    """rand() & mask with the sign-fixup the decompile applies (for mask like 3/1/0xff): result in [0,mask]."""
    u = v & (0x80000000 | mask)
    if u & 0x80000000:
        u = ((u - 1) | ~mask) + 1
    return u & 0xffffffff


class Region:
    """Minimal Region object: the fields the generator writes that we care about.
    We model the 64 cells as dicts; other Region state as attributes."""
    def __init__(self, with_cells=False, light=False):
        self.field = {}          # Region[3..5] etc. (index -> int)
        self.cells = [dict() for _ in range(64)]
        self.with_cells = with_cells   # populate cell fields (cx/cz/radius/height/type) -- slower
        self.light = light             # skip the per-tile base_height (height=None) -- for wide scouting


def pass1(rng, reg, base, regX, regZ):
    """Region-level fields (crt_stl.cpp:72558-72585)."""
    t = tier(regX, regZ)
    reg.field[3] = t
    reg.field[4] = 0
    if t > 4:
        reg.field[4] = rng.rand() % 5
    reg.field[5] = _smod(rng.rand(), 3)                       # rand()&3
    reg.local_2ac = rng.rand() % 10000
    site = region_site(base, regX, regZ)                     # the region's own site
    reg.site = site
    if site['humid'] > f32(0.81):
        reg.field[5] = _smod(rng.rand(), 1) + 4
    # lib_fn_522290(site, &local_310, &local_21c) -- TODO: does it draw rands? (verify)
    return reg


def pass2(rng, reg, base, regX, regZ):
    """Candidate-list builder (crt_stl.cpp:72609-72777). 8x8 tiles; per tile the nearest region
    site (World_findNearestEntityInRegion=FUN_0042e090 == cw_gate.chunk_to_region, PROVEN) gates:
      COMPUTE (nearest==own): rand()&0xff (radius) + rand() (X jitter) + rand() (Z jitter) + biome
        sample; re-check nearest at the jittered pos -> if still own: rand() (score) + append cand.
      COPY (own-site tile, if world[0xa4]!=0): rand()%200.
    Records candidates as (score_placeholder, col, row) -- the exact jitter/score refined later."""
    from cw_gate import chunk_to_region
    site = reg.site
    own = (regX, regZ)
    own_col = (site['x'] >> 11) & 7
    own_row = (site['z'] >> 11) & 7
    rbX, rbZ = regX * 0x4000, regZ * 0x4000
    world_a4 = getattr(reg, 'world_a4', 1)          # hypothesis: nonzero -> own tile COPY
    cands = []
    reg.cand_pos = {}                               # cellIdx -> (X16, Z16, radius) for compute tiles
    for col in range(8):                            # outer = X (local_2fc / local_314)
        for row in range(8):                        # inner = Z (local_30c / local_2f4)
            tcx = rbX + col * 0x800 + 0x400          # tile center
            tcz = rbZ + row * 0x800 + 0x400
            is_own_tile = (col == own_col and row == own_row)
            if world_a4 != 0 and is_own_tile:
                cr = rng.rand()                      # COPY: radius = rand()%200 + 512
                cands.append(('copy', col, row))
                if reg.with_cells:                   # own-site tile = VILLAGE (type 1)
                    from cw_height import base_height as _bh
                    import cw_gate
                    # site position clamped into the tile (crt_stl.cpp:72697-72756); approximated as
                    # the site pos here -- refine clamp later. height = base_height at that pos.
                    sx = site['x']; sz = site['z']
                    if reg.light:
                        chgt = None
                    else:
                        cw_gate.set_features(False)
                        chgt = f32(float(_bh(base, sx, sz)))
                        if chgt < 0.0:               # copy path clamps biome<0 -> 0 (crt_stl.cpp:72762)
                            chgt = 0.0
                    reg.cells[row + col * 8] = {
                        "cx16": sx << 16, "cz16": sz << 16, "radius": f32(float(cr % 200 + 0x200)),
                        "height": chgt, "type": 1,
                        "subtype": reg.field.get(5, 0), "col": col, "row": row}
                continue
            if chunk_to_region(base, tcx, tcz) != own:
                continue                             # neighbour site nearest -> no draws
            r_rad = _smod(rng.rand(), 0xff)          # RAND: radius base (rand()&0xff)
            radius = r_rad + 0x200
            # exact 16.16 candidate position (disasm 0x50e657-0x50e801):
            #   pos16 = (tilebase<<16) + ftol(radius*65536) + 0x1000000 + ftol(jitter*65536)
            #   jitter = (rand * (2048 - (radius+256)*2)) / 32767   (in blocks)
            free = f32(f32(2048.0) - f32(f32(f32(radius) + f32(256.0)) * f32(2.0)))
            rad16 = _ftol(f32(f32(radius) * f32(65536.0)))
            # CROSSED (disasm 0x50e808): the FIRST jitter rand -> cz (Z), the SECOND -> cx (X).
            rj1 = rng.rand()                         # RAND: 1st jitter -> Z
            jz16 = _ftol(f32(f32(f32(f32(rj1) * free) / f32(32767.0)) * f32(65536.0)))
            Z16 = ((rbZ + row * 0x800) << 16) + rad16 + 0x1000000 + jz16
            Z = Z16 >> 16
            rj2 = rng.rand()                         # RAND: 2nd jitter -> X
            jx16 = _ftol(f32(f32(f32(f32(rj2) * free) / f32(32767.0)) * f32(65536.0)))
            X16 = ((rbX + col * 0x800) << 16) + rad16 + 0x1000000 + jx16
            X = X16 >> 16
            cellidx = row + col * 8
            reg.cand_pos[cellidx] = (X16, Z16, radius)
            if reg.with_cells:                        # Pass-2 cell fields (compute path)
                if reg.light:                         # scout mode: skip the per-tile base_height
                    hgt = None
                else:
                    from cw_height import base_height as _bh
                    import cw_gate
                    cw_gate.set_features(False)
                    hgt = f32(float(_bh(base, X, Z)))  # height = base_height at cand pos (param_4=0, OPEN)
                reg.cells[cellidx] = {"cx16": X16, "cz16": Z16, "radius": f32(float(radius)),
                                      "height": hgt, "type": 0, "subtype": 0, "col": col, "row": row}
            # biome sample (no rand); re-check nearest at jittered pos
            if chunk_to_region(base, X, Z) == own:
                sr = rng.rand()                       # RAND: score
                # score = (sr*4/32767 + dist) - 2 ; dist = sqrt((own_col-col)^2+(own_row-row)^2)
                dd = f32(f32(f32(own_col - col) * f32(own_col - col)) +
                         f32(f32(own_row - row) * f32(own_row - row)))
                dist = f32(math.sqrt(dd))
                score = f32(f32(f32(f32(sr * 4) / f32(32767.0)) + dist) - f32(2.0))
                cands.append((score, col, row, cellidx))
    reg.candidates = cands
    return reg


def _sub_count(idx):
    """cell+0x24 = lib_fn_54a910(formula_inverse(idx*0.015625)) -- formula_inverse(x)=(1/(1-x)-1)*20+1,
    then truncated to int. Drives the sub-switch draw (crt_stl.cpp:72871/73041)."""
    x = idx / 64.0
    return int((1.0 / (1.0 - x) - 1.0) * 20.0 + 1.0)

def _subswitch(rng, cnt):
    """The shared count sub-switch: 1 rand iff cnt>=5, else 0 (crt_stl.cpp:72872-72912 / 73041-73070)."""
    if cnt < 5:
        return
    rng.rand()                                   # <10: &1 ; <0xf: %3 ; >=0xf: (>0x12 &3 else %3)

def pass3(rng, reg, base, regX, regZ):
    """Candidate-processing (crt_stl.cpp:72781-73078). Iterate loop index 0..0x3f; process EVEN
    indices (pop a candidate from the front of the sorted list); break when the list empties. Per
    processed candidate: DUNGEON path if (idx>>1)&1 else a switch(rand()&7) type path. The rand
    DRAWS depend only on (idx parity, the rand-driven switch, and a count sub-switch on
    _sub_count(idx)) -- NOT on candidate identity -- so the sort is irrelevant to the rand stream.
    Climate (lib_fn_4f8b40/4f8570) only sets subtypes (no draws)."""
    cands = [c for c in reg.candidates if c[0] != 'copy']       # (score, col, row, cellidx)
    ncand = len(cands)
    # sorted list: ASCENDING by score (PROVEN 52/52 -- Pass 3 processes the lowest-32 by score)
    srt = sorted(cands, key=lambda c: c[0]) if reg.with_cells else None
    elevneg = reg.site['elev'] < 0
    left = ncand
    k = 0                                        # pop index (k-th popped candidate)
    for idx in range(0x40):
        if left == 0:
            break                                # list empty -> loop exits
        if idx & 1:
            continue                             # odd index -> skip (no pop, no draw)
        left -= 1                                # even -> process + pop front
        cnt = _sub_count(idx)
        cell = reg.cells[srt[k][3]] if (reg.with_cells and srt[k][3] < 64) else None
        if cell is not None and cell["height"] is not None and cell["height"] < 0.0:
            cell["height"] = 0.0                          # clamp negative biome to 0 (crt_stl.cpp:72801)
        if (idx >> 1) & 1:                       # DUNGEON (type 0xe = 14): snap pos, radius 150
            rng.rand()                           # &3 subtype
            rng.rand()                           # %10000000 + 1
            rng.rand()                           # %0x32 -> local_2ac
            _subswitch(rng, cnt)
            if cell is not None:
                cell["type"] = 0xe
                cell["radius"] = f32(150.0)
                cell["cx16"] = _snap(cell["cx16"] >> 16) << 16
                cell["cz16"] = _snap(cell["cz16"] >> 16) << 16
        else:                                    # switch(rand()&7) type path
            sel = rng.rand() & 7
            ty = None
            if sel == 0:   ty = 2
            elif sel == 1: ty = 3; rng.rand()    # %3 subtype
            elif sel == 2: ty = 0xf if elevneg else 4
            elif sel == 3:                        # type 5: reposition + new radius
                ty = 5
                nr = _smod(rng.rand(), 0xff) + 0x100          # new radius = rand&0xff + 0x100
                if cell is not None:
                    _reposition(cell, cell["col"], cell["row"], regX, regZ, nr, rng)
                else:
                    rng.rand(); rng.rand()       # X, Z jitter (kept for the rand stream)
            elif sel == 4: ty = 0xf if elevneg else 6
            elif sel == 5: ty = 0xf if elevneg else 7
            elif sel == 6: ty = 0xb              # 11: snap pos, radius 128
            elif sel == 7: ty = 0xc              # 12: snap pos, radius 128
            _subswitch(rng, cnt)                 # shared tail sub-switch
            rng.rand()                           # %0x32 -> local_2ac
            if cell is not None:
                cell["type"] = ty
                if ty in (0xb, 0xc):
                    cell["radius"] = f32(128.0)
                    cell["cx16"] = _snap(cell["cx16"] >> 16) << 16
                    cell["cz16"] = _snap(cell["cz16"] >> 16) << 16
        k += 1
    reg.sorted_cands = srt
    reg.pass3_processed = min(ncand, 32)
    reg.leftover = ncand - reg.pass3_processed        # candidates remaining for Pass 4
    return reg


def pass4(rng, reg, base, regX, regZ):
    """Lake placement (crt_stl.cpp:73081-73119): up to 5 iterations, each `rand()%listlen` (pick a
    random leftover candidate) + `rand()%1e7` (cell field), removing the picked candidate; break
    when the list empties. Places type-10 (lake) features. 2 rands/iteration."""
    # leftover list = the sorted candidates beyond the first 32 (Pass 3 popped the first 32)
    leftlist = list(reg.sorted_cands[32:]) if (reg.with_cells and reg.sorted_cands) else None
    left = reg.leftover
    for _ in range(5):
        if left == 0:
            break
        listlen = left
        pick = rng.rand() % listlen                   # rand() % listlen  (pick a leftover)
        rng.rand()                                     # rand() % 10000000 + 1  (cell field)
        if leftlist is not None:
            c = leftlist.pop(pick)                     # remove the picked candidate
            if c[3] < 64 and reg.cells[c[3]]:
                reg.cells[c[3]]["type"] = 10           # type 10 = lake
        left -= 1
    reg.pass4_left = left
    return reg


def pass5(rng, reg, base, regX, regZ):
    """Grid-marker writes (crt_stl.cpp:73121-73215): an 8-iteration loop, NO rand draws."""
    return reg


def generate_region(base, regX, regZ, record=False, with_cells=False, light=False):
    """Top-level: reproduce the region's feature grid. Returns (Region, LCG). RAND STREAM (passes
    1-4) is bit-exact 52/52; passes 5-7 are rand-free. with_cells=True fills the cell fields
    (cx/cz/radius/height/type). light=True skips the per-tile base_height (height=None) for fast
    world scouting (types/positions/radii still exact)."""
    import cw_gate
    saved_feat = cw_gate.FEATURES_ON          # cell HEIGHT is computed with features OFF (open
    try:                                       # biome); save/restore so we never corrupt a caller
        rng = LCG(feature_seed(base, regX, regZ))   # that is mid-deform with features ON.
        reg = Region(with_cells=with_cells, light=light)
        pass1(rng, reg, base, regX, regZ)
        pass2(rng, reg, base, regX, regZ)
        pass3(rng, reg, base, regX, regZ)
        pass4(rng, reg, base, regX, regZ)
        pass5(rng, reg, base, regX, regZ)
        # passes 6-7 are rand-free and do not touch cx/cz/type/radius/height
    finally:
        cw_gate.set_features(saved_feat)
    return reg, rng


def generated_cells(base, regX, regZ):
    """The 64 feature cells for region (regX,regZ), generated from the rand sequence (NO captured-cell
    dependency). Returns cells in cw_featuregrid's format (cx/cz 16.16, radius/height f32, type) --
    a drop-in for cw_featuregrid's captured-cell store. Deform-relevant fields PROVEN 3328/3328 vs
    the capture. type-0 (empty) cells come back as an all-zero record."""
    reg, _ = generate_region(base, regX, regZ, with_cells=True)
    out = []
    for mc in reg.cells:
        if mc:
            out.append({"cx": mc["cx16"], "cz": mc["cz16"], "radius": mc["radius"],
                        "height": mc["height"], "type": mc["type"],
                        "subtype": mc.get("subtype", 0), "raw": None})
        else:
            out.append({"cx": 0, "cz": 0, "radius": 0.0, "height": 0.0, "type": 0, "subtype": 0, "raw": None})
    return out

"""
T1 -- seed -> world init cascade (clean-slate).

Ported directly from the Server.exe decompile of the seed-init FUN_004d83a0
(decomp_FUN_004d83a0.c), using the F0.4-proven MSVCR110 LCG. The function does:
    world[0x800164] = seed
    srand(seed)
    world[0x800188] = rand()%100000                      # 'base' (1 draw)
    then 15 loops of rand()%100000 into offset tables:
        (count, dest_off) in DECOMPILE (draw) order below.
Total = 1 + 76 = 77 draws. Every rand() < 32768, so %100000 is identity.

Verified against the live capture f0_lcg_capture.jsonl (first 24 draws after
srand(42069) match value-for-value).
"""
import json, os

# MSVCR110 LCG (F0.4-proven: 24/24 live)
class Rng:
    def __init__(self, seed): self.s = seed & 0xffffffff
    def rand(self):
        self.s = (self.s * 214013 + 2531011) & 0xffffffff
        return (self.s >> 16) & 0x7fff

# (count, dest byte-offset into the world object) in exact draw order from FUN_004d83a0
CASCADE = [
    (1,  0x800188),   # base
    (4,  0x800168),
    (20, 0x80018c),   # <-- 20 entries (candidate octave offsets)
    (2,  0x8001dc),
    (2,  0x8001e4),
    (2,  0x8001ec),
    (2,  0x8001f4),
    (8,  0x8001fc),
    (6,  0x80021c),
    (6,  0x800234),
    (10, 0x80024c),
    (4,  0x800274),
    (2,  0x800284),
    (4,  0x800178),
    (2,  0x80028c),
    (2,  0x800294),
]

def seed_init(seed):
    """Return (fields, draws): fields[dest_off] = [values]; draws = flat rand sequence."""
    rng = Rng(seed)
    fields = {}
    draws = []
    for count, off in CASCADE:
        vals = []
        for i in range(count):
            r = rng.rand() % 100000
            vals.append(r); draws.append(r)
        fields[off] = vals
    return fields, draws


def base_for_seed(seed):
    """The world base = world[0x800188] for `seed` (a pure LCG function of the seed)."""
    return seed_init(seed)[0][0x800188][0]


def configure(seed):
    """Reconfigure the WHOLE toolkit for a different world `seed` and return its base
    (world[0x800188]). Recomputes every port module's seed-derived noise-octave offset tables so
    base_height / gate / color / rivers all use `seed`'s offsets. `region_site` /
    `generate_region` are already base-parameterized (pass `base`), so world_scout / world_survey
    work for any seed once this is called. Global toolkit state -- call once per seed. Default 42069.

    NOTE ON CONFIDENCE: the feature/climate half (region_site + generate_region: feature
    types/positions/radii + temp/humid/elev/ocean) is PROVEN seed-agnostic (live 256/256 feature
    cells + base on seed 12345, f0_seedcheck.py). The height/color half (base_height, land_mask,
    surface color) uses the same algorithm with this seed's offsets -- byte-exact-PROVEN on seed
    42069; for other seeds it is algorithm-consistent but not independently re-verified.
    """
    base = base_for_seed(seed)
    for name in ("cw_gate", "cw_height", "cw_river", "cw_color"):
        try:
            mod = __import__(name)
            if hasattr(mod, "set_seed"):
                mod.set_seed(seed)
        except Exception:
            pass
    return base


if __name__ == "__main__":
    SEED = 42069
    fields, draws = seed_init(SEED)
    print(f"seed = {SEED}   total draws = {len(draws)} (expect 77)")
    print(f"base  @0x800188 = {fields[0x800188][0]}")
    print(f"octave offsets @0x80018c (20) = {fields[0x80018c]}")
    print(f"group @0x800168 (4)  = {fields[0x800168]}")
    print(f"group @0x8001fc (8)  = {fields[0x8001fc]}")
    print(f"group @0x80024c (10) = {fields[0x80024c]}")

    # --- verify vs live capture (first 24 draws after srand(42069)) ---
    cap = os.path.join(os.path.dirname(os.path.abspath(__file__)), "f0_lcg_capture.jsonl")
    live = []
    if os.path.exists(cap):
        ev = [json.loads(l) for l in open(cap, encoding="utf-8") if l.strip()]
        grab = False
        for p in ev:
            if p.get("ev") == "srand":
                grab = (p["seed"] == SEED)
            elif p.get("ev") == "rand" and grab:
                live.append(p["ret"])
    k = min(len(draws), len(live))
    if k:
        ok = draws[:k] == live[:k]
        print(f"\nverify vs live: {k}/{len(draws)} cascade draws after srand({SEED}): {'MATCH' if ok else 'MISMATCH'}")
        if not ok or k < len(draws):
            print("  replay:", draws[:k])
            print("  live  :", live[:k])
        if k >= len(draws):
            print(f"  FULL 77-draw cascade live-verified.")
    else:
        print("\n(no live capture to verify against)")

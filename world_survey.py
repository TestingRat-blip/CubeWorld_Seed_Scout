"""
world_survey -- streaming, memory-safe WIDE-area world census for ANY seed (built on the proven,
seed-agnostic gen ports; a big-area companion to world_scout).

Sweeps a large region area around spawn PLUS the far-edge (high world-tier) corners, accumulating
only counters + best-of (discarding per-region data, so it scales to hundreds of thousands of
regions): ocean fraction, feature-type distribution (near vs far -- tests whether the type mix
shifts with world-tier), any type-13 VOLCANO hits, biome extremes (coldest/hottest/wettest/driest
region, deepest ocean), and the biggest mountain/plateau/lake. Writes JSON incrementally.

    python world_survey.py --seed 12345
    python world_survey.py --seed 42069 --lo 290 --hi 740 --budget 720

Output: world_survey_<seed>.json  (incremental) + a printed summary.
"""
import time, math, json, sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cw_seed, cw_region
from cw_region import region_site
from cw_featuregen import generate_region
from collections import Counter

TYPE_NAMES = {1: 'village', 2: 'type2', 3: 'type3', 4: 'plateau', 5: 'type5', 6: 'mountain',
              7: 'mountain', 10: 'lake', 11: 'type0xb', 12: 'type0xc', 13: 'VOLCANO',
              14: 'dungeon', 15: 'type0xf'}


class Survey:
    def __init__(self, seed=42069):
        self.seed = seed
        self.base = cw_seed.configure(seed)
        sp = region_site(self.base, 512, 512)
        self.spawn = (sp['x'], sp['z'])
        self.nreg = 0; self.nocean = 0; self.nland = 0
        self.types = Counter(); self.edge_types = Counter(); self.edge_reg = 0
        self.volcanoes = []
        self.ext = {}          # key -> (value, record)
        self.biggest = {}      # feature type -> (radius, record)

    def _upd(self, key, val, better, rec):
        if key not in self.ext or better(val, self.ext[key][0]):
            self.ext[key] = (val, rec)

    def region(self, rx, rz, edge=False):
        s = region_site(self.base, rx, rz)
        if not s:
            return
        if edge:
            self.edge_reg += 1
        else:
            self.nreg += 1
            rec = [rx, rz, s['x'], s['z']]
            if s['elev'] < 1:
                self.nocean += 1
                self._upd('deepest_ocean', s['elev'], lambda a, b: a < b, rec + [s['elev']])
            else:
                self.nland += 1
                t = s.get('temp'); h = s.get('humid')
                if t is not None:
                    self._upd('coldest', t, lambda a, b: a < b, rec + [round(t, 3), round(h or -1, 3)])
                    self._upd('hottest', t, lambda a, b: a > b, rec + [round(t, 3), round(h or -1, 3)])
                if h is not None:
                    self._upd('wettest', h, lambda a, b: a > b, rec + [round(t or -1, 3), round(h, 3)])
                    self._upd('driest', h, lambda a, b: a < b, rec + [round(t or -1, 3), round(h, 3)])
        reg, _ = generate_region(self.base, rx, rz, with_cells=True, light=True)
        tt = self.edge_types if edge else self.types
        for ci, c in enumerate(reg.cells):
            ct = c.get('type', 0) if c else 0
            if not ct:
                continue
            tt[ct] += 1
            if ct == 13:
                x, z = c['cx16'] >> 16, c['cz16'] >> 16
                self.volcanoes.append([rx, rz, ci, x, z, round(c['radius'], 1)])
            if not edge and ct in (4, 6, 7, 10):
                if ct not in self.biggest or c['radius'] > self.biggest[ct][0]:
                    self.biggest[ct] = (c['radius'], [rx, rz, c['cx16'] >> 16, c['cz16'] >> 16])

    def dump(self, path, elapsed, done):
        d = {'seed': self.seed, 'base': self.base, 'spawn': list(self.spawn),
             'elapsed_s': round(elapsed), 'complete': done, 'regions_main': self.nreg,
             'ocean': self.nocean, 'land': self.nland,
             'ocean_frac': round(self.nocean / max(1, self.nreg), 4),
             'feature_types_near': {TYPE_NAMES.get(t, t): n for t, n in sorted(self.types.items())},
             'feature_types_edge': {TYPE_NAMES.get(t, t): n for t, n in sorted(self.edge_types.items())},
             'edge_regions': self.edge_reg, 'volcanoes': self.volcanoes,
             'extremes': {k: v[1] for k, v in self.ext.items()},
             'biggest': {TYPE_NAMES.get(t, t): [round(r, 0), rec] for t, (r, rec) in self.biggest.items()}}
        json.dump(d, open(path, 'w'), indent=1)
        return d


def main():
    ap = argparse.ArgumentParser(description="Wide-area Cube World census for a seed.")
    ap.add_argument("--seed", type=int, default=42069, help="world seed (default 42069)")
    ap.add_argument("--lo", type=int, default=290, help="lowest region index (default 290)")
    ap.add_argument("--hi", type=int, default=740, help="highest region index (default 740)")
    ap.add_argument("--budget", type=float, default=720.0, help="main-sweep time budget seconds (default 720)")
    a = ap.parse_args()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"world_survey_{a.seed}.json")

    s = Survey(seed=a.seed); t0 = time.time(); done = True
    for rx in range(a.lo, a.hi + 1):
        if time.time() - t0 > a.budget:
            done = False; break
        for rz in range(a.lo, a.hi + 1):
            s.region(rx, rz)
        if rx % 5 == 0:
            if len(cw_region._SITE_CACHE) > 250000:
                cw_region._SITE_CACHE.clear()
            el = time.time() - t0
            print(f"  main rx={rx} regions={s.nreg} elapsed={el:.0f}s volc={len(s.volcanoes)}", flush=True)
            s.dump(out, el, False)
    print("  edge probe (high-tier corners)...", flush=True)
    for (elo, ehi) in [(4, 24), (999, 1019)]:
        for (flo, fhi) in [(4, 24), (999, 1019)]:
            for rx in range(elo, ehi + 1):
                for rz in range(flo, fhi + 1):
                    s.region(rx, rz, edge=True)
    d = s.dump(out, time.time() - t0, done)
    print(f"\n===== WORLD SURVEY  seed={a.seed} =====")
    print(json.dumps(d, indent=1))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

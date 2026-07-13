"""
world_scout -- OFFLINE Cube World (2013 alpha) reconnaissance for ANY seed.

Given only a SEED, index the world's features and biomes and print exact coordinates -- no server,
no walking. Cube World generates terrain only where a player explores, so finding a volcano / lake /
ocean / cold-or-wet biome normally means wandering. This reconstructs the generator OFFLINE (the
ports are byte-exact: feature cells 3328/3328, region sites 49/49, climate 10495/10495; and PROVEN
seed-agnostic -- live 256/256 feature cells + base on a 2nd seed) so you can jump straight to coords.

QUICK START
    python world_scout.py --seed 12345                 # scan near spawn, print nearest of each kind
    python world_scout.py --seed 12345 --lo 480 --hi 544
    python world_scout.py --seed 42069 --find volcanoes --top 10

LIBRARY
    from world_scout import WorldScout
    s = WorldScout(seed=12345).scan(490, 534)
    s.summary()
    for v in s.volcanoes()[:5]: print(v)     # {'rx','rz','cell','x','z','type','radius','dist'}
    for c in s.cold_wet()[:5]:  print(c)     # region sites, nearest first

COORDINATE MODEL
    The world is a 1024x1024 grid of regions; each region is 0x4000 (16384) blocks. Spawn is the
    centre region (512,512). Results carry world block coords (x,z) and 'dist' = blocks from spawn.

WHAT IT FINDS
    features (type/pos/radius EXACT): volcanoes(13) lakes(10) villages(1) mountains(6,7) plateaus(4)
        dungeons(14), or feature(<type>).  NOTE type-13 VOLCANO is structurally never emitted by
        this alpha's generator (0 in 250k+ regions) -- .volcanoes() will be empty for real worlds.
    biomes (region-site climate): oceans() cold() wet() cold_wet() hot_dry() coast().

Feature cells come from cw_featuregen.generate_region(light=True) (types/positions/radii exact; the
per-tile height is skipped for speed). Climate/ocean come from cw_region.region_site. Both are
base-parameterised, so world_scout works for any seed once the base is derived from it.
"""
import math, sys, os, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cw_seed
from cw_region import region_site
from cw_featuregen import generate_region

TYPE_NAMES = {0: 'empty', 1: 'village', 2: 'type2', 3: 'type3', 4: 'plateau', 5: 'type5',
              6: 'mountain', 7: 'mountain', 10: 'lake', 11: 'type0xb', 12: 'type0xc',
              13: 'VOLCANO', 14: 'dungeon', 15: 'type0xf'}
SPAWN_REGION = (512, 512)


class WorldScout:
    """Offline world index for a given seed. `base` is derived from the seed; `spawn` is the
    seed's spawn-region site position (distances are measured from it)."""

    def __init__(self, seed=42069, base=None):
        self.seed = seed
        # base = world[0x800188], a pure LCG function of the seed; also reconfigure the whole
        # toolkit's offsets so any follow-up base_height/color call uses this seed.
        self.base = base if base is not None else cw_seed.configure(seed)
        sp = region_site(self.base, *SPAWN_REGION)
        self.spawn = (sp['x'], sp['z'])
        self.regions = {}    # (rx,rz) -> {'site': dict, 'cells': [64 cell dicts]}

    def _dist(self, x, z):
        return round(math.hypot(x - self.spawn[0], z - self.spawn[1]))

    def scan(self, lo=490, hi=534, cells=True, progress=True):
        """Sweep regions [lo..hi]^2, indexing each region's site (climate/ocean) + feature cells."""
        n = 0
        for rx in range(lo, hi + 1):
            for rz in range(lo, hi + 1):
                if (rx, rz) in self.regions:
                    continue
                e = {'site': region_site(self.base, rx, rz)}
                if cells:
                    reg, _ = generate_region(self.base, rx, rz, with_cells=True, light=True)
                    e['cells'] = reg.cells
                self.regions[(rx, rz)] = e
                n += 1
            if progress:
                print(f"  scanned rx={rx}  ({n} regions)", flush=True)
        return self

    # --- feature-cell queries (type/position exact) ---
    def _feature_cells(self, types):
        out = []
        for (rx, rz), e in self.regions.items():
            for ci, c in enumerate(e.get('cells', [])):
                if c and c.get('type') in types:
                    x, z = c['cx16'] >> 16, c['cz16'] >> 16
                    out.append({'rx': rx, 'rz': rz, 'cell': ci, 'x': x, 'z': z, 'type': c['type'],
                                'radius': round(c['radius'], 1), 'dist': self._dist(x, z)})
        return sorted(out, key=lambda a: a['dist'])

    def volcanoes(self):  return self._feature_cells({13})
    def lakes(self):      return self._feature_cells({10})
    def villages(self):   return self._feature_cells({1})
    def mountains(self):  return self._feature_cells({6, 7})
    def plateaus(self):   return self._feature_cells({4})
    def dungeons(self):   return self._feature_cells({14})
    def feature(self, t): return self._feature_cells({t})

    # --- climate / ocean queries (region-site level) ---
    def _regions_where(self, pred):
        out = []
        for (rx, rz), e in self.regions.items():
            s = e['site']
            if s and pred(s):
                out.append({'rx': rx, 'rz': rz, 'x': s['x'], 'z': s['z'],
                            'temp': round(s.get('temp', -1), 3), 'humid': round(s.get('humid', -1), 3),
                            'wet': s['wet'], 'elev': s['elev'], 'dist': self._dist(s['x'], s['z'])})
        return sorted(out, key=lambda a: a['dist'])

    def oceans(self):   return self._regions_where(lambda s: s['elev'] < 1)               # ocean = elev<1
    def cold(self):     return self._regions_where(lambda s: s.get('temp', 1.0) < 0.2)
    def wet(self):      return self._regions_where(lambda s: s['wet'] == 1 or s.get('humid', 0.0) > 0.8)
    def cold_wet(self): return self._regions_where(lambda s: s.get('temp', 1.0) < 0.2 and
                                                             (s['wet'] == 1 or s.get('humid', 0.0) > 0.6))
    def hot_dry(self):  return self._regions_where(lambda s: s.get('temp', 0.0) > 0.8 and s.get('humid', 1.0) < 0.2)

    def coast(self):
        """Land region sites (elev>=1) adjacent to an ocean region -- for coastal/low-surfH work."""
        ocean = set((o['rx'], o['rz']) for o in self.oceans())
        out = []
        for (rx, rz), e in self.regions.items():
            s = e['site']
            if s and s['elev'] >= 1 and any((rx + dx, rz + dz) in ocean
                                            for dx in (-1, 0, 1) for dz in (-1, 0, 1) if (dx or dz)):
                out.append({'rx': rx, 'rz': rz, 'x': s['x'], 'z': s['z'], 'elev': s['elev'],
                            'dist': self._dist(s['x'], s['z'])})
        return sorted(out, key=lambda a: a['dist'])

    QUERIES = {'volcanoes': volcanoes, 'lakes': lakes, 'villages': villages, 'mountains': mountains,
               'plateaus': plateaus, 'dungeons': dungeons, 'oceans': oceans, 'cold': cold, 'wet': wet,
               'cold_wet': cold_wet, 'hot_dry': hot_dry, 'coast': coast}

    def summary(self):
        from collections import Counter
        tc = Counter()
        for e in self.regions.values():
            for c in e.get('cells', []):
                if c and c.get('type'):
                    tc[c['type']] += 1
        print(f"\n== WorldScout  seed={self.seed}  base={self.base}  "
              f"spawn={self.spawn}  regions={len(self.regions)} ==")
        print("feature cells:", {TYPE_NAMES.get(t, t): n for t, n in sorted(tc.items())})
        for name in ('volcanoes', 'lakes', 'mountains', 'plateaus', 'dungeons', 'villages',
                     'oceans', 'cold', 'wet', 'cold_wet', 'hot_dry', 'coast'):
            r = self.QUERIES[name](self)
            near = r[0] if r else None
            print(f"  {name:>10}: {len(r):5d}   nearest: {near}")


def main():
    ap = argparse.ArgumentParser(description="Offline Cube World recon: find features/biomes by seed.")
    ap.add_argument("--seed", type=int, default=42069, help="world seed (default 42069)")
    ap.add_argument("--lo", type=int, default=490, help="lowest region index to scan (default 490)")
    ap.add_argument("--hi", type=int, default=534, help="highest region index to scan (default 534)")
    ap.add_argument("--find", choices=sorted(WorldScout.QUERIES), help="print only this category")
    ap.add_argument("--top", type=int, default=10, help="how many results to print for --find (default 10)")
    a = ap.parse_args()
    s = WorldScout(seed=a.seed).scan(a.lo, a.hi)
    if a.find:
        r = s.QUERIES[a.find](s)
        print(f"\n{a.find}: {len(r)} found (nearest {min(a.top, len(r))}):")
        for e in r[:a.top]:
            print("  ", e)
    else:
        s.summary()


if __name__ == "__main__":
    main()

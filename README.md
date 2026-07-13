# Cube World (2013 alpha) Seed Scout

Offline world reconnaissance for the **2013 Cube World alpha**. Give it a **seed** and it tells you
where the world's features and biomes are — **volcanoes, lakes, oceans/coasts, mountains, plateaus,
dungeons, villages, and cold / wet / hot-dry regions** — with exact coordinates, **without running
the game or walking anywhere**.

It works by reconstructing the alpha's world generator *offline*. The generator was reverse-engineered
to be **byte-exact** against the live server (region sites, climate, feature-grid cells all verified
bit-for-bit), and the generator's only seed-dependent input is a single derived `base` value — so the
scout is **seed-agnostic** and works for any seed. (Proven live on a second seed: 256/256 feature
cells + base matched, see "Confidence" below.)

> This is a fan tool for the *2013 alpha* specifically. Its worldgen differs from later Cube World
> versions.

## Requirements

- **Python 3** (3.8+). **No dependencies** — pure standard library. Nothing to install.

## Quick start

```bash
# scan the regions around spawn and print the nearest of each feature/biome
python world_scout.py --seed 12345

# widen the search area (region indices; spawn is region 512)
python world_scout.py --seed 12345 --lo 480 --hi 544

# just one category, top 10 nearest
python world_scout.py --seed 42069 --find lakes --top 10
python world_scout.py --seed 42069 --find cold_wet
```

`--find` categories: `volcanoes lakes villages mountains plateaus dungeons oceans cold wet cold_wet
hot_dry coast`.

Example output:

```
== WorldScout  seed=12345  base=7584  spawn=(8397824, 8397824)  regions=81 ==
feature cells: {'village': 81, 'plateau': 136, 'mountain': 103, 'lake': 265, 'dungeon': 1224, ...}
   volcanoes:     0   nearest: None
       lakes:   265   nearest: {'rx':512,'rz':512,'cell':18,'x':8393716,'z':8393861,'type':10,'radius':529.0,'dist':5708}
   mountains:   205   nearest: {'rx':512,'rz':512,'cell':44,'x':8399952,'z':8397906,'type':6,'radius':652.0,'dist':2130}
    cold_wet:     5   nearest: {'rx':512,'rz':513,'x':8393728,'z':8406016,'temp':0.077,'humid':0.95,'wet':0,'elev':64,'dist':9159}
   ...
```

## As a library

```python
from world_scout import WorldScout

s = WorldScout(seed=12345).scan(490, 534)   # index regions [490..534]^2 (offline)
s.summary()

for lake in s.lakes()[:5]:
    print(lake)          # {'rx','rz','cell','x','z','type','radius','dist'}

for r in s.cold_wet()[:5]:
    print(r)             # region sites, nearest first
```

## Wide-area census

`world_survey.py` sweeps a large area (hundreds of thousands of regions, memory-safe — it keeps only
counters and best-of) and writes a JSON report: ocean fraction, feature-type distribution near vs.
far from spawn, biome extremes (coldest/hottest/wettest/driest region, deepest ocean), the biggest
mountain/plateau/lake, and any volcano hits.

```bash
python world_survey.py --seed 12345                 # default wide sweep, writes world_survey_12345.json
python world_survey.py --seed 42069 --lo 290 --hi 740 --budget 720
```

## Coordinate model

The world is a **1024 × 1024 grid of regions**; each region is **0x4000 (16384) blocks**. **Spawn is
the centre region (512, 512).** Results give:

- `rx, rz` — region indices,
- `x, z` — world **block** coordinates of the feature/site,
- `dist` — blocks from spawn (results are sorted nearest-first).

## What it finds (and one caveat)

- **Features** (type / position / radius exact): `lakes` (10), `villages` (1), `mountains` (6, 7),
  `plateaus` (4), `dungeons` (14), or any raw type via `WorldScout.feature(<type>)`.
- **Biomes** (from each region's climate): `oceans` (below sea level), `cold` (temp < 0.2),
  `wet`, `cold_wet`, `hot_dry`, and `coast` (land next to ocean).

**Caveat — volcanoes:** the alpha's near-spawn generator never actually emits the volcano feature
type (0 in 250,000+ regions surveyed; the type is structurally never produced). `volcanoes()` will
be empty for real worlds — it's there for completeness.

## Confidence: what "seed-agnostic" rests on

The generator was reverse-engineered and verified **byte-exact** on seed 42069 against the live game
server. The pieces this scout uses are:

- **region sites** (position, temperature, humidity, elevation/ocean) — a pure function of the seed's
  `base`, verified 49/49 live regions;
- **feature-grid cells** (type, position, radius) — reproduced from the RNG stream, 3328/3328 cells.

Because the only seed-dependent input is `base` (itself a proven function of the seed via the game's
seed-init routine), the scout is seed-agnostic **by construction**, and this was **confirmed live on
a different seed (12345): the game's `base` and 256/256 feature cells across 4 regions matched the
offline ports exactly.**

The bundle also contains the full reverse-engineered generator (terrain height, land mask, surface
color, rivers). Those are byte-exact-proven on seed 42069 and are reconfigured for other seeds via
`cw_seed.configure(seed)`; they are algorithm-consistent for other seeds but only independently
re-verified on 42069.

## Files

`world_scout.py`, `world_survey.py` — the tools. `cw_*.py` — the reverse-engineered generator ports
they build on (seed → base, region sites, noise, feature-grid generator, climate/gates, terrain
height, color, rivers). All offline, pure stdlib.

## License

MIT — see [LICENSE](LICENSE).

## Credits

Built on a from-scratch, byte-exact reverse-engineering of the Cube World 2013 alpha world generator.
Fan project; not affiliated with or endorsed by the game's author. For research/nostalgia.

"""
T3/T4 -- region coordinate model + region-site generator (HYPOTHESIS, ported from
Server.exe FUN_0050b870 / FUN_0050e080; decomp_FUN_0050b870.c). NOT yet live-verified
below the seed formula -- pending a live hook capture of FUN_0050b870.

COORDINATE MODEL (T3), read from the code:
  - region grid 0x400 x 0x400 (1024x1024); region index = regX*0x400 + regZ.
  - region = 0x4000 (16384) blocks; site cache table @ world+0x4000bc.
  - spawn/center region = (512,512) (from spawn float 8396928.0 >>8 >>6).
  - FUN_0050e080 generates the 5x5 neighbourhood: FUN_0050b870(cx+dx, cz+dz), dx,dz in [-2,2].

SEEDS (both live-verified offline vs captured seeds):
  - region-site  seed = regX + 0x108a + regZ*0x400 + base*3   (base = world[0x800188])
  - feature-grid seed = base + regZ*0x400 + regX              (FUN_0050e080 L189)

SITE RECORD (0x1c bytes, 7 ints): [0]=Xpos [1]=Zpos [2]=flags(bit0=wet) [3]=temp
  [4]=humid [5]=id [6]=elevation (land if >=1 else ocean).

OPEN (resolve on live verify): temp/humid stored as FLOAT([0,1]) vs int-truncated(0);
exact position snap + elevation int. This port stores them as float (best hypothesis).
"""
import struct
from cw_seed import Rng
from cw_noise import noise2d

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]

HUMA_OFF = float(f32(0.4))   # _DAT_00573a10 = f32(0.4) widened to double = 0.4000000059604645

def _f32chain(r, mul, div, add):
    """(float)r * mul / div [+ add], ALL float32 per-op (temp + most humids)."""
    v = f32(f32(f32(r) * f32(mul)) / f32(div))
    return f32(v + f32(add)) if add is not None else v

def _dbl_f32(r, mul, div, add):
    """(float)((double)r * mul / div + add) -- double math, single f32 (base/ocean-odd humid)."""
    return f32(float(r) * mul / div + add)

# region-site float constants (read via ReadDats.java)
NOISE_OFF = 843.0
ELEV_F1, ELEV_F2 = 1.4, 4.0
ELEV_ADD, ELEV_MUL, ELEV_SUB, ELEV_W2 = 1.0, 100.0, 70.0, 30.0
SPAWNF = 8396928.0   # world[0x8000f0]=[0x8000f4]

def _coin(rng):
    # rand() & 0x80000001 == 0  ==  (rand()&1)==0  (rand in 0..32767, bit31 clear)
    return (rng.rand() & 1) == 0

def region_seed(base, regX, regZ):
    return (regX + 0x108a + regZ * 0x400 + base * 3) & 0xffffffff

def spawn_region():
    v = int(SPAWNF)                      # 8396928
    r = (v >> 8) >> 6                    # 512
    return (r, r)

_SITE_CACHE = {}   # (base,regX,regZ) -> site dict; region_site is pure (deterministic per region)

def region_site(base, regX, regZ, log=None):
    """Return the site record dict. If log is a list, append each rand() value drawn
    (so a live capture of FUN_0050b870's rand sequence can be diffed). Cached (pure fn) unless
    a log list is passed (the log path re-runs to capture the rand sequence)."""
    if not (0 <= regX <= 0x3ff and 0 <= regZ <= 0x3ff):
        return None
    if log is None:
        key = (base, regX, regZ)
        c = _SITE_CACHE.get(key)
        if c is not None:
            return c
    rng = Rng(region_seed(base, regX, regZ))
    def rnd():
        v = rng.rand()
        if log is not None: log.append(v)
        return v

    site = {'id': regZ * 0x400 + regX + base, 'wet': 0}
    is_spawn = (regX, regZ) == spawn_region()

    coin1 = (rnd() & 1) == 0
    pos_from_spawn = False
    if coin1 or is_spawn:
        site['temp']  = _f32chain(rnd(), 0.4, 32767.0, 0.3)   # float32 per-op
        site['humid'] = _dbl_f32(rnd(), 0.4, 32767.0, HUMA_OFF)  # double then f32
        if is_spawn:
            pos_from_spawn = True               # spawn overrides POSITION (not temp); goto skips wetcheck+pos rands
        elif rnd() % 10 == 0:
            site['wet'] = 1
            site['humid'] = _f32chain(rnd(), 0.2, 32767.0, 0.8)
            site['temp']  = _f32chain(rnd(), 0.5, 32767.0, None)
    else:
        # coin-odd, not spawn: draw coin2 BEFORE the temp value (exact order from decompile)
        c2 = (rnd() & 1) == 0
        site['temp']  = _f32chain(rnd(), 0.1, 32767.0, None if c2 else 0.9)
        c3 = (rnd() & 1) == 0
        site['humid'] = _f32chain(rnd(), 0.1, 32767.0, None if c3 else 0.9)

    if pos_from_spawn:
        site['x'] = int(SPAWNF); site['z'] = int(SPAWNF)
    else:
        z = regZ * 0x4000 + rnd() % 0x3c00 + 0x200
        x = regX * 0x4000 + 0x200 + rnd() % 0x3c00
        site['x'] = x; site['z'] = z
    # snap X,Z to 0x800 grid + 0x400
    site['x'] = (site['x'] & 0xfffff800) + 0x400
    site['z'] = (site['z'] & 0xfffff800) + 0x400

    # elevation: 2 noise octaves
    o1 = noise2d(regX * ELEV_F1 + base, regZ * ELEV_F1 + base + NOISE_OFF)
    e1 = f32((o1 + ELEV_ADD) * ELEV_MUL - ELEV_SUB)
    o2 = noise2d(regX * ELEV_F2 + base, regZ * ELEV_F2 + base + NOISE_OFF)
    site['elev'] = int(f32(e1 + o2 * ELEV_W2))

    if site['elev'] < 1:                          # ocean
        site['wet'] = 0
        if is_spawn:
            site['elev'] = rnd() % 0x32 + 0x14
        else:
            site['elev'] = max(site['elev'] - 100, -100)
            if (rnd() & 1) == 0:                  # coin even
                site['temp']  = _f32chain(rnd(), 0.1, 32767.0, 0.9)
                site['humid'] = _f32chain(rnd(), 0.1, 32767.0, 0.9)
            else:                                 # coin odd
                site['temp']  = _f32chain(rnd(), 0.4, 32767.0, 0.3)
                site['humid'] = _dbl_f32(rnd(), 0.4, 32767.0, HUMA_OFF)
    if log is None:
        _SITE_CACHE[(base, regX, regZ)] = site
    return site


if __name__ == "__main__":
    base = 6346
    print("spawn region:", spawn_region())
    for rc in [(509, 509), (511, 511), (512, 512)]:
        log = []
        s = region_site(base, *rc, log=log)
        print(f"region {rc}: seed={region_seed(base,*rc)} rands={len(log)} -> {s}")

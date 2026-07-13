"""
T4 (climate blend) -- per-column climate = spatial WEIGHTED-AVERAGE of nearby region-site
temperature/humidity. Ported from Server.exe FUN_004f8570 (temperature, site field +0xc)
and FUN_004f8b40 (humidity, site field +0x10) -- decomp_FUN_004f8570.c.

Algorithm (3x3 region block around the coord's region):
  1. domain-warped, CROSS-axis query: qx = (int)(worldX + noise(worldZ*5e-4, 3423)*768),
     qz = (int)(worldZ + noise(worldX*5e-4, 23421)*768).   [768 = 3.0*256.0]
  2. pass 1: nearest site by dist^2 (16.16 fixed-point diff -> f32) -> minD.
  3. pass 2: weight = 1 - clamp((dist^2 - minD)*5e-7, 1); accumulate wsum += weight,
     vsum += site[field]*weight.
  4. return vsum / wsum   (AVERAGE -- divides by total weight; the old 'saturating SUM' was WRONG).
FIELD: temp = site index 3 (+0xc, FUN_004f8570); humid = site index 4 (+0x10, FUN_004f8b40).
Constants read from binary. **PROVEN bit-exact 40/40 live** for BOTH temp and humid (direct-call,
f0_climate_probe.py). NOTE: FUN_004f8570's first arg is INT (Ghidra mistyped it float — passing
float bailed the region calc). GAP: the temp-only feature-cell adjustment (dungeon-border bump,
FUN_004f8570 lines 179-197) was NOT exercised (no test coord hit a feature cell) — verify near a
dungeon later; not yet ported here.
"""
import struct
from cw_noise import noise2d
from cw_region import region_site

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]

WARP_FREQ = 0.0005          # _DAT_00573748 (double)
NARG_X = 3423.0             # DAT_00573ad8 : warpX = noise(worldZ*freq, 3423)
NARG_Z = 23421.0           # DAT_00573b50 : warpZ = noise(worldX*freq, 23421)
WS1, WS2 = 3.0, 256.0       # DAT_00558718, DAT_00573c14  (warp scale = 768)
FIX2F = f32(1.0 / 65536.0)  # DAT_0055869c
DIST_SCALE = f32(5e-7)      # DAT_0057394c
ONE = 1.0                   # DAT_005586dc

def _rblk(coord, off):
    # C: (int)(coord + off + ((coord+off) >> 0x1f & 0x3fff)) >> 0xe   (round-toward-zero /0x4000)
    v = coord + off
    v = v + ((v >> 31) & 0x3fff)
    return v >> 14

def _distsq(site_pos, q):
    # ((site<<16) - (q<<16)) as int64, ->float32, *1/65536  (per-axis), then dx^2+dz^2 as float32
    return None  # (inlined below to match op order)

def climate_blend(base, worldX, worldZ, field):
    """field: 3=temp (+0xc), 4=humid (+0x10). Returns blended value (float32) or None."""
    rx_lo, rz_lo = _rblk(worldX, -0x4000), _rblk(worldZ, -0x4000)
    rx_hi, rz_hi = _rblk(worldX, +0x4000), _rblk(worldZ, +0x4000)

    warpX = f32(f32(f32(noise2d(worldZ * WARP_FREQ, NARG_X)) * f32(WS1)) * f32(WS2))
    warpZ = f32(f32(f32(noise2d(worldX * WARP_FREQ, NARG_Z)) * f32(WS1)) * f32(WS2))
    qx = int(f32(float(int(worldX)) + warpX))     # (int)((float)(int)worldX + warpX)
    qz = int(f32(float(int(worldZ)) + warpZ))

    def site(rx, rz):
        if rx < 0 or rz < 0 or rx > 0x3ff or rz > 0x3ff:
            return None
        return region_site(base, rx, rz)

    def dist2(s):
        dxf = f32(float(((s['x'] << 16) - (qx << 16))) * FIX2F)   # (float)(int64) * 1/65536
        dzf = f32(float(((s['z'] << 16) - (qz << 16))) * FIX2F)
        return int(f32(f32(dxf * dxf) + f32(dzf * dzf)))          # (int)(dx^2 + dz^2)

    # pass 1: nearest site (min dist^2) over the 3x3 block
    minD = None
    for rx in range(rx_lo, rx_hi + 1):
        for rz in range(rz_lo, rz_hi + 1):
            s = site(rx, rz)
            if s is None:
                return None                     # matches goto LAB (missing site -> early out)
            d = dist2(s)
            if minD is None or d < minD:
                minD = d
    if minD is None:
        return None

    # pass 2: weighted average
    wsum = 0.0; vsum = 0.0
    for rx in range(rx_lo, rx_hi + 1):
        for rz in range(rz_lo, rz_hi + 1):
            s = site(rx, rz)
            if s is None:
                return None
            reldist = f32(float(dist2(s) - minD) * DIST_SCALE)
            if reldist > ONE:
                reldist = ONE
            w = f32(ONE - reldist)
            wsum = f32(wsum + w)
            val = s['temp'] if field == 3 else s['humid']
            vsum = f32(vsum + f32(f32(val) * w))
    if wsum > 0.0:
        return f32(vsum / wsum)
    return None


if __name__ == "__main__":
    base = 6346
    # spawn area coords (~region 512)
    for (x, z) in [(8396928, 8396928), (8340480, 8346624), (8360000, 8380000)]:
        t = climate_blend(base, x, z, 3)
        h = climate_blend(base, x, z, 4)
        print(f"({x},{z}): temp={t} humid={h}")

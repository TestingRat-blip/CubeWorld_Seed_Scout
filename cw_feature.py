"""
T6/T7 feature falloff -- FUN_0052c820 (World_objectFalloffWeight).

A PURE function `float f(feature, pos_a, pos_b)` (thiscall, this=feature): the normalized
squared distance from a query point to a feature centre, over radius^2. Used by the GATE
(FUN_0052cd50: +（1-w)^2 for feature types {1,2,4,0xd}, +0.5(1-w)^2 for {6,7}) and by
base_height / land_mask feature deforms. Mechanically transcribed from the DISASSEMBLY
(disasm_FUN_0052c820.txt, 0x52c820-0x52cd4a) -- the qad3n decompile was CONCAT44/ftol soup
and (wrongly) showed the 0xd and default branches as identical; the asm shows they differ
only in the warp SCALE (100 for 0xd, 256 otherwise).

Coordinates are 16.16 fixed (block << 16), passed as signed int64: pos_a = x<<16,
pos_b = z<<16, feature[0:1] = fx<<16, feature[2:3] = fz<<16, feature[4] = radius (float),
feature[6] = type. radius < 0.001 -> weight 0.

Three paths:
  type in {0xb,0xc,0xe}:  simple   d2 = ((pos_a-fa)*2^-16)^2 + ((pos_b-fb)*2^-16)^2
  type == 0xd:            warped, warp scale 100
  else:                   warped, warp scale 256
  return d2 / radius^2   (all f32).

Warp (per axis): t = ftol(f64(pos)*-0.0025); two noise samples displace the query by
ftol(f32(f32(noise)*SCALE)*65536) before the distance. Constants from the asm .rdata refs.
"""
import struct
from cw_noise import noise2d

def f32(x): return struct.unpack('<f', struct.pack('<f', x))[0]

K16      = f32(1.5258789e-05)     # [0x55869c] f32  (~2^-16, the float used for *2^-16)
NEG0025  = -0.0025                 # [0x573c48] f64
D2P16    = 1.52587890625e-05       # [0x573730] f64 = 2^-16 exact
C65536   = f32(65536.0)            # [0x55878c] f32
MIN_R    = f32(0.001)              # [0x558858] f32
SCALE_D  = f32(100.0)              # [0x5588e8] f32  (type 0xd warp scale)
SCALE_X  = f32(256.0)              # [0x573c14] f32  (default warp scale)

# warp constants (64-bit; const - t):
WA_QZ = 0x1617d0000    # first noise qz base   (0x1:0x617d0000)
WA_QX = 0x80ad580000   # first noise qx base   (0x80:0xad580000)
WB_QZ = 0x700000       # second noise qz base
WB_QX = 0xd5f0000      # second noise qx base

_M64 = (1 << 64) - 1
def _s64(x):
    x &= _M64
    return x - (1 << 64) if x >= (1 << 63) else x

def _ftol(x):
    """CRT _ftol (0x54a946): truncate toward zero to int64 (verified by direct-call)."""
    return int(x)     # Python int() truncates toward zero

def _warp_axis(scale, pos_a, pos_b, fa, fb, radius):
    """Return the warped normalized squared distance (f32) for a warped feature type."""
    t1 = _ftol(float(pos_b) * NEG0025)      # ftol(f64(pos_b) * -0.0025)
    t2 = _ftol(float(pos_a) * NEG0025)      # ftol(f64(pos_a) * -0.0025)
    # ---- first noise -> X displacement ----
    qx1 = float(_s64(WA_QX - t2)) * D2P16
    qz1 = float(_s64(WA_QZ - t1)) * D2P16
    n1  = noise2d(qx1, qz1)
    warp1 = _ftol(f32(f32(f32(n1) * scale) * C65536))
    dvalX = _s64(_s64(warp1 - fa) + pos_a)  # (warp1 - fa) + pos_a, 64-bit
    dxs = f32(f32(float(dvalX)) * K16)
    # ---- second noise -> Z displacement ----
    qx2 = float(_s64(WB_QX - t2)) * D2P16
    qz2 = float(_s64(WB_QZ - t1)) * D2P16
    n2  = noise2d(qx2, qz2)
    warp2 = _ftol(f32(f32(f32(n2) * scale) * C65536))
    dvalZ = _s64(_s64(warp2 - fb) + pos_b)
    dzs = f32(f32(float(dvalZ)) * K16)
    return f32(f32(f32(dxs * dxs) + f32(dzs * dzs)) / f32(radius * radius))

def _simple(pos_a, pos_b, fa, fb, radius):
    dx = f32(float(_s64(pos_a - fa)))
    dz = f32(float(_s64(pos_b - fb)))
    dxs = f32(dx * K16); dzs = f32(dz * K16)
    return f32(f32(f32(dxs * dxs) + f32(dzs * dzs)) / f32(radius * radius))

def falloff_weight(fa, fb, radius, ftype, pos_a, pos_b):
    """FUN_0052c820. fa/fb/pos_a/pos_b are signed int64 (block<<16); radius is a float."""
    radius = f32(radius)
    if radius < MIN_R:
        return f32(0.0)
    if ftype in (0xb, 0xc, 0xe):
        return _simple(pos_a, pos_b, fa, fb, radius)
    scale = SCALE_D if ftype == 0xd else SCALE_X
    return _warp_axis(scale, pos_a, pos_b, fa, fb, radius)

def falloff_weight_blocks(fx, fz, radius, ftype, x, z):
    """Convenience: feature centre (fx,fz) and query (x,z) in integer blocks."""
    return falloff_weight(fx << 16, fz << 16, radius, ftype, x << 16, z << 16)

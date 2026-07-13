"""
T2 -- value-noise primitive (clean-slate), ported from Server.exe FUN_004d5d30
(decomp_FUN_004d5d30.c). 2-D value noise with cosine interpolation.

Signature: float FUN_004d5d30(double qx, double qz)  (__cdecl, pure).
Constants read from the binary (ReadDats.java):
  PI = 3.1415927 (the float32 value of pi, stored as double), 0.5, 1.0, 2^-30.
Lattice uses (int) TRUNCATION toward zero (not floor) -- matters for negatives.
Verified bit-exact vs the live function (f0_noise_probe.py).
"""
import math, struct

PI = 3.1415927          # exact double bytes 0x400921fb5a7ed197
INV2P30 = 2.0 ** -30    # 9.3132257461547850e-10

def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]

def _corner(ix, iz):
    n = (ix + iz * 57) & 0xffffffff
    n = (n ^ ((n << 13) & 0xffffffff)) & 0xffffffff
    h = ((n * n * 60493 + 19990303) * n + 0xD208DD0D) & 0x7fffffff
    return 1.0 - h * INV2P30

def noise2d(qx, qz):
    cx = math.trunc(qx); cz = math.trunc(qz)          # (int) truncation
    fx = qx - cx;        fz = qz - cz
    wx = (1.0 - math.cos(fx * PI)) * 0.5
    wz = (1.0 - math.cos(fz * PI)) * 0.5
    v00 = _corner(cx,     cz);     v01 = _corner(cx + 1, cz)
    v10 = _corner(cx,     cz + 1); v11 = _corner(cx + 1, cz + 1)
    row0 = v00 * (1.0 - wx) + v01 * wx
    row1 = v10 * (1.0 - wx) + v11 * wx
    return f32(row0 * (1.0 - wz) + row1 * wz)

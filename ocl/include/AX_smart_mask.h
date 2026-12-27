// Noise layers for the AX Smart Mask COP. Every function takes a 3D point and
// returns a float in [0,1], so noise has no UV seams.
#ifndef AX_SMART_MASK_H
#define AX_SMART_MASK_H

#include <mtlx_noise.h>

static float ax_fbm3(float3 p)
{
    float n = mtlx_fractal3d_1(1.f, 6, 2.f, 0.55f, p, (int3)(0));
    return clamp(0.5f + 0.6f * n, 0.f, 1.f);
}

static float ax_cell3(float3 p)
{
    return clamp(mtlx_worleynoise3d_1(p, 1.f, (int3)(0)), 0.f, 1.f);
}

// Small separate dots: a disc around each cell point, in two sizes. Low
// frequency noise varies the radius, so dots differ in size and thin out.
static float ax_speckle(float3 p)
{
    float grow = mtlx_fractal3d_1(1.f, 2, 2.f, 0.5f, p * 1.3f, (int3)(0));
    float radius = clamp(0.33f + 0.35f * grow, 0.08f, 0.5f);
    float big = 1.f - smoothstep(radius * 0.6f, radius, ax_cell3(p * 7.f));
    float small_ = 1.f - smoothstep(radius * 0.5f, radius * 0.9f,
                                    ax_cell3(p * 15.f + (float3)(31.4f)));
    return max(big, small_ * 0.8f);
}

// Noise compressed along up by 1/length, so features run downwards.
static float ax_streak(float3 p, float3 up, float length_)
{
    float3 q = p - up * dot(p, up) * (1.f - 1.f / max(length_, 1.f));
    float n = mtlx_fractal3d_1(1.f, 3, 2.f, 0.5f, q * 3.f, (int3)(0));
    return smoothstep(-0.05f, 0.35f, n);
}

// Thin lines: ridges of noise stretched along three directions. The directions
// lie in the axis plane the surface faces most, so strokes stay straight on it.
static float ax_scratch(float3 p, float3 n)
{
    float3 a = fabs(n);
    float3 f = a.z >= a.x && a.z >= a.y ? p
        : (a.y >= a.x ? (float3)(p.x, p.z, p.y) : (float3)(p.z, p.y, p.x));
    float m = 0.f;
    for (int i = 0; i < 3; ++i) {
        float angle = 0.35f + 1.1f * i;
        float along = f.x * cos(angle) + f.y * sin(angle);
        float across = f.y * cos(angle) - f.x * sin(angle);
        float3 q = (float3)(along * 0.35f, across * 5.f, f.z * 2.f + 11.7f * i);
        float ridge = 1.f - fabs(mtlx_fractal3d_1(1.f, 1, 2.f, 0.5f, q, (int3)(0)));
        float line = smoothstep(0.9f, 0.98f, ridge);
        // Break the lines into separate strokes.
        float gate = mtlx_fractal3d_1(1.f, 1, 2.f, 0.5f, p * 1.7f + (float3)(5.3f * i), (int3)(0));
        m = max(m, line * smoothstep(0.f, 0.3f, gate));
    }
    return m;
}

#endif

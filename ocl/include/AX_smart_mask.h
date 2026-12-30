// Building blocks for the AX Smart Mask COP. Patterns are 3D and evaluated on
// the surface position, so they have no UV seams.
#ifndef AX_SMART_MASK_H
#define AX_SMART_MASK_H

#include <mtlx_noise.h>

// ---- basics

// Three random numbers in [0,1) for an integer cell.
static float3 ax_hash3(int3 cell, uint salt)
{
    uint x = (uint)cell.x * 1664525u + 1013904223u + salt * 747796405u;
    uint y = (uint)cell.y * 1664525u + 1013904223u + salt * 2891336453u;
    uint z = (uint)cell.z * 1664525u + 1013904223u + salt * 277803737u;
    x += y * z; y += z * x; z += x * y;
    x ^= x >> 16; y ^= y >> 16; z ^= z >> 16;
    x += y * z; y += z * x; z += x * y;
    return (float3)((float)(x >> 8), (float)(y >> 8), (float)(z >> 8)) / 16777216.f;
}

static float ax_noise(float3 p, int octaves)
{
    return mtlx_fractal3d_1(1.f, octaves, 2.f, 0.55f, p, (int3)(0));
}

// Fractal noise spread over [0,1], centred on 0.5.
static float ax_fbm3(float3 p)
{
    return clamp(0.5f + 0.75f * ax_noise(p, 6), 0.f, 1.f);
}

static float3 ax_warp3(float3 p, float amount)
{
    return p + amount * (float3)(ax_noise(p + 13.7f, 3), ax_noise(p + 47.1f, 3),
                                 ax_noise(p - 29.3f, 3));
}

// The one threshold every effect ends in. level 0 is empty, level 1 is full.
static float ax_cut(float source, float level, float contrast)
{
    float w = max(0.5f * (1.f - contrast), 0.005f);
    float c = mix(1.001f + w, -0.001f - w, level);
    return smoothstep(c - w, c + w, clamp(source, 0.f, 1.f));
}

// Threshold with subtle cloudy tonal mottling inside covered areas.
// Strictly preserves 0 at level=0 and 1 at level=1.
static float ax_cut_mottled(float source, float mottle, float level,
                            float contrast, float amount)
{
    float m = ax_cut(source, level, contrast);
    float fade_full = 1.f - smoothstep(0.88f, 1.f, level);
    float tone = mix(1.f - amount * fade_full, 1.f, clamp(mottle, 0.f, 1.f));
    return clamp(m * tone, 0.f, 1.f);
}

// ---- patterns

typedef struct
{
    float border;   // distance to the nearest cell wall
    float dist;     // distance to the cell point
    float3 centre;  // cell point
    float3 rnd;     // random numbers of the cell
} AxCell;

typedef struct
{
    float dist;     // distance to the nearest cell point
    float3 centre;  // cell point
    float3 rnd;     // random numbers of the cell
} AxFastCell;

static AxFastCell ax_voronoi_fast(float3 p, uint salt)
{
    int3 base = convert_int3(floor(p));
    AxFastCell cell;
    float best = 1e9f;
    int3 best_cell = base;
    cell.centre = convert_float3(base);
    for (int z = -1; z <= 1; ++z)
    for (int y = -1; y <= 1; ++y)
    for (int x = -1; x <= 1; ++x) {
        int3 c = base + (int3)(x, y, z);
        float3 centre = convert_float3(c) + ax_hash3(c, salt);
        float d = distance(p, centre);
        if (d < best) { best = d; best_cell = c; cell.centre = centre; }
    }
    cell.dist = best;
    cell.rnd = ax_hash3(best_cell, salt + 7u);
    return cell;
}

static AxCell ax_voronoi(float3 p, uint salt)
{
    int3 base = convert_int3(floor(p));
    AxCell cell;
    float best = 1e9f;
    int3 best_cell = base;
    cell.centre = convert_float3(base);
    for (int z = -1; z <= 1; ++z)
    for (int y = -1; y <= 1; ++y)
    for (int x = -1; x <= 1; ++x) {
        int3 c = base + (int3)(x, y, z);
        float3 centre = convert_float3(c) + ax_hash3(c, salt);
        float d = distance(p, centre);
        if (d < best) { best = d; best_cell = c; cell.centre = centre; }
    }
    cell.dist = best;
    cell.rnd = ax_hash3(best_cell, salt + 7u);
    cell.border = 1e9f;
    for (int z = -1; z <= 1; ++z)
    for (int y = -1; y <= 1; ++y)
    for (int x = -1; x <= 1; ++x) {
        int3 c = base + (int3)(x, y, z);
        if (all(c == best_cell)) continue;
        float3 other = convert_float3(c) + ax_hash3(c, salt);
        float3 axis = other - cell.centre;
        float len = max(length(axis), 1e-4f);
        cell.border = min(cell.border, dot(0.5f * (other + cell.centre) - p, axis / len));
    }
    return cell;
}

static float2 ax_hash2(int2 cell, uint salt)
{
    uint x = (uint)cell.x * 1664525u + 1013904223u + salt * 747796405u;
    uint y = (uint)cell.y * 1664525u + 1013904223u + salt * 2891336453u;
    x += y * 1597334677u; y += x * 3812015801u;
    x ^= x >> 16; y ^= y >> 16;
    x += y * 1597334677u; y += x * 3812015801u;
    return (float2)((float)(x >> 8), (float)(y >> 8)) / 16777216.f;
}

typedef struct
{
    float dist;
    float2 rnd;
} AxCell2;

static AxCell2 ax_voronoi2(float2 p, uint salt)
{
    int2 base = convert_int2(floor(p));
    AxCell2 cell;
    float best = 1e9f;
    int2 best_cell = base;
    for (int y = -1; y <= 1; ++y)
    for (int x = -1; x <= 1; ++x) {
        int2 c = base + (int2)(x, y);
        float2 centre = convert_float2(c) + ax_hash2(c, salt);
        float d = distance(p, centre);
        if (d < best) { best = d; best_cell = c; }
    }
    cell.dist = best;
    cell.rnd = ax_hash2(best_cell, salt + 13u);
    return cell;
}

// Organic pitted blotches and dark pinholes (Substance BnW Spots / corroded lace).
static float ax_spots(float3 p)
{
    float3 w1 = ax_warp3(p * 1.15f, 0.55f);
    float3 w2 = ax_warp3(p * 2.85f + 19.3f, 0.45f);
    AxFastCell c1 = ax_voronoi_fast(w1, 31u);
    AxFastCell c2 = ax_voronoi_fast(w2, 53u);
    float blotch = smoothstep(0.08f, 0.82f, c1.dist);
    float pits = smoothstep(0.05f, 0.58f, c2.dist);
    float grit = clamp(0.5f + 0.90f * ax_noise(w2 * 2.6f, 4), 0.f, 1.f);
    float v = 0.40f * blotch + 0.40f * (blotch * (0.25f + 0.75f * pits)) + 0.25f * grit - 0.05f;
    return clamp((v - 0.5f) * 1.45f + 0.5f, 0.f, 1.f);
}

// Multi-scale Substance-style grunge: macro clouds, pitted spots, fine grit and veins.
static float ax_grunge(float3 p)
{
    float3 q = ax_warp3(p * 0.48f, 1.25f);
    float clouds = clamp(0.5f + 0.90f * ax_noise(q, 5), 0.f, 1.f);
    float spots = ax_spots(p * 1.35f);
    float grain = clamp(0.5f + 0.90f * ax_noise(ax_warp3(p * 6.5f, 0.55f), 4), 0.f, 1.f);
    float veins = 1.f - 2.2f * fabs(ax_noise(q * 1.7f + 5.f, 4));
    float v = 0.38f * clouds + 0.38f * spots + 0.20f * grain + 0.08f * veins - 0.04f;
    return clamp((v - 0.5f) * 1.55f + 0.5f, 0.f, 1.f);
}

// Corroded rust grunge: macro blotches, lacy dark pitting with slight gravity stretch,
// and fine rust micro-grain (Substance Grunge Rust Fine style).
static float ax_rust_grunge(float3 p, float3 up)
{
    float3 q = ax_warp3(p * 0.55f, 1.20f);
    float macro_ = clamp(0.5f + 0.95f * ax_noise(q, 5), 0.f, 1.f);
    float3 p_grav = p - up * (dot(p, up) * 0.35f);
    float med_pits = ax_spots(p_grav * 1.65f + 3.7f);
    float fine_pits = ax_spots(p * 3.8f - 11.3f);
    float grain = clamp(0.5f + 0.95f * ax_noise(p * 11.f, 3), 0.f, 1.f);
    float v = 0.34f * macro_ + 0.34f * med_pits + 0.20f * fine_pits + 0.14f * grain - 0.02f;
    return clamp((v - 0.5f) * 1.65f + 0.5f, 0.f, 1.f);
}

// Irregular organic droplets/specks in three sizes, in loose clusters.
static float ax_speckle(float3 p)
{
    float3 q = ax_warp3(p, 0.16f);
    float grow = ax_noise(p * 1.3f, 2);
    float m = 0.f;
    float scales[3] = { 6.5f, 13.5f, 26.f };
    float weights[3] = { 1.f, 0.9f, 0.7f };
    for (int i = 0; i < 3; ++i) {
        AxFastCell c = ax_voronoi_fast(q * scales[i], 90u + (uint)i);
        float radius = clamp((0.06f + 0.28f * c.rnd.x * c.rnd.x) * (1.f + 1.8f * grow), 0.f, 0.44f);
        float dot_ = 1.f - smoothstep(radius * 0.55f, radius + 1e-4f, c.dist);
        m = max(m, dot_ * weights[i]);
    }
    return m;
}

// Straight scratches with organic along-stroke chatter. Each grid cell holds one
// random slab; where it cuts the surface it leaves a line, avoiding UV stretch.
static float ax_stroke_layer(float3 p, float3 n, float density, float len,
                             float width, uint salt)
{
    int3 base = convert_int3(floor(p));
    float m = 0.f;
    for (int z = -1; z <= 1; ++z)
    for (int y = -1; y <= 1; ++y)
    for (int x = -1; x <= 1; ++x) {
        int3 c = base + (int3)(x, y, z);
        float3 r0 = ax_hash3(c, salt), r1 = ax_hash3(c, salt + 1u), r2 = ax_hash3(c, salt + 2u);
        if (r1.x > density) continue;
        // Uniform random slab normal.
        float cosz = 2.f * r0.x - 1.f, phi = 6.2831853f * r0.y;
        float sinz = sqrt(max(1.f - cosz * cosz, 0.f));
        float3 slab = (float3)(sinz * cos(phi), sinz * sin(phi), cosz);
        float3 along_dir = cross(n, slab);
        float tangential = length(along_dir);
        if (tangential < 0.45f) continue;
        float3 d = p - (convert_float3(c) + (float3)(r1.y, r1.z, r0.z));
        if (fabs(dot(d, n)) > 0.45f) continue;
        float along = dot(d, along_dir) / tangential;
        float reach = 0.85f * len * mix(0.30f, 1.f, r2.x);
        float t = along / max(reach, 1e-3f);
        if (fabs(t) >= 1.f) continue;
        float bend = (r2.y - 0.5f) * 0.14f * along * along;
        float chatter = ax_noise(p * 5.5f + (float)salt * 1.7f, 2);
        float across = fabs(dot(d, slab) / tangential + bend + 0.008f * width * chatter);
        // Deep at one end, fading out at the other, with micro skip/chatter.
        float taper = (1.f - t * t) * mix(0.38f, 1.f, 0.5f + 0.5f * t);
        float half_width = width * mix(0.35f, 1.f, r2.z) * taper * (0.82f + 0.35f * chatter);
        float line = 1.f - smoothstep(half_width * 0.35f, half_width + 1e-4f, across);
        float skip = smoothstep(-0.55f, 0.15f, chatter);
        m = max(m, line * mix(0.42f, 1.f, r2.y) * mix(0.55f, 1.f, skip));
    }
    return m;
}

static float ax_strokes(float3 p, float3 n, float density, float len, float width)
{
    float m = ax_stroke_layer(p * 0.55f, n, density, len, width * 0.015f, 11u);
    m = max(m, ax_stroke_layer(p * 1.25f + 31.f, n, density, len, width * 0.024f, 23u) * 0.88f);
    return max(m, ax_stroke_layer(p * 2.75f - 17.f, n, density, len, width * 0.036f, 41u) * 0.65f);
}

// How ready the paint is to come off, constant per flake so patches get
// jagged, torn outlines. border returns noisy distance to the nearest flake edge.
static float ax_flakes(float3 p, float *border)
{
    float3 q = ax_warp3(p * 1.95f, 0.30f);
    AxCell big = ax_voronoi(q, 3u);
    AxFastCell mid = ax_voronoi_fast(q * 2.5f, 5u);
    AxFastCell chip = ax_voronoi_fast(ax_warp3(q * 6.5f, 0.35f), 9u);
    float area = ax_noise(big.centre * 0.34f, 3) + 0.32f * ax_noise(mid.centre * 0.3f, 2);
    float crack_jitter = 0.012f * ax_noise(p * 12.f, 2);
    *border = max(big.border + crack_jitter, 0.f);
    return clamp(0.5f + 0.72f * area + 0.32f * (big.rnd.x - 0.5f)
                 + 0.28f * (mid.rnd.x - 0.5f) + 0.14f * (chip.rnd.x - 0.5f), 0.f, 1.f);
}

// Where drips start: x is the strength, y the relative length of the drip.
// Uses 2D horizontal cellular columns (continuous vertically) at two widths so
// every edge/groove spawns dense, smoothly crowned organic drip fingers.
static float2 ax_drip_seed(float3 p, float3 up, float width, float variation)
{
    float2 h = fabs(up.z) > 0.5f ? p.xy : p.xz;
    float inv_w = 1.f / max(width, 0.08f);
    // Gentle 3D horizontal warp so columns meander softly and decorrelate by height.
    float2 warp = 0.24f * (float2)(
        ax_noise(p * 0.55f + 3.1f, 2),
        ax_noise(p * 0.55f + 17.7f, 2));
    // Primary broader drip fingers.
    float2 q1 = (h + warp) * (2.2f * inv_w);
    AxCell2 c1 = ax_voronoi2(q1, 61u);
    float r1 = mix(0.42f, 0.72f, c1.rnd.x);
    float col1 = 1.f - smoothstep(0.04f * r1, r1, c1.dist);
    // Secondary narrower trickles interspersed between primary drips.
    float2 q2 = (h + warp * 1.25f) * (4.4f * inv_w) + (float2)(11.3f, 7.9f);
    AxCell2 c2 = ax_voronoi2(q2, 79u);
    float r2 = mix(0.32f, 0.58f, c2.rnd.x);
    float col2 = (1.f - smoothstep(0.04f * r2, r2, c2.dist)) * 0.90f;
    float pick2 = step(col1, col2);
    float body = max(col1, col2);
    float col_len = mix(c1.rnd.y, c2.rnd.y * 0.80f, pick2);
    // Macro clustering so drips form natural dense groups and clean gaps.
    float cluster = smoothstep(-0.28f, 0.28f, ax_noise(p * 0.60f + (float3)(5.f, 0.f, 5.f), 3));
    float strength = body * mix(1.f, 0.22f + 0.78f * cluster, variation);
    float rel_len = mix(1.f, 0.14f + 0.86f * col_len * col_len, variation);
    return (float2)(clamp(strength, 0.f, 1.f), clamp(rel_len, 0.05f, 1.f));
}

#endif

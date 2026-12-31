// Procedural painterly primitives, color math and stroke evaluators for the
// AX Stylization COP. All spatial noise and stroke fields operate in 3D or
// surface-aligned coordinates so results stay seamless across UV boundaries.
#ifndef AX_STYLIZATION_H
#define AX_STYLIZATION_H

#include <mtlx_noise.h>

#define AX_PI 3.14159265f
#define AX_TAU 6.28318531f

// --- Color & Tone Math -------------------------------------------------------

static inline float ax_luma(float3 c)
{
    return dot(c, (float3)(0.2126f, 0.7152f, 0.0722f));
}

static inline float3 ax_rgb_to_hsv(float3 c)
{
    float4 K = (float4)(0.0f, -1.0f / 3.0f, 2.0f / 3.0f, -1.0f);
    float4 p = c.y < c.z ? (float4)(c.z, c.y, K.w, K.z)
                         : (float4)(c.y, c.z, K.x, K.y);
    float4 q = c.x < p.x ? (float4)(p.x, p.y, p.w, c.x)
                         : (float4)(c.x, p.y, p.z, p.x);
    float d = q.x - min(q.w, q.y);
    float e = 1e-6f;
    float h = fabs(q.z + (q.w - q.y) / (6.0f * d + e));
    float s = d / (q.x + e);
    return (float3)(h, s, q.x);
}

static inline float3 ax_hsv_to_rgb(float3 hsv)
{
    float h = hsv.x - floor(hsv.x);
    float s = clamp(hsv.y, 0.0f, 1.0f);
    float v = max(hsv.z, 0.0f);
    float3 k = (float3)(1.0f, 2.0f / 3.0f, 1.0f / 3.0f);
    float3 hk = (float3)(h, h, h) + k;
    hk -= floor(hk);
    float3 p = fabs(hk * 6.0f - 3.0f);
    return v * mix((float3)(1.0f), clamp(p - 1.0f, 0.0f, 1.0f), s);
}

static inline float ax_overlay_f(float b, float f)
{
    return b < 0.5f ? (2.0f * b * f) : (1.0f - 2.0f * (1.0f - b) * (1.0f - f));
}

static inline float ax_softlight_f(float b, float f)
{
    return (1.0f - 2.0f * f) * b * b + 2.0f * f * b;
}

static inline float3 ax_blend_mode(float3 base, float3 blend, int mode)
{
    float3 b = clamp(base, 0.0f, 1.0f);
    float3 f = clamp(blend, 0.0f, 1.0f);
    if (mode == 1) {
        return b * f;
    } else if (mode == 2) {
        return (float3)(ax_overlay_f(b.x, f.x),
                        ax_overlay_f(b.y, f.y),
                        ax_overlay_f(b.z, f.z));
    } else if (mode == 3) {
        return (float3)(ax_softlight_f(b.x, f.x),
                        ax_softlight_f(b.y, f.y),
                        ax_softlight_f(b.z, f.z));
    } else if (mode == 4) {
        // Color blend: keep base luminance, adopt blend hue & saturation.
        float3 bh = ax_rgb_to_hsv(b);
        float3 fh = ax_rgb_to_hsv(f);
        float3 cand = ax_hsv_to_rgb((float3)(fh.x, fh.y, bh.z));
        float lb = ax_luma(b);
        float lc = max(ax_luma(cand), 1e-4f);
        return clamp(cand * (lb / lc), 0.0f, 1.0f);
    } else if (mode == 5) {
        // Screen
        return 1.0f - (1.0f - b) * (1.0f - f);
    } else if (mode == 6) {
        // Linear Dodge (Add)
        return clamp(b + f, 0.0f, 1.0f);
    }
    return f;
}

static inline float ax_posterize_soft(float x, float steps, float softness)
{
    if (steps < 1.5f) return x;
    float n = max(steps - 1.0f, 1.0f);
    float s = clamp(x, 0.0f, 1.0f) * n;
    float i = floor(s);
    float f = s - i;
    float e = clamp(softness * 0.5f, 0.002f, 0.5f);
    float t = smoothstep(0.5f - e, 0.5f + e, f);
    return clamp((i + t) / n, 0.0f, 1.0f);
}

static inline float3 ax_eval_gradient3(float t, float3 low_c, float3 mid_c,
                                       float3 high_c, float mid_pos)
{
    float u = clamp(t, 0.0f, 1.0f);
    float mp = clamp(mid_pos, 0.02f, 0.98f);
    if (u < mp) {
        return mix(low_c, mid_c, u / mp);
    }
    return mix(mid_c, high_c, (u - mp) / (1.0f - mp));
}

// --- Hashing, Noise & Tangent Basis ------------------------------------------

static inline uint ax_pcg(uint v)
{
    uint state = v * 747796405u + 2891336453u;
    uint word = ((state >> ((state >> 28u) + 4u)) ^ state) * 277803737u;
    return (word >> 22u) ^ word;
}

static inline float3 ax_hash23(int2 p, uint seed)
{
    uint h0 = ax_pcg((uint)p.x ^ ax_pcg((uint)p.y ^ ax_pcg(seed)));
    uint h1 = ax_pcg(h0 + 1013904223u);
    uint h2 = ax_pcg(h1 + 1664525u);
    float inv = 1.0f / 4294967295.0f;
    return (float3)((float)h0 * inv, (float)h1 * inv, (float)h2 * inv);
}

static inline float3 ax_hash33(int3 p, uint seed)
{
    uint h0 = ax_pcg((uint)p.x ^ ax_pcg((uint)p.y ^ ax_pcg((uint)p.z ^ seed)));
    uint h1 = ax_pcg(h0 + 1013904223u);
    uint h2 = ax_pcg(h1 + 1664525u);
    float inv = 1.0f / 4294967295.0f;
    return (float3)((float)h0 * inv, (float)h1 * inv, (float)h2 * inv);
}

static inline float ax_fbm3_s(float3 p, int octaves)
{
    float n = mtlx_fractal3d_1(1.0f, octaves, 2.0f, 0.55f, p, (int3)(0));
    return clamp(0.5f + 0.6f * n, 0.0f, 1.0f);
}

static inline void ax_orthonormal_basis(float3 N, float3 up, float3 *T, float3 *B)
{
    float3 ref = fabs(dot(N, up)) > 0.96f
        ? (fabs(N.x) < 0.9f ? (float3)(1.0f, 0.0f, 0.0f) : (float3)(0.0f, 0.0f, 1.0f))
        : up;
    *T = normalize(cross(ref, N));
    *B = normalize(cross(N, *T));
}

// --- Procedural Brush Stroke Shapes ------------------------------------------

typedef struct {
    float alpha;
    float height;     // [0, 1], 0.5 neutral
    float edge_pool;  // watercolor/gouache perimeter pigment buildup
} AxStrokeEval;

// Evaluates a single brush stamp in local stroke coordinates q in [-1, 1]^2,
// where q.x runs along the stroke length and q.y runs across its width.
static inline AxStrokeEval ax_eval_brush_shape(float2 q, float3 rnd,
                                               int mode, float hardness)
{
    AxStrokeEval out;
    out.alpha = 0.0f;
    out.height = 0.5f;
    out.edge_pool = 0.0f;

    float edge_w = mix(0.32f, 0.04f, clamp(hardness, 0.0f, 1.0f));
    float ph1 = rnd.x * 37.0f;
    float ph2 = rnd.y * 53.0f;
    float bristle_hi = 0.5f + 0.5f * sin(q.y * 29.0f + ph1 + 0.8f * sin(q.x * 4.0f + ph2));
    float bristle_lo = 0.5f + 0.5f * sin(q.y * 13.0f + ph2);
    float bristle = 0.65f * bristle_hi + 0.35f * bristle_lo;

    if (mode == 0) {
        // 0: Flat Bristle — chiseled rectangular stroke with combed hairs.
        float tip_taper = 0.14f * q.x * q.x;
        float2 d = fabs(q) - (float2)(0.86f, 0.72f - tip_taper);
        float sdf = length(max(d, (float2)(0.0f))) + min(max(d.x, d.y), 0.0f);
        float end_fray = (bristle - 0.5f) * 0.22f * smoothstep(0.45f, 0.95f, fabs(q.x));
        float a = 1.0f - smoothstep(-edge_w, edge_w, sdf + end_fray);
        float tip_push = smoothstep(0.45f, 0.82f, q.x) * (1.0f - smoothstep(0.82f, 0.96f, q.x));
        out.alpha = a * mix(0.82f, 1.0f, bristle);
        out.height = 0.5f + a * (0.20f * (bristle - 0.5f) + 0.22f * tip_push);
    } else if (mode == 1) {
        // 1: Oil Dab — plump almond dab with thick impasto perimeter ridge.
        float2 p = q * (float2)(1.0f, 1.12f);
        float ang = atan2(p.y, p.x);
        float wobble = 0.07f * sin(ang * 3.0f + ph1) + 0.04f * cos(ang * 5.0f + ph2);
        float r = length(p) + wobble;
        float a = 1.0f - smoothstep(0.86f - edge_w, 0.86f + edge_w, r);
        float rim = exp(-((r - 0.74f) * (r - 0.74f)) / 0.022f);
        float dome = clamp(1.0f - r * r, 0.0f, 1.0f);
        out.alpha = a;
        out.height = 0.5f + a * (0.14f * dome + 0.34f * rim + 0.14f * (bristle - 0.5f));
    } else if (mode == 2) {
        // 2: Gouache — broad opaque rounded pad with subtle paper-tooth border.
        float2 d = fabs(q) - (float2)(0.42f, 0.30f);
        float r = length(max(d, (float2)(0.0f)));
        float tooth = 0.5f + 0.5f * sin(q.x * 23.0f + q.y * 19.0f + ph1)
                                  * cos(q.x * 17.0f - q.y * 27.0f + ph2);
        float a = 1.0f - smoothstep(0.46f - edge_w, 0.46f + edge_w, r + (tooth - 0.5f) * 0.12f);
        out.alpha = a;
        out.height = 0.5f + a * (0.10f + 0.08f * (tooth - 0.5f));
        out.edge_pool = a * smoothstep(0.30f, 0.48f, r) * 0.25f;
    } else if (mode == 3) {
        // 3: Watercolor Wash — lobed translucent blotch with dark pigment rim.
        float ang = atan2(q.y, q.x);
        float lobe = 0.12f * sin(ang * 2.0f + ph1)
                   + 0.09f * cos(ang * 3.0f + ph2)
                   + 0.05f * sin(ang * 5.0f - ph1);
        float r = length(q) + lobe;
        float w = mix(0.24f, 0.06f, clamp(hardness, 0.0f, 1.0f));
        float a = 1.0f - smoothstep(0.84f - w, 0.84f + w, r);
        float pool = smoothstep(0.54f, 0.82f, r) * a;
        out.alpha = a * mix(0.72f, 1.0f, pool);
        out.height = 0.5f + a * (0.05f * pool);
        out.edge_pool = pool;
    } else if (mode == 4) {
        // 4: Dry Brush — streaky broken bristles with dry paper gaps.
        float2 p = q * (float2)(1.0f, 1.18f);
        float env = 1.0f - smoothstep(0.78f - edge_w, 0.94f, length(p));
        float streak = smoothstep(0.28f, 0.78f, bristle_hi);
        float gap = smoothstep(0.22f, 0.72f,
            0.5f + 0.5f * sin(q.x * 7.5f + q.y * 11.0f + ph1)
                        * cos(q.x * 4.3f - ph2));
        float a = env * streak * mix(0.35f, 1.0f, gap);
        out.alpha = a;
        out.height = 0.5f + a * (0.28f * (bristle_hi - 0.35f));
    } else {
        // 5: Palette Knife — angular chamfered scrape with crisp trailing ridge.
        float2 s = (float2)(q.x + 0.18f * q.y, q.y);
        float2 d = fabs(s) - (float2)(0.84f, 0.66f);
        float sdf = max(d.x, d.y);
        float crisp = mix(0.14f, 0.02f, clamp(hardness, 0.0f, 1.0f));
        float a = 1.0f - smoothstep(-crisp, crisp, sdf);
        float ridge_x = smoothstep(0.58f, 0.82f, s.x) * (1.0f - smoothstep(0.82f, 0.90f, s.x));
        float ridge_y = smoothstep(0.46f, 0.64f, fabs(s.y)) * (1.0f - smoothstep(0.64f, 0.72f, fabs(s.y)));
        float scrape = 0.5f + 0.5f * sin(s.y * 41.0f + ph1);
        out.alpha = a;
        out.height = 0.5f + a * (-0.06f + 0.42f * max(ridge_x, 0.75f * ridge_y) + 0.06f * (scrape - 0.5f));
    }

    return out;
}

typedef struct {
    float alpha;
    float height;
    float edge_pool;
    float3 rnd;
    float2 offset;  // vector from sample p to winning stroke center in plane units
} AxStrokeField;

// Cells to search each way so the longest possible stroke is never cut off.
// Stroke centers stay 0.15 cells inside their cell; 1.15 is the stamp cutoff.
static inline int ax_stroke_reach(float aspect, float scale_rand)
{
    float a = sqrt(max(aspect, 0.2f));
    float sc = 0.88f * mix(1.0f, 1.25f, clamp(scale_rand, 0.0f, 1.0f));
    float rx = max(sc * a, 0.15f), ry = max(sc / a, 0.15f);
    return clamp((int)ceil(1.15f * sqrt(rx * rx + ry * ry) - 0.15f), 1, 6);
}

// 2D non-uniform cell search reach for independent (sx, sy) stroke sizes.
static inline int ax_stroke_reach_2d(float sx, float sy, float scale_rand)
{
    float sc = 1.10f * mix(1.0f, 1.25f, clamp(scale_rand, 0.0f, 1.0f));
    float rx = max(sc * clamp(sx, 0.1f, 4.0f), 0.15f);
    float ry = max(sc * clamp(sy, 0.1f, 4.0f), 0.15f);
    return clamp((int)ceil(1.15f * sqrt(rx * rx + ry * ry) - 0.15f), 1, 6);
}

// Evaluates two staggered overlapping stroke strata in a 2D plane so strokes
// cover organically with no visible cell boundaries.
static inline AxStrokeField ax_stroke_plane(float2 p, float base_angle,
                                            float aspect, float scale_rand,
                                            float rot_rand, float amount,
                                            int mode, float hardness,
                                            float relief_var, uint seed)
{
    AxStrokeField best;
    best.alpha = 0.0f;
    best.height = 0.5f;
    best.edge_pool = 0.0f;
    best.rnd = (float3)(0.5f);
    best.offset = (float2)(0.0f);

    float best_prio = -1.0f;
    float accum_a = 0.0f;
    float accum_h = 0.5f;
    float accum_pool = 0.0f;
    int reach = ax_stroke_reach(aspect, scale_rand);

    // Two overlapping strata offset by half a cell + slight rotation break grid feel.
    for (int layer = 0; layer < 2; ++layer) {
        float2 lp = p + (layer == 1 ? (float2)(0.47f, 0.61f) : (float2)(0.0f));
        int2 cell = convert_int2(floor(lp));
        uint lseed = seed + (uint)layer * 7919u;

        for (int dy = -reach; dy <= reach; ++dy) {
            for (int dx = -reach; dx <= reach; ++dx) {
                int2 c = cell + (int2)(dx, dy);
                float3 r1 = ax_hash23(c, lseed);
                float3 r2 = ax_hash23(c, lseed + 131071u);

                // Coverage density gate driven by strokes_amount.
                if (r2.z > clamp(amount * 1.15f, 0.0f, 1.0f)) continue;

                float2 center = convert_float2(c) + (float2)(0.15f) + 0.70f * r1.xy;
                float2 diff = lp - center;

                float ang = base_angle + (r2.x - 0.5f) * AX_PI * rot_rand;
                float ca = cos(ang), sa = sin(ang);
                float2 rot_d = (float2)(ca * diff.x + sa * diff.y,
                                        -sa * diff.x + ca * diff.y);

                float sc = mix(0.68f, 1.25f, r1.z);
                sc = mix(1.0f, sc, clamp(scale_rand, 0.0f, 1.0f));
                // Stroke radius overlaps neighbors generously so paint fills surface.
                float rx = max(0.88f * sc * sqrt(max(aspect, 0.2f)), 0.15f);
                float ry = max(0.88f * sc / sqrt(max(aspect, 0.2f)), 0.15f);
                float2 q = (float2)(rot_d.x / rx, rot_d.y / ry);

                if (fabs(q.x) > 1.15f || fabs(q.y) > 1.15f) continue;

                AxStrokeEval ev = ax_eval_brush_shape(q, r2, mode, hardness);
                if (ev.alpha <= 1e-4f) continue;

                // Per-stroke paint thickness variation (uncorrelated with rotation/color).
                float r_thick = ax_hash23(c, lseed + 262139u).x;
                float thick = mix(1.0f, mix(0.20f, 1.85f, r_thick), clamp(relief_var, 0.0f, 1.0f));
                float sh = clamp(0.5f + (ev.height - 0.5f) * thick, 0.0f, 1.0f);

                // Deterministic painter's-order layering per cell & stratum.
                float prio = (float)layer + r1.z * 0.99f;
                float w = ev.alpha;
                if (prio > best_prio) {
                    // Topmost stroke paints over lower strata.
                    accum_h = mix(accum_h, sh, w);
                    accum_pool = max(accum_pool * (1.0f - 0.5f * w), ev.edge_pool);
                    accum_a = max(accum_a, w);
                    if (w > 0.30f || best_prio < 0.0f) {
                        best_prio = prio;
                        best.rnd = r2;
                        best.offset = center - lp;
                    }
                } else {
                    // Lower stroke peeks through where top stroke is transparent.
                    float under = (1.0f - accum_a) * w;
                    if (under > 1e-4f) {
                        accum_h = mix(accum_h, sh, under);
                        accum_pool = max(accum_pool, ev.edge_pool * under);
                        accum_a = clamp(accum_a + under, 0.0f, 1.0f);
                    }
                }
            }
        }
    }

    best.alpha = clamp(accum_a, 0.0f, 1.0f);
    best.height = clamp(accum_h, 0.0f, 1.0f);
    best.edge_pool = clamp(accum_pool, 0.0f, 1.0f);
    return best;
}

// --- Normal Map Math ---------------------------------------------------------

// Reoriented Normal Mapping (RNM): blends detail normal onto base normal
// in tangent space without flattening steep details.
static inline float3 ax_rnm_blend(float3 n_base, float3 n_detail)
{
    float3 t = n_base + (float3)(0.0f, 0.0f, 1.0f);
    float3 u = (float3)(-n_detail.x, -n_detail.y, n_detail.z);
    float denom = max(t.z, 1e-4f);
    float3 r = t * (dot(t, u) / denom) - u;
    float len = length(r);
    return len > 1e-5f ? r / len : (float3)(0.0f, 0.0f, 1.0f);
}

// Alpha-aware normal blending selector:
//   0 = Reoriented (RNM), 1 = Weighted Average, 2 = Alpha Blend,
//   3 = Combine (Whiteout), 4 = Replace.
static inline float3 ax_normal_blend_alpha(float3 n_base, float3 n_detail, float alpha, int mode)
{
    float a = clamp(alpha, 0.0f, 1.0f);
    if (mode == 3) {
        float3 d = normalize(mix((float3)(0.0f, 0.0f, 1.0f), n_detail, a));
        float3 r = (float3)(n_base.x + d.x, n_base.y + d.y, n_base.z * d.z);
        float l = length(r);
        return l > 1e-5f ? r / l : (float3)(0.0f, 0.0f, 1.0f);
    }
    if (mode == 2 || mode == 4) {
        // Overwrite the base normal by alpha. Replace differs only in what the caller
        // passes: stroke coverage alone, instead of coverage * Normal Variation.
        float3 r = mix(n_base, n_detail, a);
        float l = length(r);
        return l > 1e-5f ? r / l : (float3)(0.0f, 0.0f, 1.0f);
    }
    if (mode == 1) {
        // Weighted Average: proportional blend between base normal and stroke normal.
        float3 r = mix(n_base, n_detail, 0.5f * a);
        float l = length(r);
        return l > 1e-5f ? r / l : (float3)(0.0f, 0.0f, 1.0f);
    }
    float3 d = normalize(mix((float3)(0.0f, 0.0f, 1.0f), n_detail, a));
    return ax_rnm_blend(n_base, d);
}

// Backwards-compatible wrapper for 3-arg callers.
static inline float3 ax_normal_blend(float3 n_base, float3 n_detail, int mode)
{
    return ax_normal_blend_alpha(n_base, n_detail, 1.0f, mode);
}

// --- 3D Procedural Grunge Patterns (Colorize) --------------------------------

// Seamless 3D grunge evaluator in [0, 1] for Colorize Grunge Variation.
// pattern:
//   0 = Soft Clouds (FBM)
//   1 = Painterly Blots (Worley + FBM breakup)
//   2 = Dry Splatter / Speckle
//   3 = Canvas Weave / Crosshatch
//   4 = Vertical Wash / Streaks
//   5 = Fine Scratches
static inline float ax_eval_grunge(float3 pos, float3 N, float3 up,
                                   int pattern, float tiling, float scale,
                                   uint seed)
{
    float freq = max(tiling, 0.05f) * 2.5f / max(scale, 0.05f);
    float3 off = (float3)(
        (float)(ax_pcg(seed + 17u) & 1023u) * 0.031f,
        (float)(ax_pcg(seed + 59u) & 1023u) * 0.031f,
        (float)(ax_pcg(seed + 101u) & 1023u) * 0.031f
    );
    float3 p = pos * freq + off;

    if (pattern == 0) {
        // Soft Clouds: multi-octave FBM
        float n = ax_fbm3_s(p, 5);
        return smoothstep(0.18f, 0.82f, n);
    } else if (pattern == 1) {
        // Painterly Blots: Worley cells warped by low-freq FBM
        float3 warp = (float3)(
            mtlx_fractal3d_1(1.0f, 3, 2.0f, 0.5f, p * 0.65f, (int3)(0)),
            mtlx_fractal3d_1(1.0f, 3, 2.0f, 0.5f, p * 0.65f + (float3)(7.3f), (int3)(0)),
            mtlx_fractal3d_1(1.0f, 3, 2.0f, 0.5f, p * 0.65f + (float3)(13.1f), (int3)(0))
        );
        float c = clamp(mtlx_worleynoise3d_1(p * 0.85f + warp * 0.45f, 1.0f, (int3)(0)), 0.0f, 1.0f);
        return 1.0f - smoothstep(0.22f, 0.72f, c);
    } else if (pattern == 2) {
        // Dry Splatter / Speckle: two-scale cellular dots gated by macro FBM
        float macro = ax_fbm3_s(p * 0.55f, 3);
        float c1 = clamp(mtlx_worleynoise3d_1(p * 2.4f, 1.0f, (int3)(0)), 0.0f, 1.0f);
        float c2 = clamp(mtlx_worleynoise3d_1(p * 5.2f + (float3)(19.7f), 1.0f, (int3)(0)), 0.0f, 1.0f);
        float d1 = 1.0f - smoothstep(0.18f, 0.36f, c1);
        float d2 = 1.0f - smoothstep(0.14f, 0.30f, c2);
        return clamp(max(d1, d2 * 0.85f) * smoothstep(0.25f, 0.75f, macro), 0.0f, 1.0f);
    } else if (pattern == 3) {
        // Canvas Weave / Crosshatch: triplanar woven linen threads + organic breakup
        float3 w = fabs(N);
        w = w * w;
        w /= max(w.x + w.y + w.z, 1e-5f);
        float3 q = p * 5.5f;
        float wx = 0.5f + 0.5f * sin(q.y * AX_TAU) * sin(q.z * AX_TAU);
        float wy = 0.5f + 0.5f * sin(q.x * AX_TAU) * sin(q.z * AX_TAU);
        float wz = 0.5f + 0.5f * sin(q.x * AX_TAU) * sin(q.y * AX_TAU);
        float weave = wx * w.x + wy * w.y + wz * w.z;
        float breakup = ax_fbm3_s(p * 0.8f, 3);
        return clamp(weave * mix(0.45f, 1.0f, breakup), 0.0f, 1.0f);
    } else if (pattern == 4) {
        // Vertical Wash / Streaks: compressed along world up
        float3 q = p - up * dot(p, up) * 0.78f;
        float n = mtlx_fractal3d_1(1.0f, 4, 2.0f, 0.55f, q * 1.4f, (int3)(0));
        return smoothstep(-0.15f, 0.45f, n);
    } else {
        // Fine Scratches: multi-angle sharp noise ridges projected on dominant axis
        float3 a = fabs(N);
        float3 f = a.z >= a.x && a.z >= a.y ? p
            : (a.y >= a.x ? (float3)(p.x, p.z, p.y) : (float3)(p.z, p.y, p.x));
        float m = 0.0f;
        for (int i = 0; i < 3; ++i) {
            float ang = 0.40f + 1.05f * (float)i;
            float along = f.x * cos(ang) + f.y * sin(ang);
            float across = f.y * cos(ang) - f.x * sin(ang);
            float3 q = (float3)(along * 0.35f, across * 4.5f, f.z * 1.8f + 9.3f * (float)i);
            float ridge = 1.0f - fabs(mtlx_fractal3d_1(1.0f, 1, 2.0f, 0.5f, q, (int3)(0)));
            float line = smoothstep(0.86f, 0.97f, ridge);
            float gate = mtlx_fractal3d_1(1.0f, 1, 2.0f, 0.5f, p * 1.3f + (float3)(4.7f * (float)i), (int3)(0));
            m = max(m, line * smoothstep(-0.1f, 0.35f, gate));
        }
        return clamp(m, 0.0f, 1.0f);
    }
}

#endif

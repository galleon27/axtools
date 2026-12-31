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

// --- Structure Tensor, Hashing & Noise --------------------------------------

static inline float ax_guide_luma(float3 c, float4 r, float rim_weight)
{
    return ax_luma(c) + rim_weight * (r.x - r.y - 0.5f * r.z);
}

static inline float4 ax_structure_tensor_solve(float jxx, float jxy, float jyy,
                                               float wsum, float l0)
{
    if (wsum > 1e-5f) {
        jxx /= wsum;
        jxy /= wsum;
        jyy /= wsum;
    }

    float diff = jxx - jyy;
    float tmp = sqrt(max(diff * diff + 4.0f * jxy * jxy, 0.0f));
    float l1 = 0.5f * (jxx + jyy + tmp);
    float l2 = 0.5f * (jxx + jyy - tmp);
    float aniso = (l1 - l2) / max(l1 + l2, 1e-6f);

    float2 gvec = (jxx >= jyy) ? (float2)(l1 - jyy, jxy) : (float2)(jxy, l1 - jxx);
    float glen = length(gvec);
    float2 tang = glen > 1e-6f ? (float2)(-gvec.y / glen, gvec.x / glen)
                               : (float2)(1.0f, 0.0f);
    return (float4)(tang.x, tang.y, clamp(aniso, 0.0f, 1.0f), l0);
}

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

static inline float ax_fbm3_s(float3 p, int octaves)
{
    float n = mtlx_fractal3d_1(1.0f, octaves, 2.0f, 0.55f, p, (int3)(0));
    return clamp(0.5f + 0.6f * n, 0.0f, 1.0f);
}

// 2D non-uniform cell search reach for independent (sx, sy) stroke sizes.
// Stroke centers stay 0.15 cells inside their cell; 1.15 is the stamp cutoff.
static inline int ax_stroke_reach_2d(float sx, float sy, float scale_rand)
{
    float sc = 1.10f * mix(1.0f, 1.25f, clamp(scale_rand, 0.0f, 1.0f));
    float rx = max(sc * clamp(sx, 0.1f, 4.0f), 0.15f);
    float ry = max(sc * clamp(sy, 0.1f, 4.0f), 0.15f);
    return clamp((int)ceil(1.15f * sqrt(rx * rx + ry * ry) - 0.15f), 1, 6);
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

// --- 3D Procedural Grunge Patterns (Colorize) --------------------------------

// Seamless 3D grunge evaluator in [0, 1] for Colorize Grunge Variation:
//   0 = Canvas Weave / Crosshatch
//   1 = Vertical Wash / Streaks
//   2 = Fine Scratches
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
    } else if (pattern == 1) {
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

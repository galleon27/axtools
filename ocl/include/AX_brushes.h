// Procedural organic brush stroke synthesizer for AX Brushes & AX Stylization COPs.
// Provides 25 single-stroke archetypes and 8 multi-variant brush families (4 variants
// each) with alpha, impasto height relief, and perimeter pigment pooling.
// Designed for pre-synthesized GPU brush atlases (no external bitmaps required).
#ifndef AX_BRUSHES_H
#define AX_BRUSHES_H

#define AX_B_PI  3.14159265f
#define AX_B_TAU 6.28318531f

typedef struct {
    float alpha;      // [0, 1] brush mask coverage
    float height;     // [0, 1] impasto paint relief, 0.5 neutral
    float edge_pool;  // [0, 1] perimeter pigment buildup (watercolor / gouache)
} AxBrushSample;

// --- Deterministic 2D Hashing, Value Noise & FBM -----------------------------

static inline uint ax_b_pcg(uint v)
{
    uint state = v * 747796405u + 2891336453u;
    uint word = ((state >> ((state >> 28u) + 4u)) ^ state) * 277803737u;
    return (word >> 22u) ^ word;
}

static inline float ax_b_hash21(int2 p, uint seed)
{
    uint h = ax_b_pcg((uint)p.x ^ ax_b_pcg((uint)p.y ^ ax_b_pcg(seed)));
    return (float)h * (1.0f / 4294967295.0f);
}

static inline float ax_b_hash11(int p, uint seed)
{
    uint h = ax_b_pcg((uint)p ^ ax_b_pcg(seed));
    return (float)h * (1.0f / 4294967295.0f);
}

static inline float ax_b_vnoise2(float2 p, uint seed)
{
    float2 fl = floor(p);
    int2 i = convert_int2(fl);
    float2 f = p - fl;
    float2 u = f * f * (3.0f - 2.0f * f);
    float a = ax_b_hash21(i, seed);
    float b = ax_b_hash21(i + (int2)(1, 0), seed);
    float c = ax_b_hash21(i + (int2)(0, 1), seed);
    float d = ax_b_hash21(i + (int2)(1, 1), seed);
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

static inline float ax_b_fbm2(float2 p, int octaves, uint seed)
{
    float sum = 0.0f;
    float amp = 0.5f;
    float norm = 0.0f;
    float2 q = p;
    for (int i = 0; i < octaves; ++i) {
        sum += amp * ax_b_vnoise2(q, seed + (uint)i * 7919u);
        norm += amp;
        // Slight irrational rotation per octave breaks axial alignment.
        q = (float2)(q.x * 1.62f - q.y * 1.18f, q.x * 1.18f + q.y * 1.62f) + (float2)(13.7f, 29.3f);
        amp *= 0.52f;
    }
    return sum / max(norm, 1e-5f);
}

// 1D smooth value noise along brush width for realistic non-periodic bristle hairs.
static inline float ax_b_bristle1d(float x, uint seed)
{
    float fl = floor(x);
    int i = (int)fl;
    float f = x - fl;
    float u = f * f * (3.0f - 2.0f * f);
    return mix(ax_b_hash11(i, seed), ax_b_hash11(i + 1, seed), u);
}

// Multi-scale combed bristle hair pattern running along q.x across q.y.
static inline float ax_b_bristle_field(float2 q, float freq, uint seed)
{
    float drift = (ax_b_vnoise2((float2)(q.x * 2.2f, q.y * 2.5f), seed + 31u) - 0.5f) * 0.16f;
    float y = (q.y + drift) * freq;
    float fine = ax_b_bristle1d(y * 2.6f, seed + 101u);
    float mid  = ax_b_bristle1d(y * 1.1f, seed + 211u);
    float coarse = ax_b_bristle1d(y * 0.45f, seed + 307u);
    float along = ax_b_vnoise2((float2)(q.x * 3.5f, y * 0.55f), seed + 409u);
    return clamp(0.45f * fine + 0.35f * mid + 0.20f * coarse + (along - 0.5f) * 0.25f, 0.0f, 1.0f);
}

static inline float2 ax_b_rot2(float2 p, float ang)
{
    float c = cos(ang), s = sin(ang);
    return (float2)(c * p.x - s * p.y, s * p.x + c * p.y);
}

// Returns (distance_to_segment, param_t_along_segment [0..1]).
static inline float2 ax_b_sd_segment(float2 p, float2 a, float2 b)
{
    float2 pa = p - a;
    float2 ba = b - a;
    float denom = max(dot(ba, ba), 1e-8f);
    float t = clamp(dot(pa, ba) / denom, 0.0f, 1.0f);
    return (float2)(length(pa - ba * t), t);
}

// Smooth tile-edge guard so no brush ever clips abruptly at UV 0 or 1.
static inline float ax_b_tile_guard(float2 q)
{
    float m = max(fabs(q.x), fabs(q.y));
    return 1.0f - smoothstep(0.90f, 0.99f, m);
}

// Helper for a rich painterly horizontal stroke with curved spine, tapered ends,
// dry trailing bristles, and optional paint-bead edge ridges.
static inline AxBrushSample ax_b_painterly_strip(
    float2 q, float half_len, float half_w, float curve_amp,
    float dry_tail, float dry_body, float tooth, float beads,
    float bristle_detail, float roughness_edge, uint seed)
{
    AxBrushSample s;
    float warp_x = (ax_b_fbm2(q * 3.2f + (float2)(1.7f, 4.1f), 3, seed + 11u) - 0.5f) * 0.16f * roughness_edge;
    float warp_y = (ax_b_fbm2(q * 3.5f + (float2)(7.3f, 2.9f), 3, seed + 23u) - 0.5f) * 0.14f * roughness_edge;
    float2 p = q + (float2)(warp_x, warp_y);

    // Curved spine centerline along x
    float spine_y = curve_amp * (1.0f - (p.x / max(half_len, 0.1f)) * (p.x / max(half_len, 0.1f)));
    float dy = p.y - spine_y;
    float tx = clamp((p.x + half_len) / max(2.0f * half_len, 0.1f), 0.0f, 1.0f);

    // Asymmetric width: square/rounded loaded brush head tapering gently toward trailing tail
    float head_round = sqrt(clamp(1.0f - pow(max(0.06f - tx, 0.0f) / 0.06f, 2.0f), 0.0f, 1.0f));
    float w_profile = mix(0.88f, 1.0f, head_round)
                    * mix(1.0f, 1.0f - 0.42f * dry_tail, smoothstep(0.55f, 1.0f, tx));
    float edge_jag = (ax_b_fbm2((float2)(p.x * 7.5f, dy * 5.0f), 4, seed + 47u) - 0.5f) * 0.14f * roughness_edge;
    // Subtle rounded paint beads pushed off the sides of a knife or loaded flat brush
    float bead_n = ax_b_vnoise2((float2)(p.x * 16.0f, sign(dy) * 3.1f), seed + 61u);
    float bead_lobe = beads * 0.055f * smoothstep(0.45f, 0.88f, bead_n) * (1.0f - smoothstep(0.65f, 0.95f, tx));
    float local_w = max(half_w * w_profile + edge_jag + bead_lobe, 0.025f);

    float dist_y = fabs(dy) - local_w;
    float dist_x = fabs(p.x) - half_len;

    // Bristle comb along stroke length
    float bristle = ax_b_bristle_field((float2)(p.x, dy / max(half_w, 0.1f)), 16.0f, seed + 83u);
    float fine_b  = ax_b_bristle_field((float2)(p.x, dy / max(half_w, 0.1f)), 34.0f, seed + 127u);

    // Split feathery bristle tail at trailing end (tx > 0.52) and subtle head tooth
    float tail_fray = (bristle - 0.42f) * (0.34f + 0.48f * dry_tail) * smoothstep(0.48f, 0.98f, tx);
    float head_fray = (bristle - 0.50f) * 0.08f * (1.0f - smoothstep(0.0f, 0.18f, tx));
    float2 box_d = (float2)(dist_x - tail_fray - head_fray, dist_y);
    float sdf = length(max(box_d, (float2)(0.0f))) + min(max(box_d.x, box_d.y), 0.0f);

    float aa = mix(0.055f, 0.022f, clamp(1.0f - dry_tail * 0.5f, 0.0f, 1.0f));
    float env = 1.0f - smoothstep(-aa, aa, sdf);

    // Dry-brush interior gaps (canvas tooth + broken bristle ribbons)
    float canvas = ax_b_fbm2(q * (float2)(14.0f, 22.0f), 4, seed + 157u);
    float dry_streak = smoothstep(0.18f + 0.45f * dry_body, 0.65f + 0.25f * dry_body,
                                  mix(bristle, fine_b, 0.45f));
    float dry_mask = mix(1.0f, dry_streak, clamp(dry_body + dry_tail * smoothstep(0.42f, 0.96f, tx), 0.0f, 1.0f));
    float tooth_mask = mix(1.0f, smoothstep(0.22f, 0.72f, canvas), tooth * (0.35f + 0.65f * smoothstep(0.55f, 1.0f, fabs(dy) / max(local_w, 0.05f))));

    float a = env * dry_mask * tooth_mask;
    float edge_ridge = exp(-pow(fabs(dy) / max(local_w, 0.05f) - 0.86f, 2.0f) / 0.025f);
    float lead_ridge = exp(-pow(tx - 0.08f, 2.0f) / 0.012f);
    float h = 0.5f + a * (
        0.16f * bristle_detail * (fine_b - 0.45f)
        + 0.24f * beads * max(edge_ridge, lead_ridge)
        + 0.10f * (1.0f - tx * 0.5f)
    );

    s.alpha = clamp(a, 0.0f, 1.0f);
    s.height = clamp(h, 0.0f, 1.0f);
    s.edge_pool = clamp(a * edge_ridge * 0.35f, 0.0f, 1.0f);
    return s;
}

// --- 25 Single-Stroke Archetypes (Substance Painter parity) ------------------
// brush_id in [0..24]:
//   0: Stain      1: Leak       2: Blend      3: Scribble   4: Cut
//   5: Gradient   6: Sharp      7: Oil        8: Strokes    9: Blur
//  10: Hatched   11: Soft      12: Charcoal  13: Cloudy    14: Smudge
//  15: Tornado   16: Patch     17: Wavy      18: Smear     19: Bumpy
//  20: Paint     21: Crossed   22: Droplet   23: Straight Lines  24: Straight Waves
static inline AxBrushSample ax_synth_single_brush(
    float2 q, int brush_id, float bristle_detail, float roughness_edge, uint seed)
{
    AxBrushSample s;
    s.alpha = 0.0f;
    s.height = 0.5f;
    s.edge_pool = 0.0f;

    float bd = clamp(bristle_detail, 0.0f, 1.0f);
    float re = clamp(roughness_edge, 0.0f, 1.0f);
    uint bs = seed + (uint)(brush_id + 1) * 19391u;

    if (brush_id == 0) {
        // 0: Stain — multi-lobed organic blotch with dark pigment rim & mottled wash
        float2 w = (float2)(
            ax_b_fbm2(q * 2.8f + (float2)(2.1f, 5.4f), 4, bs + 1u) - 0.5f,
            ax_b_fbm2(q * 2.8f + (float2)(8.3f, 1.9f), 4, bs + 2u) - 0.5f
        ) * (0.48f * (0.4f + 0.6f * re));
        float2 p = q + w;
        float ang = atan2(p.y, p.x);
        float lobes = 0.14f * sin(ang * 3.0f + 1.1f) + 0.09f * cos(ang * 5.0f - 0.7f);
        float r = length(p * (float2)(0.95f, 1.10f)) + lobes;
        float a = 1.0f - smoothstep(0.56f, 0.78f, r);
        float mottle = ax_b_fbm2(q * 5.5f, 4, bs + 3u);
        float rim = smoothstep(0.42f, 0.68f, r) * a;
        s.alpha = a * mix(0.58f, 1.0f, mix(mottle, 1.0f, rim * 0.65f));
        s.height = 0.5f + a * (0.08f * rim + 0.06f * (mottle - 0.5f));
        s.edge_pool = rim;
    } else if (brush_id == 1) {
        // 1: Leak — vertical tapering paint drip with swollen top and runny tail
        float2 w = (float2)(ax_b_fbm2(q * 4.5f, 3, bs + 5u) - 0.5f, 0.0f) * (0.22f * re);
        float2 p = q + w;
        float ty = clamp((0.82f - p.y) / 1.64f, 0.0f, 1.0f);
        float half_w = mix(0.38f, 0.04f, pow(ty, 0.75f)) + 0.08f * sin(ty * 19.0f + 0.8f);
        float run = 1.0f - smoothstep(half_w - 0.07f, half_w + 0.07f, fabs(p.x));
        float cap = smoothstep(-0.86f, -0.68f, p.y) * (1.0f - smoothstep(0.70f, 0.86f, p.y));
        float streak = ax_b_bristle_field((float2)(p.y, p.x * 2.2f), 14.0f, bs + 7u);
        float a = run * cap * mix(1.0f, 0.55f + 0.45f * streak, bd);
        s.alpha = a * mix(0.55f, 1.0f, 1.0f - 0.45f * ty);
        s.height = 0.5f + a * (0.16f * (1.0f - ty) + 0.10f * bd * (streak - 0.5f));
        s.edge_pool = a * smoothstep(0.55f, 0.95f, fabs(p.x) / max(half_w, 0.04f)) * 0.5f;
    } else if (brush_id == 2) {
        // 2: Blend — soft feathered wide painterly smear
        float2 w = (float2)(
            ax_b_fbm2(q * 2.6f, 3, bs + 11u) - 0.5f,
            ax_b_fbm2(q * 2.6f + (float2)(5.1f, 3.2f), 3, bs + 13u) - 0.5f
        ) * 0.25f * re;
        float2 p = (q + w) * (float2)(0.95f, 1.30f);
        float r2 = dot(p, p);
        float soft = exp(-r2 * 3.4f) * (1.0f - smoothstep(0.65f, 0.96f, sqrt(r2)));
        float grain = ax_b_fbm2(q * 7.0f, 3, bs + 17u);
        s.alpha = clamp(soft * mix(0.75f, 1.15f, grain), 0.0f, 1.0f);
        s.height = 0.5f + s.alpha * 0.10f;
    } else if (brush_id == 3) {
        // 3: Scribble — jagged diagonal back-and-forth bristle scratch
        float acc = 0.0f;
        float h_acc = 0.0f;
        float2 pts[6] = {
            (float2)(-0.70f,  0.62f),
            (float2)( 0.15f,  0.34f),
            (float2)(-0.56f,  0.08f),
            (float2)( 0.52f, -0.14f),
            (float2)(-0.34f, -0.44f),
            (float2)( 0.68f, -0.64f)
        };
        float b = ax_b_bristle_field(ax_b_rot2(q, 0.45f), 26.0f, bs + 19u);
        float jag = (ax_b_fbm2(q * 9.0f, 3, bs + 23u) - 0.5f) * 0.14f * re;
        for (int i = 0; i < 5; ++i) {
            float2 seg = ax_b_sd_segment(q + (float2)(jag, -jag * 0.6f), pts[i], pts[i + 1]);
            float rad = mix(0.11f, 0.06f, (float)i * 0.18f) * (0.75f + 0.5f * b);
            float sa = (1.0f - smoothstep(rad * 0.45f, rad * 1.45f, seg.x)) * mix(0.55f, 1.0f, b);
            acc = max(acc, sa);
            h_acc = max(h_acc, sa * (0.5f + 0.5f * b));
        }
        s.alpha = acc;
        s.height = 0.5f + h_acc * (0.20f + 0.15f * bd);
    } else if (brush_id == 4) {
        // 4: Cut — crisp chiseled angled blade/knife slice with dry-edge taper
        float2 p = ax_b_rot2(q, -0.22f);
        float shear = p.x + 0.22f * p.y;
        float2 d = fabs((float2)(shear, p.y)) - (float2)(0.78f, 0.25f);
        float sdf = length(max(d, (float2)(0.0f))) + min(max(d.x, d.y), 0.0f);
        float chip = (ax_b_fbm2(p * 11.0f, 3, bs + 29u) - 0.5f) * 0.06f * re;
        float stria = ax_b_bristle_field(p, 26.0f, bs + 31u);
        float tx = clamp((shear + 0.78f) / 1.56f, 0.0f, 1.0f);
        float dry_end = mix(1.0f, smoothstep(0.20f, 0.75f, stria), smoothstep(0.62f, 0.98f, tx));
        float a = (1.0f - smoothstep(-0.025f, 0.025f, sdf + chip)) * dry_end * mix(0.84f, 1.0f, stria);
        float edge = smoothstep(0.15f, 0.24f, fabs(p.y)) * a;
        s.alpha = a;
        s.height = 0.5f + a * (-0.05f + 0.34f * edge + 0.16f * bd * (stria - 0.5f));
    } else if (brush_id == 5) {
        // 5: Gradient — smooth directional fade stroke from dense head to wispy tail
        s = ax_b_painterly_strip(q, 0.80f, 0.34f, 0.06f, 0.45f, 0.05f, 0.15f, 0.08f, bd, re, bs + 37u);
        float ramp = smoothstep(0.86f, -0.68f, q.x);
        s.alpha *= ramp;
        s.height = 0.5f + (s.height - 0.5f) * ramp;
    } else if (brush_id == 6) {
        // 6: Sharp — curved calligraphic tapered flick/arc (like img_00 R0C3)
        float2 p = q;
        float arc_y = -0.35f * p.x * p.x + 0.22f * p.x + 0.12f;
        float dy = p.y - arc_y;
        float tx = clamp((p.x + 0.80f) / 1.60f, 0.0f, 1.0f);
        float taper = sin(tx * AX_B_PI);
        float half_w = 0.16f * pow(max(taper, 0.0f), 0.7f) + 0.02f * (1.0f - tx);
        float dist_x = fabs(p.x) - 0.80f;
        float bristle = ax_b_bristle_field((float2)(p.x, dy * 3.0f), 14.0f, bs + 41u);
        float a = (1.0f - smoothstep(half_w - 0.03f, half_w + 0.03f, fabs(dy)))
                * (1.0f - smoothstep(-0.04f, 0.04f, dist_x));
        s.alpha = a * mix(0.75f, 1.0f, bristle);
        s.height = 0.5f + a * (0.18f * taper + 0.12f * bd * (bristle - 0.5f));
    } else if (brush_id == 7) {
        // 7: Oil — plump loaded almond oil dab with impasto perimeter ridge & combed bristles
        float2 w = (float2)(
            ax_b_fbm2(q * 3.5f, 3, bs + 43u) - 0.5f,
            ax_b_fbm2(q * 3.5f + (float2)(4.2f, 7.1f), 3, bs + 47u) - 0.5f
        ) * 0.14f * re;
        float2 p = (q + w) * (float2)(1.0f, 1.25f);
        float r = length(p);
        float bristle = ax_b_bristle_field(p, 20.0f, bs + 53u);
        float a = 1.0f - smoothstep(0.68f, 0.80f, r + (bristle - 0.5f) * 0.09f * bd);
        float rim = exp(-pow(r - 0.66f, 2.0f) / 0.018f);
        float dome = clamp(1.0f - r * r, 0.0f, 1.0f);
        s.alpha = a * mix(0.84f, 1.0f, bristle);
        s.height = 0.5f + a * (0.14f * dome + 0.32f * rim + 0.18f * bd * (bristle - 0.5f));
    } else if (brush_id == 8) {
        // 8: Strokes — broad flat-brush acrylic sweep with rounded head & split tail
        s = ax_b_painterly_strip(q, 0.82f, 0.40f, 0.08f, 0.65f, 0.12f, 0.32f, 0.22f, bd, re, bs + 59u);
    } else if (brush_id == 9) {
        // 9: Blur — ultra-soft mottled airbrush cloud
        float2 w = (float2)(
            ax_b_fbm2(q * 2.2f, 3, bs + 61u) - 0.5f,
            ax_b_fbm2(q * 2.2f + (float2)(6.7f, 2.1f), 3, bs + 67u) - 0.5f
        ) * 0.35f * (0.4f + 0.6f * re);
        float r = length((q + w) * (float2)(0.92f, 1.22f));
        float cloud = ax_b_fbm2(q * 4.0f, 4, bs + 71u);
        float a = (1.0f - smoothstep(0.18f, 0.88f, r)) * mix(0.65f, 1.0f, cloud);
        s.alpha = a;
        s.height = 0.5f + a * 0.06f;
    } else if (brush_id == 10) {
        // 10: Hatched — angled parallel dry-bristle hatch block (like img_00 R3C3)
        float2 p = ax_b_rot2(q, 0.52f);
        float env = (1.0f - smoothstep(0.55f, 0.80f, fabs(p.x)))
                  * (1.0f - smoothstep(0.42f, 0.64f, fabs(p.y)));
        float hatch = ax_b_bristle_field(p * (float2)(0.8f, 1.6f), 11.0f, bs + 73u);
        float fine = ax_b_bristle_field(p, 28.0f, bs + 79u);
        float breaks = ax_b_fbm2(p * (float2)(4.5f, 11.0f), 3, bs + 83u);
        float a = env * smoothstep(0.22f, 0.72f, hatch * 0.65f + breaks * 0.35f) * mix(0.6f, 1.0f, fine);
        s.alpha = a;
        s.height = 0.5f + a * (0.22f * bd * (hatch - 0.35f));
    } else if (brush_id == 11) {
        // 11: Soft — cottony rounded pad with gentle paper-grain edge
        float2 w = (float2)(
            ax_b_fbm2(q * 3.0f, 3, bs + 89u) - 0.5f,
            ax_b_fbm2(q * 3.0f + (float2)(9.1f, 3.3f), 3, bs + 97u) - 0.5f
        ) * 0.22f * re;
        float2 p = q + w;
        float d = min(length(p - (float2)(-0.22f, -0.04f)) - 0.44f,
                  min(length(p - (float2)( 0.22f,  0.02f)) - 0.42f,
                      length(p - (float2)( 0.00f,  0.14f)) - 0.40f));
        float tooth = ax_b_fbm2(q * 12.0f, 3, bs + 101u);
        float a = (1.0f - smoothstep(-0.14f, 0.16f, d)) * mix(0.78f, 1.0f, tooth);
        s.alpha = a;
        s.height = 0.5f + a * 0.10f;
        s.edge_pool = a * smoothstep(-0.10f, 0.10f, d) * 0.30f;
    } else if (brush_id == 12) {
        // 12: Charcoal — gritty dry-tooth chalky stroke with heavy canvas grain
        s = ax_b_painterly_strip(q, 0.78f, 0.36f, 0.04f, 0.55f, 0.45f, 0.85f, 0.05f, bd, re, bs + 103u);
        float grit = ax_b_fbm2(q * 24.0f, 4, bs + 107u);
        s.alpha *= smoothstep(0.18f, 0.76f, grit);
        s.height = 0.5f + s.alpha * (0.24f * (grit - 0.4f));
    } else if (brush_id == 13) {
        // 13: Cloudy — puffy multi-lobed cumulus dab with internal mottling (img_00 R2C1)
        float2 w = (float2)(
            ax_b_fbm2(q * 3.8f, 4, bs + 109u) - 0.5f,
            ax_b_fbm2(q * 3.8f + (float2)(4.5f, 8.2f), 4, bs + 113u) - 0.5f
        ) * (0.34f * (0.45f + 0.55f * re));
        float2 p = q + w;
        float d = length(p - (float2)(-0.34f, -0.10f)) - 0.32f;
        d = min(d, length(p - (float2)( 0.34f, -0.08f)) - 0.30f);
        d = min(d, length(p - (float2)( 0.00f,  0.14f)) - 0.38f);
        d = min(d, length(p - (float2)(-0.16f,  0.04f)) - 0.34f);
        d = min(d, length(p - (float2)( 0.20f,  0.06f)) - 0.32f);
        float puffy = ax_b_fbm2(q * 6.5f, 4, bs + 127u);
        float a = (1.0f - smoothstep(-0.08f, 0.14f, d)) * mix(0.62f, 1.0f, smoothstep(0.20f, 0.80f, puffy));
        s.alpha = a;
        s.height = 0.5f + a * (0.14f * puffy);
        s.edge_pool = a * smoothstep(-0.06f, 0.10f, d) * 0.45f;
    } else if (brush_id == 14) {
        // 14: Smudge — 5 stacked loose overlapping soft painterly strokes (img_00 R0C2 / R4C0)
        float acc = 0.0f;
        float h_acc = 0.5f;
        for (int i = 0; i < 5; ++i) {
            float fi = (float)i;
            float yc = mix(-0.56f, 0.56f, fi / 4.0f);
            float xc = ((i & 1) ? 0.12f : -0.10f) + (ax_b_hash11(i + 17, bs) - 0.5f) * 0.12f;
            float2 lp = ax_b_rot2(q - (float2)(xc, yc), 0.22f + ((i & 1) ? 0.10f : -0.08f));
            float len = 0.56f - 0.07f * fabs(fi - 2.0f);
            float2 seg = ax_b_sd_segment(lp, (float2)(-len, 0.0f), (float2)(len, 0.0f));
            float b = ax_b_bristle_field(lp, 20.0f, bs + 131u + (uint)i * 23u);
            float n = ax_b_fbm2(lp * 6.5f + (float2)(fi * 3.1f), 3, bs + 133u + (uint)i * 19u);
            float rad = 0.13f * (0.75f + 0.50f * sin(seg.y * AX_B_PI));
            float sa = (1.0f - smoothstep(rad * 0.35f, rad * 1.45f, seg.x + (n - 0.5f) * 0.07f * re))
                     * mix(0.45f, 1.0f, ax_b_hash11(i, bs + 137u))
                     * mix(0.68f, 1.0f, mix(b, n, 0.5f));
            acc = clamp(acc + sa * (1.0f - 0.55f * acc), 0.0f, 1.0f);
            h_acc = mix(h_acc, 0.5f + 0.20f * (0.5f + 0.5f * b), sa);
        }
        s.alpha = acc;
        s.height = h_acc;
    } else if (brush_id == 15) {
        // 15: Tornado — vertical tapering zigzag cone (img_00 R1C1 / R0C0)
        float ty = clamp((0.82f - q.y) / 1.64f, 0.0f, 1.0f);
        float zig = sin(ty * 24.0f) * mix(0.18f, 0.04f, ty);
        float half_w = mix(0.36f, 0.05f, ty);
        float2 w = (float2)(ax_b_fbm2(q * 6.0f, 3, bs + 139u) - 0.5f, 0.0f) * 0.10f * re;
        float dx = fabs(q.x + w.x - zig) - half_w;
        float cap = smoothstep(-0.84f, -0.72f, q.y) * (1.0f - smoothstep(0.72f, 0.84f, q.y));
        float wave_bar = 0.55f + 0.45f * sin(ty * 34.0f + q.x * 5.0f);
        float a = (1.0f - smoothstep(-0.04f, 0.08f, dx)) * cap * mix(0.70f, 1.0f, wave_bar);
        s.alpha = a;
        s.height = 0.5f + a * (0.18f * wave_bar);
    } else if (brush_id == 16) {
        // 16: Patch — irregular ragged horizontal dry-paint patch (img_00 R1C2)
        float2 w = (float2)(
            ax_b_fbm2(q * 4.2f, 4, bs + 149u) - 0.5f,
            ax_b_fbm2(q * 4.2f + (float2)(5.3f, 2.7f), 4, bs + 151u) - 0.5f
        ) * 0.30f * (0.4f + 0.6f * re);
        float2 p = q + w;
        float2 d = fabs(p) - (float2)(0.64f, 0.24f);
        float sdf = length(max(d, (float2)(0.0f))) + min(max(d.x, d.y), 0.0f);
        float tex = ax_b_fbm2(q * 11.0f, 4, bs + 157u);
        float a = (1.0f - smoothstep(-0.06f, 0.10f, sdf + (tex - 0.5f) * 0.14f)) * mix(0.55f, 1.0f, tex);
        s.alpha = a;
        s.height = 0.5f + a * (0.20f * (tex - 0.35f));
    } else if (brush_id == 17) {
        // 17: Wavy — broad curved S-wave brushstroke with flow grooves (img_00 R3C1)
        float wave = 0.22f * sin(q.x * 3.1f + 0.5f);
        float2 p = (float2)(q.x, q.y - wave);
        s = ax_b_painterly_strip(p, 0.78f, 0.32f, 0.0f, 0.55f, 0.10f, 0.20f, 0.14f, bd, re, bs + 163u);
    } else if (brush_id == 18) {
        // 18: Smear — bold crescent curved swoosh with split bristle tail (img_00 R1C4)
        float2 c = q - (float2)(0.06f, 0.38f);
        float rad = length(c);
        float ang = atan2(c.y, c.x);  // swoosh sits along bottom arc [-2.6 .. -0.5]
        float t = clamp((ang + 2.65f) / 2.15f, 0.0f, 1.0f);
        float in_arc = smoothstep(-2.72f, -2.50f, ang) * (1.0f - smoothstep(-0.72f, -0.42f, ang));
        float thick = 0.24f * sin(t * AX_B_PI) + 0.04f;
        float bristle = ax_b_bristle_field((float2)(t * 1.4f, (rad - 0.72f) * 3.5f), 18.0f, bs + 167u);
        float tail_fray = (bristle - 0.45f) * 0.28f * smoothstep(0.55f, 1.0f, t);
        float a = (1.0f - smoothstep(thick - 0.04f, thick + 0.05f, fabs(rad - 0.72f) - tail_fray * 0.3f))
                * in_arc * mix(0.75f, 1.0f, bristle);
        s.alpha = a;
        s.height = 0.5f + a * (0.20f * sin(t * AX_B_PI) + 0.16f * bd * (bristle - 0.5f));
    } else if (brush_id == 19) {
        // 19: Bumpy — pebbled impasto dab with strong localized relief peaks
        float2 w = (float2)(ax_b_fbm2(q * 4.5f, 3, bs + 173u) - 0.5f,
                            ax_b_fbm2(q * 4.5f + (float2)(3.9f, 6.2f), 3, bs + 179u) - 0.5f) * 0.20f * re;
        float r = length((q + w) * (float2)(1.0f, 1.15f));
        float bumps = ax_b_fbm2(q * 11.0f, 4, bs + 181u);
        float peaks = smoothstep(0.35f, 0.78f, bumps);
        float a = (1.0f - smoothstep(0.62f, 0.80f, r)) * mix(0.70f, 1.0f, bumps);
        s.alpha = a;
        s.height = 0.5f + a * (0.42f * (peaks - 0.25f));
    } else if (brush_id == 20) {
        // 20: Paint — wide oval loaded-brush dab with diagonal combed bristles (img_00 R4C4)
        float2 p = ax_b_rot2(q, 0.62f);
        float2 w = (float2)(ax_b_fbm2(p * 4.0f, 3, bs + 191u) - 0.5f,
                            ax_b_fbm2(p * 4.0f + (float2)(2.3f, 7.7f), 3, bs + 193u) - 0.5f) * 0.12f * re;
        float2 pp = (p + w) * (float2)(1.05f, 1.48f);
        float r = length(pp);
        float bristle = ax_b_bristle_field(p, 26.0f, bs + 197u);
        float a = (1.0f - smoothstep(0.68f, 0.82f, r + (bristle - 0.5f) * 0.12f * bd))
                * mix(0.72f, 1.0f, smoothstep(0.15f, 0.70f, bristle));
        s.alpha = a;
        s.height = 0.5f + a * (0.24f * bd * (bristle - 0.4f) + 0.14f * (1.0f - r));
    } else if (brush_id == 21) {
        // 21: Crossed — two broad dry-bristle strokes intersecting at ~55 deg
        AxBrushSample a1 = ax_b_painterly_strip(ax_b_rot2(q,  0.48f), 0.76f, 0.24f, 0.04f, 0.55f, 0.25f, 0.30f, 0.12f, bd, re, bs + 199u);
        AxBrushSample a2 = ax_b_painterly_strip(ax_b_rot2(q, -0.52f), 0.74f, 0.22f, -0.04f, 0.55f, 0.25f, 0.30f, 0.12f, bd, re, bs + 211u);
        s.alpha = clamp(a1.alpha + a2.alpha * (1.0f - 0.45f * a1.alpha), 0.0f, 1.0f);
        s.height = clamp(mix(a1.height, a2.height, a2.alpha) + 0.10f * a1.alpha * a2.alpha, 0.0f, 1.0f);
        s.edge_pool = max(a1.edge_pool, a2.edge_pool);
    } else if (brush_id == 22) {
        // 22: Droplet — circular swirled paint drop with hollow shaded center (img_00 R4C3)
        float2 w = (float2)(ax_b_fbm2(q * 3.6f, 3, bs + 223u) - 0.5f,
                            ax_b_fbm2(q * 3.6f + (float2)(7.1f, 4.4f), 3, bs + 227u) - 0.5f) * 0.16f * re;
        float2 p = q + w;
        float r = length(p);
        float ang = atan2(p.y, p.x);
        float outer = 1.0f - smoothstep(0.68f, 0.84f, r + 0.06f * sin(ang * 2.0f + 0.6f));
        float notch = smoothstep(0.18f, 0.48f, fabs(ang - 1.1f)) + (1.0f - smoothstep(0.32f, 0.55f, r));
        float swirl = 0.5f + 0.5f * sin(r * 14.0f - ang * 2.0f);
        float rim = smoothstep(0.32f, 0.70f, r);
        float a = outer * clamp(notch, 0.0f, 1.0f) * mix(0.45f, 1.0f, max(rim, swirl * 0.65f));
        s.alpha = a;
        s.height = 0.5f + a * (0.28f * rim + 0.10f * (swirl - 0.5f));
        s.edge_pool = a * rim * 0.55f;
    } else if (brush_id == 23) {
        // 23: Straight Lines — 7 stacked parallel horizontal brush bars (img_00 R4C2)
        float env_x = 1.0f - smoothstep(0.64f, 0.82f, fabs(q.x));
        float env_y = 1.0f - smoothstep(0.70f, 0.86f, fabs(q.y));
        float y_scaled = (q.y + 0.82f) * (7.0f / 1.64f);
        int row = clamp((int)floor(y_scaled), 0, 6);
        float fy = y_scaled - floor(y_scaled) - 0.5f;
        float row_op = mix(0.38f, 1.0f, ax_b_hash11(row, bs + 229u));
        float bar = 1.0f - smoothstep(0.28f, 0.46f, fabs(fy));
        float bristle = ax_b_bristle_field(q, 24.0f, bs + 233u);
        float a = env_x * env_y * bar * row_op * mix(0.82f, 1.0f, bristle);
        s.alpha = a;
        s.height = 0.5f + a * (0.18f * (1.0f - fabs(fy) * 2.0f) + 0.10f * bd * (bristle - 0.5f));
    } else {
        // 24: Straight Waves — 7 stacked parallel sinusoidal wave bands (img_00 R4C1)
        float wave = 0.09f * sin(q.x * 4.2f + 0.6f);
        float qy = q.y - wave;
        float env_x = 1.0f - smoothstep(0.64f, 0.82f, fabs(q.x));
        float env_y = 1.0f - smoothstep(0.68f, 0.84f, fabs(qy));
        float y_scaled = (qy + 0.80f) * (7.0f / 1.60f);
        int row = clamp((int)floor(y_scaled), 0, 6);
        float fy = y_scaled - floor(y_scaled) - 0.5f;
        float row_op = mix(0.42f, 1.0f, ax_b_hash11(row, bs + 239u));
        float bar = 1.0f - smoothstep(0.26f, 0.45f, fabs(fy));
        float bristle = ax_b_bristle_field((float2)(q.x, qy), 22.0f, bs + 241u);
        float a = env_x * env_y * bar * row_op * mix(0.82f, 1.0f, bristle);
        s.alpha = a;
        s.height = 0.5f + a * (0.18f * (1.0f - fabs(fy) * 2.0f) + 0.10f * bd * (bristle - 0.5f));
    }

    float g = ax_b_tile_guard(q);
    s.alpha = clamp(s.alpha * g, 0.0f, 1.0f);
    s.height = mix(0.5f, clamp(s.height, 0.0f, 1.0f), g);
    s.edge_pool = clamp(s.edge_pool * g, 0.0f, 1.0f);
    return s;
}

// --- 8 Multi-Stroke Families (4 distinct variants per family) ----------------
// family_id in [0..7]:
//   0: Waves     1: Spots      2: Clouds    3: Stripes
//   4: Strokes   5: Splatters  6: Smudges   7: Knife
static inline AxBrushSample ax_synth_multi_brush(
    float2 q, int family_id, int variant, float bristle_detail, float roughness_edge, uint seed)
{
    int v = variant & 3;
    float bd = clamp(bristle_detail, 0.0f, 1.0f);
    float re = clamp(roughness_edge, 0.0f, 1.0f);
    uint fs = seed + (uint)(family_id + 1) * 3571u + (uint)v * 9973u;
    AxBrushSample s;

    if (family_id == 0) {
        // 0: Waves
        const int map[4] = { 17, 24, 18, 15 };
        s = ax_synth_single_brush(q, map[v], bd, re, fs);
    } else if (family_id == 1) {
        // 1: Spots
        const int map[4] = { 0, 22, 16, 19 };
        s = ax_synth_single_brush(q, map[v], bd, re, fs);
    } else if (family_id == 2) {
        // 2: Clouds
        const int map[4] = { 13, 9, 11, 2 };
        s = ax_synth_single_brush(q, map[v], bd, re, fs);
    } else if (family_id == 3) {
        // 3: Stripes — 4 long streaky horizontal dry-bristle bands (modeled on SP img_04/05)
        if (v == 0) {
            // Thin broken dry bristle line
            s = ax_b_painterly_strip(q, 0.86f, 0.14f, 0.04f, 0.70f, 0.50f, 0.45f, 0.06f, bd, re, fs + 1u);
        } else if (v == 1) {
            // Spongy rough dry canvas band
            s = ax_b_painterly_strip(q, 0.84f, 0.24f, -0.03f, 0.65f, 0.35f, 0.80f, 0.10f, bd, re, fs + 2u);
        } else if (v == 2) {
            // Thick teardrop drag tapering to fine hairs
            s = ax_b_painterly_strip((float2)(-q.x, q.y), 0.82f, 0.28f, 0.08f, 0.85f, 0.18f, 0.30f, 0.20f, bd, re, fs + 3u);
        } else {
            // Parallel dry ribbons with heavy bristle splits
            s = ax_b_painterly_strip(q, 0.85f, 0.20f, 0.02f, 0.80f, 0.62f, 0.55f, 0.08f, bd, re, fs + 4u);
        }
        float g = ax_b_tile_guard(q);
        s.alpha *= g;
        s.height = mix(0.5f, s.height, g);
    } else if (family_id == 4) {
        // 4: Strokes — 4 painterly acrylic/oil sweeps (modeled on SP img_02/03)
        if (v == 0) {
            // Gently arched tapered acrylic sweep
            s = ax_b_painterly_strip(q, 0.84f, 0.30f, 0.14f, 0.72f, 0.10f, 0.22f, 0.18f, bd, re, fs + 11u);
        } else if (v == 1) {
            // Broad rough canvas-tooth flat brush
            s = ax_b_painterly_strip(q, 0.80f, 0.44f, -0.05f, 0.60f, 0.15f, 0.48f, 0.14f, bd, re, fs + 12u);
        } else if (v == 2) {
            // Loaded oil dab
            s = ax_synth_single_brush(q, 7, bd, re, fs + 13u);
            return s;
        } else {
            // Feathered flat bristle sweep
            s = ax_b_painterly_strip(q, 0.82f, 0.34f, 0.06f, 0.80f, 0.24f, 0.35f, 0.22f, bd, re, fs + 14u);
        }
        float g = ax_b_tile_guard(q);
        s.alpha *= g;
        s.height = mix(0.5f, s.height, g);
    } else if (family_id == 5) {
        // 5: Splatters — jagged dry scribble, choppy fan burst with flecks, crossed, charcoal
        if (v == 0) {
            s = ax_synth_single_brush(q, 3, bd, re, fs + 21u);
        } else if (v == 1) {
            // Choppy brush fan + detached FBM paint flecks
            s = ax_b_painterly_strip(ax_b_rot2(q, 0.18f), 0.66f, 0.34f, 0.05f, 0.85f, 0.48f, 0.60f, 0.10f, bd, re, fs + 22u);
            float r = length(q);
            float fleck_n = ax_b_fbm2(q * 19.0f, 3, fs + 23u);
            float flecks = smoothstep(0.74f, 0.86f, fleck_n) * (1.0f - smoothstep(0.55f, 0.90f, r));
            s.alpha = clamp(max(s.alpha, flecks), 0.0f, 1.0f);
            s.height = max(s.height, 0.5f + 0.16f * flecks);
            float g = ax_b_tile_guard(q);
            s.alpha *= g;
            s.height = mix(0.5f, s.height, g);
        } else if (v == 2) {
            s = ax_synth_single_brush(q, 21, bd, re, fs + 24u);
        } else {
            s = ax_synth_single_brush(q, 12, bd, re, fs + 25u);
        }
    } else if (family_id == 6) {
        // 6: Smudges — stacked smears, gradient wipe, vertical leak, hatched smudge
        const int map[4] = { 14, 5, 1, 10 };
        s = ax_synth_single_brush(q, map[v], bd, re, fs);
    } else {
        // 7: Knife — 4 distinct smooth-bodied impasto palette-knife strokes with crisp leading scrape
        // and clean painterly fill (modeled on Substance Painter's Knife / Flat Shaded stroke look).
        float tilt = (v == 0 ? 0.0f : (v == 1 ? 0.06f : (v == 2 ? -0.07f : 0.03f)));
        float hw = (v == 0 ? 0.34f : (v == 1 ? 0.40f : (v == 2 ? 0.28f : 0.36f)));
        float dry_t = (v == 0 ? 0.48f : (v == 1 ? 0.38f : (v == 2 ? 0.58f : 0.44f)));
        s = ax_b_painterly_strip(ax_b_rot2(q, tilt), 0.86f, hw, 0.015f * (float)(v - 1),
                                 dry_t, 0.02f, 0.10f, 0.55f, bd * 0.7f, re * 0.65f, fs + 31u);
        float g = ax_b_tile_guard(q);
        s.alpha *= g;
        s.height = mix(0.5f, s.height, g);
    }

    return s;
}

// Applies final edge hardness shaping to a synthesized brush sample.
static inline AxBrushSample ax_b_apply_hardness(AxBrushSample s, float hardness)
{
    float h = clamp(hardness, 0.0f, 1.0f);
    // Neutral at h = 0.5; softer below, crisper above.
    float lo = mix(0.0f, 0.38f, max(h - 0.5f, 0.0f) * 2.0f);
    float hi = mix(1.0f, 0.62f, max(h - 0.5f, 0.0f) * 2.0f);
    float a = smoothstep(lo, max(hi, lo + 0.02f), s.alpha);
    if (h < 0.5f) {
        float soft = (0.5f - h) * 2.0f;
        a = mix(a, pow(clamp(s.alpha, 0.0f, 1.0f), mix(1.0f, 1.8f, soft)), soft);
    }
    s.alpha = clamp(a, 0.0f, 1.0f);
    return s;
}

#endif

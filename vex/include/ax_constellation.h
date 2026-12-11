// AX Constellation shared VEX helpers.
// Sky frame: unit vector d = (cos(dec)cos(ra), cos(dec)sin(ra), sin(dec)).
// Tangent frame at (ra0, dec0): c = centre, e = east, n = north.
#ifndef AX_CONSTELLATION_VEX_H
#define AX_CONSTELLATION_VEX_H

vector sky_frame_c(float ra0_deg; float dec0_deg)
{
    float a = radians(ra0_deg), d = radians(dec0_deg);
    return set(cos(d) * cos(a), cos(d) * sin(a), sin(d));
}

vector sky_frame_e(float ra0_deg; float dec0_deg)
{
    float a = radians(ra0_deg);
    return set(-sin(a), cos(a), 0.0);
}

vector sky_frame_n(float ra0_deg; float dec0_deg)
{
    float a = radians(ra0_deg), d = radians(dec0_deg);
    return set(-sin(d) * cos(a), -sin(d) * sin(a), cos(d));
}

// s = 2 tan(fov / 2): width of the tangent plane for the longest image side.
float tan_scale(float fov_deg)
{
    return 2.0 * tan(radians(clamp(fov_deg, 1.0, 120.0)) * 0.5);
}

// Gnomonic projection. x, y in units of the longest image side (y up).
// Image +x is west (towards lower RA), image +y is north.
vector img_to_dir(float x; float y; float fov_deg; vector c; vector e; vector n)
{
    float s = tan_scale(fov_deg);
    return normalize(c - x * s * e + y * s * n);
}

// Inverse of img_to_dir. Returns {1e9, 1e9} for directions behind the centre.
vector2 dir_to_img(vector d; float fov_deg; vector c; vector e; vector n)
{
    float dc = dot(d, c);
    if (dc <= 1e-6)
        return set(1e9, 1e9);
    vector t = d / dc;
    float s = tan_scale(fov_deg);
    return set(-dot(t, e) / s, dot(t, n) / s);
}

// Inverse CDF for p(m) ~ 10^(k m) on [m0, m1], k = 0.48 (observed star counts).
float sample_mag(float r; float m0; float m1)
{
    float k = 0.48;
    float a = pow(10.0, k * m0);
    float b = pow(10.0, k * m1);
    return log10(a + r * (b - a)) / k;
}

// Standard normal from two uniform randoms (Box-Muller).
float gauss(float r1; float r2)
{
    return sqrt(-2.0 * log(max(r1, 1e-9))) * cos(6.28318530718 * r2);
}

// Ballesteros (2012): B-V colour index to effective temperature in K.
float bv_to_temp(float bv)
{
    return 4600.0 * (1.0 / (0.92 * bv + 1.7) + 1.0 / (0.92 * bv + 0.62));
}

// Pogson scale: radius (radians) for a star of magnitude mag, with the
// brightest star (m0) at size_deg. gamma = 1 keeps disk area ~ flux.
float star_radius(float mag; float m0; float size_deg; float gamma)
{
    return radians(size_deg) * pow(10.0, -0.2 * gamma * (mag - m0));
}

// Bayer letter for a brightness rank (0 = brightest): Greek, then a-z.
string bayer(int rank)
{
    string greek[] = array("α", "β", "γ", "δ", "ε", "ζ", "η", "θ", "ι", "κ", "λ", "μ",
                           "ν", "ξ", "ο", "π", "ρ", "σ", "τ", "υ", "φ", "χ", "ψ", "ω");
    string latin[] = array("a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
                           "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z");
    if (rank < 0)
        return "";
    if (rank < 24)
        return greek[rank];
    if (rank < 50)
        return latin[rank - 24];
    return "";
}

// RA in degrees [0, 360) and Dec in degrees from a unit vector.
float dir_ra(vector d)
{
    float ra = degrees(atan2(d.y, d.x));
    return ra < 0.0 ? ra + 360.0 : ra;
}

float dir_dec(vector d)
{
    return degrees(asin(clamp(d.z, -1.0, 1.0)));
}

// Unit vector from RA and Dec in degrees.
vector radec_dir(float ra_deg; float dec_deg)
{
    float r = radians(ra_deg), d = radians(dec_deg);
    return set(cos(d) * cos(r), cos(d) * sin(r), sin(d));
}

// Wrap an angle in degrees to [-180, 180).
float wrap180(float a)
{
    return a - 360.0 * floor((a + 180.0) / 360.0);
}

// Sky direction to position. mode 0: sphere seen from the centre (centre at -Z,
// north +Y, east -X). mode 1: true equatorial axes (Y = celestial north).
// mode 2: stereographic flat chart in the XY plane.
vector sky_to_P(vector d; int mode; float R; vector c; vector e; vector n)
{
    if (mode == 0)
        return R * set(-dot(d, e), dot(d, n), -dot(d, c));
    if (mode == 1)
        return R * set(d.x, d.z, -d.y);
    float k = 2.0 * R / (1.0 + dot(d, c));
    return set(-dot(d, e) * k, dot(d, n) * k, 0.0);
}

// Union-find over an int array. parent[i] == i marks a root.
int uf_find(export int parent[]; int x)
{
    int r = x;
    while (parent[r] != r)
        r = parent[r];
    while (parent[x] != r)
    {
        int nx = parent[x];
        parent[x] = r;
        x = nx;
    }
    return r;
}

void uf_union(export int parent[]; int a; int b)
{
    int ra = uf_find(parent, a);
    int rb = uf_find(parent, b);
    if (ra != rb)
        parent[rb] = ra;
}

#endif

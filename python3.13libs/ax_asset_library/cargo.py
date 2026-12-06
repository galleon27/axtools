"""Kitbash3D Cargo downloads: browse them in place.

No hou or Qt imports, so it is tested with plain Python. Layout (Cargo writes one folder per
kit and version; GSG kits bought through Cargo use the same layout):
    <Kit>/<version>/Materials/<Name>/<Name>.usd     MaterialX material, texture_variant set
    <Kit>/<version>/Models/<Name>/<Name>.usd        component (+ payload, geo, mtl layers)
    <Kit>/<version>/Textures/png2k/<Name>_basecolor.png ...   maps of the materials
    <Kit>/<version>/Textures/<Name>/<Name>.tif      plain texture
    <Kit>/<version>/HDRIs/<Name>/<Name>.exr .hdr
The USD files select the png4k texture variant by default, but Cargo only downloads the
resolution picked in the app, so records keep the variant that is on disk (usd_variant).
The scan reuses megascans.scan_root (cached records, nothing written into the library).
"""
import os
import re

from . import megascans, schema, textures

# Folder name -> Cargo kind; scan_root walks into these instead of treating them as assets.
KIND_FOLDERS = {"materials": "material", "models": "model", "hdris": "hdri",
                "textures": "texture"}
KIND_LABELS = {"material": "Materials", "model": "Models", "hdri": "HDRIs",
               "texture": "Textures"}
VERSION_RE = re.compile(r"^\d+(\.\d+)*$")
VARIANT_RE = re.compile(r"^(png|jpg|jpeg|exr|tif|tiff)(\d+)k$", re.IGNORECASE)
VARIANT_SET = "texture_variant"
VARIANT_FORMATS = ("png", "jpg", "jpeg")      # formats that name a texture_variant
HDRI_ORDER = (".exr", ".hdr")
FORMAT_ORDER = ("png", "jpg", "jpeg", "tif", "tiff", "exr")   # same resolution: png first
DISP_FORMAT_ORDER = ("exr", "tif", "tiff", "png", "jpg", "jpeg")
_EXTENTS_RE = re.compile(r"extentsHint\s*=\s*\[\s*\(([^)]*)\)\s*,\s*\(([^)]*)\)")
# mtl.usd of a model: over "<prim>" ( prepend references = @../../Materials/<Mat>/<Mat>.usd@
_MTL_REF_RE = re.compile(r'over\s+"([^"]+)"\s*\(\s*prepend\s+references\s*=\s*'
                         r'@\.\./\.\./Materials/([^/@]+)/')
_MAX_LAYER_READ = 1024 * 1024


def _version_key(name):
    return tuple(int(p) for p in name.split("."))


def _kit_dirs(folder):
    """(kit folder, version folder) for an asset folder <kit>/<version>/<Kind>/<Name>, or
    None when that is not a Cargo layout or a newer version of the kit sits next to it."""
    version_dir = os.path.dirname(os.path.dirname(folder.rstrip("/\\")))
    version = os.path.basename(version_dir)
    if not VERSION_RE.match(version):
        return None
    kit_dir = os.path.dirname(version_dir)
    try:
        siblings = [n for n in os.listdir(kit_dir)
                    if VERSION_RE.match(n) and os.path.isdir(os.path.join(kit_dir, n))]
    except OSError:
        return None
    if siblings and max(siblings, key=_version_key) != version:
        return None
    return kit_dir, version_dir


def _vendor(kit):
    return "greyscalegorilla" if kit.upper().startswith("GSG") else "kitbash3d"


class CargoAsset:
    def __init__(self, folder, kind, kit, version):
        self.folder = folder
        self.id = self.name = os.path.basename(folder.rstrip("/\\"))
        self.kind = kind
        self.kit = kit
        self.version = version
        self.preview = None
        self.tags = [_vendor(kit), kit.lower(), kind]
        self.category = kit.lower()
        self.browse_category = kit + "/" + KIND_LABELS[kind]
        self.fallback_category = kind
        self.descend = False
        self._files = None

    @property
    def files(self):
        if self._files is None:
            self._files = megascans.list_files(self.folder)
        return self._files

    @property
    def version_dir(self):
        return os.path.dirname(os.path.dirname(self.folder.rstrip("/\\")))

    def __repr__(self):
        return "<CargoAsset %s %s %s>" % (self.kind, self.kit, self.id)


def read_asset(folder, names=None, hint=None):
    """CargoAsset for an asset folder of a Cargo kit, or None. The kind comes from the
    parent folder (Materials, Models, HDRIs, Textures), not from `hint`."""
    if names is None:
        try:
            names = os.listdir(folder)
        except OSError:
            return None
    folder = folder.rstrip("/\\")
    kind = KIND_FOLDERS.get(os.path.basename(os.path.dirname(folder)).lower())
    if kind is None:
        return None
    dirs = _kit_dirs(folder)
    if dirs is None:
        return None
    kit_dir, version_dir = dirs
    base = os.path.basename(folder)
    low = {n.lower() for n in names}
    if kind in ("material", "model"):
        if (base + ".usd").lower() not in low:
            return None
    elif kind == "hdri":
        if not any(schema.file_ext(n) in HDRI_ORDER for n in names):
            return None
    else:
        if VARIANT_RE.match(base):      # png2k, exr2k: maps of the materials, not assets
            return None
        if not any(schema.is_image(n) for n in names):
            return None
    return CargoAsset(folder, kind, os.path.basename(kit_dir), os.path.basename(version_dir))


def _variant_folders(textures_dir):
    """{folder name: (format, resolution in k)} of the resolution folders under Textures/."""
    out = {}
    try:
        with os.scandir(textures_dir) as it:
            for e in it:
                m = VARIANT_RE.match(e.name)
                if m and e.is_dir():
                    out[e.name] = (m.group(1).lower(), int(m.group(2)))
    except OSError:
        pass
    return out


def _pick_variant(names):
    """The texture_variant to select: highest resolution of the png/jpg folders, png first."""
    best = None
    for n in names:
        m = VARIANT_RE.match(n)
        if not m or m.group(1).lower() not in VARIANT_FORMATS:
            continue
        key = (int(m.group(2)), -VARIANT_FORMATS.index(m.group(1).lower()))
        if best is None or key > best[0]:
            best = (key, n)
    return best[1] if best else None


def material_channels(textures_dir, name):
    """({channel: file}, extra files, variant folder names) for a material's maps.

    Per channel the highest resolution wins, then png before jpg (exr first for height).
    Maps the builders don't know (transweight) are extra files."""
    prefix = name.lower() + "_"
    cands, extra, variants = {}, [], set()
    for folder, (fmt, res) in sorted(_variant_folders(textures_dir).items()):
        path = os.path.join(textures_dir, folder)
        try:
            names = sorted(os.listdir(path))
        except OSError:
            continue
        for n in names:
            stem = schema.strip_ext(n)
            if not stem.lower().startswith(prefix) or not schema.is_image(n):
                continue
            f = os.path.join(path, n)
            if fmt in VARIANT_FORMATS:
                variants.add(folder)
            # Only the suffix: a name like ..._Metal_transweight is not metallic.
            channel = textures.classify(stem[len(prefix):] + schema.file_ext(n))[1]
            if channel is None:
                extra.append(f)
            else:
                cands.setdefault(channel, []).append((f, fmt, res))
    channels = {}
    for channel, files in cands.items():
        order = DISP_FORMAT_ORDER if channel == "displacement" else FORMAT_ORDER

        def rank(c, order=order):
            f, fmt, res = c
            return (-res, order.index(fmt) if fmt in order else len(order), f.lower())
        files.sort(key=rank)
        channels[channel] = files[0][0]
        extra.extend(c[0] for c in files[1:])
    return channels, extra, sorted(variants)


def _bounds(usd_file):
    """[[min], [max]] from the extentsHint of a small text .usd layer, or None."""
    try:
        if os.path.getsize(usd_file) > _MAX_LAYER_READ:
            return None
        with open(usd_file, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return None
    if not text.startswith("#usda"):
        return None
    m = _EXTENTS_RE.search(text)
    if not m:
        return None
    try:
        lo = [float(v) for v in m.group(1).split(",")]
        hi = [float(v) for v in m.group(2).split(",")]
    except ValueError:
        return None
    if len(lo) != 3 or len(hi) != 3:
        return None
    return [lo, hi]


def model_materials(folder):
    """{material prim name under <model>/mtl: Cargo material name} from a model's mtl.usd.

    The geometry's material bindings point at /<model>/mtl/<prim>, so a SOP import can
    assign the kit's material records by the usdmaterialpath attribute."""
    path = os.path.join(folder, "mtl.usd")
    try:
        if os.path.getsize(path) > 4 * _MAX_LAYER_READ:
            return {}
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return {}
    if not text.startswith("#usda"):
        return {}
    return {prim: mat for prim, mat in _MTL_REF_RE.findall(text)}


def _kit_variant(textures_dir):
    """The texture_variant on disk for a whole kit (models select it on all materials)."""
    names = []
    for folder in _variant_folders(textures_dir):
        try:
            if os.listdir(os.path.join(textures_dir, folder)):
                names.append(folder)
        except OSError:
            continue
    return _pick_variant(names)


def _usd_file(asset):
    want = (asset.name + ".usd").lower()
    for f in asset.files:
        if os.path.dirname(f) == asset.folder and os.path.basename(f).lower() == want:
            return f
    return os.path.join(asset.folder, asset.name + ".usd")


def plan(asset):
    """[(asset type, name, {key: file}, info, extra files)] for one Cargo asset.

    Materials: the texture maps (built for any renderer); info also holds the Cargo .usd and
    the variant on disk, which Karma imports into LOPs reference. Models: the component
    .usd, referenced as-is with its own materials. HDRIs: the .exr (else .hdr). Textures:
    an image asset."""
    textures_dir = os.path.join(asset.version_dir, "Textures")
    base = {"cargo_id": asset.id, "cargo_kit": asset.kit, "vendor_kind": asset.kind}
    if asset.kind == "material":
        channels, extra, variants = material_channels(textures_dir, asset.name)
        if not channels:
            return []
        info = dict(base, channels=sorted(channels))
        color = channels.get("basecolor") or next(iter(channels.values()))
        m = VARIANT_RE.match(os.path.basename(os.path.dirname(color)))
        if m:
            info["resolution"] = [int(m.group(2)) * 1024] * 2
        variant = _pick_variant(variants)
        if variant:
            info.update(usd_file=_usd_file(asset), usd_prim="/" + asset.name,
                        usd_variant_set=VARIANT_SET, usd_variant=variant)
        return [("material", asset.name, channels, info, extra)]
    if asset.kind == "model":
        usd = _usd_file(asset)
        info = dict(base, usd_prim="/" + asset.name, usd_variant_set=VARIANT_SET)
        variant = _kit_variant(textures_dir)
        if variant:
            info["usd_variant"] = variant
        bounds = _bounds(usd)
        if bounds:
            info["bounds"] = bounds
        mats = model_materials(asset.folder)
        if mats:
            info["cargo_materials"] = mats
        extra = [f for f in asset.files if f != usd]
        return [("geometry", asset.name, {"usd": usd}, info, extra)]
    if asset.kind == "hdri":
        files = [f for f in asset.files if schema.file_ext(f) in HDRI_ORDER]
        if not files:
            return []
        files.sort(key=lambda f: (HDRI_ORDER.index(schema.file_ext(f)),
                                  os.path.basename(f).lower()))
        return [("hdri", asset.name, {"hdri": files[0]}, dict(base), files[1:])]
    if asset.kind == "texture":
        images = [f for f in asset.files if schema.is_image(f)]
        if not images:
            return []

        def size(f):
            try:
                return os.path.getsize(f)
            except OSError:
                return 0
        images.sort(key=lambda f: (-size(f), os.path.basename(f).lower()))
        return [("image", asset.name, {"image": images[0]}, dict(base), images[1:])]
    return []


def records_for(asset, root, thumb_dir, thumbs, mtime):
    return megascans.build_records(asset, plan(asset), root, thumb_dir, thumbs, mtime,
                                   "cargo", "Cargo")


def scan_root(root, cached=None, thumb_dir="", progress=None, on_batch=None, cancelled=None):
    """Records for every Cargo asset under `root`, without writing anything there.

    Kit and version folders hold no asset and are walked into; root, kit, version, kind
    folder and asset folder fit in megascans.MAX_DEPTH."""
    return megascans.scan_root(root, cached, thumb_dir, reader=read_asset,
                               recorder=records_for, kind_folders=KIND_FOLDERS,
                               progress=progress, on_batch=on_batch, cancelled=cancelled)


def _is_version_dir(path):
    if not VERSION_RE.match(os.path.basename(path.rstrip("/\\"))):
        return False
    try:
        return any(n.lower() in KIND_FOLDERS and os.path.isdir(os.path.join(path, n))
                   for n in os.listdir(path))
    except OSError:
        return False


def _subdirs(path):
    with os.scandir(path) as it:
        return [e.path for e in it if e.is_dir() and not e.name.startswith(".")]


def _is_kit_dir(path):
    try:
        return any(_is_version_dir(d) for d in _subdirs(path))
    except OSError:
        return False


def looks_like_library(path):
    """True for a Cargo download folder (a folder of kits), one kit or one kit version."""
    try:
        if _is_version_dir(path) or _is_kit_dir(path):
            return True
        subs = _subdirs(path)[:20]
    except OSError:
        return False
    return any(_is_kit_dir(s) for s in subs)

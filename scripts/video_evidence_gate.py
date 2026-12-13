"""Read-only v1 manifest audit. See VideoEditTestSuite.evidence for the schema.
Frames are half-open. Decode, licensing and visual claims require separate review.
"""
import csv
import hashlib
import json
import math
import re
import stat
import sys
from datetime import date
from fractions import Fraction
from pathlib import Path, PureWindowsPath


def require(condition, key):
    if not condition:
        raise ValueError(key)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate key")
    return obj


def field(obj, key, kind=str):
    require(type(obj) is dict and key in obj and type(obj[key]) is kind, key)
    value = obj[key]
    if kind is str:
        require(value.strip(), key)
    return value


def integer(obj, key, minimum=None):
    value = field(obj, key, int)
    require(minimum is None or value >= minimum, key)
    return value


def names(obj, key, optional=False):
    values = field(obj, key, list)
    require((optional or values) and all(type(v) is str and v.strip() for v in values), key)
    require(len(set(values)) == len(values), key)
    return values


def digest(obj):
    value = field(obj, "sha256")
    require(re.fullmatch("[0-9a-f]{64}", value), "sha256")
    return value


def local(root, name):
    path = root
    for part in name.replace("\\", "/").split("/"):
        require(part not in ("", ".", "..") and part == part.rstrip(". ")
                and not re.search(r'[:*?"<>|\x00-\x1f]', part)
                and not PureWindowsPath(part).is_reserved(), "relative path")
        path = path / part
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "link")
    require(path.is_file() and path.resolve().is_relative_to(root), "file")
    return path


def validate(value, root):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("path", "permission") or key.endswith("_path"):
                local(root, field(value, key))
            validate(item, root)
    elif isinstance(value, list):
        for item in value:
            validate(item, root)
    elif isinstance(value, float):
        require(math.isfinite(value), "finite number")


class Audit:
    def __init__(self):
        self.rows = []
        self.context("SCHEMA", "spec")

    def context(self, code, evidence, shot=None, frame=None):
        self.code, self.ref, self.shot, self.frame = code, evidence, shot, frame

    def check(self, expected, actual, status="FAIL"):
        self.rows.append(dict(code=self.code, shot=self.shot, frame=self.frame,
                              expected=expected, actual=actual, evidence=self.ref,
                              status="PASS" if expected == actual else status))

    def artifact(self, obj):
        path = local(self.root, field(obj, "path"))
        self.check(True, path.stat().st_size > 0)
        with path.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        self.check(digest(obj), actual)
        return path, actual

    def run(self, path):
        self.root = path.parent.resolve()
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        validate(data, self.root)
        require(integer(data, "version") == 1, "version")
        self.stage = field(data, "stage")
        require(self.stage in ("preview", "release"), "stage")
        intent = field(data, "intent")
        require(intent in ("cinema_cover", "beat_sync", "documentary", "edit"), "intent")
        raw = data.get("fps")
        require(type(raw) in (str, int) and re.fullmatch(r"\d+(/\d+)?", str(raw)), "fps")
        self.fps = Fraction(raw)
        require(self.fps > 0, "fps")
        self.total = integer(data, "total_frames", 1)
        shots = field(data, "shots", list)
        require(shots, "shots")
        self.render(data)
        self.ledger(data, shots)
        seen = set()
        cursor = 0
        for shot in shots:
            self.context("SCHEMA", "shots")
            sid = field(shot, "id")
            start, end = integer(shot, "start", 0), integer(shot, "end", 1)
            require(sid not in seen and cursor == start < end <= self.total, "shot timeline")
            cursor = end
            seen.add(sid)
            layers = set(names(shot, "layers"))
            require(layers <= set("scene title subtitle grain halation render3d music "
                                  "beat header footer beam matte credits".split()), "layers")
            modules = set(names(shot, "modules", True))
            require(modules <= {"cover", "grain", "audio", "blender"}, "modules")
            active = modules.union(shot)
            used = names(shot, "edl")
            self.context("SLOP_PPT_COVER_BARS", "cover", sid, start)
            if "cover" in active or (intent == "cinema_cover" and "credits" not in layers):
                cover = field(shot, "cover", dict)
                bars = {"header", "footer"} <= layers
                self.check(False, bars and not field(cover, "narrative", bool))
                self.check(False, field(cover, "pixel_suspect", bool), "REVIEW")
            self.context("GRAIN_OVER_TEXT_ORDER", "grain", sid, start)
            if "grain" in active or "grain" in layers:
                self.grain(field(shot, "grain", dict), layers)
            self.context("AUDIO_MEASURED_GRID_REQUIRED", "audio", sid, start)
            if ("audio" in active or intent == "beat_sync" or {"beat", "music"} & layers
                    or any(self.kinds.get(k) == "music" for k in used)):
                self.audio(field(shot, "audio", dict), used, start, end)
            self.context("BLENDER_WHITELIST_GUARD", "blender", sid, start)
            if "blender" in active or "render3d" in layers:
                self.spatial(field(shot, "blender", dict), start, end)
        require(cursor == self.total, "timeline coverage")

    def grain(self, obj, layers):
        expected = ["scene"] + (["title"] if "title" in layers else [])
        self.check(expected + ["halation", "encode", "grain"], names(obj, "order"))
        self.check(1, integer(obj, "passes", 0))
        if "title" in layers:
            for key in ("plate", "phase"):
                self.check(field(obj, "scene_" + key), field(obj, "text_" + key))
            self.check(True, field(obj, "edge_registered", bool))
            for region in ("ink", "background"):
                self.check(True, integer(obj, region + "_samples", 0) >= 2)
            residual = obj.get("ink_sigma")
            require(type(residual) in (int, float), "ink_sigma")
            self.check(True, residual > 0)

    def audio(self, obj, used, start, end):
        source = field(obj, "source")
        self.check(True, source in used and self.kinds.get(source) in ("music", "sound"))
        self.check(self.hashes.get(source), digest(obj))
        self.check("samples", field(obj, "method"))
        rate = integer(obj, "sample_rate", 1)
        origin = integer(obj, "start_sample")
        offset = integer(obj, "pts_offset_samples")
        self.check(1 if offset else 0, integer(obj, "offset_applications", 0))
        previous = start - 1
        peaks = field(obj, "peaks", list)
        require(peaks, "peaks")
        for peak in peaks:
            pos = integer(peak, "sample", 0) + offset - origin
            mapped = math.floor(pos * self.fps / rate + Fraction(1, 2))
            self.frame = integer(peak, "frame", 0)
            self.check(True, previous < mapped < end)
            self.check(mapped, self.frame)
            decoded = integer(peak, "decoded_frame", 0)
            self.check(True, start <= decoded < end and abs(decoded - mapped) <= 3)
            previous = mapped

    def spatial(self, obj, start, end):
        role = field(obj, "role")
        self.check("5.0", field(obj, "version"))
        self.check(True, role in ("landmark", "blueprint", "camera"))
        if role == "landmark":
            self.check(True, field(obj, "low_angle", bool))
            self.check(True, field(obj, "occlusion", bool))
            channel = field(obj, "channel")
            self.check(True, channel in ("alpha", "z"))
            if field(obj, "continuous_depth", bool) or channel == "z":
                self.check("z", channel)
                self.check(True, field(obj, "depth_sampled", bool))
        elif role == "blueprint":
            self.check("orthographic", field(obj, "projection"))
            self.check(True, field(obj, "restored", bool))
        elif role == "camera":
            self.check(True, field(obj, "reprojected", bool))
            self.check(False, field(obj, "retimed", bool))
            path, _ = self.artifact(obj)
            with path.open(encoding="utf-8-sig", newline="") as stream:
                rows = csv.reader(stream, strict=True)
                header = ["frame", "lens"] + [f"{m}{i}" for m in ("v", "p") for i in range(16)]
                require(next(rows, None) == header, "matrix header")
                count = 0
                for row in rows:
                    require(len(row) == len(header) and all(math.isfinite(float(x)) for x in row),
                            "matrix row")
                    self.frame = int(row[0])
                    self.check(start + count, self.frame)
                    self.check(True, float(row[1]) > 0)
                    count += 1
                self.check(end - start, count)

    def ledger(self, data, shots):
        self.context("CLEARANCE_AND_CREDITS", "ledger")
        self.kinds, self.hashes = {}, {}
        used = {key for shot in shots for key in names(shot, "edl")}
        planned = date.fromisoformat(field(data, "use_date"))
        credits = set()
        entries = field(data, "ledger", list)
        require(entries, "ledger")
        for entry in entries:
            key = field(entry, "id")
            require(key not in self.hashes, "duplicate asset")
            self.ref = key
            _, self.hashes[key] = self.artifact(entry)
            if key not in used:
                continue
            kind = field(entry, "kind")
            require(kind in ("image", "video", "music", "sound", "font", "person", "logo"), "kind")
            self.kinds[key] = kind
            cleaned = field(entry, "cleaned", bool)
            if self.stage == "preview":
                self.check(True, field(entry, "isolated", bool))
                self.check(False, field(entry, "generation_input", bool))
                continue
            self.check(False, cleaned)
            self.check("approved", field(entry, "clearance"))
            self.check(True, date.fromisoformat(field(entry, "valid_until")) >= planned)
            proof = local(self.root, field(entry, "permission"))
            self.check(True, proof.stat().st_size > 0)
            self.check(True, field(entry, "scope_ok", bool))
            if field(entry, "cropped", bool):
                self.check(True, field(entry, "crop_allowed", bool))
            if field(entry, "credit_required", bool):
                credits.add(field(entry, "credit"))
        self.check(sorted(used), sorted(self.kinds))
        if self.stage == "release":
            self.check(sorted(credits), sorted(names(data, "credits", True)))
            if credits:
                self.check(True, field(data, "credits_readable", bool))

    def render(self, data):
        self.context("RENDER_RECEIPT", "receipt")
        _, actual = self.artifact(field(data, "output", dict))
        receipt = field(data, "receipt", dict)
        self.check("completed", field(receipt, "status"))
        self.check(field(data, "run_id"), field(receipt, "run_id"))
        self.check(True, integer(receipt, "entries", 0) > 0)
        self.check(actual, digest(receipt))
        self.check(True, field(receipt, "decoded", bool))
        self.check(self.total, integer(receipt, "frames", 0))
        if field(receipt, "session_created", bool):
            self.check(True, field(receipt, "inactive", bool), "REVIEW")


def main(argv):
    audit = Audit()
    try:
        require(len(argv) == 2 and argv[0] == "--spec", "--spec")
        path = Path(argv[1])
        require(not str(path).startswith(("//", "\\\\")) and path.is_file(), "manifest")
        audit.run(path)
    except (OSError, ValueError, ArithmeticError, RuntimeError, csv.Error) as exc:
        audit.check("valid evidence", type(exc).__name__ if isinstance(exc, OSError)
                    else str(exc)[:100], "INVALID")
    statuses = {row["status"] for row in audit.rows}
    status = next(s for s in ("INVALID", "FAIL", "REVIEW", "PASS") if s in statuses)
    print(json.dumps(dict(status=status, stage=getattr(audit, "stage", None),
                          checks=audit.rows), allow_nan=False))
    return {"INVALID": 2, "FAIL": 1, "REVIEW": 2, "PASS": 0}[status]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

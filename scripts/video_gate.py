"""Deterministic checks for a frame-based edit. See references/video-edit.md for JSON fields."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from fractions import Fraction
from pathlib import Path
from typing import Any


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), f"{path.name}: expected a JSON object")
    return data


def records(data: dict, key: str) -> list[dict]:
    items = data.get(key)
    require(isinstance(items, list) and all(isinstance(x, dict) for x in items),
            f"{key}: expected an array of objects")
    return items


def text(value: Any, label: str) -> str:
    require(isinstance(value, str) and bool(value.strip()), f"{label}: expected nonempty text")
    return value.strip()


def number(value: Any, label: str) -> float:
    require(type(value) in (int, float) and math.isfinite(value), f"{label}: expected a finite number")
    return value


def positive_int(value: Any, label: str) -> int:
    require(type(value) is int and value > 0, f"{label}: expected a positive integer")
    return value


def fps(value: Any) -> Fraction:
    require(type(value) in (int, float, str) and re.fullmatch(r"\d+(?:[./]\d+)?", str(value)) is not None,
            "fps: expected a positive rate, e.g. 24 or 30000/1001")
    _, _, denominator = str(value).partition("/")
    require(int(denominator or "1") > 0, "fps: zero denominator")
    rate = Fraction(str(value))
    require(rate > 0, "fps: must be positive")
    return rate


def interval(pair: Any, limit: int, label: str) -> tuple[int, int]:
    require(isinstance(pair, list) and len(pair) == 2 and all(type(x) is int for x in pair),
            f"{label}: expected integer [start, end)")
    start, end = pair
    require(0 <= start < end <= limit, f"{label}: invalid [{start}, {end}) for {limit} frames")
    return start, end


def timeline(spec: dict) -> dict:
    rate = fps(spec.get("fps"))
    total = positive_int(spec.get("total_frames"), "total_frames")
    grid = None
    if "beat_grid" in spec:
        beats = spec["beat_grid"]
        require(isinstance(beats, list) and all(type(x) is int and 0 <= x <= total for x in beats)
                and beats == sorted(set(beats)), "beat_grid: expected increasing frame numbers")
        grid = set(beats)

    cursor = 0
    cuts = records(spec, "cuts")
    for i, cut in enumerate(cuts):
        label = f"cuts[{i}]"
        start, end = interval([cut.get("start"), cut.get("end")], total, label)
        require(start <= cursor, f"{label}: gap at frame {cursor}")
        require(start >= cursor, f"{label}: overlap at frame {start}")
        source_frames = positive_int(cut.get("source_frames"), f"{label}.source_frames")
        interval([cut.get("source_start"), cut.get("source_end")], source_frames, f"{label}.source")
        if grid is not None:
            require(start in grid and end in grid, f"{label}: boundary outside beat_grid")
        cursor = end
    require(cursor == total, f"cuts: gap from {cursor} to total_frames {total}")
    return {"fps": str(rate), "total_frames": total, "cuts": len(cuts), "beat_grid_checked": grid is not None}


def geometry(spec: dict) -> dict:
    width = positive_int(spec.get("width"), "width")
    height = positive_int(spec.get("height"), "height")
    ratio = number(spec.get("max_anchor_ratio", 0.02), "max_anchor_ratio")
    require(0 <= ratio <= 1, "max_anchor_ratio: expected a fraction in [0, 1]")
    limit = min(width, height) * ratio

    def coords(values: Any, n: int, label: str) -> list:
        require(isinstance(values, list) and len(values) == n, f"{label}: expected {n} pixel coordinates")
        return [number(v, label) for v in values]

    distances = []
    for i, match in enumerate(records(spec, "match_cuts")):
        label = f"match_cuts[{i}]"
        a = coords(match.get("before"), 2, f"{label}.before")
        b = coords(match.get("after"), 2, f"{label}.after")
        for x, y in (a, b):
            require(0 <= x < width and 0 <= y < height, f"{label}: anchor outside frame")
        distance = math.dist(a, b)
        require(distance <= limit, f"{label}: anchor deviation {distance:g}px exceeds {limit:g}px")
        distances.append(distance)

    crops = records(spec, "crops")
    for i, item in enumerate(crops):
        label = f"crops[{i}]"
        left, top, right, bottom = coords(item.get("crop"), 4, f"{label}.crop")
        x0, y0, x1, y1 = coords(item.get("safe_zone"), 4, f"{label}.safe_zone")
        require(0 <= left <= x0 < x1 <= right <= width and 0 <= top <= y0 < y1 <= bottom <= height,
                f"{label}: crop outside frame or clips safe_zone")
    require(bool(crops or distances), "geometry: no declared anchors or crops")
    return {"max_deviation_px": limit, "deviations_px": distances, "crops": len(crops)}


def provenance(spec: dict, base: Path) -> dict:
    sources = records(spec, "sources")
    require(bool(sources), "sources: empty inventory")
    by_id = {}
    protected = set()
    for i, source in enumerate(sources):
        label = f"sources[{i}]"
        key = text(source.get("id"), f"{label}.id")
        require(key not in by_id, f"{label}: duplicate source id")
        require(source.get("authorized") is True, f"{label}: missing authorization")
        regions = source.get("protected_regions")
        require(isinstance(regions, list) and all(isinstance(r, str) and r.strip() for r in regions),
                f"{label}: declare protected_regions, using [] only when none")
        path = base / text(source.get("path"), f"{label}.path")
        require(path.is_file() and path.stat().st_size > 0, f"{label}: missing or empty source")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        actual = digest.hexdigest()
        require(actual == text(source.get("sha256"), f"{label}.sha256").lower(), f"{label}: SHA-256 mismatch")
        by_id[key] = actual
        if regions:
            protected.add(actual)  # An alias of the same bytes retains protection.

    inputs = records(spec, "generation_inputs")
    exemptions = []
    for i, item in enumerate(inputs):
        label = f"generation_inputs[{i}]"
        key = text(item.get("source_id"), f"{label}.source_id")
        require(key in by_id, f"{label}: unregistered source")
        mode = text(item.get("mode"), f"{label}.mode")
        if by_id[key] in protected:
            exemption = item.get("exemption")
            require(isinstance(exemption, dict) and exemption.get("approved") is True,
                    f"{label}: protected source routed to {mode} without approved exemption")
            exemptions.append(text(exemption.get("ref"), f"{label}.exemption.ref"))
    return {"source_sha256": by_id, "generation_inputs": len(inputs), "exemption_refs": exemptions}


def merge_ranges(ranges: list[tuple[int, int]]) -> list[list[int]]:
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def silence_ranges(log: str, rate: Fraction, total: int) -> list[list[int]]:
    spans = []
    start = None
    for event, timestamp in re.findall(r"\[.*?silencedetect.*?\]\s+silence_(start|end):\s*(\S+)", log):
        frame = float(timestamp) * rate
        require(math.isfinite(frame), "silencedetect: invalid timestamp")
        # Snap printed timestamps near a frame boundary, otherwise cover every affected frame.
        if abs(round(frame) - frame) < 0.001:
            frame = round(frame)
        if event == "start":
            require(start is None, "silencedetect: duplicate start")
            start = max(0, math.floor(frame))
        else:
            require(start is not None, "silencedetect: missing start")
            spans.append([start, min(total, math.ceil(frame))])
            start = None
    if start is not None:
        spans.append([start, total])
    return spans


def media_info(path: Path) -> tuple[str, str, Fraction, str, str | None]:
    """Inspect the first video/audio streams. Count frames in the actual decode."""
    require(path.is_file(), "media: file not found")
    media = str(path.resolve())
    ffmpeg = os.environ.get("FFMPEG_EXE") or "ffmpeg"
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        info = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,avg_frame_rate",
             "-of", "json", media], capture_output=True, encoding="utf-8", errors="replace", check=True,
        )
        require(not info.stderr.strip(), f"ffprobe: {info.stderr[-500:]}")
        streams = records(json.loads(info.stdout), "streams")
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
        return (ffmpeg, media, fps(video.get("avg_frame_rate")),
                text(video.get("codec_name"), "video_codec"), audio.get("codec_name"))

    # The input summary rounds rates like 24000/1001 to 23.98. Ask the filter for the exact rate.
    log = subprocess.run(
        [ffmpeg, "-nostdin", "-hide_banner", "-xerror", "-i", media, "-map", "0:v:0",
         "-vf", "showinfo", "-frames:v", "1", "-f", "null", "-"],
        capture_output=True, encoding="utf-8", errors="replace", check=True,
    ).stderr
    header = log.partition("Stream mapping:")[0]
    video = re.search(r"(?m)^\s*Stream #0:\d+[^\r\n]*?Video:\s*(\w+)([^\r\n]*)", header)
    audio = re.search(r"(?m)^\s*Stream #0:\d+[^\r\n]*?Audio:\s*(\w+)", header)
    require(video is not None, "ffmpeg: missing video stream")
    rate = re.search(r"config in [^\r\n]*?frame_rate:\s*(\d+/\d+)", log)
    if not rate or rate[1] == "0/0":
        rate = re.search(r"([\d.]+)\s+fps\b", video[2])
    require(rate is not None, "ffmpeg: missing fps")
    return ffmpeg, media, fps(rate[1]), video[1], audio[1] if audio else None


def probe_media(path: Path) -> dict:
    ffmpeg, media, rate, video, audio = media_info(path)
    require(bool(audio), "media: video and audio are both required")
    decoded = subprocess.run(
        [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-xerror", "-i", media,
         "-map", "0:v:0", "-map", "0:a:0", "-vf", "blackframe=amount=98:threshold=32",
         "-af", "silencedetect=noise=-50dB:d=0.1,loudnorm=I=-14:TP=-1.5:print_format=json",
         "-vsync", "0", "-progress", "pipe:1", "-f", "null", "-"],
        capture_output=True, encoding="utf-8", errors="replace", check=True,
    )
    counts = re.findall(r"(?m)^frame=\s*(\d+)", decoded.stdout)
    require(bool(counts) and "progress=end" in decoded.stdout, "ffmpeg: incomplete frame count")
    frames = positive_int(int(counts[-1]), "decoded_frames")
    log = decoded.stderr
    blocks = re.findall(r'\{[^{}]*"input_i"[^{}]*\}', log)
    require(len(blocks) == 1, "ffmpeg: missing or ambiguous loudnorm measurement")
    loudness = json.loads(blocks[0])
    black = [int(n) for n in re.findall(r"\[.*?blackframe.*?\]\s+frame:\s*(\d+)", log)]
    return {
        "video_codec": video, "audio_codec": audio,
        "decoded_frames": frames, "fps": str(rate),
        "integrated_lufs": float(loudness.get("input_i", "nan")),
        "true_peak_dbtp": float(loudness.get("input_tp", "nan")),
        "black_ranges": merge_ranges([(n, n + 1) for n in black]),
        "silence_ranges": silence_ranges(log, rate, frames),
    }


def delivery(spec: dict, probe: dict) -> dict:
    total = positive_int(spec.get("total_frames"), "total_frames")
    require(positive_int(probe.get("decoded_frames"), "decoded_frames") == total,
            "decoded_frames: mismatch with total_frames")
    require(fps(probe.get("fps")) == fps(spec.get("fps")), "fps: encoded rate mismatch")
    for key, default in (("video_codec", "h264"), ("audio_codec", "aac")):
        expected = text(spec.get(key, default), key)
        require(probe.get(key) == expected, f"{key}: expected {expected}, got {probe.get(key)}")

    integrated = number(probe.get("integrated_lufs"), "integrated_lufs")
    peak = number(probe.get("true_peak_dbtp"), "true_peak_dbtp")
    require(abs(integrated + 14) <= 0.5, f"integrated_lufs: {integrated} outside -14 ± 0.5 LUFS")
    require(peak <= -1.0, f"true_peak_dbtp: {peak} above -1.0 dBTP (target -1.5)")
    measured = {"decoded_frames": total, "fps": str(fps(spec["fps"])),
                "video_codec": probe["video_codec"], "audio_codec": probe["audio_codec"],
                "integrated_lufs": integrated, "true_peak_dbtp": peak, "target_dbtp": -1.5}
    for key in ("black_ranges", "silence_ranges"):
        allowed = spec.get("allowed_" + key, [])
        detected = probe.get(key)
        require(isinstance(allowed, list) and isinstance(detected, list),
                f"{key}: expected measured and allowed range arrays")
        windows = merge_ranges([interval(pair, total, "allowed_" + key) for pair in allowed])
        measured[key] = merge_ranges([interval(pair, total, key) for pair in detected])
        for start, end in measured[key]:
            require(any(a <= start and end <= b for a, b in windows),
                    f"{key}: [{start}, {end}) outside allowed_{key}")
    return measured


# All spatial thresholds below refer to the same low-pass, 8-bit luma plane.
WIDTH, HEIGHT = 128, 72
LOW_MOTION = 1.0
SAMPLES = [(y * WIDTH + x, x - 63.5, y - 35.5, y // 18 * 8 + x // 16)
           for y in range(1, HEIGHT - 1, 3) for x in range(1, WIDTH - 1, 3)]


def decoded_luma(ffmpeg: str, media: str):
    """Stream every frame without timestamp-based duplication or sparse sampling."""
    command = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-i", media, "-map", "0:v:0",
               "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area,format=gray,boxblur=1:1",
               "-vsync", "0", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]
    # Keep diagnostic output off the binary pipe without risking a full stderr pipe.
    with tempfile.TemporaryFile() as errors, subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors) as proc:
        while frame := proc.stdout.read(WIDTH * HEIGHT):
            require(len(frame) == WIDTH * HEIGHT, "ffmpeg: incomplete luma frame")
            yield frame
        if proc.wait():
            errors.seek(0)
            raise ValueError(f"ffmpeg exited {proc.returncode}: {errors.read()[-500:].decode(errors='replace')}")


def motion_features(a: bytes, b: bytes) -> tuple[bool, bool, bool, bool]:
    """Fit a radial optical flow model to luma gradients, then test spatial support."""
    blocks = [0] * 32
    rows = set()
    changed = magnitude = 0
    center = edge = energy = power = 0.0
    for i, x, y, tile in SAMPLES:
        delta = b[i] - a[i]
        magnitude += abs(delta)
        blocks[tile] += delta
        if abs(delta) >= 8:
            changed += 1
            rows.add(i // WIDTH)
        # For a zoom about the center, I_t ~= -scale * (x I_x + y I_y).
        gx = a[i + 1] - a[i - 1] + b[i + 1] - b[i - 1]
        gy = a[i + WIDTH] - a[i - WIDTH] + b[i + WIDTH] - b[i - WIDTH]
        radial = (x * gx + y * gy) / 4
        if abs(x) < 32 and abs(y) < 18:
            center += radial * delta
        else:
            edge += radial * delta
        energy += delta * delta
        power += radial * radial

    dot = center + edge
    zoom = (center * edge > 0 and abs(dot) <= 0.035 * power
            and dot * dot > 0.45 * power * energy)
    # Random grain cancels within tiles. A flashing caption changes a narrow band only.
    noise = sum(map(abs, blocks)) < 0.26 * magnitude and len(rows) >= 20
    band = 0 < len(rows) <= 10 and changed < 0.28 * len(SAMPLES)
    broad = changed > 0.35 * len(SAMPLES)
    return zoom, noise, band, broad


def probe_motion(path: Path) -> dict:
    ffmpeg, media, rate, video, audio = media_info(path)
    speeds, low, black = [], [], []
    history = deque(maxlen=6)
    slow_zooms = 0
    frames = placeholders = slams = active = zooms = noise = bands = flickers = 0
    for index, frame in enumerate(decoded_luma(ffmpeg, media)):
        frames += 1
        high = max(frame)
        if high - min(frame) <= 3:
            if high < 32:
                black.append((index, index + 1))
            else:
                placeholders += 1
        # A six-frame baseline exposes subpixel drift hidden by rounding on adjacent frames.
        if len(history) == history.maxlen:
            slow_zooms += motion_features(history[0], frame)[0]
        if history:
            previous = history[-1]
            speed = sum(abs(x - y) for x, y in zip(previous, frame)) / len(frame)
            speeds.append(speed)
            if speed < LOW_MOTION:
                low.append((index, index + 1))
            if speed >= 0.25:
                active += 1
                zoom, grain, band, broad = motion_features(previous, frame)
                zooms += zoom
                noise += grain
                bands += band
                if len(history) >= 2 and (band or broad):
                    # A single hard cut has no immediate return to the pre-impact view.
                    residual = sum(abs(history[-2][i] - frame[i]) for i, *_ in SAMPLES) / len(SAMPLES)
                    if residual < 0.6 * min(speeds[-2:]):
                        slams += broad
                        flickers += band
        history.append(frame)

    require(bool(speeds), "motion: at least two decoded frames required")
    speeds.sort()
    p10, p95 = (speeds[math.ceil(q * len(speeds)) - 1] for q in (0.10, 0.95))
    return {
        "fps": str(rate), "decoded_frames": frames, "video_codec": video, "has_audio": bool(audio),
        "mean_motion": sum(speeds) / len(speeds), "p10": p10, "p95": p95,
        "ramp_ratio": p95 / max(p10, 0.01), "static_frame_ratio": len(low) / len(speeds),
        "low_motion_ranges": merge_ranges(low), "blank_black_ranges": merge_ranges(black),
        "placeholder_frames": placeholders, "full_frame_slams": slams,
        "global_micro_zoom_only": (zooms > 0.75 * active or
                                   slow_zooms > 0.75 * max(0, frames - history.maxlen)),
        "noise_only": noise > 0.80 * active,
        "text_overlay_only_flicker": bands > 0.80 * active and flickers >= 2,
    }


def ranges(data: dict, key: str, total: int) -> list[list[int]]:
    pairs = data.get(key, [])
    require(isinstance(pairs, list), f"{key}: expected an array of frame intervals")
    return merge_ranges([interval(pair, total, key) for pair in pairs])


def outside_windows(detected: list[list[int]], allowed: list[list[int]]) -> list[list[int]]:
    """Subtract only the intersection, keeping both sides of a partially covered run."""
    remaining = []
    for start, end in detected:
        for a, b in allowed:
            if a >= end:
                break
            if start < a:
                remaining.append([start, a])
            start = max(start, b)
        if start < end:
            remaining.append([start, end])
    return remaining


def accent_error(spec: dict, total: int) -> float | None:
    accents = spec.get("accent_frames")
    transients = spec.get("audio_transient_frames")
    offset = number(spec.get("audio_priming_offset_frames", 0), "audio_priming_offset_frames")
    if "accent_frames" not in spec and "audio_transient_frames" not in spec:
        require(offset == 0, "audio_priming_offset_frames: missing accent pairs")
        return None
    for key, frames in (("accent_frames", accents), ("audio_transient_frames", transients)):
        require(isinstance(frames, list) and all(type(f) is int and 0 <= f < total for f in frames)
                and frames == sorted(set(frames)), f"{key}: expected increasing frame numbers")
    require(len(accents) == len(transients), "accent_frames and audio_transient_frames must pair one-to-one")
    return max((abs(sound - offset - cut) for cut, sound in zip(accents, transients)), default=None)


def motion_limits(spec: dict) -> dict:
    profile = spec.get("profile", "kinetic_short")
    require(profile in ("kinetic_short", "contemplative"), "profile: unknown motion profile")
    limits = {"static_frame_ratio": 0.40, "max_continuous_low_motion_s": 0.75, "ramp_ratio": 8.0}
    custom = spec.get("motion_thresholds", {})
    require(isinstance(custom, dict) and custom.keys() <= limits.keys(), "motion_thresholds: unknown field")
    if profile == "contemplative":
        limits.update(static_frame_ratio=0.75, max_continuous_low_motion_s=2.5, ramp_ratio=2.0)
        for key, value in custom.items():
            require(number(value, key) >= 0, f"{key}: negative threshold")
            limits[key] = value
        require(limits["static_frame_ratio"] <= 1, "static_frame_ratio: threshold exceeds 1")
    else:
        require(not custom, "motion_thresholds: kinetic_short limits are fixed")
    return limits


def motion(spec: dict, probe: dict, errors: list[str] | None = None) -> dict:
    total = positive_int(spec.get("total_frames"), "total_frames")
    rate = fps(spec.get("fps"))
    require(total >= 2 and positive_int(probe.get("decoded_frames"), "decoded_frames") == total,
            "decoded_frames: need at least two frames and a match with total_frames")
    require(fps(probe.get("fps")) == rate, "fps: encoded rate mismatch")
    limits = motion_limits(spec)
    holds = ranges(spec, "allowed_hold_ranges", total)
    measured = {"profile": spec.get("profile", "kinetic_short"), "thresholds": limits,
                "fps": str(rate), "decoded_frames": total}
    for key in ("placeholder_frames", "full_frame_slams"):
        counts = (probe.get(key), spec.get(key, 0))
        require(all(type(n) is int and 0 <= n <= total for n in counts), f"{key}: invalid count")
        measured[key] = max(counts)
    for cut in records(spec, "cuts") if "cuts" in spec else []:
        require(not cut.get("placeholder") and cut.get("kind") != "placeholder",
                "placeholder_frames: placeholder in cut list")
    black = outside_windows(ranges(probe, "blank_black_ranges", total),
                            ranges(spec, "allowed_black_ranges", total))
    measured["placeholder_frames"] = max(measured["placeholder_frames"],
                                         probe["placeholder_frames"] + sum(b - a for a, b in black))
    for key in ("static_frame_ratio", "ramp_ratio"):
        measured[key] = number(probe.get(key), key)
        require(measured[key] >= 0, f"{key}: negative measurement")
    require(measured["static_frame_ratio"] <= 1, "static_frame_ratio: must be a fraction")
    duration = "max_continuous_low_motion_s"
    if "low_motion_ranges" in probe:
        low = ranges(probe, "low_motion_ranges", total)
        remaining = outside_windows(low, holds)
        measured["low_motion_ranges"] = low
        measured["unexempted_low_motion_ranges"] = remaining
        measured[duration] = float(max((b - a for a, b in remaining), default=0) / rate)
        if duration in probe:
            raw = float(max((b - a for a, b in low), default=0) / rate)
            require(math.isclose(number(probe[duration], duration), raw, abs_tol=0.0001),
                    f"{duration}: inconsistent with raw low_motion_ranges")
    else:
        require(not holds, "low_motion_ranges: required for allowed_hold_ranges")
        measured[duration] = number(probe.get(duration), duration)
        require(measured[duration] >= 0, f"{duration}: negative measurement")

    error = accent_error(spec, total)
    if error is not None:
        require(probe.get("has_audio", True) is True, "audio_transient_frames: no audio track")
    if "accent_max_error_frames" in probe:
        reported = number(probe["accent_max_error_frames"], "accent_max_error_frames")
        require(reported >= 0, "accent_max_error_frames: negative measurement")
        error = max(reported, error or 0)
    measured["accent_max_error_frames"] = error
    for key in ("mean_motion", "p10", "p95"):
        if key in probe:
            measured[key] = number(probe[key], key)
    if "has_audio" in probe:
        require(type(probe["has_audio"]) is bool, "has_audio: expected boolean")
        measured["has_audio"] = probe["has_audio"]

    violations = []
    for key in ("global_micro_zoom_only", "text_overlay_only_flicker", "noise_only",
                "noise_only_flicker", "noise_only_motion", "grain_only"):
        flag = probe.get(key, False)
        require(type(flag) is bool, f"{key}: expected boolean")
        if flag:
            violations.append(f"{key}: artificial motion")
        if key in probe:
            measured[key] = flag
    for key, limit in {**limits, "placeholder_frames": 0, "full_frame_slams": 3,
                       "accent_max_error_frames": 3}.items():
        value = measured[key]
        if value is not None and (value < limit if key == "ramp_ratio" else value > limit):
            relation = ">=" if key == "ramp_ratio" else "<="
            violations.append(f"{key}: {value:g}, expected {relation} {limit:g}")
    if errors is None:
        require(not violations, " | ".join(violations))
    else:
        errors.extend(violations)
    return measured


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="gate", required=True)
    for name, help_text in (
        ("timeline", "Check cut continuity, source bounds and optional beat grid"),
        ("geometry", "Check declared anchor pairs and safe-zone crops"),
        ("provenance", "Hash authorized sources and check protected generation inputs"),
        ("delivery", "Check decoded frames, codecs, loudness, black frames and silence"),
        ("motion", "Check movement, holds, placeholders, impacts and accent timing"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--spec", type=Path, required=True, help="Edit specification JSON")
        command.add_argument("--out", type=Path, help="Also write the JSON report to this file")
        if name in ("delivery", "motion"):
            inputs = command.add_mutually_exclusive_group(required=True)
            inputs.add_argument("--media", type=Path, help="Encoded file to decode with FFmpeg")
            inputs.add_argument("--probe-json", type=Path, help="Offline measurements for this gate")
    args = parser.parse_args()
    report = {"gate": args.gate, "pass": False, "status": "FAIL", "errors": []}
    try:
        spec = read_json(args.spec)
        if args.gate == "timeline":
            result = timeline(spec)
        elif args.gate == "geometry":
            result = geometry(spec)
        elif args.gate == "provenance":
            result = provenance(spec, args.spec.resolve().parent)
        else:
            report["evidence"] = "offline" if args.probe_json else "decoded"
            decoder = probe_motion if args.gate == "motion" else probe_media
            probe = read_json(args.probe_json) if args.probe_json else decoder(args.media)
            result = motion(spec, probe, report["errors"]) if args.gate == "motion" else delivery(spec, probe)
        report["measurements"] = result
        if not report["errors"]:
            report.update({"pass": True, "status": "PASS"})
    except subprocess.CalledProcessError as exc:
        report["errors"].append(f"{exc.cmd[0]} exited {exc.returncode}: {exc.stderr[-500:]}")
    except (OSError, ValueError, OverflowError) as exc:
        report["errors"].append(str(exc))

    output = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    sys.stdout.write(output)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

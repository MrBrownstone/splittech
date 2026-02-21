from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class Segment:
    name: str
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def parse_timestamp(raw: str) -> float:
    text = raw.strip()
    if not text:
        raise ValueError("timestamp is empty")

    if ":" not in text:
        return _parse_non_negative_float(text, label="seconds")

    parts = text.split(":")
    if len(parts) == 2:
        minutes = _parse_non_negative_int(parts[0], label="minutes")
        seconds = _parse_non_negative_float(parts[1], label="seconds")
        return minutes * 60 + seconds
    if len(parts) == 3:
        hours = _parse_non_negative_int(parts[0], label="hours")
        minutes = _parse_non_negative_int(parts[1], label="minutes")
        seconds = _parse_non_negative_float(parts[2], label="seconds")
        return hours * 3600 + minutes * 60 + seconds

    raise ValueError(f"invalid timestamp format: {raw!r}")


def _parse_non_negative_int(raw: str, *, label: str) -> int:
    text = raw.strip()
    if not re.fullmatch(r"\d+", text):
        raise ValueError(f"{label} must be an integer, got {raw!r}")
    return int(text)


def _parse_non_negative_float(raw: str, *, label: str) -> float:
    text = raw.strip()
    if not re.fullmatch(r"\d+(?:\.\d+)?", text):
        raise ValueError(f"{label} must be numeric, got {raw!r}")
    return float(text)


def parse_segments_file(path: Path) -> list[Segment]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        segments = _parse_csv_segments(path)
    elif suffix in {".json"}:
        segments = _parse_json_segments(path)
    elif suffix in {".yaml", ".yml"}:
        segments = _parse_yaml_segments(path)
    else:
        segments = _parse_text_segments(path)

    _validate_segments(segments)
    return segments


def _parse_csv_segments(path: Path) -> list[Segment]:
    with path.open("r", encoding="utf-8", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            has_header = csv.Sniffer().has_header(sample)
        except csv.Error:
            has_header = False

        if has_header:
            rows = list(csv.DictReader(f))
            return [_segment_from_mapping(row, f"{path}:{i + 2}") for i, row in enumerate(rows)]

    segments: list[Segment] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        for i, row in enumerate(reader, start=1):
            if not row:
                continue
            segments.append(_segment_from_sequence(row, f"{path}:{i}"))
    return segments


def _parse_json_segments(path: Path) -> list[Segment]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, dict):
        data = data.get("segments")
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list or a dict with 'segments'")

    return [_segment_from_mapping(item, f"{path}:{i + 1}") for i, item in enumerate(data)]


def _parse_yaml_segments(path: Path) -> list[Segment]:
    try:
        import yaml  # type: ignore
    except ModuleNotFoundError as exc:
        raise ValueError(
            "YAML requires PyYAML. Install with: pip install pyyaml"
        ) from exc

    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if isinstance(data, dict):
        data = data.get("segments")
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list or a dict with 'segments'")

    return [_segment_from_mapping(item, f"{path}:{i + 1}") for i, item in enumerate(data)]


def _parse_text_segments(path: Path) -> list[Segment]:
    segments: list[Segment] = []
    with path.open("r", encoding="utf-8") as f:
        for i, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            if "->" in line:
                parts = [part.strip() for part in line.split("->")]
                if len(parts) != 3:
                    raise ValueError(f"{path}:{i}: expected 'start -> end -> name'")
                start, end, name = parts[0], parts[1], parts[2]
                segments.append(
                    Segment(name=name, start=parse_timestamp(start), end=parse_timestamp(end))
                )
                continue

            row = next(csv.reader([line]))
            segments.append(_segment_from_sequence(row, f"{path}:{i}"))
    return segments


def _segment_from_mapping(mapping: object, source: str) -> Segment:
    if not isinstance(mapping, dict):
        raise ValueError(f"{source}: expected object/dict segment, got {type(mapping).__name__}")

    start = _first(mapping, "start", "from", "begin")
    end = _first(mapping, "end", "to", "stop")
    name = _first(mapping, "name", "title", "label")

    if start is None or end is None or name is None:
        raise ValueError(
            f"{source}: segment must include name/title/label + start/from + end/to"
        )

    return Segment(name=str(name).strip(), start=parse_timestamp(str(start)), end=parse_timestamp(str(end)))


def _segment_from_sequence(row: list[str], source: str) -> Segment:
    tokens = [token.strip() for token in row if token.strip()]
    if len(tokens) < 3:
        raise ValueError(f"{source}: expected at least 3 fields")

    # Accept both:
    # 1) start,end,name
    # 2) name,start,end
    first_is_time = _looks_like_timestamp(tokens[0]) and _looks_like_timestamp(tokens[1])
    second_is_time = _looks_like_timestamp(tokens[1]) and _looks_like_timestamp(tokens[2])

    if first_is_time:
        return Segment(
            name=tokens[2],
            start=parse_timestamp(tokens[0]),
            end=parse_timestamp(tokens[1]),
        )
    if second_is_time:
        return Segment(
            name=tokens[0],
            start=parse_timestamp(tokens[1]),
            end=parse_timestamp(tokens[2]),
        )

    raise ValueError(f"{source}: could not infer format, use start,end,name or name,start,end")


def _looks_like_timestamp(text: str) -> bool:
    return bool(re.fullmatch(r"\d+(?::\d+(?::\d+(?:\.\d+)?)?)?", text.strip()))


def _first(mapping: dict[str, object], *keys: str) -> object | None:
    for key in keys:
        if key in mapping:
            return mapping[key]
    return None


def _validate_segments(segments: Iterable[Segment]) -> None:
    checked = list(segments)
    if not checked:
        raise ValueError("no segments found")

    for i, seg in enumerate(checked, start=1):
        if not seg.name.strip():
            raise ValueError(f"segment #{i} has an empty name")
        if seg.end <= seg.start:
            raise ValueError(
                f"segment #{i} ({seg.name}) has end <= start "
                f"({format_seconds(seg.end)} <= {format_seconds(seg.start)})"
            )


def safe_filename(text: str, *, index: int) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", text.strip())
    slug = slug.strip("._")
    if not slug:
        slug = f"clip_{index:02d}"
    return slug


def format_seconds(seconds: float) -> str:
    return f"{seconds:.3f}".rstrip("0").rstrip(".")


def build_ffmpeg_cmd(
    input_path: Path,
    output_path: Path,
    segment: Segment,
    *,
    mode: str,
    overwrite: bool,
    video_codec: str,
    audio_codec: str,
    audio_bitrate: str,
    crf: int,
    preset: str,
) -> list[str]:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if mode == "copy":
        cmd.extend(
            [
                "-ss",
                format_seconds(segment.start),
                "-i",
                str(input_path),
                "-t",
                format_seconds(segment.duration),
                "-map",
                "0",
                "-c",
                "copy",
                "-movflags",
                "+faststart",
            ]
        )
    else:
        cmd.extend(
            [
                "-i",
                str(input_path),
                "-ss",
                format_seconds(segment.start),
                "-t",
                format_seconds(segment.duration),
                "-map",
                "0",
                "-c:v",
                video_codec,
                "-preset",
                preset,
                "-crf",
                str(crf),
                "-c:a",
                audio_codec,
                "-b:a",
                audio_bitrate,
                "-movflags",
                "+faststart",
            ]
        )

    cmd.append("-y" if overwrite else "-n")
    cmd.append(str(output_path))
    return cmd


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="splittech",
        description="Split one long video into technique clips from a segments file.",
    )
    parser.add_argument("input", type=Path, help="Input video path")
    parser.add_argument("segments", type=Path, help="Segments file: txt/csv/json/yaml")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("clips"),
        help="Output directory (default: ./clips)",
    )
    parser.add_argument(
        "--mode",
        choices=["copy", "accurate"],
        default="copy",
        help="copy: fast, no re-encode. accurate: slower, precise cut (re-encode).",
    )
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    parser.add_argument("--dry-run", action="store_true", help="Print ffmpeg commands only")
    parser.add_argument(
        "--ext",
        default=None,
        help="Output extension (default: input extension without dot)",
    )

    parser.add_argument("--video-codec", default="libx264", help="Accurate mode video codec")
    parser.add_argument("--audio-codec", default="aac", help="Accurate mode audio codec")
    parser.add_argument("--audio-bitrate", default="192k", help="Accurate mode audio bitrate")
    parser.add_argument("--crf", type=int, default=18, help="Accurate mode CRF")
    parser.add_argument("--preset", default="medium", help="Accurate mode preset")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if shutil.which("ffmpeg") is None:
        print("Error: ffmpeg is not installed or not in PATH.", file=sys.stderr)
        return 2
    if not args.input.exists():
        print(f"Error: input video not found: {args.input}", file=sys.stderr)
        return 2
    if not args.segments.exists():
        print(f"Error: segments file not found: {args.segments}", file=sys.stderr)
        return 2

    try:
        segments = parse_segments_file(args.segments)
    except Exception as exc:
        print(f"Error parsing segments: {exc}", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    extension = (args.ext or args.input.suffix.lstrip(".") or "mp4").lstrip(".")

    print(f"Loaded {len(segments)} segments from {args.segments}")
    print(f"Output directory: {args.out_dir}")
    print(f"Mode: {args.mode}")

    for index, segment in enumerate(segments, start=1):
        filename = f"{index:02d}_{safe_filename(segment.name, index=index)}.{extension}"
        output_path = args.out_dir / filename
        cmd = build_ffmpeg_cmd(
            input_path=args.input,
            output_path=output_path,
            segment=segment,
            mode=args.mode,
            overwrite=args.overwrite,
            video_codec=args.video_codec,
            audio_codec=args.audio_codec,
            audio_bitrate=args.audio_bitrate,
            crf=args.crf,
            preset=args.preset,
        )
        print(
            f"[{index}/{len(segments)}] "
            f"{segment.name}: {format_seconds(segment.start)} -> {format_seconds(segment.end)}"
        )
        if args.dry_run:
            print(" ", " ".join(cmd))
            continue

        try:
            subprocess.run(cmd, check=True)
        except subprocess.CalledProcessError as exc:
            print(f"Error while creating {output_path.name}: {exc}", file=sys.stderr)
            return 1

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

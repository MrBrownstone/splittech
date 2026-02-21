# splittech

Split one long training video into clean technique clips with `ffmpeg`.

## What it supports

- Timestamp formats: `84`, `1:24`, `01:24`, `01:02:03.5`
- Segments files: `.txt`, `.csv`, `.json`, `.yaml`/`.yml`
- Fast mode (`copy`) and precise mode (`accurate`)

## Install

From this folder:

```bash
python3 -m pip install -e .
```

## Segments file examples

### Text (`segments.txt`)

```txt
1:24 -> 3:45 -> crucifix choke
3:52 -> 4:24 -> canto choke
4:27 -> 5:10 -> arm triangle
```

### CSV (`segments.csv`)

```csv
name,start,end
crucifix choke,1:24,3:45
canto choke,3:52,4:24
arm triangle,4:27,5:10
```

### JSON (`segments.json`)

```json
[
  {"name": "crucifix choke", "start": "1:24", "end": "3:45"},
  {"name": "canto choke", "start": "3:52", "end": "4:24"}
]
```

### YAML (`segments.yaml`)

Requires `pip install pyyaml`.

```yaml
segments:
  - name: crucifix choke
    start: "1:24"
    end: "3:45"
  - name: canto choke
    start: "3:52"
    end: "4:24"
```

## Run

Fast split, no re-encode:

```bash
splittech rolling.mp4 segments.txt --out-dir clips
```

Accurate split (re-encode):

```bash
splittech rolling.mp4 segments.txt --mode accurate --out-dir clips
```

Preview commands only:

```bash
splittech rolling.mp4 segments.txt --dry-run
```

Without installing, run directly from source:

```bash
PYTHONPATH=src python3 -m splittech rolling.mp4 segments.txt --out-dir clips
```

## Output naming

Files are emitted as:

- `01_crucifix_choke.mp4`
- `02_canto_choke.mp4`

## Notes

- `copy` mode is fastest but may cut at nearby keyframes.
- `accurate` mode is slower but frame-precise.

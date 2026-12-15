#!/usr/bin/env python3
"""Review decoded video frames. Local, read-only inputs. Requires Python 3.9+, Pillow 9.1+ and FFmpeg/ffprobe."""
import argparse
import json
import math
import shutil
import subprocess
import sys
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont, ImageStat


def run(args):
    result = subprocess.run([str(x) for x in args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-1400:] or "decoder failed")
    return result.stdout


def tool(hint, name):
    value = shutil.which(str(hint or name))
    if not value:
        raise ValueError(f"Cannot find {name}. Set --{name} or PATH.")
    return Path(value).resolve()


def probe(path, ffprobe):
    if not path.is_file():
        raise ValueError(f"Missing local input: {path}")
    args = [ffprobe, "-v", "error", "-select_streams", "v:0", "-of", "json"]
    data = json.loads(run(args + ["-show_streams", path]))["streams"]
    if not data:
        raise ValueError(f"No video: {path}")
    info = data[0]
    frames = str(info.get("nb_frames", ""))
    if not frames.isdigit() or not int(frames):
        counted = json.loads(run(args + ["-count_frames", "-show_entries", "stream=nb_read_frames", path]))
        frames = counted["streams"][0].get("nb_read_frames", "")
    if not str(frames).isdigit() or int(frames) <= 0:
        raise ValueError(f"Unknown decoded length: {path}")
    fps = info.get("avg_frame_rate", "0/0")
    try:
        rate = float(Fraction(fps))
    except (ValueError, ZeroDivisionError):
        rate = 0
    return {"frames": int(frames), "avg_frame_rate": fps, "fps_estimate": rate,
            "nominal_rate": info.get("r_frame_rate"), "size": [info["width"], info["height"]],
            "pixel_format": info.get("pix_fmt")}


def selected(src, indices, folder, width, ffmpeg):
    """Decode from frame zero. No seek-rounding errors. Keep command lengths bounded on Windows."""
    ordered = sorted(indices)
    files = {}
    for k in range(0, len(ordered), 650):
        batch = ordered[k:k+650]
        pattern = folder / (f"b{k:05}_" + "%06d.png")
        groups = []
        for n in batch:
            if groups and groups[-1][1] == n-1:
                groups[-1][1] = n
            else:
                groups.append([n, n])
        condition = "+".join(f"between(n,{i},{j})" if i != j else f"eq(n,{i})" for i, j in groups)
        vf = f"select='{condition}',scale={width}:max(2\\,round({width}/dar/2)*2):flags=lanczos,setsar=1"
        run([ffmpeg, "-nostdin", "-loglevel", "error", "-xerror", "-threads", "4", "-i", src,
             "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", vf, "-frames:v", len(batch),
             "-fps_mode", "passthrough", "-threads", "2", "-pix_fmt", "rgb24", "-start_number", "1", pattern])
        for j, n in enumerate(batch, 1):
            file = folder / f"b{k:05}_{j:06}.png"
            if not file.is_file():
                raise ValueError(f"Frame count mismatch. Could not decode F{n} in {src.name}.")
            files[n] = file
    return files


def integer(x, field):
    if type(x) is not int:
        raise ValueError(f"{field} must be a zero-based integer frame index")
    return x


def make_shots(args, ffprobe):
    rows = [{"start": args.start, "end": args.end, "beats": args.beats}]
    base = Path.cwd()
    if args.shots:
        if args.start or args.end is not None or args.beats:
            raise ValueError("Put start, end and beats inside each JSON row when using --shots")
        base = args.shots.resolve().parent
        rows = json.loads(args.shots.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty JSON array of shots")
    sources, shots = {}, []
    for idx, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Invalid row {idx}")
        file = (base / row["file"]).resolve() if "file" in row else args.video.resolve() if args.video else None
        if not file:
            raise ValueError(f"No video path in row {idx} or command line")
        if file not in sources:
            sources[file] = probe(file, ffprobe)
        info = sources[file]
        count = info["frames"]
        a = integer(row.get("start", row.get("a", 0)), "start")
        end = row.get("end", row.get("b"))
        b = count if end is None else integer(end, "end")
        if not (0 <= a < b <= count):
            raise ValueError(f"Row {idx}: [{a},{b}) outside {count} frames")
        beats = row.get("beats", [])
        if not isinstance(beats, list) or any(not a <= integer(f, "beat") < b for f in beats):
            raise ValueError(f"Row {idx}: list all beats inside [{a},{b})")
        n = b-a
        enter = min(round(info["fps_estimate"]*.23) or 6, max(0, n//4))
        tail = min(round(info["fps_estimate"]*.13) or 4, max(0, n//5))
        frames = set() if args.only else {a+enter, a+n//2, b-1-tail}
        if n <= 3 and not args.only:
            frames.update(range(a,b))
        for f in beats:
            frames.update(range(max(a, f-args.radius), min(b, f+args.radius+1)))
        if args.edges:
            for f in (a,b):
                frames.update(range(max(0, f-args.edges), min(count, f+args.edges)))
        if not frames:
            raise ValueError(f"Row {idx}: --only needs beats or --edges")
        hashes = sorted({a+int((i+.5)*n/args.hash_samples) for i in range(args.hash_samples)}) if args.compare else []
        shots.append({"id": idx, "name": str(row.get("name") or row.get("key") or file.stem),
                      "file": str(file), "start": a, "end": b, "beats": beats,
                      "frames": sorted(frames), "hash_frames": hashes})
        if "source" in row or "src_in" in row or "src_out" in row:
            key = row.get("source")
            if not isinstance(key,str) or not key.strip():
                raise ValueError(f"Row {idx}: source must be a stable, nonempty string")
            shots[-1]["source"] = key.strip()
            if "src_in" in row or "src_out" in row:
                times = [row.get(z) for z in ("src_in","src_out")]
                if not all(type(t) in (float,int) and math.isfinite(t) for t in times) or times[0]==times[1]:
                    raise ValueError(f"Row {idx}: specify two distinct source times in seconds")
                shots[-1]["source_span_seconds"] = sorted(times)
    return sources, shots


def common_sources(shots):
    # Only explicitly mapped source media. File names and edit timeline times are insufficient.
    pairs = []
    for a, b in combinations([s for s in shots if s.get("source")], 2):
        if a["source"]!=b["source"]:
            continue
        x, y = (s.get("source_span_seconds") for s in (a,b))
        sec = None if not x or not y else round(max(0, min(x[1],y[1])-max(x[0],y[0])),6)
        pairs.append({"shots":[a["id"], b["id"]],"overlap_seconds":sec})
    return pairs


def fingerprint(file):
    with Image.open(file) as im:
        gray = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    if ImageStat.Stat(gray).stddev[0] < 6:
        return None
    w = 0
    for y in range(8):
        for x in range(8):
            w = (w << 1) | int(gray.getpixel((x,y)) > gray.getpixel((x+1,y)))
    return w


def compare(shots, pictures, limit):
    hashed = {}
    for shot in shots:
        hashes = [(n, fingerprint(pictures[shot["file"]][n])) for n in shot["hash_frames"]]
        hashed[shot["id"]] = [(n, h) for n, h in hashes if h is not None]
        shot["usable_hash_samples"] = len(hashed[shot["id"]])
    suspects = []
    for a, b in combinations(shots, 2):
        X, Y = hashed[a["id"]], hashed[b["id"]]
        # Order-preserving, one-to-one matches. No frame can count twice in a pair.
        prev = [(0, 0, []) for _ in range(len(Y)+1)]
        for i, x in X:
            cur = [(0, 0, [])]
            for k, (j, y) in enumerate(Y):
                dist = bin(x ^ y).count("1")
                best = max(prev[k+1], cur[-1])
                if dist <= limit:
                    n, cost, pairs = prev[k]
                    best = max(best, (n+1, cost-dist, pairs+[[i,j,dist]]))
                cur.append(best)
            prev = cur
        hits, cost, pairs = prev[-1]
        if hits >= 2:
            suspects.append({"shots": [a["id"], b["id"]], "hits": hits,
                             "mean_hamming": round(-cost/hits, 2), "matched_frames_and_distance": pairs})
    return sorted(suspects, key=lambda row:(-row["hits"],row["mean_hamming"]))


def font(size):
    for path in ("msyh.ttc", "NotoSansCJK-Regular.ttc", "DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def sheets(shots, images, out, cols, width, rows):
    tiles = [(shot, n) for shot in shots for n in shot["frames"]]
    size = min(24, max(13, width//28))
    face = font(size)
    names = []
    gap = max(3, width//100)
    for start in range(0, len(tiles), cols*rows):
        page = tiles[start:start+cols*rows]
        heights = []
        for shot,n in page:
            with Image.open(images[shot["file"]][n]) as im:
                heights.append(im.height)
        h = max(heights)
        row_height = h+size*2+gap
        canvas = Image.new("RGB", ((width+gap)*min(len(page),cols)+gap, row_height*((len(page)+cols-1)//cols)+gap), "#151C21")
        draw = ImageDraw.Draw(canvas)
        for idx, (shot,n) in enumerate(page):
            x = gap+(idx%cols)*(width+gap)
            y = gap+(idx//cols)*row_height
            with Image.open(images[shot["file"]][n]) as im:
                canvas.paste(im, (x,y+(h-im.height)//2))
            state = "*" if n in shot["beats"] else ">" if not shot["start"] <= n < shot["end"] else ""
            label = f"{shot['id']:02}   F{n}{state}   " + shot["name"].replace("\n"," ")[:80]
            while len(label)>1 and draw.textlength(label,font=face)>width-10:
                label = label[:-1]
            draw.text((x+4,y+h+size//4),label,font=face,fill="#6FE3BB" if state=="*" else "#F0F3F6")
        name = f"sheet_{len(names)+1:03}.png"
        canvas.save(out / name)
        names.append(name)
    return names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, nargs="?", help="local video. Indices always start at decoded F0.")
    parser.add_argument("--out", type=Path, required=True, help="new directory, never overwritten")
    parser.add_argument("--shots", type=Path, help="JSON array with optional file, name, start, end, beats")
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int, help="exclusive")
    parser.add_argument("--beats", type=lambda s:[int(n) for n in s.split(",")], default=[], help="absolute frame numbers, e.g. 30,72")
    parser.add_argument("--only", action="store_true", help="disable the three default scene samples")
    parser.add_argument("--radius", type=int, default=2, help="neighboring frames on each side of beats")
    parser.add_argument("--edges", type=int, default=0, help="include N frames before and after each cut")
    parser.add_argument("--width", type=int, default=480, help="tile width in pixels")
    parser.add_argument("--cols", type=int, default=3)
    parser.add_argument("--rows", type=int, default=4)
    parser.add_argument("--compare", action="store_true", help="flag potential repeated shots for visual review")
    parser.add_argument("--hash-samples", type=int, default=5)
    parser.add_argument("--threshold", type=int, default=7, help="max Hamming distance, out of 64")
    parser.add_argument("--ffmpeg")
    parser.add_argument("--ffprobe")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new --out directory")
    if not (128 <= args.width <= 4096 and 1 <= args.cols <= 8 and 1 <= args.rows <= 10
            and 0 <= args.radius <= 240 and 0 <= args.edges <= 240
            and 2 <= args.hash_samples <= 32 and 0 <= args.threshold <= 64):
        parser.error("check image dimensions, grid, sample count, radius, edges and hash threshold")
    ffmpeg = tool(args.ffmpeg, "ffmpeg")
    sibling = ffmpeg.with_name("ffprobe"+ffmpeg.suffix)
    ffprobe = tool(args.ffprobe or (sibling if sibling.is_file() else None), "ffprobe")
    sources, shots = make_shots(args, ffprobe)
    args.out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(dir=args.out, prefix="_decode_") as work:
        pictures = {}
        for idx, path in enumerate(sources):
            indices = {f for row in shots if row["file"]==str(path) for f in row["frames"]+row["hash_frames"]}
            folder = Path(work) / str(idx)
            folder.mkdir()
            pictures[str(path)] = selected(path, indices, folder, args.width, ffmpeg)
        candidates = compare(shots, pictures, args.threshold) if args.compare else None
        pages = sheets(shots,pictures,args.out,args.cols,args.width,args.rows)
    report = {"index": "decoded, zero-based, end exclusive. * = beat, > = outside shot.",
              "sources": {str(k):v for k,v in sources.items()}, "shots": shots, "sheets": pages,
              "threshold": args.threshold if args.compare else None, "visual_candidates": candidates,
              "same_source_pairs": common_sources(shots),
              "warning": "Candidates are not proof. Verify the actual edit, source time overlap, crops and retimes."}
    (args.out/"review.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(shots)} shot(s), {len(pages)} sheet(s). "+(f"{len(candidates)} candidate pair(s)." if args.compare else "Comparison off."))


if __name__=="__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, RuntimeError, KeyError) as e:
        sys.exit(f"Review failed: {e}")

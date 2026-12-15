#!/usr/bin/env python3
"""动感体检：用成片和构建脚本做两项客观检查。

1. 视频：逐帧算画面变化，找出"空转段"（几乎不动）和"低能量段"（只有细小变化）。
2. 脚本：统计手写表达式和库调用里各类缓动的使用次数，看慢进慢出是否占了大头。

它只能发现问题，不能证明动画好看。通过了仍要连播看。

用法:
  python feel_check.py --video scene.mp4 [--hold 90-120] [--ffmpeg path]
  python feel_check.py --jsx build.jsx
  两个参数可以一起给。--hold 是允许留读的帧段，可以给多个，逗号分隔，如 140-170,200-215。
"""
import argparse
import math
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

W, H = 320, 180
STILL = 0.3      # 变化像素 < 0.3%：几乎不动
LOW = 1.5        # 变化像素 < 1.5%：只有细小变化

def rate(path, ffprobe):
    raw = subprocess.check_output([ffprobe, '-v', 'error', '-select_streams', 'v:0',
                                   '-show_entries', 'stream=avg_frame_rate',
                                   '-of', 'default=nw=1:nk=1', str(path)])
    try:
        fps = float(Fraction(raw.decode().strip()))
        if fps <= 0 or not math.isfinite(fps):
            raise ValueError
        return fps
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ValueError('Cannot determine frame rate. Set --fps for a constant-rate clip.')


def frames_activity(video, ffmpeg):
    cmd = [ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-i', str(video),
           '-map', '0:v:0', '-vf', f'scale={W}:{H},format=gray',
           '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']
    act, prev = [], None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        for frame in iter(lambda: proc.stdout.read(W * H), b''):
            if len(frame) != W * H:
                raise ValueError("Incomplete decoded frame")
            cur = frame[::4]
            if prev is not None:
                changed = sum(1 for a, b in zip(cur, prev) if abs(a - b) > 8)
                act.append(100.0 * changed / len(cur))
            prev = cur
        if proc.wait():
            raise ValueError("FFmpeg decode failed")
    if not act:
        raise ValueError("Need at least two video frames")
    return act


def spans(act, limit, minlen, holds):
    out, start = [], None
    for i, v in enumerate(act + [999]):
        if v < limit and not any(a <= i <= b for a, b in holds):
            start = i if start is None else start
        else:
            if start is not None and i - start >= minlen:
                out.append((start, i - 1))
            start = None
    return out


def check_video(video, ffmpeg, holds, fps):
    act = frames_activity(video, ffmpeg)
    n = len(act) + 1
    if any(end >= n for _, end in holds):
        raise ValueError("Hold outside decoded frame range")
    still = spans(act, STILL, math.ceil(0.5 * fps), holds)
    low = spans(act, LOW, math.ceil(1.5 * fps), holds)
    print(f'\n[视频] {video}  共 {n} 帧，按 {fps:.4f} fps 估算')
    print(f'  有明显变化的帧: {100.0 * sum(v >= STILL for v in act) / len(act):.0f}%')
    bad = False
    for a, b in still:
        bad = True
        tail = '（结尾）' if b >= n - 3 else ''
        print(f'  ✗ 空转 F{a}-F{b}，{(b - a + 1) / fps:.2f} 秒{tail}：画面几乎不动。要么给结果一个落点动作，要么提前交给下一镜')
    for a, b in low:
        if not any(x <= a and b <= y for x, y in still):
            bad = True
            print(f'  ✗ 低能量 F{a}-F{b}，{(b - a + 1) / fps:.2f} 秒：只有细小元素在动。检查主视觉是否太小、动作是否太慢太细')
    if not bad:
        print('  ✓ 没有超长空转或低能量段')


def check_jsx(path):
    t = open(path, encoding='utf-8', errors='ignore').read()
    # 手写的局部缓动函数调用，如 s(12,30)、o(5,20)
    hand = {k: len(re.findall(r'(?<![\w.])' + k + r'\s*\(\s*-?\d', t))
            for k in ['s', 'j', 'imp', 'o', 'k', 'glide', 'arrive', 'settle']}
    lib = {k: len(re.findall(r"""["']""" + k + r"""["']""", t))
           for k in ['smooth', 'out', 'fast', 'back', 'spring']}
    soft = hand['s'] + hand['j'] + hand['glide'] + lib['smooth']
    firm = hand['o'] + hand['k'] + hand['arrive'] + hand['settle'] + sum(lib.values()) - lib['smooth']
    print(f'\n[脚本] {path}  按名称估算，需人工核对')
    print('  手写函数', hand)
    print('  曲线名称', lib)
    if not soft + firm:
        print('  未识别出足够的缓动调用，无法估算比例。')
        return
    share = 100.0 * soft / max(1, soft + firm)
    if share > 35:
        print(f'  ✗ 慢进慢出占 {share:.0f}%。进场、落位、描线、进度条、展开都应改成缓出或回弹，slow-in-out 只留给两端都静止的平移和镜头')
    else:
        print(f'  ✓ 慢进慢出占 {share:.0f}%')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video')
    ap.add_argument('--jsx')
    ap.add_argument('--hold', default='')
    ap.add_argument('--ffmpeg', default=shutil.which('ffmpeg') or 'ffmpeg')
    ap.add_argument('--ffprobe')
    ap.add_argument('--fps', type=float, help='Override average rate for constant-rate footage')
    a = ap.parse_args()
    if not a.video and not a.jsx:
        ap.error('give --video and/or --jsx')
    if not a.video and (a.hold or a.fps is not None):
        ap.error('--hold and --fps require --video')
    if a.video:
        video = Path(a.video).resolve()
        if not video.is_file():
            ap.error('expected a local video file')
        holds = []
        for pair in a.hold.split(',') if a.hold else []:
            if not re.fullmatch(r'[0-9]+-[0-9]+', pair):
                ap.error('use --hold 20-40,90-100')
            start, end = map(int, pair.split('-'))
            if start > end:
                ap.error('invalid hold range')
            holds.append((start, end))
        exe = Path(shutil.which(a.ffmpeg) or a.ffmpeg)
        sibling = exe.with_name("ffprobe" + exe.suffix)
        probe = a.ffprobe or (str(sibling.resolve()) if sibling.is_file() else "ffprobe")
        fps = rate(video, probe) if a.fps is None else a.fps
        if not math.isfinite(fps) or fps <= 0:
            ap.error('expected positive fps')
        check_video(video, a.ffmpeg, holds, fps)
    if a.jsx:
        check_jsx(a.jsx)


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Check failed: {exc}")

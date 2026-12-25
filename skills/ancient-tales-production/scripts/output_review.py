"""Optional offline frame sequence and decoded media checks. No approval."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess


def sequence(folder, prefix, first, count, padding, suffix='.png'):
    if first < 0 or count < 1 or not 1 <= padding <= 16 or Path(prefix + '0' + suffix).name != prefix + '0' + suffix:
        raise ValueError('Invalid sequence')
    expected = {f'{prefix}{n:0{padding}d}{suffix}': n for n in range(first, first + count)}
    pattern = re.compile(re.escape(prefix) + r'\d+' + re.escape(suffix))
    stale = sorted(p.name for p in folder.iterdir() if pattern.fullmatch(p.name) and p.name not in expected)
    missing, repeats, last = [], [], None
    for name, n in expected.items():
        path = folder / name
        if not path.is_file() or not path.stat().st_size:
            missing.append(n)
            last = None
            continue
        current = hashlib.sha256(path.read_bytes()).digest()
        if current == last:
            repeats.append(n)
        last = current
    return dict(status='revise' if missing else 'pass', missing_or_empty=missing,
                repeated_after_previous=repeats, stale_or_mispadded=stale)


def decode(path, fps, total, audio=False):
    if fps <= 0 or total <= 0:
        raise ValueError('Positive fps and frame count required')
    path = str(path.resolve(strict=True))
    probe = subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',path],
                           capture_output=True, check=True, text=True)
    streams = json.loads(probe.stdout)['streams']
    video = next((s for s in streams if s['codec_type'] == 'video'), None)
    sound = [s for s in streams if s['codec_type'] == 'audio']
    if not video:
        raise ValueError('No video')
    # Decode actual frames, do not trust container frame totals or duplicate frames at output.
    command = ['ffmpeg','-nostdin','-v','info','-xerror','-threads','1','-filter_threads','1',
               '-i',path,'-map','0:v:0','-map','0:a?', '-vf',
               'scale=160:-2,blackdetect=d=0.08,freezedetect=d=0.5',
               '-fps_mode','passthrough','-threads','1','-progress','pipe:1','-f','null','-']
    run = subprocess.run(command, capture_output=True, text=True, check=True)
    counts = re.findall(r'^frame=(\d+)', run.stdout, re.M)
    if not counts or 'progress=end' not in run.stdout:
        raise ValueError('Incomplete decode')
    count = int(counts[-1])
    issues = []
    if count != total or Fraction(video['avg_frame_rate']) != fps:
        issues.append('frame count or average rate')
    if audio and not sound:
        issues.append('missing required audio')
    fields = ('codec_name','width','height','pix_fmt','color_space','color_transfer','channels',
              'start_time','duration','avg_frame_rate')
    return dict(status='revise' if issues else 'pass', decoded_frames=count, issues=issues,
                streams=[{k:s[k] for k in fields if k in s} for s in [video]+sound],
                signals=[line.split(']')[-1].strip() for line in run.stderr.splitlines()
                         if 'black_start:' in line or 'lavfi.freezedetect.' in line],
                visual_review='pending', listening='pending' if sound else 'no audio')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='mode', required=True)
    seq = modes.add_parser('sequence')
    seq.add_argument('folder', type=Path)
    seq.add_argument('prefix')
    for key in ('first', 'count', 'padding'):
        seq.add_argument(key, type=int)
    seq.add_argument('--suffix', default='.png')
    media = modes.add_parser('decode')
    media.add_argument('path', type=Path)
    media.add_argument('fps', type=int)
    media.add_argument('total', type=int)
    media.add_argument('--audio', action='store_true')
    opts = vars(p.parse_args())
    op = opts.pop('mode')
    try:
        report = (sequence if op == 'sequence' else decode)(**opts)
    except (ValueError, OSError, ZeroDivisionError, subprocess.CalledProcessError) as error:
        p.error(str(error))
    print(json.dumps(report, ensure_ascii=False))
    return int(report['status'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())

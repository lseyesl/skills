"""Make a 1:1 before/after plate for the same shot, crop and evaluated poses."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def load_take(directory):
    review = json.loads((directory / 'review.json').read_text(encoding='utf-8'))
    clip = directory / 'preview' / 'clip-000'
    poses = json.loads((clip / 'poses.json').read_text(encoding='utf-8'))
    return review, poses, clip / 'frames'


def compare(before, after, frames, crop, output):
    left, old_poses, old_frames = load_take(before)
    right, new_poses, new_frames = load_take(after)
    shot_fields = ('clip', 'fps', 'frames', 'start_frame')
    if any(left[k] != right[k] for k in shot_fields) or old_poses != new_poses:
        raise ValueError('Compare the same clip and evaluated motion in both takes')
    if not frames or len(frames) != len(set(frames)):
        raise ValueError('Choose distinct shot frame numbers')
    board = None
    frame_size = None
    label_height = 24
    for row, frame in enumerate(frames):
        index = frame - left['start_frame']
        if not 0 <= index < left['frames']:
            raise ValueError(f'Frame {frame} is outside the shot')
        name = f'{index:08d}.png'
        with Image.open(old_frames / name) as old, Image.open(new_frames / name) as new:
            if frame_size is None:
                frame_size = old.size
            if old.size != frame_size or new.size != frame_size:
                raise ValueError('Keep the same output dimensions in both takes')
            x0, y0, x1, y1 = crop or (0, 0, *old.size)
            if not (0 <= x0 < x1 <= old.width and 0 <= y0 < y1 <= old.height):
                raise ValueError('Crop must fall inside both frames')
            width, height = x1 - x0, y1 - y0
            row_height = height + label_height
            if board is None:
                board = Image.new('RGB', (2 * width, len(frames) * row_height), '#323232')
                label = ImageDraw.Draw(board)
            for column, (version, image) in enumerate((('Before', old), ('After', new))):
                patch = image.crop((x0, y0, x1, y1)).convert('RGBA')
                x, y = column * width, row * row_height
                label.text((x + 3, y + 4), f'{version} | F{frame}', fill='white')
                board.paste(patch, (x, y + label_height), patch.getchannel('A'))
    with output.open('xb') as destination:
        board.save(destination, format='PNG')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path, help='earlier rehearse_shot.py output directory')
    parser.add_argument('after', type=Path, help='revised rehearse_shot.py output directory')
    parser.add_argument('--frames', required=True, nargs='+', type=int, help='shot frame numbers')
    parser.add_argument('--crop', nargs=4, type=int, metavar=('LEFT', 'TOP', 'RIGHT', 'BOTTOM'))
    parser.add_argument('--output', required=True, type=Path, help='new PNG file')
    args = parser.parse_args()
    try:
        compare(args.before, args.after, args.frames, args.crop, args.output)
    except (KeyError, ValueError, OSError) as error:
        parser.exit(2, f'{error}\n')

"""read and write pictures and text.  OpenCV cannot open files in folders with non-English names on Windows, and Python there does not write utf-8 by itself"""
import json, os
import numpy as np

def imread(path, flags=1):
    import cv2
    im = cv2.imdecode(np.fromfile(path, np.uint8), flags)
    if im is None:
        raise ValueError(f'not a picture: {path}')
    return im

def imwrite(path, im, quality=92):
    import cv2
    folder = os.path.dirname(os.path.abspath(path)); os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(path)[1].lower() or '.png'
    ok, buf = cv2.imencode(ext, im, [cv2.IMWRITE_JPEG_QUALITY, quality] if ext in ('.jpg', '.jpeg') else [])
    if not ok:
        raise ValueError(f'cannot write {path}')
    buf.tofile(path)

def jload(path):
    with open(path, encoding='utf-8-sig') as f:
        return json.load(f)

def jsave(path, data):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

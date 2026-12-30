#!/usr/bin/env python3
"""Cut every player photo to a face square, once, at build time.

The Egyptian players come from the source as a headshot on a plain background; a Wikimedia
photo is often a full-body training shot, which reads as a random picture inside a small circle.
So each stored photo is downloaded, the largest face is found, and a square around the head and
shoulders is written to data/photos/. A photo with no detectable face, or a face too small to
crop cleanly, is dropped and the player keeps the placeholder.
"""
import hashlib, json, os, subprocess, sys
import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'photos')
REJ = os.path.join(DATA, 'photos_rejected.json')
PH = os.path.join(DATA, 'player_photos.json')
CASCADE = os.environ.get('CASCADE', '/tmp/haar/face.xml')
CAP = int(os.environ.get('CAP', '300'))
SIZE = 300


def load(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def fetch(url, path):
    r = subprocess.run(['curl', '-s', '-L', '-m', '25', '-o', path, '-w', '%{http_code}',
                        '-A', 'zsc-app/1.0 (contact: amini66744@gmail.com)', url],
                       capture_output=True, text=True)
    return r.stdout.strip() == '200' and os.path.getsize(path) > 8000


def main():
    os.makedirs(OUT, exist_ok=True)
    ph = load(PH, {})
    rej = load(REJ, {})
    face = cv2.CascadeClassifier(CASCADE)
    order = [k for k in ph if k not in rej and not str(ph[k]).startswith('data/photos/')]
    print('to crop', len(order), 'capped', min(len(order), CAP))
    made = dropped = 0
    for key in order[:CAP]:
        url = ph[key]
        tmp = '/tmp/_ph.jpg'
        if not fetch(url, tmp):
            rej[key] = 'download'
            continue
        img = cv2.imread(tmp)
        if img is None:
            rej[key] = 'decode'
            continue
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = face.detectMultiScale(gray, 1.1, 5, minSize=(48, 48))
        if len(faces) == 0:
            rej[key] = 'no face'
            ph.pop(key, None)      # a photo we cannot crop to a face is not used at all
            dropped += 1
            continue
        x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
        if fw < w * 0.12 or fw < 70:
            rej[key] = 'face too small'
            ph.pop(key, None)
            dropped += 1
            continue
        cx, cy = x + fw / 2.0, y + fh / 2.0
        side = fw * 2.5
        left = int(max(0, min(w - side, cx - side / 2)))
        top = int(max(0, min(h - side, cy - side * 0.46)))
        side = int(min(side, w - left, h - top))
        if side < 100:
            rej[key] = 'crop too small'
            dropped += 1
            continue
        crop = img[top:top + side, left:left + side]
        crop = cv2.resize(crop, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
        name = hashlib.sha1((key + url).encode()).hexdigest()[:16] + '.jpg'
        cv2.imwrite(os.path.join(OUT, name), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 84])
        ph[key] = 'data/photos/' + name
        made += 1
        if made % 50 == 0:
            save(PH, ph); save(REJ, rej); print('  cropped', made, 'dropped', dropped)
    save(PH, ph)
    save(REJ, rej)
    print('cropped', made, 'dropped', dropped, 'remaining remote', sum(1 for v in ph.values() if str(v).startswith('http')))
    return 0


if __name__ == '__main__':
    sys.exit(main())

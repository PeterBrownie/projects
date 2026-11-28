"""Fetches the artwork a painting puzzle was made from, for "Show the painting".

Usage (Pillow required):
    python3 nonogram/tools/fetch_original.py <art json> <out jpg> [<Commons file title>]

<art json> is a file in tools/art/ saved by tools/pixel-art.html. The image
comes from its "source" (a Wikimedia Commons file page), or from the Commons
file title given, e.g. "File:Farmhouse in Provence, 1888, Vincent van Gogh, NGA.jpg".
It is cropped the way the pixel art was (settings.crop, fractions of the
image), scaled to at most 1200 pixels on its long side and saved as JPEG.

It prints how far the crop, shrunk to the pixel art's size, is from the pixel
art (mean difference per channel, 0-255). The pixel art's palette and
adjustments keep it from 0; a different copy or crop of the picture scores
far worse, so comparing candidates picks the copy the art was made from.
"""
import sys, json, base64, io, urllib.request, urllib.parse
from PIL import Image

UA = {'User-Agent': 'nonogram-art-fetch/1.0'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r:
        return r.read()


def commons_image(title, width=2400):
    api = ('https://commons.wikimedia.org/w/api.php?action=query&prop=imageinfo&iiprop=url'
           '&format=json&iiurlwidth=%d&titles=%s' % (width, urllib.parse.quote(title)))
    page = next(iter(json.loads(get(api))['query']['pages'].values()))
    info = page['imageinfo'][0]
    return Image.open(io.BytesIO(get(info.get('thumburl') or info['url']))).convert('RGB')


def main():
    art_path, out = sys.argv[1], sys.argv[2]
    with open(art_path) as f:
        art = json.load(f)
    if len(sys.argv) > 3:
        title = sys.argv[3]
    else:
        title = urllib.parse.unquote(art['source'].split('/wiki/', 1)[1]).replace('_', ' ')
    im = commons_image(title)
    W, H = im.size
    c = art['settings']['crop']
    box = (round(c['x'] * W), round(c['y'] * H), round((c['x'] + c['w']) * W), round((c['y'] + c['h']) * H))
    im = im.crop(box)
    small = im.resize((art['w'], art['h']), Image.BOX).tobytes()
    px = base64.b64decode(art['pixels'])
    diff = sum(abs(a - b) for a, b in zip(small, px)) / len(px)
    k = 1200 / max(im.size)
    if k < 1:
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    im.save(out, quality=85, optimize=True, progressive=True)
    print('%s: %dx%d, mean difference %.1f' % (title, im.width, im.height, diff))


main()

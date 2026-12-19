"""Draw TVShuffle's logo, app icons, TV banner and splash screen from code, so a rename or recolour is one edit here.

Run from the repository root:  python3 scripts/make_brand_art.py
Needs Pillow and the Inter Display font (any bold sans works: change FONT_*). Writes:
  roku/images/icon_fhd.png, icon_hd.png, splash_fhd.png, wordmark.png
  android-tv/app/src/main/res/drawable-xhdpi/banner_art.png, app_icon.png, wordmark.png, mark.png
  backend/app/admin/static/logo.png
  backend/app/webapp/static/icon-192.png, icon-512.png, apple-touch-icon.png, wordmark.png (phone app)
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
NAME_A, NAME_B = "TV", "SHUFFLE"          # wordmark, two colours
TAGLINE = "YOUR TV · YOUR SHOWS · YOUR SCHEDULE"
BG = (10, 10, 13)                          # near-black theatre
GLOW = (120, 18, 30)                       # deep red spotlight behind the logo
RED = (215, 38, 61)                        # cinema red (play button)
GOLD = (242, 181, 68)                      # marquee gold
WHITE = (246, 243, 236)
FONT_BLACK = "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf"
FONT_MED = "/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf"
SS = 4  # supersampling for smooth edges


def background(w: int, h: int, cx: float = 0.5, cy: float = 0.45, radius: float = 0.75) -> Image.Image:
    """Dark stage with a soft red spotlight."""
    img = Image.new("RGB", (w, h), BG)
    glow = Image.new("RGB", (w // 4, h // 4), BG)
    d = ImageDraw.Draw(glow)
    gw, gh = w // 4, h // 4
    r = radius * max(gw, gh) / 2
    for i in range(40, 0, -1):
        t = i / 40
        col = tuple(int(BG[k] + (GLOW[k] - BG[k]) * (1 - t) ** 1.6) for k in range(3))
        d.ellipse([cx * gw - r * t * 1.4, cy * gh - r * t, cx * gw + r * t * 1.4, cy * gh + r * t], fill=col)
    glow = glow.filter(ImageFilter.GaussianBlur(max(gw, gh) / 30)).resize((w, h), Image.BILINEAR)
    img.paste(glow)
    return img


def mark(size: int) -> Image.Image:
    """The symbol: a TV screen edged with film-strip holes, a red play button inside, a gold shuffle tick."""
    s = size * SS
    im = Image.new("RGBA", (s, int(s * 0.82)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = im.size
    pad = s * 0.04
    # Screen body (gold frame, dark glass)
    d.rounded_rectangle([pad, pad, w - pad, h - pad - s * 0.06], radius=s * 0.13, fill=GOLD)
    inset = s * 0.055
    d.rounded_rectangle([pad + inset, pad + inset, w - pad - inset, h - pad - s * 0.06 - inset], radius=s * 0.09, fill=(20, 18, 24))
    # Film-strip perforations along top and bottom of the glass
    top, bot = pad + inset, h - pad - s * 0.06 - inset
    n = 7
    hw, hh = s * 0.055, s * 0.04
    x0, x1 = pad + inset + s * 0.09, w - pad - inset - s * 0.09
    for i in range(n):
        x = x0 + (x1 - x0) * i / (n - 1)
        for y in (top + s * 0.035, bot - s * 0.035 - hh):
            d.rounded_rectangle([x - hw / 2, y, x + hw / 2, y + hh], radius=hh * 0.3, fill=(58, 52, 64))
    # Play triangle
    cx, cy = w / 2 + s * 0.025, (top + bot) / 2
    r = s * 0.19
    d.polygon([(cx - r * 0.75, cy - r), (cx - r * 0.75, cy + r), (cx + r, cy)], fill=RED)
    # Stand (two little feet)
    fy = h - pad - s * 0.06
    d.rounded_rectangle([w * 0.34, fy - s * 0.01, w * 0.42, fy + s * 0.05], radius=s * 0.015, fill=GOLD)
    d.rounded_rectangle([w * 0.58, fy - s * 0.01, w * 0.66, fy + s * 0.05], radius=s * 0.015, fill=GOLD)
    return im.resize((size, int(size * 0.82)), Image.LANCZOS)


def wordmark(height: int) -> Image.Image:
    """'TV' in gold + 'SHUFFLE' in white, tight caps."""
    hs = height * SS
    f = ImageFont.truetype(FONT_BLACK, int(hs * 1.0))
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    track = hs * 0.02
    def width(t):
        return sum(tmp.textlength(ch, font=f) + track for ch in t) - track
    wa, wb = width(NAME_A), width(NAME_B)
    gap = hs * 0.12
    im = Image.new("RGBA", (int(wa + gap + wb + hs * 0.1), int(hs * 1.25)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 0.0
    for text, col in ((NAME_A, GOLD), (NAME_B, WHITE)):
        for ch in text:
            d.text((x, 0), ch, font=f, fill=col)
            x += tmp.textlength(ch, font=f) + track
        x += gap - track
    im = im.crop(im.getbbox())
    return im.resize((max(1, im.width // SS), max(1, im.height // SS)), Image.LANCZOS)


def tagline(height: int, color=(190, 182, 170)) -> Image.Image:
    f = ImageFont.truetype(FONT_MED, height * SS)
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    track = height * SS * 0.18
    w = sum(tmp.textlength(c, font=f) + track for c in TAGLINE)
    im = Image.new("RGBA", (int(w), int(height * SS * 1.4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 0.0
    for c in TAGLINE:
        d.text((x, 0), c, font=f, fill=color)
        x += tmp.textlength(c, font=f) + track
    im = im.crop(im.getbbox())
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


def lockup(w: int, h: int, with_tag: bool, mark_frac: float = 0.42, word_frac: float = 0.17) -> Image.Image:
    """Mark above the wordmark, centred on a spotlight background."""
    img = background(w, h).convert("RGBA")
    m = mark(int(h * mark_frac / 0.82))
    wm = wordmark(int(h * word_frac))
    if wm.width > w * 0.86:
        wm = wm.resize((int(w * 0.86), int(wm.height * w * 0.86 / wm.width)), Image.LANCZOS)
    parts = [m, wm]
    gaps = [h * 0.06]
    if with_tag:
        t = tagline(max(8, int(h * 0.028)))
        parts.append(t)
        gaps.append(h * 0.045)
    total = sum(p.height for p in parts) + sum(gaps)
    y = (h - total) / 2
    for i, p in enumerate(parts):
        img.alpha_composite(p, (int((w - p.width) / 2), int(y)))
        y += p.height + (gaps[i] if i < len(gaps) else 0)
    return img.convert("RGB")


def side_lockup(w: int, h: int) -> Image.Image:
    """Mark left, wordmark right: for wide, short spaces (Android TV banner)."""
    img = background(w, h, cx=0.5, cy=0.5).convert("RGBA")
    m = mark(int(h * 0.62 / 0.82 * 0.82))
    wm = wordmark(int(h * 0.24))
    gap = int(w * 0.04)
    total = m.width + gap + wm.width
    if total > w * 0.9:
        k = w * 0.9 / total
        m = m.resize((int(m.width * k), int(m.height * k)), Image.LANCZOS)
        wm = wm.resize((int(wm.width * k), int(wm.height * k)), Image.LANCZOS)
        gap = int(gap * k)
        total = m.width + gap + wm.width
    x = int((w - total) / 2)
    img.alpha_composite(m, (x, int((h - m.height) / 2)))
    img.alpha_composite(wm, (x + m.width + gap, int((h - wm.height) / 2)))
    return img.convert("RGB")


def square_icon(size: int) -> Image.Image:
    img = background(size, size, cy=0.5, radius=0.9).convert("RGBA")
    m = mark(int(size * 0.78))
    img.alpha_composite(m, (int((size - m.width) / 2), int((size - m.height) / 2)))
    return img.convert("RGB")


def main() -> None:
    roku = ROOT / "roku" / "images"
    lockup(540, 405, with_tag=False).save(roku / "icon_fhd.png")
    lockup(290, 218, with_tag=False).save(roku / "icon_hd.png")
    lockup(1920, 1080, with_tag=True, mark_frac=0.34, word_frac=0.12).save(roku / "splash_fhd.png")
    wm = wordmark(64)
    logo = Image.new("RGBA", (wm.width, wm.height), (0, 0, 0, 0))
    logo.alpha_composite(wm)
    wordmark(112).save(roku / "wordmark.png")
    res = ROOT / "android-tv" / "app" / "src" / "main" / "res" / "drawable-xhdpi"
    res.mkdir(parents=True, exist_ok=True)
    side_lockup(640, 360).save(res / "banner_art.png")
    square_icon(192).save(res / "app_icon.png")
    logo.save(res / "wordmark.png")
    mark(96).save(res / "mark.png")
    static = ROOT / "backend" / "app" / "admin" / "static"
    static.mkdir(parents=True, exist_ok=True)
    logo.save(static / "logo.png")
    web = ROOT / "backend" / "app" / "webapp" / "static"
    web.mkdir(parents=True, exist_ok=True)
    square_icon(192).save(web / "icon-192.png")
    square_icon(512).save(web / "icon-512.png")
    square_icon(180).save(web / "apple-touch-icon.png")
    wordmark(56).save(web / "wordmark.png")
    print("Brand art written")


if __name__ == "__main__":
    main()

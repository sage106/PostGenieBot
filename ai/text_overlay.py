from PIL import Image, ImageDraw, ImageFont
import os
import uuid
import urllib.request

FONT_PATHS_BOLD = [
    "fonts/Montserrat-Bold.ttf",
    "C:/Windows/Fonts/Montserrat-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

FONT_PATHS_REGULAR = [
    "fonts/Montserrat-Regular.ttf",
    "C:/Windows/Fonts/Montserrat-Regular.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def download_fonts_if_missing():
    """Ensure Montserrat fonts are downloaded locally."""
    fonts_dir = "fonts"
    if not os.path.exists(fonts_dir):
        os.makedirs(fonts_dir)
    font_urls = {
        "Montserrat-Bold.ttf": "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf/Montserrat-Bold.ttf",
        "Montserrat-Regular.ttf": "https://github.com/JulietaUla/Montserrat/raw/master/fonts/ttf/Montserrat-Regular.ttf"
    }
    for filename, url in font_urls.items():
        filepath = os.path.join(fonts_dir, filename)
        if not os.path.exists(filepath):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req) as resp, open(filepath, "wb") as f:
                    f.write(resp.read())
                print(f"Downloaded {filename}")
            except Exception as e:
                print(f"Font download failed: {e}")

download_fonts_if_missing()


def get_font(paths, size):
    """Try each font path, fallback to default."""
    for path in paths:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except:
                continue
    try:
        return ImageFont.truetype("arial.ttf", size)
    except:
        return ImageFont.load_default()


def wrap_text(text, font, max_width, draw):
    """Word-wrap text to fit within max_width pixels."""
    if not text:
        return []
    words = text.split()
    lines, current = [], []
    for word in words:
        test = " ".join(current + [word]) if current else word
        w = draw.textbbox((0, 0), test, font=font)[2]
        if w <= max_width:
            current.append(word)
        else:
            if current:
                lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def hex_to_rgba(hex_str, alpha=255):
    """Convert hex color string to RGBA tuple."""
    if not hex_str:
        return None
    hex_str = hex_str.lstrip('#')
    try:
        if len(hex_str) == 6:
            r = int(hex_str[0:2], 16)
            g = int(hex_str[2:4], 16)
            b = int(hex_str[4:6], 16)
            return (r, g, b, alpha)
        elif len(hex_str) == 8:
            r = int(hex_str[0:2], 16)
            g = int(hex_str[2:4], 16)
            b = int(hex_str[4:6], 16)
            a = int(hex_str[6:8], 16)
            return (r, g, b, a)
        elif len(hex_str) == 3:
            r = int(hex_str[0]*2, 16)
            g = int(hex_str[1]*2, 16)
            b = int(hex_str[2]*2, 16)
            return (r, g, b, alpha)
    except Exception as e:
        print(f"Error parsing hex color {hex_str}: {e}")
    return None


def get_shadow_color(text_rgba):
    """Return dark shadow for light text, light shadow for dark text."""
    r, g, b = text_rgba[:3]
    brightness = 0.299 * r + 0.587 * g + 0.114 * b
    if brightness > 127:
        return (0, 0, 0, 220)  # dark shadow
    else:
        return (255, 255, 255, 220)  # light shadow


def draw_centered(draw, lines, font, start_y, width, spacing=10, fill=(255, 255, 255, 255)):
    """Draw each line centered horizontally with drop shadow."""
    y = start_y
    shadow_fill = get_shadow_color(fill)
    for line in lines:
        bb = draw.textbbox((0, 0), line, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        x = (width - tw) // 2
        draw.text((x + 2, y + 2), line, font=font, fill=shadow_fill)
        draw.text((x, y), line, font=font, fill=fill)
        y += th + spacing
    return y


def find_best_zone(img):
    """Analyze pixel brightness to find darkest image zone for text.
    Returns 'top', 'middle', or 'bottom' — darker = better readability."""
    try:
        gray = img.convert("L")
        w, h = gray.size
        zh = h // 3
        zones = {}
        for name, ys in [("top", 0), ("middle", zh), ("bottom", zh * 2)]:
            total, count = 0, 0
            for y in range(ys, min(ys + zh, h), 4):
                for x in range(0, w, 4):
                    total += gray.getpixel((x, y))
                    count += 1
            zones[name] = total / count if count else 128.0
        best = min(zones, key=zones.get)
        print(f"[placement] top:{zones['top']:.0f} mid:{zones['middle']:.0f} bot:{zones['bottom']:.0f} -> {best}")
        return best
    except Exception as e:
        print(f"[placement] Zone error: {e}")
        return "bottom"


def draw_scrim(draw, w, h, zone, zs, scrim_rgb=(0, 0, 0)):
    """Draw a gradient dark scrim at the chosen zone."""
    r, g, b = scrim_rgb[:3]
    if zone == "top":
        for y in range(zs):
            op = int(210 * ((1.0 - y / zs) ** 1.8))
            draw.line([(0, y), (w, y)], fill=(r, g, b, op))
    elif zone == "bottom":
        bt = h - zs
        for y in range(bt, h):
            op = int(210 * (((y - bt) / zs) ** 1.8))
            draw.line([(0, y), (w, y)], fill=(r, g, b, op))
    else:  # middle band
        ms = (h - zs) // 2
        for y in range(ms, ms + zs):
            d = abs(y - (ms + zs // 2)) / (zs // 2)
            op = int(200 * max(0.0, 1.0 - d ** 1.5))
            draw.line([(0, y), (w, y)], fill=(r, g, b, op))


def add_text_overlay(image_path, shop_name=None, offer=None, tagline=None, layout_config=None):
    """Add professional text overlay to poster image.
    Automatically detects darkest zone and places text there for best readability."""
    try:
        img = Image.open(image_path).convert("RGBA")
        W, H = img.size

        if layout_config is None:
            layout_config = {}

        # detect best zone (top / middle / bottom)
        zone = layout_config.get("placement")
        if not zone or zone not in ["top", "middle", "bottom"]:
            zone = find_best_zone(img)
            
        zs = int(H * 0.30)

        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dr = ImageDraw.Draw(ov)

        # parse colors from layout config
        text_color_hex = layout_config.get("text_color")
        text_rgba = hex_to_rgba(text_color_hex) or (255, 255, 255, 255)
        
        tagline_rgba = (text_rgba[0], text_rgba[1], text_rgba[2], int(text_rgba[3] * 0.8))
        
        accent_color_hex = layout_config.get("accent_color")
        accent_rgba = hex_to_rgba(accent_color_hex) or (255, 215, 0, 255) # default gold
        
        scrim_color_hex = layout_config.get("scrim_color")
        scrim_rgb = hex_to_rgba(scrim_color_hex) or (0, 0, 0, 255)

        layout_style = layout_config.get("layout_style", "scrim")

        # gradient scrim in the chosen zone if scrim style
        if layout_style == "scrim":
            draw_scrim(dr, W, H, zone, zs, scrim_rgb[:3])

        # fonts
        fl = get_font(FONT_PATHS_BOLD, 60)      # shop name
        fm = get_font(FONT_PATHS_BOLD, 38)      # offer
        fs = get_font(FONT_PATHS_REGULAR, 26)   # tagline

        mw = W - 80
        ol = wrap_text(offer, fm, mw, dr)
        tl = wrap_text(tagline, fs, mw, dr)

        # measure total text block height
        th = 0
        if shop_name:
            b = dr.textbbox((0, 0), shop_name, font=fl)
            th += (b[3] - b[1]) + 15
        for line in ol:
            b = dr.textbbox((0, 0), line, font=fm)
            th += (b[3] - b[1]) + 10
        if ol:
            th += 5
        for line in tl:
            b = dr.textbbox((0, 0), line, font=fs)
            th += (b[3] - b[1]) + 8

        # Draw card if card layout_style is chosen
        if layout_style == "card":
            # card dimensions
            card_w = min(W - 40, int(W * 0.85))
            card_h = th + 40
            card_x = (W - card_w) // 2
            
            # zone band start
            if zone == "top":
                bs = 0
            elif zone == "bottom":
                bs = H - zs
            else:
                bs = (H - zs) // 2
                
            card_y = bs + (zs - card_h) // 2
            
            try:
                dr.rounded_rectangle(
                    [card_x, card_y, card_x + card_w, card_y + card_h],
                    radius=15,
                    fill=(scrim_rgb[0], scrim_rgb[1], scrim_rgb[2], 180)
                )
            except AttributeError:
                dr.rectangle(
                    [card_x, card_y, card_x + card_w, card_y + card_h],
                    fill=(scrim_rgb[0], scrim_rgb[1], scrim_rgb[2], 180)
                )

        # zone band start
        if zone == "top":
            bs = 0
        elif zone == "bottom":
            bs = H - zs
        else:
            bs = (H - zs) // 2

        # vertically center text block within band
        sy = max(bs + (zs - th) // 2, bs + 15)
        cy = sy

        # 1. shop name — large bold
        if shop_name:
            b = dr.textbbox((0, 0), shop_name, font=fl)
            tw2, th2 = b[2] - b[0], b[3] - b[1]
            x = (W - tw2) // 2
            shop_shadow = get_shadow_color(text_rgba)
            dr.text((x + 3, cy + 3), shop_name, font=fl, fill=shop_shadow)
            dr.text((x, cy), shop_name, font=fl, fill=text_rgba)
            cy += th2 + 15

        # 2. offer — accent color
        if ol:
            cy = draw_centered(dr, ol, fm, cy, W, 10, accent_rgba)
            cy += 5

        # 3. tagline — tagline_rgba
        if tl:
            draw_centered(dr, tl, fs, cy, W, 8, tagline_rgba)

        out = Image.alpha_composite(img, ov)
        path = f"temp_poster_{uuid.uuid4().hex}.png"
        out.save(path, "PNG")
        # delete the source image now that we have the final composite
        if os.path.exists(image_path) and image_path != path:
            try:
                os.remove(image_path)
            except Exception:
                pass
        return path

    except Exception as e:
        print(f"Overlay error: {e}")
        return image_path

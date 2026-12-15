"""Editable Clubhouse artwork. All mascot geometry and layouts are drawn here."""

from pathlib import Path
from math import cos, pi, sin
import sys
from urllib.parse import urlsplit

from PIL import Image, ImageDraw, ImageFilter, ImageFont
import qrcode

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.model import LOGO, load_config, read_json

INK, EDGE, BLUE, AQUA, PAPER, SUN = "#091725", "#122842", "#168EFF", "#4ECAFF", "#E8F7FF", "#FFD65C"
THEMES = {
    "light": ("#DDF4FF", "#BED9FA", "#439FE5", INK),
    "mint": ("#D9F8EE", "#C3EAFB", "#249BA0", INK),
    "yellow": ("#FFF1C9", "#FFD995", "#E8A63D", INK),
    "dark": ("#0B2944", "#125971", "#4ECAFF", "#FFF7E9"),
}


def typeface(name, size, weight):
    f = ImageFont.truetype(str(ROOT / "assets/fonts" / f"{name}.ttf"), size)
    names = f.get_variation_axes()
    axes = [weight if b"Weight" in a["name"] else a["default"] for a in names]
    f.set_variation_by_axes(axes)
    return f


def star(draw, x, y, radius, fill, n=4):
    coords = [(x+cos(i*pi/n-pi/2)*radius*(1 if i%2==0 else .34),
               y+sin(i*pi/n-pi/2)*radius*(1 if i%2==0 else .34)) for i in range(n*2)]
    draw.polygon(coords, fill=fill)


def shape(draw, start, curves, fill, border=None, width=5):
    points = [start]
    for a, b, c in curves:
        p = points[-1]
        for step in range(1, 17):
            t = step / 16
            v = 1-t
            points.append(tuple(v**3*p[i] + 3*v*v*t*a[i] + 3*v*t*t*b[i] + t**3*c[i] for i in (0, 1)))
    draw.polygon(points, fill=fill)
    if border:
        draw.line(points+[points[0]], fill=border, width=width, joint="curve")


def mascot(emotion, size=512):
    image = Image.new("RGBA", (512, 512))
    d = ImageDraw.Draw(image)
    # Tail, dorsal fin, body and flipper share a recognizable jumping silhouette.
    shape(d, (168,351), [((122,329),(89,335),(74,279)),((51,307),(58,346),(82,370)),
                        ((55,372),(36,404),(54,432)),((97,417),(137,425),(174,384))], BLUE, EDGE, 9)
    shape(d, (184,238), [((151,195),(153,122),(183,105)),((193,139),(250,157),(262,199)),
                        ((234,218),(217,235),(184,238))], BLUE, EDGE, 9)
    shape(d, (111,381), [((152,365),(146,242),(236,178)),((289,140),(367,141),(403,205)),
                        ((415,236),(420,250),(460,247)),((487,244),(481,280),(444,301)),
                        ((424,313),(410,309),(385,307)),((347,389),(239,420),(133,397)),
                        ((121,393),(114,388),(111,381))], AQUA, EDGE, 10)
    shape(d, (139,385), [((217,395),(285,368),(325,318)),((363,277),(403,296),(447,263)),
                        ((463,257),(468,263),(471,269)),((461,299),(426,312),(385,307)),
                        ((354,378),(266,425),(139,385))], PAPER)
    shape(d, (238,335), [((231,358),(223,415),(237,447)),((282,430),(303,397),(297,349)),
                        ((282,330),(261,329),(238,335))], "#2CA6F0", EDGE, 8)
    d.arc((221,177,386,270), 206, 288, fill="#E5FAFF", width=9)
    d.ellipse((354,274,383,287), fill="#FFABAD")
    d.ellipse((291,279,311,288), fill="#FFABAD")
    for x,y in ((326,225),(387,229)):
        if emotion in {"joy","grateful","celebrate"}:
            d.arc((x-13,y-7,x+13,y+15), 180, 350, fill=INK, width=6)
        elif emotion in {"tired","sad","embarrassed"}:
            d.arc((x-12,y-7,x+12,y+10), 12, 170, fill=INK, width=5)
        else:
            large = emotion in {"excited","surprise","curious"}
            d.ellipse((x-9,y-10,x+9,y+(13 if large else 8)), fill=INK)
            d.ellipse((x-5,y-8,x,y-3), fill=PAPER)
    if emotion in {"surprise","confused","curious"}:
        d.ellipse((362,264,379,285), fill=EDGE)
    elif emotion == "sad":
        d.arc((352,275,382,299), 190, 344, fill=EDGE, width=5)
        shape(d,(319,263), [((311,275),(308,284),(317,288)),((328,285),(326,275),(319,263))], BLUE)
    elif emotion in {"excited","celebrate","welcome","joy"}:
        d.pieslice((335,254,405,300), 10, 171, fill=EDGE)
        d.pieslice((350,278,388,294), 8, 170, fill="#FF9E9F")
    else:
        d.arc((352,255,392,286), 7, 170, fill=EDGE, width=5)
    if emotion == "determined":
        d.line((316,203,335,214), fill=INK, width=5)
        d.line((379,213,395,204), fill=INK, width=5)
    if emotion in {"excited","celebrate","welcome","surprise"}:
        star(d, 430, 150, 30, SUN)
        star(d, 235, 112, 19, "#F999BD")
    if emotion in {"grateful","joy","embarrassed"}:
        for x,y in ((151,156),(444,169)):
            d.ellipse((x-16,y-11,x+4,y+9), fill="#FF83A6")
            d.ellipse((x,y-11,x+20,y+9), fill="#FF83A6")
            d.polygon([(x-16,y),(x+20,y),(x+2,y+22)], fill="#FF83A6")
    if emotion == "confused":
        d.text((375,104), "?", font=typeface("Fredoka",80,660), fill=SUN, stroke_width=2, stroke_fill=EDGE)
    if emotion == "tired":
        d.text((400,121), "z", font=typeface("Fredoka",64,660), fill=BLUE)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def save(image, folder, name):
    target = ROOT / folder
    target.mkdir(parents=True, exist_ok=True)
    image.save(target / (name + ".png"), optimize=True)


def card(data):
    key, title, subtitle, emotion, theme = data
    bg, swell, accent, text = THEMES[theme]
    image = Image.new("RGBA", (1280, 640), bg)
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((34,34,1245,606), radius=55, outline=accent, width=2)
    if theme == "dark":
        d.polygon([(927,56),(1219,56),(1219,577),(725,577)], fill="#104367")
        d.line((929,56,729,577), fill=SUN, width=5)
    d.ellipse((767,56,1241,585), fill=swell)
    d.arc((714,105,1290,601), 204, 322, fill=accent, width=3)
    d.arc((743,156,1242,603), 27, 119, fill=accent, width=3)
    for x,y,r in ((779,171,15),(1149,123,26),(1210,427,22),(827,503,12),(1101,550,11)):
        d.ellipse((x-r,y-r,x+r,y+r), outline=accent, width=3)
    star(d, 782, 333, 46, SUN)
    star(d, 1182, 471, 51, SUN)
    star(d, 1228, 281, 22, "#F999BD")
    image.alpha_composite(mascot(emotion, 563), (666, 7))
    d = ImageDraw.Draw(image)
    if key != "welcome" and key != "recruitment":
        d.text((83,88),"CSUCI ESPORTS", font=typeface("DMSans",23,770), fill=text)
    size = 104
    while size > 58:
        title_font = typeface("Fredoka",size,715)
        if max(d.textlength(line, font=title_font) for line in title.split("\n")) < 605:
            break
        size -= 2
    line_step = int(size*.94)
    lines = title.split("\n")
    y = (232 if len(lines) == 1 else 178) if subtitle else (268 if len(lines) == 1 else 200)
    for line in lines:
        d.text((76,y), line, font=title_font, fill=text)
        y += line_step
    if subtitle:
        font = typeface("DMSans",29,580)
        if d.textlength(subtitle, font=font) > 595:
            font = typeface("DMSans",26,580)
        d.text((81,451), subtitle, font=font, fill=text)
    shape(d,(44,556), [((155,495),(203,615),(326,549)),((391,514),(490,523),(553,602)),
                       ((378,616),(246,634),(44,597))], swell)
    save(image.convert("RGB"), "graphics/export", key)


def qr_poster(cfg):
    url = cfg["links"]["engage"]
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(url)
    code = qr.make_image(fill_color=INK, back_color="white").convert("RGB")
    im = Image.new("RGBA", (1080, 1350), "#DDF4FF")
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((45,44,1035,1306), radius=56, outline=BLUE, width=4)
    draw.text((105,80),"SPRING 2027",font=typeface("DMSans",34,760),fill=INK)
    draw.text((98,174),"Join CSUCI\nEsports",font=typeface("Fredoka",120,710),fill=INK,spacing=-5)
    draw.text((106,508),"Game nights, competitive teams, and campus events.",font=typeface("DMSans",32,570),fill=INK)
    im.paste(code,(100,619))
    im.alpha_composite(mascot("excited", 555),(502,548))
    draw.text((102,1121),"Scan for club registration",font=typeface("DMSans",39,710),fill=INK)
    draw.text((102,1201),urlsplit(cfg["links"]["club"]).netloc,font=typeface("DMSans",31,620),fill=INK)
    save(im.convert("RGB"),"graphics/export","spring-2027-qr")
    save(code, "graphics/export", "campus-qr")


def dolphin_app_icon():
    size = (1024, 1024)
    image = Image.new("RGBA", size, "#091725")
    draw = ImageDraw.Draw(image)
    draw.ellipse((76, 76, 948, 948), fill="#102D43", outline="#235475", width=5)
    draw.ellipse((131, 131, 893, 893), fill="#154460")
    draw.arc((112, 112, 912, 912), 192, 281, fill=AQUA, width=12)
    draw.arc((112, 112, 912, 912), 26, 107, fill="#2688C1", width=7)
    draw.arc((160, 160, 864, 864), 63, 144, fill="#287799", width=5)
    for x, y, r in ((264, 275, 16), (761, 733, 21), (721, 783, 8)):
        draw.ellipse((x-r, y-r, x+r, y+r), outline=AQUA, width=5)

    character = mascot("welcome", 860)
    character = character.crop(character.getbbox())
    sticker = Image.new("RGBA", size)
    sticker.alpha_composite(character, ((size[0] - character.width) // 2,
                                        (size[1] - character.height) // 2))
    outline = Image.new("RGBA", size, PAPER)
    outline.putalpha(sticker.getchannel("A").filter(ImageFilter.MaxFilter(21)))
    image.alpha_composite(outline)
    image.alpha_composite(sticker)
    save(image.convert("RGB"), "graphics/export", "dolphin-app-icon")


def main():
    spec = read_json(ROOT / "config/graphics.json")
    cfg = load_config()
    for data in spec["cards"]:
        card(data)
    for emotion in spec["emotions"]:
        save(mascot(emotion,128), "emojis", "dolphin_" + emotion)
    for emotion in spec["stickers"]:
        save(mascot(emotion,320), "stickers", "dolphin_" + emotion)
    qr_poster(cfg)
    dolphin_app_icon()
    samples = Image.open(ROOT / LOGO).convert("RGB").quantize(colors=8).getpalette()
    print("Logo palette sample:", ", ".join("#"+"".join(f"{v:02X}" for v in samples[i:i+3])
                                            for i in range(0,24,3)))
    print(f"Rendered {len(spec['cards'])} cards, a recruitment poster, a QR tile, "
          f"{len(spec['emotions'])} emojis and {len(spec['stickers'])} stickers.")


if __name__ == "__main__":
    main()

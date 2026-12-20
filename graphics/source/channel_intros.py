"""Render illustrated welcome cards using the club dolphin and supplied game marks."""

from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from graphics.source.render import mascot, star, typeface
from src.model import ROOT, load_config, read_json
from src.resources import ANIMATED_INTROS, GAME_CHAT, GAME_MARKS


EXPORT = ROOT / "graphics/export/channel-intros"
SIZE = (960, 480)
PALETTES = (
    ("#12264A", "#FFF8EE", "#68DCFF", "#244985", "#FFE47A"),
    ("#FFE7C8", "#382032", "#C82D64", "#F68B9D", "#FFF6CA"),
    ("#ECE3FF", "#321E58", "#6240AE", "#AA8BF4", "#FDF18A"),
    ("#D7F4FA", "#133B55", "#245D9A", "#77C7EE", "#FFED90"),
    ("#282341", "#FFF8E3", "#FDB0C9", "#A83E70", "#FFD75F"),
    ("#F6E9FF", "#441A57", "#793AA0", "#D295E9", "#FFF3A7"),
    ("#D9F6EE", "#113F3E", "#156A69", "#67CDB3", "#FFF6BB"),
    ("#FFDCD7", "#482235", "#9A2943", "#FF827D", "#FFF6DA"),
    ("#243159", "#FFF8EE", "#A8EFFF", "#687DDE", "#FCB6D4"),
    ("#FFF0CA", "#362546", "#745324", "#F8C45B", "#ECF6FF"),
)
BOXED_MARKS = {"rules", "socials", "faq", "announcements", "event-announcements"}
TITLES = {
    "faq": "FAQ", "staff-vc": "Staff Vc", "welcome": "Welcome!", "lounge-updates": "Lounge Info",
    "esports-servers": "Team Servers", "media-and-memes": "Media & Memes",
    "lounge-information": "Lounge Archive", "music-voice": "Music",
}
GAME_BADGES = {key: name for key, (name, _) in GAME_MARKS.items() if name}
GAME_COLORS = {
    "overwatch": ("#F19A3B", "#FFF2CB"), "valorant": ("#F5526E", "#FFD4D6"),
    "marvel-rivals": ("#6E59DB", "#FFE26E"), "deadlock": ("#94674A", "#FFE3A9"),
    "smash": ("#E7684E", "#FFE29D"), "variety-games": ("#F3C4BD", "#FFE7E1"),
}
# Paths share a sixteen-unit grid and render as crisp line art at poster size.
MARKS = {
    "wave": [[(0,8),(3,6),(6,6),(10,9),(13,9),(16,7)],[(0,13),(3,11),(6,11),(10,14),(13,14),(16,12)]],
    "ticket": [[(1,4),(15,4),(15,12),(1,12),(1,4)],[(10,5),(10,8)],[(10,10),(10,12)]],
    "shield": [[(8,1),(14,4),(13,11),(8,15),(3,11),(2,4),(8,1)],[(5,8),(7,10),(11,6)]],
    "folder": [[(1,13),(1,4),(6,4),(8,6),(15,6),(15,13),(1,13)]],
    "people": [[(6,2),(9,2),(10,5),(8,7),(5,6),(4,4),(6,2)],[(2,14),(2,11),(5,9),(10,9),(14,11),(14,14)]],
    "camera": [[(1,5),(5,5),(6,3),(10,3),(11,5),(15,5),(15,13),(1,13),(1,5)],[(6,8),(8,6),(11,8),(10,11),(7,11),(6,8)]],
    "question": [[(4,4),(6,2),(10,2),(12,4),(11,7),(8,9),(8,11)],[(8,14),(8,15)]],
    "megaphone": [[(1,7),(5,7),(12,3),(12,13),(5,10),(1,10),(1,7)],[(5,10),(7,14)],[(14,5),(16,4)],[(14,11),(16,13)]],
    "calendar": [[(2,4),(14,4),(14,14),(2,14),(2,4)],[(2,7),(14,7)],[(5,2),(5,5)],[(11,2),(11,5)],[(6,10),(10,10)]],
    "trophy": [[(4,2),(12,2),(12,8),(8,11),(4,8),(4,2)],[(1,4),(4,4)],[(12,4),(15,4)],[(8,11),(8,14)],[(5,14),(11,14)]],
    "pin": [[(8,2),(12,3),(13,7),(9,12),(8,15),(7,12),(3,7),(4,3),(8,2)],[(7,6),(9,6)]],
    "chat": [[(1,3),(15,3),(15,11),(8,11),(4,15),(4,11),(1,11),(1,3)],[(4,7),(12,7)]],
    "film": [[(1,5),(15,5),(15,14),(1,14),(1,5),(13,1)],[(1,8),(15,8)],[(6,5),(7,8)],[(10,5),(11,8)]],
    "controller": [[(4,4),(12,4),(14,6),(15,12),(13,14),(10,11),(6,11),(3,14),(1,12),(2,6),(4,4)],[(4,7),(8,7)],[(6,5),(6,9)],[(11,7),(12,7)],[(13,9),(14,9)]],
    "idea": [[(5,10),(3,7),(4,3),(8,1),(12,3),(13,7),(11,10),(11,12),(5,12),(5,10)],[(6,15),(10,15)]],
    "clock": [[(8,1),(13,3),(15,8),(13,13),(8,15),(3,13),(1,8),(3,3),(8,1)],[(8,4),(8,8),(11,10)]],
    "wrench": [[(4,14),(2,12),(8,6),(8,3),(10,1),(10,4),(13,5),(15,2),(15,6),(13,8),(10,8),(4,14)]],
    "crosshair": [[(4,3),(12,3),(14,5),(14,11),(12,13),(4,13),(2,11),(2,5),(4,3)],[(8,0),(8,5)],[(8,11),(8,16)],[(0,8),(5,8)],[(11,8),(16,8)]],
    "bolt": [[(9,0),(3,9),(7,9),(6,16),(13,6),(9,6),(9,0)]],
    "flag": [[(3,15),(3,2),(13,2),(11,5),(13,8),(3,8)]],
    "clipboard": [[(4,3),(2,3),(2,15),(14,15),(14,3),(12,3)],[(5,2),(11,2),(11,5),(5,5),(5,2)],[(5,8),(11,8)],[(5,11),(9,11)]],
    "mic": [[(6,2),(10,2),(10,8),(8,10),(6,8),(6,2)],[(3,7),(3,10),(6,13),(10,13),(13,10),(13,7)],[(8,13),(8,16)]],
    "book": [[(1,3),(5,3),(8,5),(11,3),(15,3),(15,13),(11,13),(8,15),(5,13),(1,13),(1,3)],[(8,5),(8,15)]],
    "headphones": [[(2,10),(2,6),(4,3),(8,1),(12,3),(14,6),(14,10)],[(2,8),(5,8),(5,14),(2,14),(2,8)],[(14,8),(11,8),(11,14),(14,14),(14,8)]],
    "music": [[(5,13),(5,4),(14,2),(14,11),(11,13),(9,12),(10,10),(14,10)],[(5,12),(2,12),(1,14),(3,15),(5,13)]],
    "poll": [[(2,2),(2,14),(15,14)],[(6,11),(6,8)],[(10,11),(10,4)],[(14,11),(14,6)]],
    "dice": [[(2,2),(14,2),(14,14),(2,14),(2,2)],[(5,5),(5,6)],[(8,8),(8,9)],[(11,11),(11,12)]],
}


def draw_mark(draw, mark, x, y, color):
    for path in MARKS[mark]:
        draw.line([(x + u * 4, y + v * 4) for u, v in path], fill=color, width=5, joint="curve")


def split_title(title, width, height):
    words = title.split()
    for size in range(86, 37, -2):
        font = typeface("Fredoka", size, 710)
        lines = [words[0]]
        for word in words[1:]:
            joined = f"{lines[-1]} {word}"
            if font.getlength(joined) <= width:
                lines[-1] = joined
            else:
                lines.append(word)
        line_height = round(size * .96)
        if len(lines) * line_height <= height and max(map(font.getlength, lines)) <= width:
            return font, lines, line_height
    raise ValueError(f"Channel card title does not fit: {title}")


def catalog():
    art = read_json(ROOT / "graphics/source/channel-art.json")
    cfg = load_config()
    seen = set()
    for category_index, category in enumerate(cfg["categories"]):
        category_key = category["key"]
        titles = {ch["key"]: ch["name"].replace("-", " ").title().replace("Valorant", "VALORANT")
                  for ch in category["channels"]}
        if category_key == "games":
            titles.update({key: title for key, (title, _) in GAME_CHAT.items()})
        emotions = set()
        for index, (key, title) in enumerate(titles.items()):
            emotion, mark, *layout_slot = art[key]
            if emotion in emotions:
                raise ValueError(f"Repeat dolphin pose in {category['name']}: {emotion}")
            seen.add(key)
            emotions.add(emotion)
            game = category_key.removesuffix("-team") if category_key.endswith("-team") else key
            slot = layout_slot[0] if layout_slot else index
            palette = (slot + 3 * category_index) % len(PALETTES)
            variant = (slot + category_index) % 4
            yield key, TITLES.get(key, title), category["name"], emotion, mark, game, palette, variant
    if art.keys() != seen:
        raise ValueError("The artwork list includes unrecognized channels.")


def game_screenshot(key):
    asset = ROOT / "graphics/source/game-screenshots" / f"{key}.webp"
    return asset if key in GAME_COLORS and asset.is_file() else None


def screenshot_card(source, key, title):
    accent, _ = GAME_COLORS[key]
    with Image.open(source) as supplied:
        image = ImageOps.fit(supplied.convert("RGB"), SIZE, method=Image.Resampling.LANCZOS,
                             centering=(.5, .26 if key == "valorant" else .43)).convert("RGBA")
    right = key in {"deadlock", "smash"}
    shade = Image.new("RGBA", SIZE, (15, 16, 29, 0))
    draw = ImageDraw.Draw(shade)
    for y in range(195, SIZE[1]):
        opacity = round(232 * ((y - 195) / 284) ** 1.2)
        draw.line((0, y, SIZE[0], y), fill=(15, 16, 29, opacity))
    image.alpha_composite(shade)
    draw = ImageDraw.Draw(image)
    x = 912 if right else 48
    anchor = "ra" if right else "la"
    font, lines, line_height = split_title(title, 740, 155)
    top = 421 - len(lines) * line_height
    for index, line in enumerate(lines):
        draw.text((x, top + index * line_height), line, font=font, fill="#FFF8EE", anchor=anchor)
    draw.line((x - 87, 441, x, 441) if right else (x, 441, x + 87, 441), fill=accent, width=7)
    if key in GAME_BADGES:
        with Image.open(ROOT / "emojis" / f"{GAME_BADGES[key]}.png") as supplied_mark:
            logo = supplied_mark.convert("RGBA")
        logo = ImageOps.contain(logo.crop(logo.getbbox()), (65, 65), method=Image.Resampling.LANCZOS)
        cx = 97 if right else 863
        draw.ellipse((cx - 45, 345, cx + 45, 435), fill="#FFF8EE")
        image.alpha_composite(logo, (cx - logo.width // 2, 390 - logo.height // 2))
    return image.convert("RGB")


def place_badges(image, badges, background, border):
    draw = ImageDraw.Draw(image)
    radius = 49 if len(badges) == 1 else 32
    for index, name in enumerate(badges):
        cx, cy = 476 - index * 72, 383
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius),
                     fill=background, outline=border, width=4)
        with Image.open(ROOT / "emojis" / f"{name}.png") as source:
            edge = 2 * radius - 18
            mark = ImageOps.contain(source.convert("RGBA"), (edge, edge), method=Image.Resampling.LANCZOS)
        image.alpha_composite(mark, (cx - mark.width // 2, cy - mark.height // 2))


def illustration(key, emotion, mark, game, palette, variant, phase=0):
    _, _, _, fill, highlight = PALETTES[palette]
    fill, highlight = GAME_COLORS.get(game, (fill, highlight))
    image = Image.new("RGBA", (560, 480), fill)
    draw = ImageDraw.Draw(image)
    if variant == 0:
        draw.ellipse((128, 24, 496, 392), fill=highlight)
        draw.ellipse((143, 39, 481, 377), outline=fill, width=3)
        for x in range(48, 144, 19):
            for y in range(312, 409, 19):
                draw.ellipse((x, y, x + 5, y + 5), fill=highlight)
    elif variant == 1:
        for left in (110, 173, 236, 299):
            draw.polygon([(left + 136, 0), (left + 173, 0), (left - 12, 480), (left - 49, 480)], fill=highlight)
        draw.rounded_rectangle((104, 47, 493, 413), radius=94, outline="#FAFAFF", width=3)
    elif variant == 2:
        draw.rounded_rectangle((132, -34, 479, 418), radius=166, fill=highlight)
        draw.rounded_rectangle((117, -49, 494, 434), radius=183, outline="#FAFAFF", width=3)
        draw.arc((34, 255, 164, 397), 160, 342, fill=highlight, width=5)
    else:
        for col in range(9):
            for row in range(4):
                if (col + row) % 2 == 0:
                    draw.rectangle((col * 64, 229 + row * 64, col * 64 + 64, 293 + row * 64), fill=highlight)
        draw.ellipse((121, 24, 474, 378), fill=fill, outline="#FAFAFF", width=4)
    if key in BOXED_MARKS:
        mx, my = (65, 93) if variant in (0, 2) else (463, 83)
        draw.rounded_rectangle((mx - 49, my - 49, mx + 49, my + 49), radius=27, fill="#FAFAFF")
        draw_mark(draw, mark, mx - 32, my - 32, "#1D3359")
    sparkle = round(6 * sin(phase))
    star(draw, 447 if variant in (0, 2) else 106, 118, 28 + sparkle, "#FAFAFF")
    star(draw, 113 if variant in (0, 2) else 436, 298, 17 - sparkle, "#FAFAFF")

    dolphin = mascot(emotion)
    dolphin = dolphin.crop(dolphin.getchannel("A").getbbox())
    dolphin = ImageOps.contain(dolphin, (352, 324), method=Image.Resampling.LANCZOS)
    if variant in (0, 3):
        dolphin = ImageOps.mirror(dolphin)
    dolphin = dolphin.rotate((6, -12, 11, -5)[variant], resample=Image.Resampling.BICUBIC, expand=True)
    padded = Image.new("RGBA", (dolphin.width + 22, dolphin.height + 22))
    padded.alpha_composite(dolphin, (11, 11))
    outline = Image.new("RGBA", padded.size, "#FAFAFF")
    outline.putalpha(padded.getchannel("A").filter(ImageFilter.MaxFilter(17)))
    outline.alpha_composite(padded)
    drift = (12 if key == "welcome" else 9) * sin(phase)
    sway = (11 if key == "join-the-club" else 5) * (1 - cos(phase))
    image.alpha_composite(outline, (round(280 + sway) - outline.width // 2,
                                    round(238 + drift) - outline.height // 2))

    badges = [GAME_BADGES[game]] if game in GAME_BADGES else []
    if key in ("team-information", "esports-servers"):
        badges = [GAME_BADGES[g] for g in ("overwatch", "marvel-rivals", "valorant")]
    place_badges(image, badges, "#FAFAFF", "#203458")
    return image.convert("RGB")


def card(key, title, category, emotion, mark, game, palette, variant, phase=0):
    if source := game_screenshot(key):
        return screenshot_card(source, key, title)
    background, ink, accent, _, _ = PALETTES[palette]
    image = Image.new("RGB", SIZE, background)
    scene = illustration(key, emotion, mark, game, palette, variant, phase)
    draw = ImageDraw.Draw(image)
    if variant == 0:
        area, text_x, width, radius = (400, 0, 560, 480), 44, 324, 0
    elif variant == 1:
        area, text_x, width, radius = (28, 24, 500, 432), 569, 340, 40
    elif variant == 2:
        area, text_x, width, radius = (406, 22, 526, 436), 48, 325, 130
    else:
        area, text_x, width, radius = (410, 41, 501, 398), 63, 320, 28
        draw.rounded_rectangle((423, 54, 924, 452), radius=28, fill=accent)
    x, y, w, h = area
    tile = ImageOps.fit(scene, (w, h), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    image.paste(tile, (x, y), mask)
    if variant == 0:
        draw.rectangle((400, 0, 407, 480), fill=accent)

    draw.text((text_x, 78), category.upper(), font=typeface("DMSans", 21, 830), fill=accent)
    font, lines, line_height = split_title(title, width, 241)
    top = 157 if len(lines) == 1 else 135
    for index, line in enumerate(lines):
        draw.text((text_x - 2, top + index * line_height), line, font=font, fill=ink)
    star(draw, text_x + 12, 415, 26, accent)
    draw.line((text_x + 37, 415, text_x + 104, 415), fill=accent, width=4)
    return image


def main():
    EXPORT.mkdir(parents=True, exist_ok=True)
    keys = []
    for key, *details in catalog():
        card(key, *details).save(EXPORT / f"{key}.png", optimize=True)
        if key in ANIMATED_INTROS:
            frames = [card(key, *details, phase=2 * pi * step / 24)
                      .quantize(colors=255) for step in range(24)]
            frames[0].save(EXPORT / f"{key}.gif", save_all=True, append_images=frames[1:],
                           duration=110, loop=0, optimize=True)
        keys.append(key)
    print(f"Rendered {len(keys)} club mascot and game channel cards.")


if __name__ == "__main__":
    main()

"""Compose Discord intro cards from the illustrated scene sheets."""

import json

from PIL import Image, ImageDraw, ImageOps

from graphics.source.render import star, typeface
from src.model import ROOT, load_config
from src.resources import GAME_CHAT, GAME_MARKS


SOURCE = ROOT / "graphics/source"
EXPORT = ROOT / "graphics/export/channel-intros"
SIZE = (960, 480)
PALETTES = (
    ("#151933", "#7CFFCE", "#F4FFFF"), ("#FFF0BC", "#943653", "#35172A"),
    ("#441E49", "#FFB0C9", "#FFF7FB"), ("#D3F5FF", "#125C81", "#183145"),
    ("#212534", "#FFC367", "#FFF6EA"), ("#EAE4FF", "#6139A2", "#28204C"),
    ("#143F3C", "#CEF373", "#F1FFF9"), ("#FFE2D7", "#98373A", "#461D2B"),
    ("#25205E", "#8FEAFF", "#F8F1FF"),
)
TITLES = {
    "faq": "FAQ", "welcome": "Welcome!", "lounge-updates": "Lounge Info",
    "esports-servers": "Team Servers", "media-and-memes": "Media & Memes",
    "lounge-information": "Lounge Archive", "music-voice": "Music",
}
GAME_BADGES = {key: name for key, (name, _) in GAME_MARKS.items() if name}


def split_title(title, width):
    words = title.split()
    for size in range(78, 37, -2):
        font = typeface("Fredoka", size, 680)
        lines = [words[0]]
        for word in words[1:]:
            joined = f"{lines[-1]} {word}"
            if font.getlength(joined) <= width:
                lines[-1] = joined
            else:
                lines.append(word)
        if len(lines) <= 3 and max(map(font.getlength, lines)) <= width:
            return font, lines
    raise ValueError(f"Channel card title does not fit: {title}")


def paste_scene(image, scene, area, radius):
    x, y, w, h = area
    tile = ImageOps.fit(scene, (w, h), method=Image.Resampling.LANCZOS, centering=(.5, .48))
    if radius == 0:
        image.paste(tile, (x, y))
        return
    mask = Image.new("L", (w, h))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    image.paste(tile, (x, y), mask)


def add_games(image, category, key, accent, background, area):
    branded = [game for slug, game in GAME_BADGES.items() if key == slug or category == f"{slug}-team"]
    if key in ("team-information", "esports-servers"):
        branded = [GAME_BADGES[slug] for slug in ("overwatch", "marvel-rivals", "valorant")]
    x, y, width, height = area
    draw = ImageDraw.Draw(image)
    for index, name in enumerate(branded):
        path = ROOT / "emojis" / f"{name}.png"
        with Image.open(path) as original:
            logo = ImageOps.contain(original.convert("RGBA"), (43, 43), method=Image.Resampling.LANCZOS)
        cx, cy = x + width - 42 - 63 * index, y + height - 42
        draw.ellipse((cx - 28, cy - 28, cx + 28, cy + 28), fill=background, outline=accent, width=2)
        image.paste(logo, (cx - logo.width // 2, cy - logo.height // 2), logo)


def card(scene, key, title, category, category_name, palette, layout):
    background, accent, ink = PALETTES[palette]
    image = Image.new("RGB", SIZE, background)
    draw = ImageDraw.Draw(image)
    if layout == 0:
        area, text_x, width = (429, 0, 531, 480), 47, 354
        paste_scene(image, scene, area, 0)
        draw.polygon([(403, 0), (464, 0), (429, 480), (395, 480)], fill=background)
        draw.line((463, 0, 429, 480), fill=accent, width=5)
    elif layout == 1:
        area, text_x, width = (24, 27, 518, 426), 585, 325
        draw.rounded_rectangle((15, 18, 552, 462), radius=38, outline=accent, width=3)
        paste_scene(image, scene, area, 28)
    else:
        area, text_x, width = (394, 33, 528, 414), 49, 315
        draw.rounded_rectangle((411, 54, 939, 464), radius=28, fill=accent)
        paste_scene(image, scene, area, 30)
    add_games(image, category, key, accent, background, area)
    draw.text((text_x, 103), category_name.upper(), font=typeface("DMSans", 22, 800), fill=accent)
    font, lines = split_title(title, width)
    title_at = (text_x - 2, 147)
    title_text = "\n".join(lines)
    draw.multiline_text(title_at, title_text, font=font, fill=ink, spacing=-1)
    title_bottom = draw.multiline_textbbox(title_at, title_text, font=font, spacing=-1)[3]
    motif_y = max(390, title_bottom + 33)
    star(draw, text_x + 11, motif_y, 22, accent)
    draw.rounded_rectangle((text_x + 33, motif_y - 2, text_x + 85, motif_y + 3), radius=2, fill=accent)
    return image


def scenes(sheets):
    for sheet_index, (name, sheet_keys) in enumerate(sheets.items()):
        with Image.open(SOURCE / "channel-scenes" / f"{name}.webp") as illustration:
            w, h = illustration.size
            for index, key in enumerate(sheet_keys):
                row, col = divmod(index, 3)
                padding = 7
                scene = illustration.crop((round(col * w / 3) + padding, round(row * h / 3) + padding,
                                           round((col + 1) * w / 3) - padding, round((row + 1) * h / 3) - padding))
                palette = (index + 4 * sheet_index) % len(PALETTES)
                layout = (row + col + sheet_index) % 3
                yield key, scene, palette, layout


def scene_sheets():
    return json.loads((SOURCE / "channel-scenes.json").read_text(encoding="utf-8"))


def main():
    cfg = load_config()
    specs = {channel["key"]: (channel["name"].replace("-", " ").title().replace("Valorant", "VALORANT"),
                             category["key"], category["name"])
             for category in cfg["categories"] for channel in category["channels"]}
    specs.update({key: (title, "games", "Games") for key, (title, _) in GAME_CHAT.items()})
    sheets = scene_sheets()
    keys = [key for sheet in sheets.values() for key in sheet]
    if len(keys) != len(set(keys)) or set(keys) != specs.keys() or any(len(sheet) != 9 for sheet in sheets.values()):
        raise ValueError("Every channel needs exactly one scene in a nine-panel sheet.")
    EXPORT.mkdir(parents=True, exist_ok=True)
    for key, scene, palette, layout in scenes(sheets):
        title, category, category_name = specs[key]
        card(scene, key, TITLES.get(key, title), category, category_name, palette, layout).save(
            EXPORT / f"{key}.png", optimize=True)
    print(f"Rendered {len(keys)} individually illustrated channel introductions.")


if __name__ == "__main__":
    main()

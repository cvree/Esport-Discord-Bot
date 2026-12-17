"""Render Discord game cards using supplied logos and licensed Noto Emoji art."""

from PIL import Image, ImageDraw, ImageOps

from graphics.source.channel_intros import game_screenshot, screenshot_card
from graphics.source.render import AQUA, INK, PAPER, star, typeface
from src.model import ROOT, load_config


WIDTH, HEIGHT = 960, 480
EXPORT = ROOT / "graphics/export"


def lettering(text, width, *, size=76):
    font = typeface("Fredoka", size, 680)
    if font.getlength(text) > width:
        size = int(size * width / font.getlength(text))
        font = typeface("Fredoka", size, 680)
    return font


def backdrop(accent):
    image = Image.new("RGBA", (WIDTH, HEIGHT), INK)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((23, 23, 936, 456), radius=40, fill="#142B42", outline=accent, width=2)
    draw.arc((489, 44, 948, 553), 180, 350, fill="#2A4966", width=3)
    draw.arc((455, 15, 990, 584), 183, 286, fill="#2A4966", width=2)
    draw.ellipse((79, 349, 88, 358), fill=accent)
    draw.line((107, 353, 225, 353), fill="#3D607E", width=2)
    return image, draw


def place(image, path, center, size):
    with Image.open(ROOT / path) as source:
        artwork = source.convert("RGBA")
        artwork = ImageOps.contain(artwork.crop(artwork.getchannel("A").getbbox()), (size, size),
                                   Image.Resampling.LANCZOS)
    image.alpha_composite(artwork, (center[0] - artwork.width // 2, center[1] - artwork.height // 2))


def game_card(game, accent):
    key = game["role"].removeprefix("game-")
    key = {"super-smash-bros": "smash", "other-games": "variety-games"}.get(key, key)
    if source := game_screenshot(key):
        return screenshot_card(source, key, game["name"], "CSUCI Esports")
    image, draw = backdrop(accent)
    draw.text((78, 122), "CSUCI ESPORTS", font=typeface("DMSans", 26, 700), fill=accent)
    title = game["name"]
    lines = {"Counter-Strike 2": ("Counter-Strike", "2"), "League of Legends": ("League of", "Legends"),
             "Super Smash Bros.": ("Super Smash", "Bros.")}.get(title, (title,))
    font = lettering(max(lines, key=len), 460)
    for index, line in enumerate(lines):
        draw.text((78, 194 + 66 * index), line, font=font, fill=PAPER)
    draw.ellipse((571, 103, 867, 399), fill="#0E2032", outline=accent, width=4)
    if len(game["art"]) == 2:
        place(image, game["art"][0], (702, 252), 192)
        place(image, game["art"][1], (785, 181), 85)
    else:
        place(image, game["art"][0], (719, 249), 216)
    star(draw, 856, 110, 29, accent)
    star(draw, 566, 378, 23, PAPER)
    return image


def team_directory(games, colors, heading):
    image, draw = backdrop(AQUA)
    draw.text((78, 122), "CSUCI ESPORTS", font=typeface("DMSans", 26, 700), fill=AQUA)
    for index, line in enumerate(heading):
        draw.text((78, 186 + 75 * index), line, font=lettering(line, 410, size=72), fill=PAPER)
    for index, name in enumerate(("Overwatch", "Marvel Rivals", "VALORANT")):
        game = games[name]
        x, y = 505 + 142 * index, 150 + (28 if index == 1 else 0)
        accent = colors[game["role"]]
        draw.rounded_rectangle((x, y, x + 124, y + 144), radius=26, fill="#0E2032", outline=accent, width=3)
        place(image, game["art"][0], (x + 62, y + 61), 68)
        font = lettering(name, 111, size=19)
        draw.text((x + 62, y + 113), name, font=font, fill=PAPER, anchor="mm")
    star(draw, 865, 112, 24, AQUA)
    star(draw, 704, 374, 20, PAPER)
    return image


def main():
    cfg = load_config()
    colors = {role["key"]: f"#{role['color']:06X}" for role in cfg["roles"]}
    games = {game["name"]: game for game in cfg["games"]}
    for game in games.values():
        card = game_card(game, colors[game["role"]])
        card.convert("RGB").save(EXPORT / f"{game['role']}.png", optimize=True)
    for file, heading in (("team-servers", ("Team", "Servers")), ("team-games", ("Competitive", "Teams"))):
        card = team_directory(games, colors, heading)
        card.convert("RGB").save(EXPORT / f"{file}.png", optimize=True)
    print(f"Rendered {len(games)} game cards and two team banners.")


if __name__ == "__main__":
    main()

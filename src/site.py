"""Build a self-contained Pages-ready link hub and the local project gallery."""

from html import escape as esc
import shutil

from PIL import Image

from graphics.source.channel_intros import catalog, game_screenshot, illustration
from src.model import ROOT, LOGO, PRIVATE, emoji_assets, load_config, read_json
from src.resources import GAME_CHAT, GAME_MARKS, ROSTER_STYLES, ROSTER_TEAMS, art_path, channel_intro, resources


def page(title, body, css):
    return (f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="CSUCI Esports club links and Discord resources">
<title>{esc(title)}</title><link rel="stylesheet" href="{css}"></head>
<body><a class="skip" href="#main">Skip to content</a>{body}</body></html>
""")


def link(url, label, style=""):
    cl = f' class="{style}"' if style else ""
    return f'<a{cl} href="{esc(url, quote=True)}">{esc(label)}</a>'


def logo(src):
    return f'<img src="{src}" width="52" height="52" alt="" class="logo">'


def hub(cfg):
    links = cfg["links"]
    discord_url = links["stagingInvite"] or links["engage"]
    discord_label = "Join Discord" if links["stagingInvite"] else "Discord via CSUCI"
    cards = [
        ("Club website", links["club"], "ciesports.com", "🌐"),
        ("Register for the club", links["register"], "CI Sync", "🎮"),
        ("Upcoming events", links["events"], "", "📅"),
        ("Esports Lounge", links["lounge"], "Trinity Hall hours and directions", "🌊"),
        ("Competitive teams", links["teams"], "", "🏆"),
        ("Contact officers", links["contact"], "", "💬"),
        ("Volunteer with the club", links["contact"], "Casting, design, and events", "⭐"),
    ]
    tiles = "".join(f'<a class="tile" href="{esc(url)}"><span aria-hidden="true">{icon}</span>'
                    f'<strong>{esc(label)}</strong>' +
                    (f'<small>{esc(body)}</small>' if body else '') + '</a>'
                    for label, url, body, icon in cards)
    social = "".join(link(links[k], label, "pill") for k, label in
                     (("instagram", "Instagram"), ("youtube", "YouTube"), ("twitch", "Twitch")))
    game_tiles = []
    for key, (title, body) in GAME_CHAT.items():
        mark, fallback = GAME_MARKS[key]
        icon = (f'<img src="media/{mark}.png" alt="" width="30" height="30">' if mark
                else f'<span aria-hidden="true">{fallback}</span>')
        screenshot = game_screenshot(key)
        art_class = "game-art game-screenshot" if screenshot else "game-art"
        width, height = (560, 480)
        if screenshot:
            with Image.open(screenshot) as source:
                width, height = source.size
        game_tiles.append(f'<article><img class="{art_class}" src="media/{key}.webp" loading="lazy" '
                          f'width="{width}" height="{height}" alt=""><div><h3>{icon}{esc(title)}</h3>'
                          f'<p>{esc(body)}</p></div></article>')
    content = f"""<header class="top wrap">{logo("media/logo.jpg")}<span>CSUCI Esports</span></header>
<main id="main" class="wrap hub-page">
<section class="hero"><div><h1>CSUCI<br>Esports</h1>
<p>Find teammates, play casually, or compete with CSUCI.</p>
<div class="nav">{link(discord_url, discord_label, "button")}{link("#games", "Explore games", "pill")}</div>
</div><img src="media/welcome.webp" width="560" height="480" alt="The smiling CSUCI Esports dolphin mascot"></section>
<section id="games" aria-labelledby="games-title"><h2 id="games-title">Pick your games</h2>
<p class="hub-guide">🎮 In Discord, tap the reactions in <strong>#pick-your-roles</strong> to choose your games and alerts. 👋 Say hi in <strong>#introductions</strong> or chat in <strong>#general</strong>.</p>
<div class="hub-games">{''.join(game_tiles)}</div></section>
<section aria-labelledby="resources-title"><h2 id="resources-title">Club resources</h2>
<nav class="tiles" aria-label="Club resources">{tiles}</nav>
<nav aria-label="Social media" class="nav socials">{social}</nav></section>
</main><footer class="wrap">{link(links["engage"],"California State University Channel Islands")}</footer>"""
    return page("CSUCI Esports", content, "style.css")


def dashboard(cfg):
    graphics = read_json(ROOT / "config/graphics.json")
    integrations = read_json(ROOT / "config/integrations.json")
    plan = read_json(ROOT / "preview/offline-plan.json")
    local_test = ROOT / "preview/test-results.json"
    test = read_json(local_test) if local_test.exists() else None
    check = f"{test['passed']} passed · {test['failed']} failed" if test else "Local tests pending"
    sections = "".join(
        f'<details><summary>{esc(cat["name"])} <span>{len(cat["channels"])}</span></summary><ul class="clean">'
        + "".join(f'<li><strong>{esc(("◖ " if ch["type"] == 2 else "◈ " if ch["type"] == 15 else "# ") + ch["name"])}</strong>'
                  f'<span>{esc("Private" if ch["policy"] in PRIVATE else "Tickets" if ch["policy"] == "ticket" else "Read-only" if ch["policy"] in ("read", "social") else "Conversation")}</span>'
                  f'{f"<small>{esc(ch["topic"])}</small>" if ch.get("topic") else ""}</li>'
                  for ch in cat["channels"]) + "</ul></details>"
        for cat in cfg["categories"])
    option_art = {o["title"]: o for prompt in cfg["onboarding"]["prompts"] for o in prompt["options"]}
    game_icons = {game["role"]: option_art[game["name"]] for game in cfg["games"]}
    game_icons.update({team["roster_role"]: option_art[team["name"]] for team in cfg["competitive"]})
    roles = []
    for role in cfg["roles"]:
        emblem = game_icons.get(role["key"], {})
        emoji = emblem.get("emoji", "")
        custom = emblem.get("custom_emoji")
        icon = (f'<img class="option-icon" src="../emojis/{esc(custom)}.png" alt="" width="24" height="24"> '
                if custom else f'<span aria-hidden="true">{esc(emoji)}</span> ' if emoji else "")
        roles.append(f'<li><i style="--role:#{role["color"]:06x}"></i><strong>{icon}{esc(role["name"])}</strong>'
                     f'<span>{esc(role["kind"].title())}</span></li>')
    palette = "".join(f'<li><i style="--role:{esc(color)}"></i><strong>{esc(name)}</strong>'
                      f'<span>{esc(color)}</span></li>' for name, color in graphics["palette"].items())
    cards = "".join(f'<figure>{link("../graphics/export/"+key+".png", title.replace(chr(10)," "), "download")}'
                    f'<img loading="lazy" src="../graphics/export/{key}.png" width="1280" height="640" alt="{esc(title.replace(chr(10)," ") + (". " + subtitle if subtitle else ""))}"></figure>'
                    for key, title, subtitle, _, _ in graphics["cards"])
    game_cards = "".join(f'<figure>{link(f"../graphics/export/{key}.png", title, "download")}'
                         f'<img loading="lazy" src="../graphics/export/{key}.png" width="960" height="480" '
                         f'alt="{esc(title)}"></figure>'
                         for key, title in [("team-servers", "Team Servers"), ("team-games", "Competitive Teams"),
                                            *((game["role"], game["name"]) for game in cfg["games"])])
    published_resources = resources(cfg)
    spotlights = []
    for team, title in ROSTER_TEAMS.items():
        game, _, server = ROSTER_STYLES[team]
        icon = GAME_MARKS[game][0]
        spotlights.append(f'<article><img class="game-art game-screenshot" src="../link-hub/media/{game}.webp" '
                          f'alt=""><div><h3><img src="../emojis/{icon}.png" width="30" height="30" alt="">'
                          f'{esc(title)}</h3><p>Team Discord · {esc(server)}</p></div></article>')
    channel_cards = []
    for category in cfg["categories"]:
        thumbnails = []
        titles = {channel["key"]: channel_intro(channel, published_resources)[0]
                  for channel in category["channels"]}
        if category["key"] == "games":
            titles.update({key: title for key, (title, _) in GAME_CHAT.items()})
        for key, title in titles.items():
            graphic = f"channel-intros/{key}"
            card = f"../graphics/export/{art_path(graphic)}"
            still = f"../graphics/export/{graphic}.png"
            thumbnails.append(f'<figure>{link(card, title, "download")}<picture>'
                              f'<source media="(prefers-reduced-motion: reduce)" srcset="{still}">'
                              f'<img loading="lazy" src="{card}" width="960" height="480" alt="{esc(title)}">'
                              '</picture></figure>')
        open_category = ' open' if category["key"] == "start-here" else ''
        channel_cards.append(f'<details{open_category}><summary>{esc(category["name"])}</summary>'
                             '<div class="gallery">' + "".join(thumbnails) + "</div></details>")
    emoji = "".join(f'<figure><img loading="lazy" src="../emojis/dolphin_{emotion}.png" '
                    f'width="128" height="128" alt=""><figcaption>{esc(emotion.title())}</figcaption></figure>'
                    for emotion in graphics["emotions"])
    assets = emoji_assets()
    reactions = "".join(f'<figure><img loading="lazy" src="../emojis/{esc(path.name)}" '
                        f'width="128" height="128" alt=""><figcaption>:{esc(name)}:</figcaption></figure>'
                        for name, path in assets.items() if not name.startswith(("dolphin_", "game_")))

    def onboarding_option(option):
        image = assets.get(option.get("custom_emoji"))
        icon = (f'<img class="option-icon" src="../emojis/{esc(image.name)}" alt="" width="24" height="24">'
                if image else f'<span aria-hidden="true">{esc(option["emoji"])}</span>')
        return f'<li><strong>{icon} {esc(option["title"])}</strong><small>{esc(option["description"])}</small></li>'

    apps = "".join(f'<details><summary>{esc(a["name"])} <span>{esc(a["decision"])}</span></summary>'
                   f'<div class="app"><p>{esc(a["free"])}</p><p>{esc(a["limits"])}</p>'
                   f'<p><b>Permissions</b> {esc(a["permissions"])}</p><p><b>Data</b> {esc(a["privacy"])}</p>'
                   f'<p><b>Maintenance</b> {esc(a["maintenance"])}</p>'
                   + (link(a["url"], "Provider documentation") if a["url"] != "local" else "")
                   + "</div></details>" for a in integrations)
    questions = "".join(f'<details><summary>{esc(q["title"])} <span>{esc("Required" if q["required"] else "Optional")}</span></summary>'
                        '<ul class="clean">' + "".join(onboarding_option(o) for o in q["options"]) + "</ul></details>"
                        for q in cfg["onboarding"]["prompts"])
    content = f"""<header class="top wrap">{logo("../" + LOGO)}<span>CSUCI Esports</span>
<nav class="nav" aria-label="Preview sections"><a href="#server">Server</a><a href="#channel-intros">Channel intros</a><a href="#art">Graphics</a><a href="#apps">Integrations</a><a href="#ready">Readiness</a></nav></header>
<main class="wrap" id="main"><section class="hero"><div><h1>Discord<br>Preview</h1>
<div class="nav">{link("../link-hub/index.html","Open link hub","button")}{link("offline-plan.json","Read offline plan","pill")}</div>
</div><img src="../stickers/dolphin_welcome.png" alt="Smiling blue dolphin mascot" width="320" height="320"></section>
<section id="teams"><h2>Find your CSUCI esports team</h2>
<p>In Discord, open <strong>#esports-servers</strong> to join your team, <strong>#team-information</strong> to meet the players, or <strong>#tryouts</strong> for openings.</p>
<div class="hub-games">{''.join(spotlights)}</div><p>{link(cfg['links']['club'], "Visit the club website", "pill")}</p>
<h3>On the bulletin board</h3><p>Meet our friends at CI Tabletop Games Club. Ask an esports officer in <strong>#get-help</strong> for their Discord invite.</p></section>
<section id="server"><h2>Server architecture</h2><div class="split"><div>{sections}</div>
<div><h3>Onboarding questions</h3>{questions}<h3>Role hierarchy</h3><ul class="clean scroll">{''.join(roles)}</ul></div></div></section>
<section id="art"><h2>Graphics gallery</h2><ul class="clean palette">{palette}</ul>
<div class="gallery">{cards}
<figure>{link("../graphics/export/spring-2027-qr.png","Spring 2027 recruitment poster","download")}
<img loading="lazy" width="1080" height="1350" alt="Spring recruitment poster with a QR code to campus esports resources" src="../graphics/export/spring-2027-qr.png"></figure>
<figure>{link("../graphics/export/dolphin-app-icon.png","DOLPHIN app icon","download")}
<img loading="lazy" width="1024" height="1024" alt="Smiling blue dolphin on a navy background" src="../graphics/export/dolphin-app-icon.png"></figure></div>
<h3>Game cards</h3><div class="gallery">{game_cards}</div>
<h3>Mascot expressions</h3><div class="mascots">{emoji}</div>
<h3>Chat reactions</h3><div class="mascots">{reactions}</div></section>
<section id="channel-intros"><h2>Channel introductions</h2>{''.join(channel_cards)}</section>
<section id="apps"><h2>Free integrations</h2>{apps}</section>
<section id="ready"><h2>Readiness</h2><div class="tiles">
<div class="tile"><strong>Configuration</strong><small>{len(plan['actions'])} proposed actions in the offline rehearsal</small></div>
<div class="tile"><strong>Local tests</strong><small>{esc(check)}</small></div>
<div class="tile"><strong>Deployment</strong><small>See PROJECT_STATUS.md for live verification and approval status.</small></div></div>
<h3>Manual acceptance</h3><ul>{"".join("<li>"+esc(item)+"</li>" for item in plan["manual"])}</ul>
{link("../documentation/acceptance.md", "Open acceptance checklist", "pill")}</section></main>
<footer class="wrap">Local preview · CSUCI Esports</footer>"""
    return page("CSUCI Esports Discord Preview", content, "style.css")


def main():
    cfg = load_config()
    static = ROOT / "link-hub"
    media = static / "media"
    media.mkdir(parents=True, exist_ok=True)
    for source, target in ((ROOT / LOGO, "logo.jpg"),
                           *((ROOT / "emojis" / f"{mark}.png", f"{mark}.png")
                             for mark, _ in GAME_MARKS.values() if mark),
                           *[(p, p.name) for p in (ROOT / "assets/fonts").glob("*")]):
        shutil.copyfile(source, media / target)
    for key, _, _, emotion, mark, game, palette, variant in catalog():
        if key == "welcome" or key in GAME_CHAT:
            if image := game_screenshot(key):
                shutil.copyfile(image, media / f"{key}.webp")
                continue
            illustration(key, emotion, mark, game, palette, variant).save(
                media / f"{key}.webp", "WEBP", quality=91, method=6)
    (static / ".nojekyll").touch()
    css = (ROOT / "assets/site.css").read_text(encoding="utf-8")
    (static / "style.css").write_text(css.replace("FONT_PATH", "media/"), encoding="utf-8")
    (ROOT / "preview/style.css").write_text(css.replace("FONT_PATH", "../assets/fonts/"), encoding="utf-8")
    (static / "index.html").write_text(hub(cfg), encoding="utf-8")
    (ROOT / "preview/index.html").write_text(dashboard(cfg), encoding="utf-8")
    print("Built preview/index.html and the self-contained link-hub/index.html.")


if __name__ == "__main__":
    main()

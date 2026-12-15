"""Walk the owner through installing the separate DOLPHIN app in staging."""

from getpass import GetPassWarning
import sys
from urllib.parse import urlencode
import webbrowser

from src.credentials import prompt_token, save_token
from src.model import BUILDER, GUILD, ROOT, SNOWFLAKE, read_json, save_json
from src.rest import APIError, Rest

APPS = "https://discord.com/developers/applications"


def install_url(application_id):
    if application_id == BUILDER or not SNOWFLAKE.fullmatch(application_id):
        raise ValueError("Copy the Application ID from General Information in the separate DOLPHIN app.")
    options = {
        "client_id": application_id,
        "integration_type": "0",
        "scope": "bot applications.commands",
        "permissions": "0",
        "guild_id": GUILD,
        "disable_guild_select": "true",
    }
    return "https://discord.com/oauth2/authorize?" + urlencode(options)


def check_install(rest, application_id):
    try:
        identity = rest.request("GET", "/users/@me")
    except APIError as error:
        if error.status == 401:
            raise RuntimeError("Discord rejected the token. Copy the token from the DOLPHIN Bot page.") from None
        raise
    if not identity.get("bot") or identity.get("id") != application_id:
        raise RuntimeError("The token belongs to a different app. Copy the token from the DOLPHIN Bot page.")
    try:
        guild = rest.request("GET", f"/guilds/{GUILD}")
    except APIError as error:
        if error.status in (403, 404):
            raise RuntimeError("Discord could not find DOLPHIN in CSUCI Esport 2027. Open the setup file and complete Authorize.") from None
        raise
    if guild.get("id") != GUILD:
        raise RuntimeError("Discord did not return the staging server.")


def browser_step(url):
    print(f"If your browser did not open, use this link:\n{url}", flush=True)
    try:
        webbrowser.open(url, new=2)
    except webbrowser.Error:
        pass


def main():
    if not sys.stdin.isatty():
        raise RuntimeError("Double-click CONNECT_DOLPHIN.bat in File Explorer.")
    verified_path = ROOT / ".local/verification.json"
    if not verified_path.exists() or not read_json(verified_path).get("verified"):
        raise RuntimeError("The staging server needs its completed verification file before DOLPHIN can start.")

    print("1. In the Developer Portal, open DOLPHIN > General Information.")
    print("   Click Copy beside Application ID, then return here.")
    application_id = input("Paste DOLPHIN Application ID here, then press Enter: ").strip()
    url = install_url(application_id)

    print("\n2. In the browser, check that the server says CSUCI Esport 2027.")
    print("   Click Continue, then Authorize.")
    browser_step(url)
    input("After Discord says Authorized, click back here and press Enter: ")

    print("\n3. On the DOLPHIN Bot page, click Reset Token if needed, then Copy.")
    print("   Click back in this window. Paste with Ctrl+V and press Enter.")
    print("   The token stays hidden while you paste.")
    browser_step(f"{APPS}/{application_id}/bot")
    token = prompt_token("dolphin")
    check_install(Rest(token), application_id)
    save_token("dolphin", token)
    save_json(ROOT / ".local/dolphin.json", {"application_id": application_id})


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, GetPassWarning, OSError, EOFError, KeyboardInterrupt) as error:
        print(str(error) or "DOLPHIN setup canceled.", file=sys.stderr)
        raise SystemExit(1) from None

"""Channel resources used by both the staging builder and DOLPHIN."""

from src.model import officer_fields


def resources(cfg):
    links = cfg["links"]
    return {
        "welcome": ("Welcome to CSUCI Esports", "Pick your games in **Channels & Roles**. Introduce yourself in [[introductions]] or join a game in [[looking-for-group]].", "welcome", [("Club website", links["club"]), ("Campus esports", links["engage"])]),
        "join-the-club": ("Join the Club", "Current CSUCI students can register through CI Sync. Contact officers through the university esports page if you need help. A Discord profile role is self-selected and does not verify club membership.", "join", [("Register in CI Sync", links["register"]), ("Contact CSUCI Esports", links["contact"])]),
        "rules": ("Server Rules", "\n".join(f"{i}. {rule}" for i, rule in enumerate(cfg["rules"], 1)), "rules", [("Discord Guidelines", "https://discord.com/guidelines")]),
        "resources": ("Resources", "", "resources", [("Club website", links["club"]), ("Campus esports", links["engage"]), ("Events", links["events"]), ("Lounge", links["lounge"]), ("Overwatch stats", links["stats"])]),
        "meet-the-crew": ("Meet Your Officers", f"{cfg['roster']['term']}. Ask general questions in [[get-help]]. For private matters or officer contact, use the campus contact page.", "officers", [("Campus contact", links["contact"])]),
        "socials": ("Club links", "", "socials", [("Club website", links["club"]), ("Instagram", links["instagram"]), ("Twitch", links["twitch"]), ("YouTube", links["youtube"])]),
        "faq": ("FAQ", "**Do I have to compete?** Casual players are welcome.\n**Where do I register?** See [[join-the-club]].\n**Where can I join a game?** Use [[looking-for-group]].\n**How do I join a team?** Read [[team-information]] and [[tryouts]].\n**Where is the lounge?** See [[lounge-information]].", None, []),
        "announcements": ("Club Updates", "Club news appears here. Adjust your update preferences in Channels & Roles.", None, []),
        "event-announcements": ("Upcoming Events", "Open the Discord Events tab to RSVP. Check the official CSUCI calendar for campus events.", "events", [("Campus event calendar", links["events"])]),
        "lounge-information": ("Esports Lounge", "The CSUCI Esports Lounge is in Trinity Hall. Check the university page for current hours and closures before visiting.", "lounge", [("Location and lounge hours", links["lounge"])]),
        "lounge-updates": ("Lounge Updates", "Check the university page for current hours. Officers can post day-of closures and schedule changes here.", None, [("Lounge hours", links["lounge"])]),
        "team-information": ("Competitive Teams", "The official spaces cover Overwatch, VALORANT and Marvel Rivals. Once a captain verifies your place on the roster, an officer can grant access. Game-interest roles are for community discovery.", "teams", [("Get involved", links["teams"])]),
        "tryouts": ("Tryouts", "Official tryout windows and sign-up instructions will be posted here when confirmed. Choose Tryout Updates in Channels & Roles if you want reminders.", "tryouts", []),
        "match-schedules": ("Match Schedules", "Look here for confirmed fixtures. Match announcements should include date, time zone, opponent and a stream link when available.", None, []),
        "competitive-updates": ("Competition Updates", "Find confirmed results, fixtures and club team news. See [[team-information]] for roster access.", None, []),
        "broadcast-information": ("Broadcast & Media", "Start with [[casting-opportunities]] or [[content-creation]]. Get consent before recording other people or sharing their clips.", "creators", [("Official Twitch", links["twitch"])]),
        "live-now": ("Club Streams", "The official CSUCI Esports Twitch channel is linked below. Officers can share approved public streams here.", None, [("Watch on Twitch", links["twitch"])]),
        "report-a-problem": ("Report a Problem", "Use Discord’s built-in Report action on the relevant message when appropriate. Contact a moderator privately or use CSUCI’s official esports contact page. Keep reports, personal information and student records out of public channels.", None, [("Campus contact", links["contact"])]),
        "officer-hub": ("Officer Handover", "Review the local officer handbook for role assignment, event planning, private moderation and CI Sync procedures.", None, []),
    }


def embed(cfg, key, spec):
    title, content, _, _ = spec
    output = {"title": title, "color": 0x168EFF}
    if content:
        output["description"] = content
    if key == "meet-the-crew":
        output["fields"] = officer_fields(cfg)
    return output

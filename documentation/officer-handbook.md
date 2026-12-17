# Officer handbook

## Member and roster access

Treat Discord participation, self-described identity, verified club membership, and competitive roster admission as four separate records. Use population counts in the Discord UI for Discord membership. Use CI Sync for verified current members. Review RSVP and participation only for the activity concerned. Captains hold the approved team lists in the club’s authorized system.

1. Direct students to the university’s [CI Sync club registration](https://csuci.campuslabs.com/engage/organization/csuci-esports). For members who choose not to use Discord, share [CSUCI’s esports contact route](https://www.csuci.edu/office-departments/studentaffairs/esports/contact-us.html) and [official calendar](https://www.csuci.edu/office-departments/studentaffairs/esports/events-calendar.html).
2. An authorized officer confirms membership privately in CI Sync. Ask the student to identify their Discord account without sending a student ID or credential. The owner or authorized role manager grants Verified Club Member to the confirmed Discord account.
3. For official teams, captains confirm the roster and ask the owner or authorized role manager to grant the exact team role. A Team Captain label by itself gives access only to competitive planning. Captains need their own verified team role for team rooms.
4. Verify officer accounts directly and map the displayed names in configuration to Members in Discord by hand. Never infer IDs from display names. Keep permissions and access focused on active responsibilities. Remove obsolete roles as part of term handover.

## Community moderation

- Point rule questions to **#rules**. Use AutoMod alerts as a lead, verify context and apply the least disruptive action that protects members. Keep content links, time, action and outcome in the private moderation channel only when useful. Do not mirror full conversations or transcripts.
- Offer private help through authorized moderators and the campus contact route. Route university conduct matters to university processes. Keep those records in authorized university systems. For Discord policy violations, use Discord’s native reporting on the relevant content.
- Keep 2FA enabled for moderators and owners. Keep role overrides limited to the required category. If a compromised credential is suspected, rotate it immediately and review the audit log. Keep builder credentials separate from the community app.

## Staff meetings, collaborations, and media

- Use one post per meeting in **#staff-meetings**. Title it with the date and topic. Add an Agenda, Discussion, Decisions, or Action Items tag, and record who owns each next step and when it’s due.
- Use **#club-collaborating** to plan with campus clubs. Ask an officer before sharing any internal notes outside CSUCI Esports.
- Give confirmed Tabletop Games Club officers the **Tabletop Games Club** role after they join. It gives access to **#tabletop-games-club** under Club Collaboration. Give the **Esports Staff** role to esports staff who need the staff area and meeting forum.
- Use **#media-planning** for assignments, **#media-drafts** for review, and **#club-photos** for photos shared with staff. Get permission before publishing.

### Game posts and meetings

- Open the **Game cards** section of the [local preview](../preview/index.html#art) and download the matching graphic. Put the game, time, and RSVP or tryout link in the message text so members can read it without opening the image.
- Start one **#staff-meetings** forum post per meeting. Use **Agenda** before the meeting and leave decisions, an owner, and a due date in the post afterward. Use **#staff-announcements** for deadlines, schedule changes, and decisions that staff need to see.
- The eight supplied game images carry through to the Discord game picker, forum tags, and cards. The other cards use [Noto Emoji artwork](https://github.com/googlefonts/noto-emoji/tree/3f09871afd5de7289104b2feb6192f5c196af32a/2D/png/128) with the included [Apache 2.0 license](../graphics/source/game-icons/Apache-2.0.txt) and [artwork notice](../graphics/source/game-icons/LICENSE-Noto-Emoji.txt). Render the editable layouts with `python -m graphics.source.game_cards` from the project folder.

## Raid response checklist

1. Open **Safety Setup** or an Activity Alert and pause invite joins and, when indicated, server DMs. Alert the owner and moderators in **#moderation-alerts**.
2. Set the appropriate temporary verification level. Review recent joins and the Discord audit log. Tighten mention spam and slowmode in the affected channels if necessary.
3. Remove abusive posts, time out or ban verified offenders with an authorized account, and report the abuse to Discord. Keep personal details out of public updates.
4. Verify no unexpected roles, integrations, webhooks or invites were added. Check that public channels and private roster access still work.
5. Resume invites after the owner confirms containment. Record what actions helped and remove temporary restrictions. [Discord raid response](https://support.discord.com/hc/en-us/articles/10989121220631-How-to-Protect-Your-Server-from-Raids-101)

## Sustainable weekly rhythm

Use one weekly game-night post and native RSVP, rotate a watch party or study session, and ask for voluntary clips and shout-outs. Schedule community votes only for decisions members can influence. For monthly recognition, ask the member for consent before posting. Avoid activity scoring and private member tracking.

## Optional Join to Create

Create a staging category named **Temporary Voice**, with Show/Connect for members and only DOLPHIN allowed to Manage Channels there. Allow DOLPHIN **Move Members** on the **Join to Create** voice channel and temporary category. Confirm the app cannot create or delete channels in unrelated categories. Set **enable_temporary_voice** to true in config/dolphin.json, restart, and test with ordinary users. Joining the lobby while DOLPHIN is offline grants no room, so point members to permanent **Gaming Lounge** voice. DOLPHIN tracks only rooms it creates and removes empty rooms in that category. Staff can clean up an orphaned room if the host shuts down during creation.

## Optional opt-in LFG pings

Game-interest roles are assigned through Channels & Roles with notification consent. Leave **allow_game_notifications** false initially. If officers enable the feature, update the game question copy so users know selecting a game can opt them into occasional LFG notifications. Grant DOLPHIN **Mention @everyone, @here, and All Roles** only in **#looking-for-group**. The software restricts each message to the one matching game-interest role, requires the host to hold that role, and uses cooldowns per member and game. Discord’s permission is broader than the code’s allowlist. Remove the channel override when pings are disabled.

# CSUCI Esports 2027 status

The Join the Club post is ready for review. It keeps CI Sync first and adds the Overwatch, Marvel Rivals, and VALORANT teams, both team Discord buttons, and links to rosters and tryouts. The scoped dry run proposes one edit to the existing **#join-the-club** post. The local preview is refreshed and all 61 tests passed.

Discord verified both approved competitive roster edits on staging. **#meet-the-crew** links to Team Information, team Discords, tryouts, and match schedules. **#team-information** links to **#esports-servers** and shows separate starting lineups and substitutes on three team cards. The approved player lists stay in ignored local data. `TEST_PROJECT.bat` passed all 59 tests.

Discord verified all 48 approved media and volunteer changes on staging. The private library has 39 captioned uploads and **#media-finished** and **#media-chat** are live. DOLPHIN restarted and posted the volunteer panel with six seeded reactions plus the Officer interest and Suggestion buttons. Replies go to private **#club-help-alerts**. DOLPHIN’s startup now creates the button views inside its running event loop. The launcher dispatch test passed and DOLPHIN restarted with all four picker panels. A live member DM and reply are pending. `TEST_PROJECT.bat` passed all 60 tests. See [the refreshed local preview](preview/index.html#channel-intros).

Discord verified all 15 approved channel-copy changes on staging. Public game intros are shorter, Resources and Meet the Crew link to both team Discords, and **#art** is directly above **#self-promo**. `TEST_PROJECT.bat` passed 56 tests and [the local preview](preview/index.html#channel-intros) is refreshed.

Discord verified all 15 approved visual-polish writes on staging. The 13 edited posts resolve to Discord CDN image embeds, including four GIFs. **Staff Vc** is under **Officers and Staff** and denies view and connect to @everyone. DOLPHIN is online and `/rsvp` is registered in staging. The original guild icon was preserved. A member-client check and an end-to-end RSVP DM are still pending. `TEST_PROJECT.bat` passed all 55 tests. See [the local preview](preview/index.html#channel-intros).

The rules and moderation build includes the campus Lab policies, updated Discord conduct rules, Moderator bans within Discord’s role hierarchy, a giveaway scam filter, and staff-only access for Archive/Extra. Review the scoped `--moderation-only` dry run before live deployment.

**Start Here → #pick-your-roles** is live below **#welcome**. DOLPHIN seeded 20 reactions for games, events, and alerts. The old group-finding channel and notification role were removed, and Onboarding, the welcome post, and the FAQ now point members to the picker.

The gallery has 81 distinct cards with CSUCI’s dolphin, supplied game logos, and the supplied Overwatch, Deadlock, Marvel Rivals, Smash, and Variety Games artwork. The `#welcome` post uses game emojis and explains where to pick game roles. The public link hub build includes the same game images and onboarding guide. Publishing to `ciesports.com` requires access to the existing ChatGPT Sites project.

The 23 approved welcome and voice changes are live. Discord sends join notices to the new `#welcome` and allows sticker replies. `#general` is in Community. Overwatch, VALORANT, and Marvel Rivals each have two private voice rooms. DOLPHIN synced its command list and removed `/lfg`, `/duo`, and `/kudos`. The Music room and request instructions are live. Jockie Music is installed and playback testing is pending.

The team banners, staff channels, 20 role colors, and Channels & Roles icons are live. Discord left the President role’s gold color in place because that role is above Builder.

Discord has illustrated guides in `#suggestions` and `#staff-meetings`. The `#game-forum` card remains available in the local preview.

The eight approved support changes are live. Discord verified the two Media Making moves, the read-only Archive at the bottom, the ticket permissions, and the [DOLPHIN ticket button](https://discord.com/channels/1582189447003246694/1582481876960940053/1582855916544589895). Opening and closing tickets passed locally. A regular member’s live click-through is still pending.

Both approved emoji updates are live on staging. Discord verified 25 uploads, eight game icons in Channels & Roles, the existing role assignments, and the original server icon. The server now has 37 static emojis and one animated emoji.

The 31 approved changes are live on staging. Instagram is the first social link, `#lounge-info` shows hours and a general equipment summary, and `#team-information` contains all three Fall 2026 lineups. The old lounge information channel is in the private staff archive. [Social feed setup](documentation/integrations.md#social-feeds) requires Discord and Instagram authorization before automated posts can go live.

| Item | Status |
| --- | --- |
| Builder | The simulated build, rerun and interrupted-build recovery passed. Discord confirmed all 31 writes in the approved update and reported zero remaining changes. |
| Local tests | 55 passed. See [the test report](preview/test-results.json). |
| Artwork | 82 unique channel introductions, 24 club cards, 15 game and team graphics, 37 emoji files, five stickers and a recruitment poster. See [channel introductions](preview/index.html#channel-intros). |
| Website | Local link hub built. ciesports.com returned HTTP 200. |
| Discord staging | Verified 54 project roles, 70 channels in 17 categories, six onboarding questions, and four AutoMod rules. The private Tabletop channel and Esports Staff role are live. Discord confirmed that the original icon was preserved. |
| Member list | President, Officer, Members, and Bots are set to display separately. New members get Members from the existing identity question. The owner still needs to drag Members directly above Bots in Server Settings. |
| Launch | The owner confirmed Rules Screening and the welcome message. DOLPHIN reconnected after this update and refreshed its staging commands. Member and mobile checks, social feed authorization, and launch approval are pending. |

The builder targets only guild `1582189447003246694`. The original logo is stored byte-for-byte in this project. [Setup and token instructions](START_HERE.md) · [Discord checklist](documentation/acceptance.md)

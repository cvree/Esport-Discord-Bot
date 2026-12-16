# CSUCI Esports 2027 status

The approved emoji update is live on staging. Discord verified 21 uploads, five game icons in Channels & Roles, and the existing role assignments and server icon. The server now has 33 static emojis and one animated emoji.

Four more uploads are ready for review. Marvel Rivals, Deadlock, and Fortnite will join the custom game picker icons, and Creepy Grin will join the chat reactions.

The 31 approved changes are live on staging. Instagram is the first social link, `#lounge-info` shows hours and a general equipment summary, and `#team-information` contains all three Fall 2026 lineups. The old lounge information channel is in the private staff archive. [Social feed setup](documentation/integrations.md#social-feeds) requires Discord and Instagram authorization before automated posts can go live.

| Item | Status |
| --- | --- |
| Builder | The simulated build, rerun and interrupted-build recovery passed. Discord confirmed all 31 writes in the approved update and reported zero remaining changes. |
| Local tests | 39 passed. See [the test report](preview/test-results.json). |
| Artwork | 25 cards, 37 emoji files, five stickers and a recruitment poster. See [the gallery](preview/index.html#art). |
| Website | Local link hub built. ciesports.com returned HTTP 200. |
| Discord staging | Verified 54 project roles, 70 channels in 17 categories, six onboarding questions, and four AutoMod rules. The private Tabletop channel and Esports Staff role are live. Discord confirmed that the original icon was preserved. |
| Member list | President, Officer, Members, and Bots are set to display separately. New members get Members from the existing identity question. The owner still needs to drag Members directly above Bots in Server Settings. |
| Launch | The owner confirmed Rules Screening and the welcome message. DOLPHIN reconnected after this update and refreshed its staging commands. Member and mobile checks, social feed authorization, and launch approval are pending. |

The builder targets only guild `1582189447003246694`. The original logo is stored byte-for-byte in this project. [Setup and token instructions](START_HERE.md) · [Discord checklist](documentation/acceptance.md)

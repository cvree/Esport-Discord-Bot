# Technical audit

Windows x64 PowerShell, curl and the .NET runtime were available. Python, node, git and a .NET SDK were absent from PATH. The project installs a checksum-pinned portable Python from Python.org with dependency versions pinned in requirements.txt. Python’s standard HTTP tools make the builder transport small and auditable. DOLPHIN uses discord.py for Gateway handling and application commands, SQLite for transient lobby state, Pillow for authored artwork, and qrcode for the campus poster. The preview and link hub are static files. [Python for Windows](https://www.python.org/downloads/release/python-31312/) [discord.py](https://pypi.org/project/discord.py/2.7.1/)

## Implementation matrix

| Requirement | Method | Acceptance |
| --- | --- | --- |
| Guild lock, settings, uploaded icon | Bot identity and guild ID checks, official REST, preserve live icon hash. The exact supplied image can fill an empty slot on an approved run. | Owner confirms uploaded icon appearance. |
| Category, text, voice, forum and announcement channels | Create or reconcile configured channels, order and role overwrites. Enable Community before announcement channels. Forum game tags avoid 13 empty channels. | Verify access with ordinary accounts. |
| Roles and permission policies | Guild role patch, hierarchy and role overwrites, zero permissions for self-selected roles. | Owner or trusted role manager assigns staff, roster and verified-member roles. |
| Graphics, emoji, sticker assets | Local rendering and official uploads. Five static 320-by-320 stickers, 12 transparent emoji. | API checks names, client checks art and available slots. |
| Channel resources | Managed resource embed, optional PNG attachment and link buttons. | Inspect Discord client rendering after build. |
| Community Onboarding | Official GET/PUT endpoint, seven public defaults with five writable. | Preview native client and run a new-member join. |
| Server Guide and Rules Screening | Use the official Discord UI. Public developer documentation does not expose their configuration writes. | Follow the acceptance checklist. |
| AutoMod | Official rule API for spam, harassment presets and mention spam with raid protection option. | Client reviews provider-side protections such as scam detection and CAPTCHA, and uses a controlled alert test. |
| Moderation 2FA | Owner configures in Safety Setup. | Verify eligible staff and bot operation. |
| DOLPHIN | Separate app and token, guild commands, optional voice and opt-in pings. | Local tests plus staged client acceptance. |
| Verification | State-based API reconciliation and icon hash comparison. | Follow [acceptance.md](acceptance.md) for UI-only settings. |
| Link hub and migration | Built locally with campus links and a campus QR. | Pilot, verify new invitation, and approve publication separately. |

Official references: [Guild API](https://docs.discord.com/developers/resources/guild), [permission overwrites](https://docs.discord.com/developers/topics/permissions), [AutoMod API](https://docs.discord.com/developers/resources/auto-moderation), [stickers](https://docs.discord.com/developers/resources/sticker), [Discord Rules Screening](https://support.discord.com/hc/en-us/articles/1500000466882-Rules-Screening-FAQ), [Onboarding](https://support.discord.com/hc/en-us/articles/11074987197975-Community-Onboarding-FAQ), [owner 2FA](https://discord.com/safety/360043653152-Four-steps-to-a-super-safe-server).

## References and verification

- No University of Oregon screenshots were supplied. Public University of Oregon materials identify community, competition and career as program priorities. These informed the onboarding options, public lounge links, and private team channels. [UO program](https://emu.uoregon.edu/esports) [UO program values](https://emu.uoregon.edu/esports/values)
- The supplied CSUCI references included show-match and team posters, a championship certificate, campus and club marks, and older lounge flyers. The competition cards borrow the navy, teal, cream, and gold palette and diagonal composition. The reference images, old QR codes, game art and dated hours were used only as reference.
- The supplied club site returned HTTP 200 over HTTPS and appears in **#welcome**, **#resources**, **#socials**, DOLPHIN’s `/socials`, and the public-link draft. Campus links remain the source for university schedules and registration. [Club website](https://www.ciesports.com/)
- The supplied [first video](https://youtu.be/ZpYyv7u1MLE), [second video](https://youtu.be/lYyHim4qDOU) and [priority third video](https://youtu.be/8dbZ1HSZvaA) did not expose public watch pages, transcripts or descriptions through the available searches. A public oEmbed request for the priority video also returned no available metadata. No claims were inferred from them.
- CSUCI’s Get Involved page links directly to [CI Sync Esports](https://csuci.campuslabs.com/engage/organization/ci-esports). The direct page could not be independently opened from the research environment. The university page verifies the link and provides a fallback. The university [lounge page](https://www.csuci.edu/office-departments/studentaffairs/esports/location-and-lounge-hours.html) confirms Trinity Hall. Current hours live on that page and are not hard-coded. [CSUCI Get Involved](https://www.csuci.edu/office-departments/studentaffairs/esports/get-involved.html)

## Design

The supplied logo was sampled in eight representative colors, including #79C2E4, #2F79A7, #185382 and #142F44. The final palette uses the user’s Midnight Ocean, Deep Pacific, Dolphin Blue, Electric Blue, Neon Aqua, Seafoam White and Sunshine direction plus Sea Glass. Large headings use Fredoka and text uses DM Sans. Both fonts ship with their OFL license files. The secondary mascot is an original illustration drawn with locally authored curves and reusable facial expressions.

Deployments match managed items by validated names and refuse ambiguous collisions. The live dry run records full actions before writes. The retry transport respects Discord’s rate-limit delay, and only replays ambiguous non-POST requests or nonce-protected message creates. Reconciliation resumes resource creation after a fresh approved preview. The pre-write snapshot is a recovery reference. Discord has no transactional or complete restore endpoint.

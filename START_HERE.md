# CSUCI Esports 2027

Open [the project dashboard](preview/index.html) and [the local link hub](link-hub/index.html) from File Explorer. See [project status](PROJECT_STATUS.md) for the current test and deployment results.

## Set up the staging builder

1. Double-click **INSTALL.bat** if the local Python runtime and dependencies have not been installed. The installer uses Python.org and PyPI, with no subscription, system-wide installation or paid hosting.
2. Open the [CSUCI Server Builder Bot page](https://discord.com/developers/applications/1582190403208216689/bot) in Discord’s official Developer Portal. Confirm the app is CSUCI Server Builder. Keep Public Bot and privileged intents off.
3. Under **Token**, select **Reset Token** if you need a new token. Complete Discord’s authentication prompt if shown, then copy the newly displayed bot token. Resetting revokes the previous token. [Discord Developer Quick Start](https://docs.discord.com/developers/quick-start/getting-started)
4. Double-click **SETUP_CREDENTIALS.bat** in this folder. At the hidden **Paste the builder bot token** prompt, paste the token and press Enter. The input stays hidden. Wait for **Saved in Windows Credential Manager for your Windows account**. The credential is stored as an encrypted Windows Generic Credential named **CSUCI-Esports-2027/builder**.
5. Tell the operator that the token is saved. Keep the token in the local prompt. The builder reads Credential Manager under the same Windows account. For a one-time cleanup, run `SETUP_CREDENTIALS.bat builder --remove` and rotate the token in the Developer Portal when the builder is retired.

The builder app has already been invited to the new staging server. Confirm its role has Administrator for the build and sits above any managed project roles. Discord requires Administrator to add Community. Only the named staging server **CSUCI Esport 2027** with ID **1582189447003246694** is accepted. If the app needs to be installed again, use the [official staging-locked builder install](https://discord.com/oauth2/authorize?client_id=1582190403208216689&scope=bot%20applications.commands&permissions=8&guild_id=1582189447003246694&disable_guild_select=true). [Modify Guild API](https://docs.discord.com/developers/resources/guild#modify-guild)

## Preview and approval

- **PREVIEW_SERVER.bat** opens the local dashboard and regenerates the offline rehearsal. It uses no token.
- **PREVIEW_SERVER.bat live** checks the application, guild, roles, channels, AutoMod, onboarding and embeds through official read-only API calls. Review the complete plan in **.local/live-plan.json**, including existing staging channels that remain outside the project. It generates an approval code for that exact plan.
- After the owner approves the reviewed live plan, run **BUILD_SERVER.bat** and enter the approval code. The script reads Discord again and stops if the plan differs. It snapshots staging configuration before applying changes and verifies the resulting server afterward.
- To resume after an interruption, rerun the live preview, review the new plan, and approve the new code. **BUILD_SERVER.bat verify** runs the independent API verification. Use [acceptance.md](documentation/acceptance.md) for the Discord client steps.

The default run preserves the uploaded icon. If its slot is empty and the owner wants to use the supplied file, run `PREVIEW_SERVER.bat live --set-icon-if-empty`, review the icon in the plan, then run the following command instead of the interactive launcher.

    src\python.bat -m src.builder apply --set-icon-if-empty --approval APPROVAL_CODE

## DOLPHIN app and local hosting

1. Open the [Discord Developer Portal](https://discord.com/developers/applications), click **New Application**, enter **DOLPHIN**, and click **Create**.
2. In **Installation**, check **Guild Install**, clear **User Install** if selected, set **Install Link** to **None**, and save. In **Bot**, turn **Public Bot** off and save. Leave privileged intents off.
3. Double-click **CONNECT_DOLPHIN.bat**. In the portal, open **DOLPHIN > General Information** and copy **Application ID**. Paste it in the setup window at **Paste DOLPHIN Application ID here**, then press **Enter**.
4. The setup file opens the Discord install page for **CSUCI Esport 2027**. Click **Continue**, then **Authorize**. Return to the setup window and press **Enter**. The setup link requests zero extra permissions. [Discord bot authorization](https://docs.discord.com/developers/topics/oauth2#bot-authorization-flow)
5. The setup file opens the **DOLPHIN Bot** page. Under **Token**, click **Reset Token**, confirm, and click **Copy**. Paste into the setup window at **Paste DOLPHIN bot token (hidden)**, then press **Enter**. Windows Credential Manager stores the token. The launcher starts DOLPHIN and registers the commands.
6. When the window says DOLPHIN is online, try **/help** in **#bot-commands**. Keep the window open while the bot is running. Use **RUN_DOLPHIN.bat** the next time you want to start it.

Members can tap reactions in **Start Here → #pick-your-roles** or make their picks in **Channels & Roles**. DOLPHIN shows chosen games in private **/help** replies, lists them first in **/meta**, and uses them for **/randomgame** when **my_games** is enabled.

Users can still use plain-text LFG, forums, native Events, polls, Discord reporting, CI Sync, and permanent voice rooms when DOLPHIN is offline.

## Review the visual polish

Run `src\python.bat -m src.builder preview --visual-polish` for the staged card, Staff Vc and RSVP permissions plan. Compare the local cards in [the preview](preview/index.html#channel-intros). After the owner approves the matching digest, run `src\python.bat -m src.builder apply --visual-polish --approval APPROVAL_CODE` and verify with `src\python.bat -m src.builder verify --visual-polish`. Restart the existing DOLPHIN runtime with `RUN_DOLPHIN.bat --sync` after approval to register `/rsvp` in staging. [RSVP posting and delivery](documentation/integrations.md#rsvp-reminders-and-animated-cards)

## Review channel copy and team links

Run `src\python.bat -m src.builder preview --channel-copy` to review concise descriptions, links to the two team Discords, and **#art** above **#self-promo**. Keep the existing approved invite URLs in `.local/team-invites.json`. The live dry run shows labels and fingerprints. After the owner approves the digest, use `src\python.bat -m src.builder apply --channel-copy --approval APPROVAL_CODE` and `src\python.bat -m src.builder verify --channel-copy`. The offline build uses the internal team-server directory link. [Discord link buttons](https://docs.discord.com/developers/components/reference#button) · [Channel positions](https://docs.discord.com/developers/resources/guild#modify-guild-channel-positions)

## Review the media library and volunteer picker

The `--media-volunteers` scope uses the existing private **#media-assets** channel and the reviewed, ignored `.local/media-library/manifest.json`. Run `src\python.bat -m src.builder preview --media-volunteers` to review the actual staging roles, channels, and file hashes. After approval, use the same scope with `apply --approval APPROVAL_CODE` and `verify`, then restart the existing DOLPHIN launcher to publish the volunteer panel. [Volunteer workflow and media channels](documentation/integrations.md#volunteer-interests-and-officer-replies)

## Review the competitive roster cards

Run `src\python.bat -m src.builder preview --competitive-rosters` to review the two existing posts in **#meet-the-crew** and **#team-information**. The roster uses the approved local team lineups and displays the two groups in each team's own card. Dry runs use roster slots and verify the lineup fingerprint. After approval, use the same scope with `apply --approval APPROVAL_CODE` and `verify`. [Discord embed limits](https://docs.discord.com/developers/resources/message#embed-limits)

Use `src\python.bat -m src.builder preview --join-the-club` for the separate Join the Club post. Its two team buttons use the same approved local invite file as Resources. The internal **#esports-servers** link is available in the offline design. After approval, apply and verify with `--join-the-club`.

## Files to operate

- [Server configuration](config/server.json) controls server, channels, roles, onboarding, rules, officer names and official links.
- [Graphics configuration](config/graphics.json) and [editable source](graphics/source/render.py) control the exported visual collection.
- [Integration audit](documentation/integrations.md) covers launch choices and optional setup.
- The staging team directory uses two owner-approved Discord invite URLs stored in the ignored `.local/team-invites.json` with `overrivals` and `valorant` keys. Keep the file local. The offline preview runs without it.
- Keep competition lineups in the ignored `.local/team-rosters.json`. Set `term` and provide `main` and `substitutes` lists for `marvel-rivals`, `overwatch`, and `valorant-red` under `teams`. Keep the file local. Use display names without mentions.
- [Social feed setup](documentation/integrations.md#social-feeds) covers free Twitch and YouTube notifications and the local Instagram launcher. Update the verified lounge inventory in `lounge_equipment` in the server configuration.
- [Officer handbook](documentation/officer-handbook.md), [templates](documentation/templates.md), and [acceptance checklist](documentation/acceptance.md) cover operation and migration.
- **TEST_PROJECT.bat** runs local checks. Backups, logs, encrypted credentials, runtime dependencies, deployment state and the community store are excluded from Git. The two static sites have no tracking scripts.

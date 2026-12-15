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

1. Create a separate app named **DOLPHIN** in the [Discord Developer Portal](https://discord.com/developers/applications). Disable Public Bot and leave all privileged intents off. Use Guild Install with `bot` and `applications.commands` and permission integer `0`. In the guild chooser select staging only. An officer may install a private app with an owner-scoped custom OAuth2 URL using the [official OAuth2 documentation](https://docs.discord.com/developers/topics/oauth2#bot-authorization-flow).
2. Copy its Application ID from **General Information**, and create **.local/dolphin.json** with `{"application_id":"PASTE_APPLICATION_ID_HERE"}`. The ID is public metadata. Save its separate bot token using `SETUP_CREDENTIALS.bat dolphin`.
3. Run the staging builder verification first. In Discord, allow DOLPHIN **View Channel**, **Send Messages**, **Embed Links**, and **Read Message History** in **#looking-for-group**, **#gaming-clips**, and **#bot-commands**. In **#suggestions** allow **View Channel**, **Send Messages**, and **Send Messages in Threads**. Verify **Attach Files** in **#bot-commands** if using mascot replies. Keep staff, team and membership channels hidden from the app.
4. Run `RUN_DOLPHIN.bat --sync` once to register commands in staging, then double-click **RUN_DOLPHIN.bat** for subsequent launches. Keep the Windows session awake when you want the bot available. Stop with Ctrl+C. Recurring costs are zero services or subscriptions.

Members pick games in **Channels & Roles**. DOLPHIN shows those games in private **/help** replies and lists them first in **/lfg** and **/duo**. Members can use **/randomgame** with **my_games** set to **True** to draw from their picks. Run the sync command again after updating the command options.

Users can still use plain-text LFG, forums, native Events, polls, Discord reporting, CI Sync, and permanent voice rooms when DOLPHIN is offline.

## Files to operate

- [Server configuration](config/server.json) controls server, channels, roles, onboarding, rules, officer names and official links.
- [Graphics configuration](config/graphics.json) and [editable source](graphics/source/render.py) control the exported visual collection.
- [Integration audit](documentation/integrations.md) covers launch choices and optional setup.
- [Officer handbook](documentation/officer-handbook.md), [templates](documentation/templates.md), and [acceptance checklist](documentation/acceptance.md) cover operation and migration.
- **TEST_PROJECT.bat** runs local checks. Backups, logs, encrypted credentials, runtime dependencies, deployment state and the community store are excluded from Git. The two static sites have no tracking scripts.

# Free integration guide

The [dashboard](../preview/index.html#apps) renders the full [integration matrix](../config/integrations.json), including official links, free features, permissions, data access, limits and recommendations. Where a provider did not publish a clear limit, the feature was kept out of the required deployment.

## Launch

- **Discord native Community** handles rules, onboarding roles, planned events, AutoMod and moderation. Create Scheduled Events in Discord’s Events tab, select the existing voice room or an eligible external location, and link it from **#event-announcements**. Let officers create polls in **#community-polls**. [Events](https://support.discord.com/hc/en-us/articles/4409494125719-Scheduled-Events) [Polls](https://support.discord.com/hc/en-us/articles/22163184112407-Polls-FAQ)
- **DOLPHIN** uses its own Discord app with no paid hosting or subscriptions. Follow START_HERE for the official Developer Portal and scoped permissions. Discord native operations and manual channel workflows remain available around the clock.

## Optional music room

1. Open [Jockie Music in Discord](https://discord.com/discovery/applications/411916947773587456), click **Add App**, and select **CSUCI Esport 2027**. Add one free bot. Allow basic text and voice permissions. Leave Administrator, Manage Server, Manage Channels, Manage Roles, and Manage Messages off. Skip paid 24/7 mode. [Free and paid features](https://www.jockiemusic.com/faq)
2. In **#music-requests**, send `m!text channel disable all`, then `m!text channel enable #music-requests`. Send `m!voice channel disable all`, then `m!voice channel enable` followed by the **Music** channel mention. Choose the channel from Discord’s suggestions. [Jockie Music commands](https://www.jockiemusic.com/commands)
3. Join **Music** and send `m!play` followed by a song name in **#music-requests**. Check that playback works there and is refused if you try from a different voice room. Do this with a regular member as well. Leave staff and private team permissions as set. [Discord channel permissions](https://support.discord.com/hc/en-us/articles/10543994968087-Channel-Permissions-Settings-101)

## Social feeds

### YouTube and Twitch

1. Open [Streamcord](https://streamcord.io/), click **Add to Discord**, choose **CSUCI Esport 2027**, and authorize the free app. Leave administrative and role management permissions off. In Discord, assign the **Social Feed** role to Streamcord. This role lets it post in **#socials**.
2. In the [Streamcord Dashboard](https://dash.streamcord.io/), choose the staging server. Click **Notifications → Create a notification → YouTube**. Enter `CSUCIesports`, choose **#socials** for **Posts to**, paste `New on YouTube: {video.url}`, and click **Add notification**. Videos, Shorts, and live streams are included by default. [YouTube setup](https://docs.streamcord.io/notifications/add-youtube)
3. Click **Create a notification → Twitch**. Enter `csuci_esports`, choose **#socials**, paste `CSUCI Esports is live on Twitch: https://www.twitch.tv/csuci_esports`, and click **Add notification**. Test at the next official stream. [Twitch setup](https://docs.streamcord.io/notifications/add-twitch)

Use the free dashboard slots. Keep both messages free of pings and use one notification per platform. Streamcord handles Twitch go-live alerts. [Notification options](https://docs.streamcord.io/notifications/)

If the dashboard still shows a permission warning, open **#socials → Edit Channel → Permissions**. Add the **Streamcord** app under **Roles/Members**, then allow **View Channel**, **Send Messages**, **Embed Links**, **Attach Files**, and **Use External Emoji** for it there. Save, refresh the dashboard, and select **#socials** again. [Streamcord channel setup](https://docs.streamcord.io/notifications/#set-up-your-notification-channel)

### Instagram

1. In [Meta My Apps](https://developers.facebook.com/apps/), open the club’s Meta app or click **Create App**. Choose **Manage messaging & content on Instagram** and the club’s business portfolio. In the new app, click **Use cases → Manage messaging & content on Instagram → Customize → API setup with Unified login**. If Meta asks for a configuration first, use **Configure your app** and choose a configuration for the club’s Instagram account. The feed reads with `instagram_basic`. [Meta Unified Login setup](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started)
2. Under **Generate access tokens**, click **Add account** and select the `@esportscsuci` professional account. If prompted to accept the tester invitation, open [Instagram settings](https://www.instagram.com/accounts/manage_access/) in a browser as the club account, choose **Tester Invites**, and click **Accept**. Back in Meta, click **Generate token** next to the club account, complete sign-in, and click **Copy**. [Meta test token steps](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started#step-2-generate-a-test-access-token)
3. In Discord, assign **Social Feed** to DOLPHIN. Double-click [SETUP_INSTAGRAM.bat](../SETUP_INSTAGRAM.bat), paste the token at **Paste Instagram access token (hidden)**, and press Enter. The launcher checks that the token can read the club account and saves it in Windows Credential Manager. Use the same launcher when replacing an expired token.
4. Keep the current DOLPHIN version running. It checks about every ten minutes, skips older posts on its first check, and posts links to new feed posts and Reels in **#socials**. Share Stories manually when appropriate.

## Optional after the staging pilot

- **Discord Activities** for casual sessions. In an appropriate voice room, open the Activity picker and choose an available free activity. Share connection instructions in the event. Keep Watch Party and Study and Chill as permanent voice rooms. [Discord Activities](https://support.discord.com/hc/en-us/articles/4422142836759-Discord-Activities)
- **GarticBOT** only if officers choose it after a small pilot. Open its [official install page](https://beta.gartic.com/en/garticbot), select staging in the Discord authorization flow and review the default permissions. Restrict usage and posting to an activity channel. Proceed only if the game is available for $0 without broader access. Native activities and DOLPHIN trivia cover launch.
- **Tournament brackets** can run locally or through a separately approved official free bracket. Test desired tournament size, formats and organizer rights before sharing the link. Members can use handles and consent to public bracket display. [Challonge](https://challonge.com/)

## Redundant or unsuitable

Carl-bot duplicates native roles. PatchBot is replaceable with publisher announcements and curated patch posts, and the full desired free feed capacity was not verified. Sesh and Raid-Helper duplicate native Events. Hosted VoiceMaster duplicates the optional local bot. Ticket Tool transcript retention, Statbot participation tracking and Wick’s broader moderation access are unnecessary for this deployment. Hosted counting, trivia, and word apps add overlap. Google Calendar, GitHub webhooks, Twitch EventSub and YouTube push integrations add credentials or callback operations beyond the launch workflow.

Use **#socials** for official social posts, **#live-now** for approved member streams, **#gaming-clips** for consented highlights, **#community-polls** for votes, and **#event-announcements** for event reminders. Staff can post these links whenever a feed is offline.

## RSVP reminders and animated cards

The guild-only DOLPHIN command `/rsvp title:<event> starts:<ISO date and time with UTC offset>` is available to the server owner, officers, the existing event staff policy and Esports Staff. It posts in **#event-announcements** and seeds ✅. Members can use the seeded reaction with their current permissions and remove it to opt out. The bot checks normal reactions shortly before sending a DM and stores only the event post, title, time and attempted recipient IDs in the ignored local database. Records expire when the event starts. Delete the RSVP post to cancel the remaining reminders. [Discord reactions](https://docs.discord.com/developers/resources/message#get-reactions) · [Discord permissions](https://docs.discord.com/developers/topics/permissions)

DOLPHIN needs to stay online for delivery around one hour before the event. After a restart, pending reminders can still go out before the event starts. Closed DMs prevent delivery. A late RSVP gets the current time until the event. Discord Events and plain-text announcements remain available with DOLPHIN offline. The bot uses Discord's existing reaction and DM APIs with no Nitro or paid RSVP service required. [Create DM](https://docs.discord.com/developers/resources/user#create-dm) · [Discord Events](https://support.discord.com/hc/en-us/articles/4409494125719-Scheduled-Events)

Welcome, Pick Your Roles, Join the Club and Resources use GIF message attachments. They require no server boost. Client accessibility settings control autoplay, and the local preview uses still images when reduced motion is enabled. [Discord uploads](https://docs.discord.com/developers/reference#uploading-files) · [Reduced motion](https://support.discord.com/hc/en-us/articles/360040613412-Reduced-Motion-Setting) · [File attachment limits](https://support.discord.com/hc/en-us/articles/25444343291031-File-Attachments-FAQ)

## Volunteer interests and officer replies

The **Would you like to help the club?** panel uses DOLPHIN’s existing reaction picker for Artist, Editor, Content Creator, Event Coordination, Broadcast & Casting, and Outreach. The role labels are opt-in interests with zero guild permissions. Approving an officer or granting access to private work channels remains a staff action. [Discord permissions](https://docs.discord.com/developers/topics/permissions)

**Officer interest** and **Suggestion** acknowledge button clicks silently and send the prompt as a DM. [Discord component responses](https://docs.discord.com/developers/interactions/receiving-and-responding#interaction-callback-type)

The member has 24 hours to send a response in DOLPHIN’s DM. The first valid message completes the prompt. The prompt names private **#club-help-alerts** as the destination for replies. DOLPHIN sends the submitted text to private **#club-help-alerts** and deletes its local prompt record. It ignores unrelated DMs and leaves their contents out of application logs. Closed DMs and offline operation fall back to **#get-help**. Direct messages with the app are available without the privileged Message Content intent or a paid bot. [Discord gateway and intents](https://docs.discord.com/developers/events/gateway#message-content-intent) · [Direct messages](https://docs.discord.com/developers/resources/user#create-dm)

## Private media library

**#media-assets** holds source files, reference artwork, and historical flyers. **#media-chat** is for coordination, and **#media-finished** is for files approved for use. The reviewed import reads its captions and approved files from the ignored `.local/media-library/` directory and verifies the bytes against the dry-run digest. Captions identify archival dates and QR references. The files are staged within the app's baseline attachment budget and require no paid media bot. [Discord file uploads](https://docs.discord.com/developers/reference#uploading-files)

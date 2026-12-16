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

### Instagram

1. An owner of the public `@esportscsuci` professional Instagram account connects it to a Meta developer app using **Instagram API with Instagram Login**. Authorize the `instagram_business_basic` read permission and generate a token for the club account in that app. [Meta setup and permissions](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/)
2. In Discord, assign **Social Feed** to DOLPHIN. Then double-click [SETUP_INSTAGRAM.bat](../SETUP_INSTAGRAM.bat), paste the token into **Paste Instagram access token (hidden)**, and press Enter. A successful setup confirms the account and saves the token in Windows Credential Manager. Use the same launcher when replacing an expired token.
3. Keep the current DOLPHIN version running. It checks about every ten minutes, skips older posts on its first check, and posts links to new feed posts and Reels in **#socials**. Share Stories manually when appropriate.

## Optional after the staging pilot

- **Discord Activities** for casual sessions. In an appropriate voice room, open the Activity picker and choose an available free activity. Share connection instructions in the event. Keep Watch Party and Study and Chill as permanent voice rooms. [Discord Activities](https://support.discord.com/hc/en-us/articles/4422142836759-Discord-Activities)
- **GarticBOT** only if officers choose it after a small pilot. Open its [official install page](https://beta.gartic.com/en/garticbot), select staging in the Discord authorization flow and review the default permissions. Restrict usage and posting to an activity channel. Proceed only if the game is available for $0 without broader access. Native activities and DOLPHIN trivia cover launch.
- **Tournament brackets** can run locally or through a separately approved official free bracket. Test desired tournament size, formats and organizer rights before sharing the link. Members can use handles and consent to public bracket display. [Challonge](https://challonge.com/)

## Redundant or unsuitable

Carl-bot duplicates native roles. PatchBot is replaceable with publisher announcements and curated patch posts, and the full desired free feed capacity was not verified. Sesh and Raid-Helper duplicate native Events. Hosted VoiceMaster duplicates the optional local bot. Ticket Tool transcript retention, Statbot participation tracking and Wick’s broader moderation access are unnecessary for this deployment. Hosted counting, trivia, and word apps add overlap. Google Calendar, GitHub webhooks, Twitch EventSub and YouTube push integrations add credentials or callback operations beyond the launch workflow.

Use **#socials** for official social posts, **#live-now** for approved member streams, **#gaming-clips** for consented highlights, **#community-polls** for votes, and **#event-announcements** for event reminders. Staff can post these links whenever a feed is offline.

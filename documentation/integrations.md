# Free integration guide

The [dashboard](../preview/index.html#apps) renders the full [integration matrix](../config/integrations.json), including official links, free features, permissions, data access, limits and recommendations. Where a provider did not publish a clear limit, the feature was kept out of the required deployment.

## Launch

- **Discord native Community** handles rules, onboarding roles, planned events, AutoMod and moderation. Create Scheduled Events in Discord’s Events tab, select the existing voice room or an eligible external location, and link it from **#event-announcements**. Let officers create polls in **#community-polls**. [Events](https://support.discord.com/hc/en-us/articles/4409494125719-Scheduled-Events) [Polls](https://support.discord.com/hc/en-us/articles/22163184112407-Polls-FAQ)
- **DOLPHIN** uses its own Discord app with no paid hosting or subscriptions. Follow START_HERE for the official Developer Portal and scoped permissions. Discord native operations and manual channel workflows remain available around the clock.

## Optional after the staging pilot

- **Streamcord** for one official public Twitch feed. Open the [official Streamcord site](https://streamcord.io/), use the provider’s Add to Discord flow, and select only staging. Before confirming, verify one standard Twitch notification is available for $0 and decline paid products. Review the authorization prompt and keep the app’s posting scope to **#live-now**. Open the Streamcord Dashboard, choose the staging server, select **Notifications > Create a notification > Twitch**, enter `csuci_esports`, choose **#live-now**, use a short public message and add the notification. Omit mass mentions. Test at the next authorized public stream. If the provider demands paid features or permissions broader than accepted, use staff posts in **#live-now**. [Official Twitch notification setup](https://docs.streamcord.io/notifications/add-twitch) [Pro feature boundaries](https://streamcord.io/pro/)
- **Discord Activities** for casual sessions. In an appropriate voice room, open the Activity picker and choose an available free activity. Share connection instructions in the event. Keep Watch Party and Study and Chill as permanent voice rooms. [Discord Activities](https://support.discord.com/hc/en-us/articles/4422142836759-Discord-Activities)
- **GarticBOT** only if officers choose it after a small pilot. Open its [official install page](https://beta.gartic.com/en/garticbot), select staging in the Discord authorization flow and review the default permissions. Restrict usage and posting to an activity channel. Proceed only if the game is available for $0 without broader access. Native activities and DOLPHIN trivia cover launch.
- **Tournament brackets** can run locally or through a separately approved official free bracket. Test desired tournament size, formats and organizer rights before sharing the link. Members can use handles and consent to public bracket display. [Challonge](https://challonge.com/)

## Redundant or unsuitable

Carl-bot duplicates native roles. PatchBot is replaceable with publisher announcements and curated patch posts, and the full desired free feed capacity was not verified. Sesh and Raid-Helper duplicate native Events. Hosted VoiceMaster duplicates the optional local bot. Ticket Tool transcript retention, Statbot participation tracking and Wick’s broader moderation access are unnecessary for this deployment. Hosted counting, trivia, word and music apps add overlap. Google Calendar, GitHub webhooks, Twitch EventSub and YouTube push integrations add credentials or callback operations beyond the launch workflow.

Use **#live-now** for official and approved member links, **#gaming-clips** for consented highlights, **#community-polls** for votes, **#event-announcements** for event reminders, and a pinned weekly thread for Clip of the Week. These work regardless of DOLPHIN uptime. No monitoring of private Discord streaming activity is configured.

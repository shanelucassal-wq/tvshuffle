# YouTube setup (one time, free)

TVShuffle uses Google's official sign-in for TVs and the YouTube Data API. Google needs a free "project" that
belongs to you. Nothing here costs money and no payment details are needed.

## 1. Create the project and turn on the YouTube API
1. On your PC, sign in at https://console.cloud.google.com with your Google account.
2. Create a project (any name, e.g. "TVShuffle").
3. Open https://console.cloud.google.com/apis/library/youtube.googleapis.com and click **Enable**.

## 2. Register the app with Google sign-in
1. Open https://console.developers.google.com/auth/branding and click **Get started**.
2. App name: `TVShuffle`. Support email: your email. Audience: **External**. Contact email: your email. Agree and **Create**.
3. Open **Audience** and click **Publish app**, then **Confirm**.
   * Why: while an app is in "Testing", Google signs you out after 7 days. Published-but-unverified apps keep
     working; you'll see a "Google hasn't verified this app" warning when you sign in (choose **Advanced**,
     then **Go to TVShuffle**). Unverified apps are limited to 100 users, which is fine for a household.

## 3. Create the TV client
1. Open https://console.developers.google.com/auth/clients and click **Create client**.
2. Application type: **TVs and Limited Input devices**. Name: `TVShuffle TV`. Click **Create**.
3. Copy the **Client ID** and **Client secret** right away. Google only shows the secret once.

## 4. Give them to TVShuffle
1. On the PC, open http://localhost:8000/admin and sign in.
2. In the **YouTube** box, paste the Client ID and Client secret and click **Save**.
   The secret is stored encrypted in the TVShuffle database on your PC. It is never sent to the TVs.

## 5. Connect your account on the TV
On the Android TV app open **YouTube → Connect YouTube** (or on Roku, **YouTube → Connect YouTube**).
The TV shows a code. On your phone go to google.com/device, enter the code, pick your account and allow
"View your YouTube account". Then pick channels from your subscriptions.

## What TVShuffle can and can't do with YouTube
* Android TV / Google TV: videos play inside TVShuffle with YouTube's own player (ads and controls are YouTube's),
  one after another, and finished videos are recorded automatically.
* Roku: Roku apps can't play YouTube inside another app or open the YouTube app, so Roku manages the list and
  you watch in the YouTube app.
* YouTube doesn't share your watch history with other apps. TVShuffle only knows about videos you play or mark
  in TVShuffle.
* Free daily allowance: 10,000 API units. Checking a channel for new videos costs about 2 units; TVShuffle checks
  each followed channel about every 2 hours.
* To disconnect: YouTube screen → Disconnect (TVShuffle deletes its copy of the sign-in and asks Google to revoke
  it). You can also remove access at https://myaccount.google.com/permissions.

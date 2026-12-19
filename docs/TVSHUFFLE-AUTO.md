# TVShuffle Auto (personal build) and Roku Autopilot

The owner asked for programs to play by themselves (2026-12-18). The standard TVShuffle app follows every
service's and platform's rules: it opens the app and asks "Did you finish?". **TVShuffle Auto** goes further
using standard Android and Roku features that the owner switches on for their own TVs. It never decrypts,
records, captures or downloads video, and never uses streaming passwords.

Not for app stores: Autopilot relies on permissions that stores restrict and, on Roku, on the PC controlling
the Roku over the home network, which Roku doesn't allow certified apps to do themselves.

## Android TV / Google TV: TVShuffle Auto app
* Separate app (`com.tvshuffle.tv.auto`, name "TVShuffle Auto"), installs next to TVShuffle and pairs on its own.
* How it works: when it opens Netflix, Peacock, etc., it follows that app's "now playing" information
  (Android media sessions: play/pause, position, duration, title). When the show reaches its last 30 seconds,
  or stops after at least 80% of its runtime, or the service starts its own next episode after half the runtime,
  TVShuffle Auto records it as watched and opens the channel's next program by itself.
* YouTube videos play inside the app back to back (same as the standard app).
* You still pick the episode inside Netflix/Peacock/etc.; TVShuffle can't choose it for you.
* One-time setup from the PC (adb, with the TV connected as before):
  1. `adb shell cmd notification allow_listener com.tvshuffle.tv.auto/com.tvshuffle.tv.autopilot.MediaWatcher`
  2. `adb shell appops set com.tvshuffle.tv.auto SYSTEM_ALERT_WINDOW allow`
  The Home screen shows whether Autopilot is ready.
* Limits: works only with apps that publish now-playing information; which ones do is tested app by app.
  If an app doesn't, TVShuffle Auto falls back to "Did you finish?".

## Roku: Autopilot from the PC
* Turn on per Roku on the PC admin page (Paired devices, Autopilot column).
* On the Roku: Settings > System > Advanced system settings > Control by mobile apps: **Enabled** (or Permissive).
* How it works: when you choose Watch on that Roku, the PC opens the right Roku app (Roku's home-network
  remote control, the same one Roku's phone app uses) and asks the Roku every 10 seconds what is playing.
  When the program ends, the PC records it and opens the next program's app.
* YouTube: the PC asks the Roku YouTube app to open the video by id (unverified; it may just open YouTube).
* Opening: the PC asks Roku Search to open the show in the chosen app (season selected where Roku supports it); if that fails it opens the app's home page.
* Limits: you pick the episode inside each app; Roku reports position for some apps only; if TVShuffle is
  closed on the PC nothing happens. Roku allows only one sideloaded app, so Roku has one TVShuffle app with this
  switch rather than two apps.

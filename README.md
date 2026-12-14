# Logos Daily Theme

Bring the daily Bible verse artwork from **Biblia/Logos** to your Omarchy
desktop, with a matching, automatically generated color palette.

An **unofficial** Omarchy bar plugin. No Logos installation, account, or API key
is needed.

**Current version: 1.3.0.** Choose Fill or Fit for daily artwork, including
images that are not full-HD or 16:9. See the
[changelog](CHANGELOG.md) for version history and migration details.

Longer-term scheduling and source availability remain subject to further use;
this is not an official Logos integration.

![Daily theme, History, and Support tabs](preview.png)

## Features

- Download the daily widescreen verse artwork and apply it as your wallpaper.
- Choose Fill to cover screens or Fit to keep the entire image visible.
- Generate a readable Omarchy palette from the image's colors automatically.
- Schedule updates at your chosen local time using hour and minute pickers.
- Restore your previous Omarchy theme until the next update, or pause theme
  changes indefinitely while daily downloads continue.
- Retain artwork and themes for a week, one month, two months, or three months.
- Keep a single **Logos Daily Theme** entry in Omarchy's theme selector;
  daily updates and History selections replace its contents.
- Preview and reapply retained themes from a dedicated **History** tab.
- Open version-prefilled bug reports and feature requests from **Support**.

There is no Dark/Light/System selector. The image determines the generated
palette, including Omarchy's internal palette mode. The original downloaded
wallpaper is retained unchanged.

Fill (the default) lets Omarchy zoom and crop the image to each screen; text or
branding at the edges may be cut off. Fit uses a padded image so the whole
artwork remains visible on all connected displays. Since Omarchy uses one
shared wallpaper, displays with different proportions can have extra borders.
Fit updates when displays are connected or disconnected; reapply the wallpaper
after changing a display's resolution or rotation.

## Installation

Requires Omarchy with its Quickshell plugin system, a graphical user session
with systemd user services, Git, Python 3.11+, and Pillow. Developed and
checked on Omarchy **4.6.0rc3-1**; other builds have not been verified.

Install Pillow if it is missing:

```sh
omarchy pkg add python-pillow
```

Clone and inspect the source, then install:

```sh
git clone https://github.com/kelmankenberg/Logos-Daily-Theme.git
cd Logos-Daily-Theme
bash install.sh 07:00 month
```

The installer copies the plugin to
`~/.config/omarchy/plugins/kel.logos-daily-theme/`, adds its open-book icon to
the right side of the bar, and enables the daily user timer. It does **not**
immediately change the theme. The initial time and retention are optional;
they default to **07:00** and **one month**.

The plugin runs inside Omarchy's unsandboxed shell and launches a local Python
helper. Read the source before installation.

### If installed through Omarchy's plugin manager

The plugin manager does not run `install.sh`. Install Pillow first, enable the
widget, then open **Daily theme**, turn on **Automatic daily downloads**, choose
the schedule, and click **Save settings**. Saving creates the systemd user
timer. Use **Download today's artwork** for an immediate first download.
Do not run `install.sh` over an existing plugin-manager installation.

## Using the plugin

Click the **open-book icon** in the bar.

The **Daily theme** tab scrolls when necessary. Schedule, retention, and
**Save settings** are below the theme restoration controls.

| Tab | What it does |
| --- | --- |
| **Daily theme** | Download today's artwork, restore your Omarchy theme, pause or resume theme changes, and choose the schedule, wallpaper display, and retention. Click **Save settings** after editing settings. |
| **History** | Click an entry to preview it. Double-click to apply its palette and exact wallpaper, or use **Apply selected**. |
| **Support** | View the installed version, report a bug, request a feature, or open this repository. |

<details>
<summary>Individual screenshots</summary>

### Daily theme

![Daily theme with example artwork](docs/images/daily.png)

### Wallpaper settings

![Wallpaper display and retention settings](docs/images/settings.png)

### History

![History showing the retained theme and its preview](docs/images/history.png)

### Support

![Support page showing the installed version and reporting buttons](docs/images/support.png)

</details>

Screenshots use example artwork and simulated history entries to show the
interface without redistributing downloaded verse artwork.

### Scheduling and retention

The timer uses your **local time zone**. If the desktop was not running at
the selected time, it checks after your next graphical login and catches up
once that time has passed. A successful scheduled update runs only once per
local day. Failed updates keep the existing theme where possible, expose an
error in the plugin, and retry every 15 minutes while the session is active.

Downloading and applying themes are independent. The **Daily theme** tab offers
two levels of restoration:

| Action | Desktop behavior | Daily downloads |
| --- | --- | --- |
| **Restore until next update** | Restore your previous non-Logos theme and wallpaper now. The next download applies Logos again. | Continue on the saved schedule. |
| **Restore and pause theme changes** | Restore your previous theme and wallpaper. New downloads generate themes without changing your desktop until you resume. | Continue on the saved schedule. |
| **Resume theme changes now** | Apply the most recent retained Logos theme immediately and re-enable application on future downloads. If history is empty, download and apply today's theme. | Keep the saved schedule. |

The plugin remembers the non-Logos theme and wallpaper before it applies a
Logos theme; switching between daily themes does not overwrite that return
point. If you manually select another Omarchy theme, that becomes the return
point when you next apply a Logos theme through the plugin.

**Existing installations:** older versions did not record the previous theme.
Choose a theme from **Restore theme** once before using a restore button. The
same picker appears if a remembered theme or wallpaper was removed. An
explicitly chosen theme uses Omarchy's own remembered/default wallpaper.

Neither restore button enables a download schedule that you previously turned
off. To stop downloads and retries entirely, turn off **Automatic daily
downloads** and save. This does not change the current desktop.

**Download today's artwork** follows the current theme-change mode: in
download-only mode it does not apply the result. **History > Apply selected**
is an explicit, one-time theme change; it does not re-enable automatic theme
changes or disable tomorrow's download. Schedule/retention edits do not reset
a paused theme-change mode.

Retention keeps the image and generated theme together. Calendar months clamp
to the nearest valid day at month boundaries. Expired entries are pruned on
subsequent updates or settings/history changes. The active theme and currently
displayed wallpaper are protected until you switch away, even if expired.
A retained image used as the remembered return wallpaper is also protected
until that return point changes.
Repeated downloads on the same day reuse that day's theme.

### Where files are stored

Downloads go into the plugin's private history, **not your Downloads folder**
or Omarchy's theme list. Only the selected entry is exposed to Omarchy through
one stable **Logos Daily Theme** link. Applying a different day updates that
link rather than adding another theme to the selector.

| Data | Default location |
| --- | --- |
| Settings | `~/.config/logos-daily-theme/config.json` |
| Retained artwork and palettes | `~/.local/state/logos-daily-theme/history/logos-daily-YYYY-MM-DD-{dark,light}/` |
| Single Omarchy theme entry | `~/.config/omarchy/themes/logos-daily-theme` (link to selected history entry) |
| Status and last error | `~/.local/state/logos-daily-theme/status.json` |
| Schedule units | `~/.config/systemd/user/logos-daily-theme.{timer,service}` |

Each history entry includes `colors.toml`, `backgrounds/wallpaper.*`, a thumbnail,
and ownership metadata. Fit mode also generates padded copies outside the
backgrounds folder. The helper honors the corresponding XDG configuration
and state directories; Omarchy's own path support depends on its installed
version.

## Support

Use **Support > Report a bug** or **Request a feature**. Both open GitHub issue
forms with your **installed plugin version** already filled in. You review and
submit the form yourself; a GitHub account is required.

You can also [open the issue chooser](https://github.com/kelmankenberg/Logos-Daily-Theme/issues/new/choose).
When reporting manually, copy the version from the Support tab.

Search existing issues first. Include your Omarchy version, reproduction
steps, and the exact error. Review diagnostics before sharing them; remove
personal paths, hostnames, credentials, cookies, and other private information.
This project cannot provide support for the Logos application.

### Troubleshooting

If the daily image is unavailable, the source website may have changed.
This integration parses a public website; it is **not a supported Logos API**
and has no availability guarantee.

If the interface appears stale after an update, restart the shell:

```sh
omarchy restart shell
```

For scheduling or download problems:

```sh
omarchy version
systemctl --user status logos-daily-theme.timer --no-pager
journalctl --user -u logos-daily-theme.service -n 40 --no-pager
python3 "${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/kel.logos-daily-theme/logos_daily_theme.py" status
```

## Updating

For an installation made with `install.sh`, run the following from your
original clone. The installer intentionally refuses to overwrite an existing
plugin, so copy the runtime files explicitly:

```sh
git pull --ff-only
target="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/kel.logos-daily-theme"
omarchy plugin validate .
install -m 0644 manifest.json BarWidget.qml PlainText.qml TimePicker.qml \
  Support.js logos_daily_theme.py LICENSE README.md "$target/"
install -m 0644 i18n/en.json "$target/i18n/"
python3 "$target/logos_daily_theme.py" migrate
omarchy restart shell
```

This preserves your settings, schedule, retained themes, and active wallpaper.
If you installed through Omarchy's Git-based plugin manager instead, use
`omarchy plugin update kel.logos-daily-theme` and restart the shell.

Version 1.2.0 migrates plugin-owned daily theme folders into private history.
Run the `migrate` command above after updating to clean up the selector
immediately; other actions and scheduled updates also perform this migration.
The selected artwork, retained history, restore target, and schedule are
preserved. If a Logos theme is active, migration reapplies the same artwork
and palette under the stable name. Unrelated or unowned folders are not removed.

## Removal

Disable the timer and stop pending retries before removing the plugin:

```sh
systemctl --user disable --now logos-daily-theme.timer
systemctl --user stop logos-daily-theme.service
omarchy plugin remove kel.logos-daily-theme
rm -- "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/logos-daily-theme.timer" \
  "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/logos-daily-theme.service"
systemctl --user daemon-reload
```

Settings, status, and private history are intentionally retained. Switch to
another theme before removing the `logos-daily-theme` link or manually deleting
any history entry, and delete only folders whose `logos-daily.json` ownership marker is
`kel.logos-daily-theme`. Removing the widget does not restore your previous
theme automatically; use a restore button first if desired.

## Source, privacy, and rights

The helper follows [Biblia's Verse of the Day](https://biblia.com/verseoftheday),
extracts its public `files.logoscdn.com` artwork URL, and requests a
1920-pixel-wide image. It uses HTTPS host allowlists, bounded downloads,
timeouts, and image validation. The artwork can include Logos branding; Fill
may crop content at the edges, but the original image is retained. The source
may change on its own schedule; the plugin cannot
guarantee that it always matches the Logos desktop Dashboard.

Requests go to Biblia/Logos servers, which receive normal connection metadata
such as your IP address. No Logos credentials, cookies, account databases,
application logs, or analytics are used by the plugin. Artwork and theme
history remain local; support buttons open your browser and do not upload
diagnostics.

**Logos Daily Theme is not affiliated with, endorsed by, or supported by Logos.**
Logos and Biblia names and artwork belong to their respective rights holders.
Bible text remains subject to its translation's terms. Public accessibility
does not grant a blanket redistribution license; respect the source's terms.

The plugin code is licensed under [MIT](LICENSE). That license does **not**
grant rights to third-party artwork, Bible text, names, or trademarks shown in
downloads or screenshots.

## Development

The UI uses Omarchy's shared QML controls and translation fallback, with English
strings in `i18n/en.json`. Downloaded text is displayed as plain text.

```sh
python -B -m unittest discover -s tests -v
bash tests/check-qml.sh
QT_QPA_PLATFORM=wayland bash tests/check-qml.sh PanelChecks.qml
qmllint -I /usr/share/omarchy/shell BarWidget.qml PlainText.qml TimePicker.qml
omarchy plugin validate .
bash -n install.sh tests/check-qml.sh
```

The QML checks require the installed Omarchy shell modules. Full-panel checks
use a short-lived test window in a graphical session; they do not apply themes
or change saved settings.

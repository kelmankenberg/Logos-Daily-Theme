#!/usr/bin/env python3
"""Download public daily verse artwork and manage user-owned Omarchy themes."""

import argparse
import calendar
import colorsys
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import fcntl
import math
from html.parser import HTMLParser
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from urllib.error import URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from PIL import Image, ImageOps, UnidentifiedImageError


PLUGIN_ID = "kel.logos-daily-theme"
THEME_ID = "logos-daily-theme"
DAILY_URL = "https://biblia.com/verseoftheday"
DEFAULTS = {"time": "07:00", "retention": "month", "enabled": False, "apply_enabled": True,
            "wallpaper_fit": "fill"}
RETENTIONS = ("week", "month", "two-months", "three-months")
ID_RE = re.compile(r"logos-daily-(\d{4}-\d{2}-\d{2})-(dark|light)")
TIME_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
Image.MAX_IMAGE_PIXELS = 20_000_000


class ThemeError(Exception):
    pass


class Paths:
    def __init__(self):
        self.home = Path.home()
        self.config_root = Path(os.environ.get("XDG_CONFIG_HOME", self.home / ".config"))
        self.config = self.config_root / "logos-daily-theme" / "config.json"
        self.state_root = Path(os.environ.get("XDG_STATE_HOME", self.home / ".local/state"))
        self.state = self.state_root / "logos-daily-theme"
        self.history = self.state / "history"
        self.themes = self.config_root / "omarchy/themes"
        self.published = self.themes / THEME_ID
        self.units = self.config_root / "systemd/user"
        # Omarchy's own commands use this path independently of XDG_STATE_HOME.
        self.current = self.home / ".local/state/omarchy/current/theme.name"
        self.background = self.home / ".local/state/omarchy/current/background"


def read_json(path, default=None):
    try:
        if path.stat().st_size > 256_000:
            raise ThemeError(f"Local metadata is too large: {path.name}")
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default
    except (ValueError, UnicodeError) as error:
        raise ThemeError(f"Invalid local metadata: {path.name}") from error


def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path, value):
    atomic_write(path, json.dumps(value, indent=2) + "\n")


def validate_config(config):
    legacy_keys = {"time", "retention", "enabled"}
    if isinstance(config, dict) and set(config) == legacy_keys | {"mode"}:
        if config["mode"] not in ("dark", "light"):
            raise ThemeError("Invalid legacy appearance setting.")
        config = {key: value for key, value in config.items() if key != "mode"}
    if isinstance(config, dict) and set(config) == legacy_keys:
        config = {**config, "apply_enabled": True}
    if isinstance(config, dict) and set(config) == set(DEFAULTS) - {"wallpaper_fit"}:
        config = {**config, "wallpaper_fit": "fill"}
    if not isinstance(config, dict) or set(config) != set(DEFAULTS):
        raise ThemeError("Invalid settings structure.")
    if not isinstance(config["time"], str) or not TIME_RE.fullmatch(config["time"]):
        raise ThemeError("Time must be local 24-hour HH:MM.")
    if config["retention"] not in RETENTIONS:
        raise ThemeError("Choose one week, one month, two months, or three months.")
    if type(config["enabled"]) is not bool or type(config["apply_enabled"]) is not bool:
        raise ThemeError("Invalid schedule or automatic theme setting.")
    if config["wallpaper_fit"] not in ("fill", "fit"):
        raise ThemeError("Invalid wallpaper display setting.")
    return config


def configuration(paths):
    return validate_config(read_json(paths.config, DEFAULTS.copy()))


@contextmanager
def locked(paths):
    paths.state.mkdir(parents=True, exist_ok=True)
    with (paths.state / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ThemeError("Another Logos Daily Theme operation is running.") from error
        yield


def safe_url(url, host):
    parsed = urlsplit(url)
    try:
        port = parsed.port
    except ValueError as error:
        raise ThemeError("Invalid artwork URL.") from error
    if (parsed.scheme != "https" or parsed.hostname != host or port not in (None, 443)
            or parsed.username or parsed.password or parsed.fragment):
        raise ThemeError("The artwork source returned an unapproved URL.")
    return parsed


class SourceRedirects(HTTPRedirectHandler):
    def __init__(self, host):
        self.host = host

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        safe_url(newurl, self.host)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, host, limit, content_prefix):
    safe_url(url, host)
    request = Request(url, headers={"User-Agent": "LogosDailyTheme/1.0 (Omarchy plugin)"})
    try:
        with build_opener(SourceRedirects(host)).open(request, timeout=25) as response:
            safe_url(response.url, host)
            if not response.headers.get_content_type().startswith(content_prefix):
                raise ThemeError("The artwork source returned an unexpected content type.")
            if int(response.headers.get("Content-Length", "0")) > limit:
                raise ThemeError("The artwork source returned an oversized response.")
            # A socket timeout alone does not bound a response that trickles data.
            import time
            deadline = time.monotonic() + 45
            data = bytearray()
            while True:
                chunk = response.read1(min(65536, limit + 1 - len(data)))
                data.extend(chunk)
                if len(data) > limit:
                    raise ThemeError("The artwork source returned an oversized response.")
                if time.monotonic() > deadline:
                    raise ThemeError("The artwork download took too long.")
                if not chunk:
                    return bytes(data), response.url
    except (URLError, TimeoutError, ConnectionError) as error:
        raise ThemeError("Cannot reach the public artwork source; try again later.") from error


class DailyPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        attrs = dict(attrs)
        source = attrs.get("src", "")
        if urlsplit(source).hostname == "files.logoscdn.com":
            self.images.append((source, attrs.get("alt", "")))


def artwork_from_html(html):
    page = DailyPage()
    page.feed(html)
    for source, alt in page.images:
        parsed = safe_url(source, "files.logoscdn.com")
        if not re.fullmatch(r"/v1/assets/\d+/optimized", parsed.path):
            continue
        params = parse_qs(parsed.query)
        share = params.get("share", [""])[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", share):
            continue
        query = urlencode({"share": share, "w": 1920, "q": 95})
        title = alt.split(": ", 1)[0].strip()
        title = "".join(c for c in title if c.isprintable())[:160] or "Verse of the Day"
        return parsed._replace(query=query).geturl(), title
    raise ThemeError("Daily artwork was not found. Biblia may have changed its page format.")


def daily_artwork():
    html, page_url = download(DAILY_URL, "biblia.com", 2_000_000, "text/html")
    try:
        image_url, title = artwork_from_html(html.decode("utf-8"))
    except UnicodeError as error:
        raise ThemeError("The daily artwork page is not valid UTF-8.") from error
    image, _ = download(image_url, "files.logoscdn.com", 20_000_000, "image/")
    return image, title, page_url, image_url


def open_artwork(data):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as original:
                if original.format not in ("JPEG", "PNG", "WEBP"):
                    raise ThemeError("Unsupported artwork image format.")
                w, h = original.size
                if w * h > 20_000_000:
                    raise ThemeError("The downloaded artwork is not a valid, safely sized image.")
                original.load()
                return original.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as error:
        raise ThemeError("The downloaded artwork is not a valid, safely sized image.") from error


def mix(a, b, weight):
    return tuple(round(x * (1 - weight) + y * weight) for x, y in zip(a, b))


def luminance(rgb):
    channels = [v / 255 for v in rgb]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
    return sum(a * b for a, b in zip(linear, (.2126, .7152, .0722)))


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + .05) / (dark + .05)


def readable(color, background, minimum, mode):
    target = (255, 255, 255) if mode == "dark" else (0, 0, 0)
    for step in range(101):
        candidate = mix(color, target, step / 100)
        if contrast(candidate, background) >= minimum:
            return candidate
    raise ThemeError("Cannot generate a readable palette.")


def palette(image):
    sample = image.copy()
    sample.thumbnail((160, 90))
    quantized = sample.quantize(colors=12)
    colors = quantized.getpalette()
    counts = sorted(quantized.getcolors(), reverse=True)
    swatches = [(count, tuple(colors[index * 3:index * 3 + 3])) for count, index in counts]
    brightness = sum(count * luminance(color) for count, color in swatches) / sum(count for count, _ in swatches)
    mode = "light" if brightness >= .45 else "dark"
    dominant = swatches[0][1]
    accent = max(swatches, key=lambda s: colorsys.rgb_to_hsv(*(v / 255 for v in s[1]))[1]
                 * s[0] ** .5)[1]
    dark = mode == "dark"
    base = (0, 0, 0) if dark else (255, 255, 255)
    background = mix(dominant, base, .91 if dark else .94)
    foreground = mix(accent, (255, 255, 255) if dark else (0, 0, 0), .90)
    foreground = readable(foreground, background, 7, mode)
    result = {
        "background": background,
        "dark_background": mix(background, (0, 0, 0), .25 if dark else .025),
        "darker_background": mix(background, (0, 0, 0), .5 if dark else .05),
        "lighter_background": mix(background, accent, .08) if dark else mix(background, base, .4),
        "foreground": foreground,
        "dark_foreground": readable(mix(foreground, background, .4), background, 3, mode),
        "light_foreground": foreground,
        "bright_foreground": mix(foreground, (255, 255, 255) if dark else (0, 0, 0), .4),
        "accent": readable(accent, background, 3, mode),
        "muted": mix(background, foreground, .22),
        "selection": mix(background, accent, .12),
    }
    hues = {"red": 0, "orange": 28, "yellow": 52, "green": 120,
            "cyan": 180, "blue": 225, "magenta": 290, "brown": 30}
    for name, hue in hues.items():
        target = tuple(round(v * 255) for v in colorsys.hsv_to_rgb(hue / 360, .6, .8 if dark else .55))
        color = readable(mix(target, accent, .15), background, 3, mode)
        result[name] = color
        if name not in ("orange", "brown"):
            result["bright_" + name] = readable(mix(color, foreground, .18), background, 3, mode)
    if contrast(foreground, result["selection"]) < 4.5:
        result["selection"] = background
    return {"mode": mode, **{key: "#" + "".join(f"{v:02x}" for v in rgb) for key, rgb in result.items()}}


def current_theme(paths):
    try:
        return paths.current.read_text().strip()
    except FileNotFoundError:
        return ""


def history(paths, root=None):
    entries = []
    roots = (root,) if root is not None else (paths.history, paths.themes)
    seen = set()
    for folder in (folder for base in roots for folder in base.glob("logos-daily-*")):
        if not ID_RE.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
            continue
        item = read_json(folder / "logos-daily.json")
        if not isinstance(item, dict) or item.get("owner") != PLUGIN_ID:
            continue
        if (item.get("id") != folder.name or not isinstance(item.get("title"), str)
                or len(item["title"]) > 160):
            raise ThemeError("Invalid retained theme metadata.")
        match = ID_RE.fullmatch(folder.name)
        try:
            date.fromisoformat(match[1])
        except ValueError as error:
            raise ThemeError("Invalid retained theme date.") from error
        wallpaper_file = item.get("wallpaper_file")
        if wallpaper_file not in ("wallpaper.jpg", "wallpaper.png", "wallpaper.webp"):
            raise ThemeError("Invalid retained wallpaper metadata.")
        entry = {key: item[key] for key in ("id", "title")}
        entry.update(day=match[1], mode=match[2],
                     thumbnail=str(folder / "thumbnail.jpg"),
                     wallpaper=str(folder / "backgrounds" / wallpaper_file))
        if folder.name not in seen:
            entries.append(entry)
            seen.add(folder.name)
    return sorted(entries, key=lambda e: e["id"], reverse=True)


def published_entry(paths):
    if not paths.published.exists() and not paths.published.is_symlink():
        return ""
    if not paths.published.is_symlink():
        raise ThemeError("A different local theme occupies Logos Daily Theme.")
    target = paths.published.resolve()
    for entry in history(paths, paths.history):
        if target == (paths.history / entry["id"]).resolve():
            return entry["id"]
    raise ThemeError("Logos Daily Theme does not point to valid private history.")


def publish_theme(paths, identifier):
    if not any(entry["id"] == identifier for entry in history(paths, paths.history)):
        raise ThemeError("Select an existing theme from the retained history.")
    published_entry(paths)
    paths.themes.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".logos-publish-", dir=paths.themes))
    link = staging / THEME_ID
    try:
        link.symlink_to(paths.history / identifier, target_is_directory=True)
        link.replace(paths.published)
    finally:
        link.unlink(missing_ok=True)
        staging.rmdir()


def migrate_history(paths):
    legacy = history(paths, paths.themes)
    if not legacy:
        return
    active = current_theme(paths)
    displayed = paths.background.resolve()
    previous = previous_theme(paths)
    paths.history.mkdir(parents=True, exist_ok=True)
    for entry in legacy:
        source = paths.themes / entry["id"]
        target = paths.history / entry["id"]
        if target.exists() or target.is_symlink():
            source_files = {file.relative_to(source) for file in source.rglob("*") if file.is_file()}
            target_files = {file.relative_to(target) for file in target.rglob("*") if file.is_file()}
            if (target.is_symlink() or source_files != target_files
                    or any((source / file).read_bytes() != (target / file).read_bytes()
                           for file in source_files)):
                raise ThemeError("Private history conflicts with a legacy theme; no history was removed.")
        else:
            staging = Path(tempfile.mkdtemp(prefix=".logos-migrate-", dir=paths.history))
            try:
                shutil.copytree(source, staging, dirs_exist_ok=True, symlinks=True)
                staging.rename(target)
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
    selected = active if any(entry["id"] == active for entry in legacy) else published_entry(paths)
    if not selected:
        selected = history(paths, paths.history)[0]["id"]
    if active == selected:
        apply_theme(paths, selected)
    else:
        publish_theme(paths, selected)
    for entry in legacy:
        source = paths.themes / entry["id"]
        target = paths.history / entry["id"]
        if displayed.is_relative_to(source):
            run_command(["omarchy", "theme", "bg", "set", str(target / displayed.relative_to(source))])
        if previous and previous["wallpaper"]:
            wallpaper = Path(previous["wallpaper"])
            if wallpaper.is_relative_to(source):
                previous = {**previous, "wallpaper": str(target / wallpaper.relative_to(source))}
                update_state(paths, previous_theme=previous)
    for entry in legacy:
        shutil.rmtree(paths.themes / entry["id"])


def cutoff(today, retention):
    if retention == "week":
        return today - timedelta(days=7)
    months = {"month": 1, "two-months": 2, "three-months": 3}[retention]
    month_index = today.year * 12 + today.month - 1 - months
    year, month = divmod(month_index, 12)
    month += 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def prune(paths, config, today):
    oldest = cutoff(today, config["retention"])
    active = active_entry(paths)
    published = published_entry(paths)
    previous = previous_theme(paths)
    remembered = Path(previous["wallpaper"]).resolve() if previous and previous["wallpaper"] else None
    for entry in history(paths):
        # Keep today's entry plus the preceding retention window; never remove
        # the active theme, displayed wallpaper, or remembered return wallpaper.
        folder = Path(entry["wallpaper"]).parent.parent
        displayed = paths.background.resolve(strict=False)
        if (date.fromisoformat(entry["day"]) <= oldest and entry["id"] not in (active, published)
                and not displayed.is_relative_to(folder.resolve())
                and not (remembered and remembered.is_relative_to(folder.resolve()))):
            shutil.rmtree(folder)


def create_theme(paths, today, image_data, title, page_url, image_url):
    image = open_artwork(image_data)
    colors = palette(image)
    identifier = f"logos-daily-{today.isoformat()}-{colors['mode']}"
    target = paths.history / identifier
    paths.history.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        existing = next((e for e in history(paths) if e["id"] == identifier), None)
        if not existing:
            raise ThemeError("A different local theme already occupies today's theme name.")
        return identifier
    staging = Path(tempfile.mkdtemp(prefix=".logos-daily-", dir=paths.history))
    try:
        (staging / "backgrounds").mkdir()
        suffix = ".png" if image_data.startswith(b"\x89PNG") else (
            ".jpg" if image_data.startswith(b"\xff\xd8") else ".webp")
        wallpaper_file = f"wallpaper{suffix}"
        (staging / "backgrounds" / wallpaper_file).write_bytes(image_data)
        image.thumbnail((480, 270))
        image.save(staging / "thumbnail.jpg", quality=88)
        (staging / "colors.toml").write_text("".join(f'{key} = "{value}"\n' for key, value in colors.items()))
        write_json(staging / "logos-daily.json", {
            "owner": PLUGIN_ID, "id": identifier, "title": title,
            "wallpaper_file": wallpaper_file,
            "downloaded_at": datetime.now().astimezone().isoformat(),
            "page_url": page_url, "image_url": image_url,
        })
        staging.rename(target)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return identifier


def run_command(args, timeout=90):
    environment = os.environ.copy()
    if args[:3] == ["omarchy", "theme", "set"]:
        environment["OMARCHY_THEME_WAIT"] = "1"
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=timeout, check=False, env=environment)
    except subprocess.TimeoutExpired as error:
        raise ThemeError(f"{args[0]} did not finish in time.") from error
    if result.returncode:
        detail = result.stderr.strip()[-1000:] or result.stdout.strip()[-1000:]
        raise ThemeError(f"{' '.join(args[:3])} failed: {detail}")
    return result.stdout.strip()


def display_ratios():
    try:
        monitors = json.loads(run_command(["hyprctl", "-j", "monitors"]))
    except (ValueError, TypeError) as error:
        raise ThemeError("Could not read connected display dimensions.") from error
    if not isinstance(monitors, list) or not monitors or len(monitors) > 32:
        raise ThemeError("Could not read connected display dimensions.")
    ratios = []
    for monitor in monitors:
        if not isinstance(monitor, dict):
            raise ThemeError("Invalid connected display dimensions.")
        if monitor.get("disabled", False):
            continue
        width, height, transform = monitor.get("width"), monitor.get("height"), monitor.get("transform")
        if (type(width) is not int or type(height) is not int or type(transform) is not int
                or not 1 <= width <= 32768 or not 1 <= height <= 32768 or transform not in range(8)):
            raise ThemeError("Invalid connected display dimensions.")
        if transform in (1, 3, 5, 7):
            width, height = height, width
        ratio = width / height
        if not 1 / 16 <= ratio <= 16:
            raise ThemeError("Unsupported connected display proportions.")
        ratios.append(ratio)
    if not ratios:
        raise ThemeError("No connected displays are available.")
    return ratios


def wallpaper_for_display(paths, entry, config):
    source = Path(entry["wallpaper"])
    if config["wallpaper_fit"] == "fill":
        return str(source)
    ratios = display_ratios()
    if source.stat().st_size > 20_000_000:
        raise ThemeError("The retained artwork is too large.")
    image = open_artwork(source.read_bytes())
    height = min(2160, max(1080, image.height), math.floor(math.sqrt(19_000_000 / max(ratios))))
    width = math.ceil(height * max(ratios))
    available_width = max(1, math.floor(height * min(ratios)) - 2)
    image = ImageOps.contain(image, (available_width, height - 2), Image.Resampling.LANCZOS)
    background = palette(image)["background"]
    canvas = Image.new("RGB", (width, height), background)
    canvas.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
    folder = source.parent.parent
    first, second = folder / "fitted-a.png", folder / "fitted-b.png"
    target = second if paths.background.resolve(strict=False) == first.resolve() else first
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".png", delete=False) as out:
        temporary = Path(out.name)
    try:
        canvas.save(temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return str(target)


def apply_wallpaper(paths, entry, config):
    run_command(["omarchy", "theme", "bg", "set", wallpaper_for_display(paths, entry, config)])


def refit_active_wallpaper(paths, config):
    identifier = active_entry(paths)
    entry = next((e for e in history(paths) if e["id"] == identifier), None)
    if not entry:
        return
    source = Path(entry["wallpaper"])
    folder = source.parent.parent
    displayed = paths.background.resolve(strict=False)
    owned = (source.resolve(), (folder / "fitted-a.png").resolve(),
             (folder / "fitted-b.png").resolve())
    if displayed in owned:
        apply_wallpaper(paths, entry, config)


def apply_theme(paths, identifier):
    entry = next((e for e in history(paths) if e["id"] == identifier), None)
    if not ID_RE.fullmatch(identifier) or not entry:
        raise ThemeError("Select an existing theme from the retained history.")
    if not Path(entry["wallpaper"]).is_file():
        raise ThemeError("The retained wallpaper is missing.")
    remember_previous_theme(paths)
    publish_theme(paths, identifier)
    run_command(["omarchy", "theme", "set", THEME_ID])
    if current_theme(paths) != THEME_ID:
        raise ThemeError("Omarchy did not confirm the requested theme.")
    apply_wallpaper(paths, entry, configuration(paths))


def state(paths):
    value = read_json(paths.state / "status.json", {})
    if not isinstance(value, dict):
        raise ThemeError("Invalid status metadata.")
    value.pop("last_mode", None)
    return value


def update_state(paths, **changes):
    value = state(paths)
    value.update(changes)
    write_json(paths.state / "status.json", value)


def restorable_name(identifier):
    return (isinstance(identifier, str) and 0 < len(identifier) <= 128
            and not identifier.startswith(".") and identifier != THEME_ID and not ID_RE.fullmatch(identifier)
            and not re.search(r"[/<>\x00-\x1f\x7f]", identifier))


def restore_themes():
    names = run_command(["omarchy", "theme", "list", "--folders"]).splitlines()
    return sorted({name for name in names if restorable_name(name)})


def previous_theme(paths):
    previous = state(paths).get("previous_theme")
    if previous is not None and (
            not isinstance(previous, dict) or set(previous) != {"id", "wallpaper"}
            or not restorable_name(previous.get("id"))
            or (previous["wallpaper"] is not None and (
                not isinstance(previous["wallpaper"], str)
                or not Path(previous["wallpaper"]).is_absolute()
                or len(previous["wallpaper"]) > 4096))):
        raise ThemeError("Invalid previous theme metadata.")
    return previous


def theme_directory(identifier):
    if not restorable_name(identifier):
        raise ThemeError("Select an existing non-Logos Omarchy theme.")
    folder = Path(run_command(["omarchy", "theme", "dir", identifier]))
    if not folder.is_absolute() or not folder.is_dir():
        raise ThemeError("The previous theme is no longer installed. Choose a restore theme.")
    return folder


def remember_previous_theme(paths):
    identifier = current_theme(paths)
    if not identifier or identifier == THEME_ID or ID_RE.fullmatch(identifier):
        return
    folder = theme_directory(identifier)
    wallpaper = None
    if paths.background.is_file():
        background = paths.background.resolve()
        staged = (paths.current.parent / "theme").resolve()
        # Omarchy replaces current/theme at every switch; retain the original
        # source path rather than a path into that replaceable staging folder.
        if background.is_relative_to(staged):
            background = folder / background.relative_to(staged)
            if not background.is_file():
                raise ThemeError("Could not locate the original wallpaper for the previous theme.")
        wallpaper = str(background)
    update_state(paths, previous_theme={"id": identifier, "wallpaper": wallpaper})


def restore_theme(paths, config, *, resume_on_update, identifier=None):
    if identifier is not None:
        previous = {"id": identifier, "wallpaper": None}
    elif current_theme(paths) and current_theme(paths) != THEME_ID and not ID_RE.fullmatch(current_theme(paths)):
        remember_previous_theme(paths)
        previous = previous_theme(paths)
    else:
        previous = previous_theme(paths)
    if previous is None:
        raise ThemeError("No previous theme was recorded. Choose a restore theme first.")
    theme_directory(previous["id"])
    wallpaper = previous["wallpaper"]
    if wallpaper is not None and not Path(wallpaper).is_file():
        raise ThemeError("The previous wallpaper is missing. Choose a restore theme to use its default wallpaper.")
    update_state(paths, previous_theme=previous)
    # Persist a pause before running Omarchy so a failed restoration cannot
    # accidentally leave automatic theme changes enabled.
    write_json(paths.config, {**config, "apply_enabled": resume_on_update})
    if current_theme(paths) != previous["id"]:
        run_command(["omarchy", "theme", "set", previous["id"]])
        if current_theme(paths) != previous["id"]:
            raise ThemeError("Omarchy did not confirm the restored theme.")
        if wallpaper is not None:
            run_command(["omarchy", "theme", "bg", "set", wallpaper])
    update_state(paths, last_error="")


def resume_themes(paths, config, today):
    entries = history(paths)
    if entries:
        apply_theme(paths, entries[0]["id"])
        update_state(paths, last_error="")
    else:
        refresh(paths, {**config, "apply_enabled": True}, today)
    write_json(paths.config, {**config, "apply_enabled": True})


def active_entry(paths):
    active = current_theme(paths)
    return published_entry(paths) if active == THEME_ID else active if ID_RE.fullmatch(active) else ""


def status(paths):
    previous = previous_theme(paths)
    candidates = restore_themes()
    available = bool(previous and previous["id"] in candidates
                     and (previous["wallpaper"] is None or Path(previous["wallpaper"]).is_file()))
    return {"config": configuration(paths), "history": history(paths),
            **state(paths), "active": current_theme(paths), "active_entry": active_entry(paths),
            "previous_theme": previous, "restore_themes": candidates, "restore_available": available}


def refresh(paths, config, today):
    image, title, page_url, image_url = daily_artwork()
    identifier = create_theme(paths, today, image, title, page_url, image_url)
    if config["apply_enabled"]:
        apply_theme(paths, identifier)
    elif not published_entry(paths):
        publish_theme(paths, identifier)
    update_state(paths, last_success=today.isoformat(), last_error="")
    prune(paths, config, today)


def scheduled_due(config, saved, now):
    return (config["enabled"] and now.strftime("%H:%M") >= config["time"]
            and saved.get("last_success") != now.date().isoformat())


def systemd_quote(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def write_units(paths, config):
    helper = Path(__file__).resolve()
    executable = Path(sys.executable).resolve()
    service = f"""[Unit]
Description=Logos Daily Theme artwork and palette update
After=graphical-session.target
PartOf=graphical-session.target
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecStart={systemd_quote(executable)} {systemd_quote(helper)} scheduled
TimeoutStartSec=360
Restart=on-failure
RestartSec=15min
"""
    timer = f"""[Unit]
Description=Logos Daily Theme daily schedule
PartOf=graphical-session.target
After=graphical-session.target

[Timer]
OnCalendar=*-*-* {config["time"]}:00
OnActiveSec=45s
Persistent=true
AccuracySec=30s
Unit=logos-daily-theme.service

[Install]
WantedBy=graphical-session.target
"""
    atomic_write(paths.units / "logos-daily-theme.service", service)
    atomic_write(paths.units / "logos-daily-theme.timer", timer)
    run_command(["systemctl", "--user", "daemon-reload"])
    if config["enabled"]:
        run_command(["systemctl", "--user", "enable", "logos-daily-theme.timer"])
        run_command(["systemctl", "--user", "restart", "logos-daily-theme.timer"])
    else:
        run_command(["systemctl", "--user", "disable", "--now", "logos-daily-theme.timer"])
        run_command(["systemctl", "--user", "stop", "logos-daily-theme.service"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("refresh")
    commands.add_parser("scheduled")
    commands.add_parser("prune")
    commands.add_parser("migrate")
    commands.add_parser("refit")
    apply = commands.add_parser("apply")
    apply.add_argument("id")
    restore = commands.add_parser("restore")
    restore.add_argument("--until", choices=("next-update", "resume"), required=True)
    restore.add_argument("--theme")
    commands.add_parser("resume")
    configure = commands.add_parser("configure")
    configure.add_argument("--time", required=True)
    configure.add_argument("--retention", choices=RETENTIONS, required=True)
    configure.add_argument("--enabled", choices=("true", "false"), required=True)
    configure.add_argument("--wallpaper-fit", choices=("fill", "fit"))
    args = parser.parse_args(argv)
    paths = Paths()
    try:
        if args.command == "status":
            print(json.dumps(status(paths)))
            return 0
        with locked(paths):
            config = configuration(paths)
            today = date.today()
            migrate_history(paths)
            if args.command == "configure":
                previous_fit = config["wallpaper_fit"]
                config = validate_config({**config, "time": args.time, "retention": args.retention,
                                          "enabled": args.enabled == "true",
                                          "wallpaper_fit": args.wallpaper_fit or previous_fit})
                write_json(paths.config, config)
                write_units(paths, config)
                if config["wallpaper_fit"] != previous_fit:
                    refit_active_wallpaper(paths, config)
                prune(paths, config, today)
                update_state(paths)
            elif args.command == "refresh":
                refresh(paths, config, today)
            elif args.command == "scheduled":
                if scheduled_due(config, state(paths), datetime.now()):
                    if run_command(["systemctl", "--user", "is-active", "graphical-session.target"]) != "active":
                        raise ThemeError("Waiting for an active graphical session.")
                    refresh(paths, config, today)
                else:
                    prune(paths, config, today)
            elif args.command == "apply":
                apply_theme(paths, args.id)
                update_state(paths, last_error="")
                prune(paths, config, today)
            elif args.command == "restore":
                restore_theme(paths, config, resume_on_update=args.until == "next-update",
                              identifier=args.theme)
            elif args.command == "resume":
                resume_themes(paths, config, today)
            elif args.command == "prune":
                prune(paths, config, today)
            elif args.command == "migrate":
                update_state(paths, last_error="")
            elif args.command == "refit":
                if config["wallpaper_fit"] == "fit":
                    refit_active_wallpaper(paths, config)
        print(json.dumps(status(paths)))
        return 0
    except (ThemeError, OSError, ValueError) as error:
        message = str(error)[:1500]
        print(message, file=sys.stderr)
        # Lock contention must not overwrite the running operation's status.
        if not isinstance(error, ThemeError) or not message.startswith("Another Logos"):
            try:
                update_state(paths, last_error=message)
            except (OSError, ThemeError) as state_error:
                print(f"Could not save error status: {state_error}", file=sys.stderr)
        if args.command == "scheduled":
            subprocess.run(["omarchy-notification-send", "Logos Daily Theme",
                            "Daily update failed. Open the plugin for details."], check=False)
        return 1


if __name__ == "__main__":
    sys.exit(main())

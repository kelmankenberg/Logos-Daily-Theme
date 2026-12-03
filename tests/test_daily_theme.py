from datetime import date, datetime
from email.message import Message
from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import logos_daily_theme as theme


class DailySourceTests(unittest.TestCase):
    def test_extracts_public_artwork_and_requests_widescreen(self):
        source = """<img src="https://files.logoscdn.com/logo.png">
          <img alt="Luke 18:17: A verse" src="https://files.logoscdn.com/v1/assets/394262/optimized?share=public_share&amp;w=1120&amp;q=75">"""
        url, title = theme.artwork_from_html(source)
        self.assertEqual(title, "Luke 18:17")
        self.assertEqual(url, "https://files.logoscdn.com/v1/assets/394262/optimized?share=public_share&w=1920&q=95")

    def test_missing_artwork_fails_instead_of_using_an_unrelated_image(self):
        for html in (
            '<img src="https://example.org/art.jpg">',
            '<img src="https://files.logoscdn.com/v1/assets/2/optimized?share=a%0Ab">',
            '<img src="http://files.logoscdn.com/v1/assets/2/optimized?share=abc">',
        ):
            with self.subTest(html=html), self.assertRaises(theme.ThemeError):
                theme.artwork_from_html(html)

    def test_source_redirects_cannot_reach_unapproved_hosts(self):
        for url in ("http://biblia.com/a", "https://biblia.com.evil.test/a",
                    "https://user:password@biblia.com/a", "https://biblia.com:8443/a"):
            with self.subTest(url=url), self.assertRaises(theme.ThemeError):
                theme.safe_url(url, "biblia.com")

    def test_markup_shaped_alt_is_retained_as_text_not_parsed_as_a_resource(self):
        source = """<img alt="&lt;img src='https://example.invalid/tracker'&gt;"
          src="https://files.logoscdn.com/v1/assets/2/optimized?share=public">"""
        url, title = theme.artwork_from_html(source)
        self.assertEqual(title, "<img src='https://example.invalid/tracker'>")
        self.assertTrue(url.startswith("https://files.logoscdn.com/"))

    def test_size_bound_is_enforced_without_content_length(self):
        class Response:
            url = "https://biblia.com/verseoftheday"
            headers = Message()
            headers["Content-Type"] = "text/html"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read1(self, size):
                return b"x" * size

        with patch.object(theme, "build_opener") as opener:
            opener.return_value.open.return_value = Response()
            with self.assertRaisesRegex(theme.ThemeError, "oversized"):
                theme.download(theme.DAILY_URL, "biblia.com", 100, "text/html")


class ThemeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        image = Image.new("RGB", (1920, 1080), "#ffe342")
        image.paste("#a745c1", (500, 200, 1400, 600))
        cls.art = image
        out = BytesIO()
        image.save(out, format="PNG")
        cls.image_bytes = out.getvalue()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.environment = patch.dict(os.environ, {
            "HOME": str(self.root),
            "XDG_CONFIG_HOME": str(self.root / ".config"),
            "XDG_STATE_HOME": str(self.root / ".local/state"),
        })
        self.environment.start()
        self.paths = theme.Paths()

    def tearDown(self):
        self.environment.stop()
        self.temporary.cleanup()

    def create(self, day):
        return theme.create_theme(self.paths, day, self.image_bytes,
                                  "Luke 18:17", "https://biblia.com/verseoftheday",
                                  "https://files.logoscdn.com/v1/assets/1/optimized?share=public")

    def test_palette_contrast_for_colorful_and_monochrome_images(self):
        for image, expected_mode in ((self.art, "light"), (Image.new("RGB", (32, 32), "white"), "light"),
                                     (Image.new("RGB", (32, 32), "black"), "dark")):
            colors = theme.palette(image)
            rgb = lambda key: tuple(bytes.fromhex(colors[key][1:]))
            with self.subTest(mode=expected_mode, background=colors["background"]):
                self.assertEqual(colors["mode"], expected_mode)
                self.assertGreaterEqual(theme.contrast(rgb("foreground"), rgb("background")), 7)
                for key in ("accent", "dark_foreground", "red", "yellow", "orange", "green",
                            "cyan", "blue", "magenta", "brown", "bright_red", "bright_green"):
                    self.assertGreaterEqual(theme.contrast(rgb(key), rgb("background")), 3)
                self.assertGreaterEqual(theme.contrast(rgb("foreground"), rgb("selection")), 4.5)

    def test_theme_keeps_exact_source_image_and_is_reusable(self):
        day = date(2026, 12, 3)
        identifier = self.create(day)
        entry = theme.history(self.paths)[0]
        self.assertEqual(Path(entry["wallpaper"]).read_bytes(), self.image_bytes)
        self.assertEqual(Path(entry["wallpaper"]).suffix, ".png")
        self.assertTrue(Path(entry["thumbnail"]).is_file())
        self.assertTrue((self.paths.themes / identifier / "colors.toml").is_file())
        self.assertEqual(self.create(day), identifier)
        self.assertEqual(len(theme.history(self.paths)), 1)

    def test_invalid_images_do_not_leave_partial_themes(self):
        for data in (b"not an image", self.image_bytes[:100]):
            with self.subTest(data=data[:15]), self.assertRaises(theme.ThemeError):
                theme.create_theme(self.paths, date.today(), data, "Title", "", "")
        self.assertEqual(theme.history(self.paths), [])

    def test_calendar_retention_clamps_end_of_month_and_handles_leap_year(self):
        self.assertEqual(theme.cutoff(date(2024, 3, 31), "month"), date(2024, 2, 29))
        self.assertEqual(theme.cutoff(date(2026, 3, 31), "month"), date(2026, 2, 28))
        self.assertEqual(theme.cutoff(date(2026, 1, 31), "three-months"), date(2025, 10, 31))
        self.assertEqual(theme.cutoff(date(2026, 12, 3), "week"), date(2026, 11, 26))

    def test_pruning_preserves_active_displayed_and_unowned_themes(self):
        expired = self.create(date(2026, 10, 1))
        active = self.create(date(2026, 10, 2))
        displayed = self.create(date(2026, 10, 3))
        recent = self.create(date(2026, 12, 3))
        unowned = self.paths.themes / "logos-daily-2026-09-01-dark"
        unowned.mkdir()
        (unowned / "keep.txt").write_text("Not plugin-owned")
        self.paths.current.parent.mkdir(parents=True)
        self.paths.current.write_text(active)
        self.paths.background.symlink_to(self.paths.themes / displayed / "backgrounds/wallpaper.png")
        theme.prune(self.paths, {**theme.DEFAULTS, "retention": "month"}, date(2026, 12, 3))
        self.assertFalse((self.paths.themes / expired).exists())
        for identifier in (active, displayed, recent, unowned.name):
            self.assertTrue((self.paths.themes / identifier).exists())

    def test_apply_history_uses_exact_retained_wallpaper(self):
        identifier = self.create(date(2026, 12, 3))
        self.paths.current.parent.mkdir(parents=True)

        def omarchy(args, **kwargs):
            if args[:3] == ["omarchy", "theme", "set"]:
                self.paths.current.write_text(args[3])
            return ""

        with patch.object(theme, "run_command", side_effect=omarchy) as command:
            theme.apply_theme(self.paths, identifier)
        self.assertEqual(command.call_args.args[0],
                         ["omarchy", "theme", "bg", "set", theme.history(self.paths)[0]["wallpaper"]])
        with self.assertRaises(theme.ThemeError):
            theme.apply_theme(self.paths, "../../unrelated")

    def test_failed_apply_does_not_mark_download_as_successful(self):
        with patch.object(theme, "daily_artwork", return_value=(self.image_bytes, "Verse", "", "")), \
                patch.object(theme, "apply_theme", side_effect=theme.ThemeError("Failed")):
            with self.assertRaises(theme.ThemeError):
                theme.refresh(self.paths, theme.DEFAULTS, date(2026, 12, 3))
        self.assertNotIn("last_success", theme.state(self.paths))
        self.assertEqual(len(theme.history(self.paths)), 1)

    def test_timer_uses_local_chosen_time_and_catches_up_at_login(self):
        config = {**theme.DEFAULTS, "enabled": True, "time": "07:00"}
        self.assertFalse(theme.scheduled_due(config, {}, datetime(2026, 12, 3, 6, 59)))
        self.assertTrue(theme.scheduled_due(config, {}, datetime(2026, 12, 3, 7, 0)))
        self.assertTrue(theme.scheduled_due(config, {}, datetime(2026, 12, 3, 10, 0)))
        saved = {"last_success": "2026-12-03", "last_mode": "dark"}
        self.assertFalse(theme.scheduled_due(config, saved, datetime(2026, 12, 3, 10, 0)))
        self.assertTrue(theme.scheduled_due(config, saved, datetime(2026, 12, 4, 10, 0)))
        self.assertFalse(theme.scheduled_due({**config, "enabled": False}, {}, datetime(2026, 12, 3, 10, 0)))

    def test_timer_settings_can_be_changed_and_disabled(self):
        config = {**theme.DEFAULTS, "enabled": True, "time": "08:35"}
        with patch.object(theme, "run_command") as command:
            theme.write_units(self.paths, config)
            self.assertIn("OnCalendar=*-*-* 08:35:00",
                          (self.paths.units / "logos-daily-theme.timer").read_text())
            command.assert_any_call(["systemctl", "--user", "restart", "logos-daily-theme.timer"])
            theme.write_units(self.paths, {**config, "enabled": False})
            command.assert_any_call(["systemctl", "--user", "disable", "--now", "logos-daily-theme.timer"])
            command.assert_any_call(["systemctl", "--user", "stop", "logos-daily-theme.service"])

    def test_settings_reject_invalid_times_before_writing_units(self):
        for time in ("7:00", "24:00", "07:60", "07:00\nExecStart=bad"):
            with self.subTest(time=time), self.assertRaises(theme.ThemeError):
                theme.validate_config({**theme.DEFAULTS, "time": time})

    def test_existing_settings_migrate_without_changing_schedule_or_history(self):
        identifier = self.create(date(2026, 12, 3))
        theme.write_json(self.paths.config, {
            "time": "08:35", "retention": "two-months", "enabled": True, "mode": "dark",
        })
        self.assertEqual(theme.configuration(self.paths), {
            "time": "08:35", "retention": "two-months", "enabled": True,
        })
        self.assertEqual(theme.history(self.paths)[0]["id"], identifier)


if __name__ == "__main__":
    unittest.main()

from datetime import date, datetime
from email.message import Message
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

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
        self.assertTrue((self.paths.history / identifier / "colors.toml").is_file())
        self.assertFalse((self.paths.themes / identifier).exists())
        self.assertEqual(self.create(day), identifier)
        self.assertEqual(len(theme.history(self.paths)), 1)

    def test_nonconforming_artwork_is_retained_without_cropping(self):
        image = Image.new("RGB", (1920, 1047), "blue")
        source = BytesIO()
        image.save(source, format="PNG")

        theme.create_theme(self.paths, date(2026, 12, 14), source.getvalue(), "Title", "", "")
        self.assertEqual(Path(theme.history(self.paths)[0]["wallpaper"]).read_bytes(), source.getvalue())
        with Image.open(theme.history(self.paths)[0]["wallpaper"]) as wallpaper:
            self.assertEqual(wallpaper.size, (1920, 1047))

    def test_fit_keeps_original_visible_on_mixed_displays(self):
        image = Image.new("RGB", (240, 180), "red")
        source = BytesIO()
        image.save(source, format="PNG")
        theme.create_theme(self.paths, date(2026, 12, 14), source.getvalue(), "Title", "", "")
        entry = theme.history(self.paths)[0]
        ratios = [16 / 9, 9 / 16]
        with patch.object(theme, "display_ratios", return_value=ratios):
            output = theme.wallpaper_for_display(self.paths, entry, {**theme.DEFAULTS, "wallpaper_fit": "fit"})
        with Image.open(output) as canvas:
            background = Image.new("RGB", canvas.size, canvas.getpixel((0, 0)))
            bounds = ImageChops.difference(canvas.convert("RGB"), background).getbbox()
            self.assertIsNotNone(bounds)
            for ratio in ratios:
                visible_width = canvas.height * ratio
                self.assertGreaterEqual(bounds[0], (canvas.width - visible_width) / 2)
                self.assertLessEqual(bounds[2], (canvas.width + visible_width) / 2)
                self.assertGreaterEqual(bounds[1], 0)
                self.assertLessEqual(bounds[3], canvas.height)
        self.assertEqual(Path(entry["wallpaper"]).read_bytes(), source.getvalue())

    def test_display_ratios_account_for_rotated_monitors(self):
        monitors = [{"width": 1920, "height": 1080, "transform": 0},
                    {"width": 1920, "height": 1080, "transform": 1}]
        with patch.object(theme, "run_command", return_value=json.dumps(monitors)):
            self.assertEqual(theme.display_ratios(), [16 / 9, 9 / 16])
        with patch.object(theme, "run_command", return_value="[]"), self.assertRaises(theme.ThemeError):
            theme.display_ratios()

    def test_refit_does_not_replace_an_unrelated_wallpaper(self):
        identifier = self.create(date(2026, 12, 14))
        self.paths.current.parent.mkdir(parents=True, exist_ok=True)
        self.paths.current.write_text(identifier)
        self.paths.background.symlink_to(self.root / "other-wallpaper.png")
        with patch.object(theme, "apply_wallpaper") as apply:
            theme.refit_active_wallpaper(self.paths, {**theme.DEFAULTS, "wallpaper_fit": "fit"})
            apply.assert_not_called()
            self.paths.background.unlink()
            self.paths.background.symlink_to(theme.history(self.paths)[0]["wallpaper"])
            theme.refit_active_wallpaper(self.paths, {**theme.DEFAULTS, "wallpaper_fit": "fit"})
            apply.assert_called_once()

    def test_fit_setting_validates_and_migrates_existing_config(self):
        old = {key: value for key, value in theme.DEFAULTS.items() if key != "wallpaper_fit"}
        self.assertEqual(theme.validate_config(old)["wallpaper_fit"], "fill")
        for value in ("stretch", "", None):
            with self.subTest(value=value), self.assertRaises(theme.ThemeError):
                theme.validate_config({**theme.DEFAULTS, "wallpaper_fit": value})

    def test_saving_fit_setting_updates_current_logos_wallpaper(self):
        identifier = self.create(date.today())
        self.paths.current.parent.mkdir(parents=True, exist_ok=True)
        self.paths.current.write_text(identifier)
        self.paths.background.symlink_to(theme.history(self.paths)[0]["wallpaper"])
        with patch.object(theme, "write_units"), patch.object(theme, "restore_themes", return_value=[]), \
                patch.object(theme, "apply_wallpaper") as apply, \
                patch("sys.stdout", new_callable=StringIO):
            self.assertEqual(theme.main(["configure", "--time", "07:00", "--retention", "month",
                                         "--enabled", "false", "--wallpaper-fit", "fit"]), 0)
        self.assertEqual(theme.configuration(self.paths)["wallpaper_fit"], "fit")
        self.assertEqual(apply.call_args.args[1]["id"], identifier)
        self.assertEqual(apply.call_args.args[2]["wallpaper_fit"], "fit")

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
        remembered = self.create(date(2026, 10, 4))
        recent = self.create(date(2026, 12, 3))
        unowned = self.paths.themes / "logos-daily-2026-09-01-dark"
        unowned.mkdir(parents=True)
        (unowned / "keep.txt").write_text("Not plugin-owned")
        self.paths.current.parent.mkdir(parents=True)
        self.paths.current.write_text(active)
        self.paths.background.symlink_to(self.paths.history / displayed / "backgrounds/wallpaper.png")
        theme.update_state(self.paths, previous_theme={
            "id": "tokyo-night",
            "wallpaper": str(self.paths.history / remembered / "backgrounds/wallpaper.png"),
        })
        theme.prune(self.paths, {**theme.DEFAULTS, "retention": "month"}, date(2026, 12, 3))
        self.assertFalse((self.paths.history / expired).exists())
        for identifier in (active, displayed, remembered, recent):
            self.assertTrue((self.paths.history / identifier).exists())
        self.assertTrue(unowned.exists())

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

    def test_daily_and_history_selections_reuse_one_selector_entry(self):
        first = self.create(date(2026, 12, 3))
        second = self.create(date(2026, 12, 4))
        self.paths.current.parent.mkdir(parents=True)
        with patch.object(theme, "run_command", side_effect=self.omarchy):
            for identifier in (first, second, first):
                theme.apply_theme(self.paths, identifier)
                self.assertEqual(theme.current_theme(self.paths), theme.THEME_ID)
                self.assertEqual(theme.active_entry(self.paths), identifier)
                self.assertEqual(self.paths.published.resolve(), self.paths.history / identifier)
                self.assertEqual([path.name for path in self.paths.themes.iterdir()], [theme.THEME_ID])
        self.assertEqual(len(theme.history(self.paths)), 2)

    def legacy_theme(self, day):
        identifier = self.create(day)
        self.paths.themes.mkdir(parents=True, exist_ok=True)
        (self.paths.history / identifier).rename(self.paths.themes / identifier)
        return identifier

    def test_migration_preserves_selected_artwork_history_and_previous_theme(self):
        first = self.legacy_theme(date(2026, 12, 3))
        second = self.legacy_theme(date(2026, 12, 4))
        self.paths.current.parent.mkdir(parents=True)
        self.paths.current.write_text(first)
        self.paths.background.symlink_to(self.paths.themes / first / "backgrounds/wallpaper.png")
        previous = {"id": "tokyo-night", "wallpaper": None}
        theme.update_state(self.paths, previous_theme=previous, last_success="2026-12-04")
        before = {entry["id"]: Path(entry["wallpaper"]).read_bytes() for entry in theme.history(self.paths)}

        def omarchy(args, **kwargs):
            if args[:4] == ["omarchy", "theme", "bg", "set"]:
                self.paths.background.unlink()
                self.paths.background.symlink_to(args[4])
            return self.omarchy(args)

        with patch.object(theme, "run_command", side_effect=omarchy):
            theme.migrate_history(self.paths)
            theme.migrate_history(self.paths)
        self.assertEqual(theme.active_entry(self.paths), first)
        self.assertEqual(self.paths.background.resolve(),
                         self.paths.history / first / "backgrounds/wallpaper.png")
        self.assertEqual({entry["id"]: Path(entry["wallpaper"]).read_bytes()
                          for entry in theme.history(self.paths)}, before)
        self.assertEqual(theme.previous_theme(self.paths), previous)
        self.assertEqual(theme.state(self.paths)["last_success"], "2026-12-04")
        self.assertEqual({path.name for path in self.paths.themes.iterdir()}, {theme.THEME_ID})
        self.assertTrue((self.paths.history / second).is_dir())

    def test_migration_does_not_change_non_logos_desktop_or_unowned_folders(self):
        identifier = self.legacy_theme(date(2026, 12, 3))
        self.install_previous_theme()
        unowned = self.paths.themes / "logos-daily-2026-11-30-dark"
        unowned.mkdir()
        (unowned / "keep.txt").write_text("Not plugin owned")
        with patch.object(theme, "run_command", side_effect=self.omarchy) as command:
            theme.migrate_history(self.paths)
            self.assertFalse(any(call.args[0][:3] == ["omarchy", "theme", "set"]
                                 for call in command.call_args_list))
        self.assertEqual(theme.current_theme(self.paths), "tokyo-night")
        self.assertEqual(theme.published_entry(self.paths), identifier)
        self.assertTrue((unowned / "keep.txt").is_file())
        self.assertFalse((self.paths.themes / identifier).exists())

    def test_migration_remaps_displayed_and_remembered_legacy_wallpaper_paths(self):
        identifier = self.legacy_theme(date(2026, 12, 3))
        wallpaper = self.paths.themes / identifier / "backgrounds/wallpaper.png"
        self.install_previous_theme()
        self.paths.background.symlink_to(wallpaper)
        theme.update_state(self.paths, previous_theme={"id": "tokyo-night", "wallpaper": str(wallpaper)})
        with patch.object(theme, "run_command", side_effect=self.omarchy) as command:
            theme.migrate_history(self.paths)
            expected = str(self.paths.history / identifier / "backgrounds/wallpaper.png")
            command.assert_any_call(["omarchy", "theme", "bg", "set", expected])
        self.assertEqual(theme.previous_theme(self.paths)["wallpaper"], expected)
        self.assertTrue(Path(expected).is_file())
        self.assertEqual(theme.current_theme(self.paths), "tokyo-night")

    def test_failed_migration_can_retry_without_losing_legacy_entries(self):
        identifier = self.legacy_theme(date(2026, 12, 3))
        self.paths.current.parent.mkdir(parents=True)
        self.paths.current.write_text(identifier)
        with patch.object(theme, "run_command", side_effect=theme.ThemeError("Apply failed")), \
                self.assertRaises(theme.ThemeError):
            theme.migrate_history(self.paths)
        self.assertTrue((self.paths.themes / identifier).is_dir())
        self.assertTrue((self.paths.history / identifier).is_dir())
        with patch.object(theme, "run_command", side_effect=self.omarchy):
            theme.migrate_history(self.paths)
        self.assertFalse((self.paths.themes / identifier).exists())
        self.assertEqual(theme.active_entry(self.paths), identifier)

    def test_migration_rejects_conflicting_private_history_without_removing_either_copy(self):
        identifier = self.legacy_theme(date(2026, 12, 3))
        shutil.copytree(self.paths.themes / identifier, self.paths.history / identifier)
        (self.paths.history / identifier / "colors.toml").write_text("Different palette")
        with self.assertRaisesRegex(theme.ThemeError, "conflicts"):
            theme.migrate_history(self.paths)
        self.assertTrue((self.paths.themes / identifier / "colors.toml").is_file())
        self.assertEqual((self.paths.history / identifier / "colors.toml").read_text(), "Different palette")

    def test_published_selection_is_protected_from_retention_even_when_not_active(self):
        identifier = self.create(date(2026, 10, 1))
        theme.publish_theme(self.paths, identifier)
        theme.prune(self.paths, theme.DEFAULTS, date(2026, 12, 7))
        self.assertTrue(self.paths.published.is_dir())
        self.assertTrue((self.paths.history / identifier).is_dir())

    def test_unowned_single_theme_target_is_not_overwritten(self):
        identifier = self.create(date(2026, 12, 3))
        self.paths.published.mkdir(parents=True)
        with self.assertRaisesRegex(theme.ThemeError, "different local theme"):
            theme.publish_theme(self.paths, identifier)
        self.assertTrue(self.paths.published.is_dir())
        self.assertFalse(self.paths.published.is_symlink())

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

    def test_theme_commands_wait_for_deferred_retints_before_service_exit(self):
        with patch.object(theme.subprocess, "run") as process:
            process.return_value.returncode = 0
            process.return_value.stdout = ""
            theme.run_command(["omarchy", "theme", "set", "tokyo-night"])
        self.assertEqual(process.call_args.kwargs["env"]["OMARCHY_THEME_WAIT"], "1")
        self.assertEqual(process.call_args.kwargs["stdin"], theme.subprocess.DEVNULL)

    def test_settings_reject_invalid_times_before_writing_units(self):
        for time in ("7:00", "24:00", "07:60", "07:00\nExecStart=bad"):
            with self.subTest(time=time), self.assertRaises(theme.ThemeError):
                theme.validate_config({**theme.DEFAULTS, "time": time})

    def test_existing_settings_migrate_without_changing_schedule_or_history(self):
        identifier = self.create(date(2026, 12, 3))
        for appearance in ({}, {"mode": "dark"}):
            with self.subTest(legacy_appearance=appearance):
                theme.write_json(self.paths.config, {
                    "time": "08:35", "retention": "two-months", "enabled": True, **appearance,
                })
                self.assertEqual(theme.configuration(self.paths), {
                    "time": "08:35", "retention": "two-months", "enabled": True, "apply_enabled": True,
                    "wallpaper_fit": "fill",
                })
        self.assertEqual(theme.history(self.paths)[0]["id"], identifier)

    def install_previous_theme(self):
        folder = self.paths.themes / "tokyo-night"
        (folder / "backgrounds").mkdir(parents=True)
        wallpaper = folder / "backgrounds/original.png"
        wallpaper.write_bytes(self.image_bytes)
        self.paths.current.parent.mkdir(parents=True, exist_ok=True)
        self.paths.current.write_text(folder.name)
        return folder, wallpaper

    def omarchy(self, args, **kwargs):
        if args[:3] == ["omarchy", "theme", "dir"]:
            return str(self.paths.themes / args[3])
        if args[:3] == ["omarchy", "theme", "set"]:
            self.paths.current.write_text(args[3])
        if args[:3] == ["omarchy", "theme", "list"]:
            return "tokyo-night\n"
        return ""

    def test_restore_captures_original_wallpaper_and_survives_daily_and_history_changes(self):
        folder, wallpaper = self.install_previous_theme()
        staged = self.paths.current.parent / "theme/backgrounds/original.png"
        staged.parent.mkdir(parents=True)
        staged.write_bytes(self.image_bytes)
        self.paths.background.symlink_to(staged)
        first = self.create(date(2026, 12, 2))
        second = self.create(date(2026, 12, 3))
        config = {**theme.DEFAULTS, "enabled": True}
        with patch.object(theme, "run_command", side_effect=self.omarchy) as command:
            theme.apply_theme(self.paths, first)
            theme.apply_theme(self.paths, second)
            self.assertEqual(theme.previous_theme(self.paths),
                             {"id": folder.name, "wallpaper": str(wallpaper)})
            staged.unlink()
            theme.restore_theme(self.paths, config, resume_on_update=True)
            command.assert_any_call(["omarchy", "theme", "bg", "set", str(wallpaper)])
        self.assertEqual(theme.current_theme(self.paths), folder.name)
        self.assertTrue(theme.configuration(self.paths)["apply_enabled"])
        self.assertTrue(theme.configuration(self.paths)["enabled"])

    def test_download_only_stores_new_themes_without_changing_desktop_and_runs_next_day(self):
        self.install_previous_theme()
        config = {**theme.DEFAULTS, "enabled": True, "apply_enabled": False}
        with patch.object(theme, "daily_artwork", return_value=(self.image_bytes, "Verse", "", "")), \
                patch.object(theme, "apply_theme") as apply:
            theme.refresh(self.paths, config, date(2026, 12, 3))
            apply.assert_not_called()
        self.assertEqual(theme.current_theme(self.paths), "tokyo-night")
        self.assertEqual(len(theme.history(self.paths)), 1)
        published = theme.published_entry(self.paths)
        self.assertTrue(published)
        with patch.object(theme, "daily_artwork", return_value=(self.image_bytes, "Another verse", "", "")):
            theme.refresh(self.paths, config, date(2026, 12, 4))
        self.assertEqual(theme.published_entry(self.paths), published)
        self.assertEqual(len(theme.history(self.paths)), 2)
        self.assertEqual(theme.current_theme(self.paths), "tokyo-night")
        self.assertEqual(theme.state(self.paths)["last_success"], "2026-12-04")
        self.assertTrue(theme.scheduled_due(config, theme.state(self.paths), datetime(2026, 12, 5, 7, 0)))

    def test_temporary_restore_applies_again_at_next_update_but_persistent_pause_does_not(self):
        for resume_on_update in (True, False):
            with self.subTest(resume_on_update=resume_on_update):
                folder = self.paths.themes / "tokyo-night"
                folder.mkdir(parents=True, exist_ok=True)
                self.paths.current.parent.mkdir(parents=True, exist_ok=True)
                self.paths.current.write_text("logos-daily-2026-12-03-dark")
                with patch.object(theme, "run_command", side_effect=self.omarchy), \
                        patch.object(theme, "daily_artwork", return_value=(self.image_bytes, "Verse", "", "")), \
                        patch.object(theme, "apply_theme") as apply:
                    theme.restore_theme(self.paths, {**theme.DEFAULTS, "enabled": True},
                                        resume_on_update=resume_on_update, identifier="tokyo-night")
                    config = theme.configuration(self.paths)
                    theme.refresh(self.paths, config, date(2026, 12, 4))
                    self.assertEqual(apply.call_count, int(resume_on_update))
                    self.assertTrue(config["enabled"])

    def test_legacy_installation_requires_explicit_restore_choice_and_rejects_unsafe_targets(self):
        self.paths.current.parent.mkdir(parents=True)
        self.paths.current.write_text("logos-daily-2026-12-03-dark")
        with self.assertRaisesRegex(theme.ThemeError, "Choose a restore theme"):
            theme.restore_theme(self.paths, theme.DEFAULTS, resume_on_update=False)
        for identifier in ("../../outside", "<img src='https://example.invalid/tracker'>",
                           "logos-daily-2026-12-03-dark"):
            with self.subTest(identifier=identifier), self.assertRaises(theme.ThemeError):
                theme.restore_theme(self.paths, theme.DEFAULTS, resume_on_update=False,
                                    identifier=identifier)
        self.assertFalse(self.paths.config.exists())

    def test_failed_restoration_keeps_downloads_enabled_and_theme_changes_paused(self):
        self.install_previous_theme()
        self.paths.current.write_text("logos-daily-2026-12-03-dark")

        def fail_set(args, **kwargs):
            if args[:3] == ["omarchy", "theme", "set"]:
                raise theme.ThemeError("Could not apply theme")
            return self.omarchy(args)

        with patch.object(theme, "run_command", side_effect=fail_set), \
                self.assertRaisesRegex(theme.ThemeError, "Could not apply"):
            theme.restore_theme(self.paths, {**theme.DEFAULTS, "enabled": True},
                                resume_on_update=False, identifier="tokyo-night")
        config = theme.configuration(self.paths)
        self.assertTrue(config["enabled"])
        self.assertFalse(config["apply_enabled"])

    def test_resume_uses_latest_download_and_remembers_manually_selected_omarchy_theme(self):
        folder, wallpaper = self.install_previous_theme()
        self.paths.background.symlink_to(wallpaper)
        identifier = self.create(date(2026, 12, 3))
        config = {**theme.DEFAULTS, "enabled": True, "apply_enabled": False}
        theme.write_json(self.paths.config, config)
        with patch.object(theme, "run_command", side_effect=self.omarchy), \
                patch.object(theme, "daily_artwork") as download:
            theme.resume_themes(self.paths, config, date(2026, 12, 3))
            download.assert_not_called()
        self.assertEqual(theme.current_theme(self.paths), theme.THEME_ID)
        self.assertEqual(theme.active_entry(self.paths), identifier)
        self.assertEqual(theme.previous_theme(self.paths)["id"], folder.name)
        self.assertTrue(theme.configuration(self.paths)["apply_enabled"])

    def test_failed_resume_does_not_reenable_automatic_theme_changes(self):
        self.create(date(2026, 12, 3))
        config = {**theme.DEFAULTS, "apply_enabled": False}
        theme.write_json(self.paths.config, config)
        with patch.object(theme, "apply_theme", side_effect=theme.ThemeError("Failed")), \
                self.assertRaises(theme.ThemeError):
            theme.resume_themes(self.paths, config, date(2026, 12, 3))
        self.assertFalse(theme.configuration(self.paths)["apply_enabled"])

    def test_restore_does_not_replace_a_manually_selected_non_logos_theme(self):
        folder, wallpaper = self.install_previous_theme()
        self.paths.background.symlink_to(wallpaper)
        with patch.object(theme, "run_command", side_effect=self.omarchy) as command:
            theme.restore_theme(self.paths, {**theme.DEFAULTS, "enabled": True},
                                resume_on_update=False)
            self.assertFalse(any(call.args[0][:3] == ["omarchy", "theme", "set"]
                                 for call in command.call_args_list))
        self.assertEqual(theme.previous_theme(self.paths)["id"], folder.name)
        self.assertFalse(theme.configuration(self.paths)["apply_enabled"])

    def test_missing_restore_wallpaper_requires_a_new_explicit_choice(self):
        folder, wallpaper = self.install_previous_theme()
        theme.update_state(self.paths, previous_theme={"id": folder.name, "wallpaper": str(wallpaper)})
        self.paths.current.write_text("logos-daily-2026-12-03-dark")
        wallpaper.unlink()
        with patch.object(theme, "run_command", side_effect=self.omarchy):
            self.assertFalse(theme.status(self.paths)["restore_available"])
            with self.assertRaisesRegex(theme.ThemeError, "previous wallpaper is missing"):
                theme.restore_theme(self.paths, theme.DEFAULTS, resume_on_update=False)
            theme.restore_theme(self.paths, theme.DEFAULTS, resume_on_update=False,
                                identifier=folder.name)
        self.assertEqual(theme.current_theme(self.paths), folder.name)

    def test_saving_schedule_preserves_download_only_mode(self):
        theme.write_json(self.paths.config, {**theme.DEFAULTS, "enabled": True, "apply_enabled": False})
        with patch.object(theme, "write_units"), patch.object(theme, "restore_themes", return_value=[]), \
                patch("sys.stdout", new_callable=StringIO) as output:
            self.assertEqual(theme.main(["configure", "--time", "08:35", "--retention", "month",
                                         "--enabled", "true"]), 0)
        self.assertFalse(json.loads(output.getvalue())["config"]["apply_enabled"])
        self.assertEqual(theme.configuration(self.paths)["time"], "08:35")


if __name__ == "__main__":
    unittest.main()

# Changelog

## 1.3.0 - 2026-12-14

- Accept safely sized daily artwork even when it is not full-HD or 16:9.
- Add Fill and Fit wallpaper options while retaining the original artwork.
- Keep the full image visible across connected displays in Fit mode using a
  shared padded wallpaper; mixed display proportions may add extra borders.

## 1.2.1 - 2026-12-07

- Double-click a History entry to apply its artwork and palette immediately.
- Single-click continues to preview; the Apply selected button remains available.
- Document the History interaction in the panel and README.

## 1.2.0 - 2026-12-07

- Expose one Logos Daily Theme entry in Omarchy's theme selector instead of a
  separate theme for every downloaded day.
- Store retained artwork and palettes in private history and update the single
  theme link when a daily update or History selection is applied.
- Migrate existing plugin-owned daily themes while preserving artwork, palettes,
  the selected entry, the previous Omarchy theme, and schedule settings.
- Keep the panel's active indicator and preview tied to the selected history
  entry rather than the stable Omarchy theme name.

## 1.1.1 - 2026-12-04

- Wait for Omarchy's deferred application-color updates before the scheduled
  service exits.
- Document setup for installations through Omarchy's plugin manager.

## 1.1.0 - 2026-12-03

- Restore the previous Omarchy theme until the next download, or pause theme
  changes indefinitely while scheduled downloads continue.
- Resume theme changes immediately using the latest retained download.
- Remember the previous non-Logos theme and wallpaper, with an explicit restore
  selection for older installations.

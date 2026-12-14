import QtQuick
import Quickshell
import "UiChecks.js" as Checks
import "../Support.js" as Support

Item {
  id: root
  width: 440
  height: 140
  property var popup: null
  property var widget: null
  property int step: 0
  readonly property string screenshotDir: Quickshell.env("LOGOS_QML_SCREENSHOTS")
  readonly property bool captureOnly: Quickshell.env("LOGOS_QML_CAPTURE_ONLY") === "1"
  readonly property bool demoCapture: Quickshell.env("LOGOS_QML_DEMO") === "1"

  function named(name) {
    var item = Checks.find(widget, function(candidate) { return candidate.objectName === name })
    Checks.check(item !== null, "Missing control: " + name)
    return item
  }

  function loadDemo() {
    var thumbnail = decodeURIComponent(Qt.resolvedUrl("thumbnail.svg").toString().replace(/^file:\/\//, ""))
    widget.snapshot = {
      config: {time: "07:00", retention: "month", enabled: true, apply_enabled: true, wallpaper_fit: "fill"},
      history: [
        {id: "example-today", title: "Example artwork", day: "2026-12-14", thumbnail: thumbnail},
        {id: "example-earlier", title: "Earlier example", day: "2026-12-13", thumbnail: thumbnail}
      ],
      active: "logos-daily-theme", active_entry: "example-today", last_success: "2026-12-14",
      restore_available: true, restore_themes: []
    }
    widget.selectedId = "example-today"
    widget.draftEnabled = true
  }

  function checkPages() {
    var actual = widget.snapshot.history[0]
    var thumbnail = actual ? actual.thumbnail
      : decodeURIComponent(Qt.resolvedUrl("thumbnail.svg").toString().replace(/^file:\/\//, ""))
    var active = {id: "current", title: actual ? actual.title : "Current theme",
      day: "2026-12-03", thumbnail: thumbnail}
    var archived = {id: "archived", title: "Previously downloaded theme",
      day: "2026-12-02", thumbnail: thumbnail}
    widget.snapshot = {config: {time: "07:00", retention: "month", enabled: true},
      history: [archived, active], active: "logos-daily-theme", active_entry: active.id}
    widget.selectedId = archived.id
    widget.draftTime = "08:35"
    widget.dirty = true
    Checks.check(widget.previewEntry.id === active.id, "Daily page must show the active theme")
    Checks.check(widget.logosActive, "Stable selector theme is not recognized as Logos")
    Checks.check(named("titleIcon").text === "󰗚", "Book icon is missing from the heading")
    named("wallpaperFit").changed("fit")
    Checks.check(widget.draftWallpaperFit === "fit" && widget.dirty,
      "Wallpaper fit setting did not update the draft")
    named("wallpaperFit").changed("fill")

    named("pageTabs").changed("history")
    Checks.check(widget.selectedTab === "history", "History tab did not activate")
    Checks.check(named("historyPage").visible && !named("dailyPage").visible, "Wrong page is visible")
    Checks.check(widget.previewEntry.id === archived.id, "History preview did not follow selection")
    Checks.check(named("applyHistory").visible && named("applyHistory").enabled, "History cannot be applied")

    named("pageTabs").changed("daily")
    Checks.check(named("dailyPage").visible && !named("historyPage").visible, "Daily tab did not activate")
    Checks.check(!named("applyHistory").visible, "History apply button leaked into the daily page")
    Checks.check(widget.previewEntry.id === active.id, "Daily preview changed with history selection")
    Checks.check(widget.draftTime === "08:35" && widget.dirty, "Tab change lost unsaved settings")
    named("pageTabs").changed("history")
    Checks.check(widget.selectedId === archived.id, "Tab change lost history selection")
    named("pageTabs").changed("daily")
    widget.selectedId = ""
    widget.loadSnapshot(JSON.stringify(widget.snapshot))
    Checks.check(widget.selectedId === active.id, "Initial history selection ignored the active private entry")
    widget.selectedId = archived.id
  }

  function checkSupport() {
    Checks.check(widget.pluginVersion !== "", "Installed manifest version is unavailable")
    var bugUrl = Support.issueUrl("bug", widget.pluginVersion)
    Checks.check(bugUrl === Support.repositoryUrl
      + "/issues/new?template=bug_report.yml&plugin_version=" + encodeURIComponent(widget.pluginVersion),
      "Bug form does not include installed version")
    Checks.check(Support.issueUrl("feature", "2.3.4-beta.1+build.7")
      === Support.repositoryUrl + "/issues/new?template=feature_request.yml&plugin_version=2.3.4-beta.1%2Bbuild.7",
      "Feature form or version encoding is incorrect")
    var invalidVersionRejected = false
    try { Support.issueUrl("bug", "<img src='https://example.invalid/tracker'>") }
    catch (error) { invalidVersionRejected = true }
    Checks.check(invalidVersionRejected, "Invalid manifest version was accepted")
    var invalidKindRejected = false
    try { Support.issueUrl("other", widget.pluginVersion) }
    catch (error) { invalidKindRejected = true }
    Checks.check(invalidKindRejected, "Unknown issue type was accepted")

    var draft = widget.draftTime
    var selected = widget.selectedId
    named("pageTabs").changed("support")
    Checks.check(named("supportPage").visible && !named("dailyPage").visible
      && !named("historyPage").visible, "Support page did not activate")
    Checks.check(!named("artworkPreview").visible && !named("applyHistory").visible,
      "Theme controls leaked into Support")
    Checks.check(named("supportVersion").text.indexOf(widget.pluginVersion) !== -1,
      "Support page does not display installed version")
    Checks.check(named("reportBug").enabled && named("requestFeature").enabled,
      "Versioned support actions are unavailable")
    named("pageTabs").changed("daily")
    Checks.check(widget.draftTime === draft && widget.selectedId === selected,
      "Support tab lost settings or history selection")
  }

  function checkHistoryClicks() {
    widget.helper = decodeURIComponent(Qt.resolvedUrl("history-click-helper.py").toString().replace(/^file:\/\//, ""))
    widget.selectedTab = "history"
    var list = named("historyList")
    list.forceLayout()
    var row = list.itemAtIndex(0)
    Checks.check(row !== null, "History row was not created")
    var mouse = Checks.find(row, function(item) { return item.objectName === "historyEntryMouse" })
    Checks.check(mouse !== null, "History mouse area was not found")
    widget.selectedId = "current"
    mouse.clicked(null)
    Checks.check(widget.selectedId === "archived" && !widget.busy,
      "Single click must preview without applying")
    widget.selectedId = "current"
    mouse.doubleClicked(null)
    Checks.check(widget.selectedId === "archived", "Double click did not select the clicked entry")
  }

  function checkThemeControls() {
    var saved = widget.snapshot
    var config = Object.assign({}, saved.config, {apply_enabled: true})
    widget.snapshot = Object.assign({}, saved, {config: config, restore_available: false,
      restore_themes: ["tokyo-night"], previous_theme: null})
    widget.restoreChoice = ""
    Checks.check(named("restoreThemeChoice").visible, "Legacy installation has no restore theme picker")
    Checks.check(!named("restoreUntilUpdate").enabled && !named("pauseThemeChanges").enabled,
      "Restoration should require an explicit first-use choice")
    named("restoreThemeChoice").changed("tokyo-night")
    Checks.check(named("restoreUntilUpdate").enabled && named("pauseThemeChanges").enabled,
      "Choosing a restore theme did not enable both pause options")
    Checks.check(JSON.stringify(widget.restoreArgs("next-update"))
      === JSON.stringify(["restore", "--until", "next-update", "--theme", "tokyo-night"]),
      "Temporary restoration did not include the chosen target")
    Checks.check(widget.restoreArgs("resume")[2] === "resume", "Persistent pause uses the wrong command")

    widget.snapshot = Object.assign({}, saved, {config: Object.assign({}, config, {apply_enabled: false}),
      active: "tokyo-night", previous_theme: {id: "tokyo-night", wallpaper: null},
      restore_available: true, restore_themes: ["tokyo-night"]})
    Checks.check(!widget.themeChangesEnabled && named("resumeThemeChanges").visible,
      "Download-only mode cannot be resumed")
    Checks.check(!named("restoreThemeChoice").visible, "Remembered theme requires another selection")
    Checks.check(named("themeChangesStatus").text.indexOf("Download only") !== -1,
      "Download-only state is not explained")
    Checks.check(JSON.stringify(widget.restoreArgs("next-update"))
      === JSON.stringify(["restore", "--until", "next-update"]),
      "A stale picker value overrode the remembered theme")
    widget.snapshot = Object.assign({}, widget.snapshot, {config: config})
    Checks.check(widget.themeChangesEnabled && !widget.logosActive && named("resumeThemeChanges").visible,
      "Temporary restoration lost the next-update mode or immediate resume action")
    Checks.check(widget.draftTime === "08:35" && widget.dirty,
      "Theme controls lost unsaved schedule settings")
    widget.snapshot = saved
    widget.restoreChoice = ""
  }

  Timer {
    running: true
    repeat: true
    interval: 800
    onTriggered: {
      try {
        if (root.step === 0) {
          var component = Qt.createComponent("file://" + Quickshell.env("LOGOS_QML_PLUGIN_DIR") + "/BarWidget.qml")
          Checks.check(component.status === Component.Ready, component.errorString())
          root.widget = component.createObject(root, {height: 30})
          Checks.check(root.widget !== null, "Widget could not be created")
          root.popup = Checks.find(widget, function(item) { return typeof item.fittedContentWidth === "function" })
          Checks.check(root.popup !== null, "Panel popup was not found")
          root.popup.triggerMode = "hover"
          widget.popupOpen = true
        } else if (root.step === 1) {
          if (!root.captureOnly) {
            root.checkPages()
            root.checkThemeControls()
          }
          else if (root.demoCapture) root.loadDemo()
          else Checks.check(widget.snapshot.history.length > 0, "No real history available for screenshots")
          root.checkSupport()
          if (!root.screenshotDir && !root.captureOnly) root.checkHistoryClicks()
          else if (!root.screenshotDir) {
            console.log("QML_CHECKS_PASS")
            Qt.quit()
          }
        } else if (root.step === 2 && !root.screenshotDir) {
          Checks.check(!widget.busy && !widget.localError, "History application did not complete")
          Checks.check(JSON.stringify(widget.snapshot.test_action) === JSON.stringify(["apply", "archived"]),
            "Double click submitted the wrong application command")
          console.log("QML_CHECKS_PASS")
          Qt.quit()
        } else if (root.step === 2 || root.step === 4 || root.step === 6 || root.step === 8) {
          var filename = root.step === 2 ? "/daily.png" : root.step === 4 ? "/settings.png"
            : root.step === 6 ? "/history.png" : "/support.png"
          root.popup.contentItem[0].grabToImage(function(image) {
            Checks.check(image.saveToFile(root.screenshotDir + filename), "Could not save screenshot")
          })
        } else if (root.step === 3) {
          var scroll = root.named("popupScroll")
          scroll.contentY = Math.max(0, scroll.contentHeight - scroll.height)
        } else if (root.step === 5) {
          widget.selectedTab = "history"
          if (root.captureOnly) widget.selectedId = widget.snapshot.history[0].id
        } else if (root.step === 7) {
          widget.selectedTab = "support"
        } else if (root.step === 9) {
          console.log("QML_CHECKS_PASS")
          Qt.quit()
        }
        root.step++
      } catch (error) {
        console.error("QML_CHECKS_FAIL " + error)
        Qt.quit()
      }
    }
  }
}

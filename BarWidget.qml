import QtQuick
import QtQuick.Controls as QQC
import Quickshell
import Quickshell.Io as Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Support.js" as Support

BarWidget {
  id: root
  moduleName: "kel.logos-daily-theme"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool popupOpen: false
  property string selectedTab: "daily"
  property var snapshot: ({config: {time: "07:00", retention: "month", enabled: false, apply_enabled: true, wallpaper_fit: "fill"},
    history: [], active: "", restore_themes: [], previous_theme: null, restore_available: false})
  property string selectedId: ""
  property string restoreChoice: ""
  property string localError: ""
  property bool dirty: false
  property string draftTime: "07:00"
  property string draftRetention: "month"
  property bool draftEnabled: false
  property string draftWallpaperFit: "fill"
  property bool savingSettings: false
  readonly property bool busy: action.running
  property string helper: decodeURIComponent(Qt.resolvedUrl("logos_daily_theme.py").toString().replace(/^file:\/\//, ""))
  readonly property string pluginVersion: {
    try {
      return Support.manifestVersion(manifestFile.text())
    } catch (error) {
      console.error("Logos Daily Theme: Could not read plugin version: " + error)
      return ""
    }
  }
  readonly property var selectedEntry: {
    for (var i = 0; i < snapshot.history.length; i++) {
      if (snapshot.history[i].id === selectedId) return snapshot.history[i]
    }
    return null
  }
  readonly property var activeEntry: {
    for (var i = 0; i < snapshot.history.length; i++) {
      if (snapshot.history[i].id === (snapshot.active_entry || snapshot.active)) return snapshot.history[i]
    }
    return snapshot.history.length ? snapshot.history[0] : null
  }
  readonly property var previewEntry: selectedTab === "history" ? selectedEntry : activeEntry
  readonly property bool logosActive: snapshot.active === "logos-daily-theme"
    || snapshot.history.some(function(entry) { return entry.id === snapshot.active })
    || /^logos-daily-\d{4}-\d{2}-\d{2}-(dark|light)$/.test(snapshot.active)
  readonly property bool themeChangesEnabled: snapshot.config.apply_enabled !== false
  readonly property bool needsRestoreChoice: logosActive && !snapshot.restore_available
  readonly property bool canRestore: snapshot.active !== "" && (!needsRestoreChoice
    || (snapshot.restore_themes || []).indexOf(restoreChoice) !== -1)
  readonly property var restoreOptions: [
    {value: "", label: strings.t("restore.choose")}
  ].concat((snapshot.restore_themes || []).map(function(identifier) {
    return {value: identifier, label: identifier}
  }))

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Io.FileView {
    id: manifestFile
    path: decodeURIComponent(Qt.resolvedUrl("manifest.json").toString().replace(/^file:\/\//, ""))
    blockLoading: true
  }

  function openSupportLink(url) {
    localError = ""
    if (!Qt.openUrlExternally(url)) {
      console.error("Logos Daily Theme: Could not open support link in the browser")
      localError = strings.t("error.openSupport")
    }
  }
  function openIssue(kind) {
    try {
      openSupportLink(Support.issueUrl(kind, pluginVersion))
    } catch (error) {
      console.error("Logos Daily Theme: Could not prepare issue form: " + error)
      localError = strings.t("error.openSupport")
    }
  }
  function close() { popupOpen = false }
  function restoreArgs(until) {
    var args = ["restore", "--until", until]
    if (needsRestoreChoice && restoreChoice !== "") args.push("--theme", restoreChoice)
    return args
  }
  function refreshStatus() {
    if (!statusProcess.running && !busy) statusProcess.running = true
  }
  function invoke(args) {
    if (busy) return
    localError = ""
    savingSettings = args[0] === "configure"
    action.command = ["python3", helper].concat(args)
    action.running = true
  }
  function loadSnapshot(text) {
    try {
      var value = JSON.parse(text)
      if (!value.config || !Array.isArray(value.history)) throw new Error("Invalid helper response")
      snapshot = value
      if (!dirty) {
        draftTime = value.config.time
        draftRetention = value.config.retention
        draftEnabled = value.config.enabled
        draftWallpaperFit = value.config.wallpaper_fit || "fill"
      }
      var found = value.history.some(function(entry) { return entry.id === selectedId })
      if (!found) {
        var activeId = value.active_entry || value.active
        selectedId = value.history.some(function(entry) { return entry.id === activeId })
          ? activeId : value.history.length ? value.history[0].id : ""
      }
    } catch (error) {
      console.error("Logos Daily Theme: " + error)
      localError = strings.t("error.status")
    }
  }
  function localFile(path) {
    return "file://" + path.split("/").map(encodeURIComponent).join("/")
  }
  function dateLabel(day) {
    return new Date(day + "T12:00:00").toLocaleDateString(Qt.locale(Commons.I18n.formatLocale), Locale.ShortFormat)
  }

  Component.onCompleted: { refreshStatus(); displayRefresh.restart() }
  onPopupOpenChanged: if (popupOpen) refreshStatus()
  onSelectedTabChanged: if (popupScroll) popupScroll.contentY = 0

  Io.Process {
    id: statusProcess
    command: ["python3", root.helper, "status"]
    stdout: Io.StdioCollector { id: statusOutput }
    stderr: Io.StdioCollector { id: statusError }
    onExited: function(code) {
      if (code === 0) root.loadSnapshot(statusOutput.text)
      else root.localError = statusError.text.trim() || strings.t("error.status")
    }
  }
  Io.Process {
    id: action
    stdout: Io.StdioCollector { id: actionOutput }
    stderr: Io.StdioCollector { id: actionError }
    onExited: function(code) {
      if (code === 0) {
        if (root.savingSettings) root.dirty = false
        root.loadSnapshot(actionOutput.text)
      } else {
        root.localError = actionError.text.trim() || strings.t("error.action")
        root.refreshStatus()
      }
    }
  }
  Timer {
    interval: 15000
    repeat: true
    running: root.popupOpen && !root.busy
    onTriggered: root.refreshStatus()
  }
  Connections {
    target: Quickshell
    function onScreensChanged() { displayRefresh.restart() }
  }
  Timer {
    id: displayRefresh
    interval: 2000
    repeat: false
    onTriggered: {
      if (root.busy || statusProcess.running) {
        restart()
      } else if (root.logosActive && root.snapshot.config.wallpaper_fit === "fit") {
        root.invoke(["refit"])
      }
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰗚"
    tooltipText: strings.t("title")
    active: root.busy || root.localError !== "" || !!root.snapshot.last_error
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) root.popupOpen = !root.popupOpen
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(460))
    contentHeight: popup.fittedContentHeight(content.implicitHeight, Style.space(860))

    Flickable {
      id: popupScroll
      objectName: "popupScroll"
      anchors.fill: parent
      contentHeight: content.implicitHeight
      clip: true
      boundsBehavior: Flickable.StopAtBounds
      QQC.ScrollBar.vertical: QQC.ScrollBar {}

      Column {
        id: content
        width: parent.width
        spacing: Style.space(10)

        Row {
          width: parent.width
          spacing: Style.space(10)
          PlainText {
            id: titleIcon
            objectName: "titleIcon"
            text: button.text
            color: Commons.Color.accent
            font.pixelSize: Style.font.subtitle
            anchors.verticalCenter: parent.verticalCenter
          }
          PlainText {
            width: parent.width - titleIcon.width - parent.spacing
            text: strings.t("title")
            font.pixelSize: Style.font.subtitle
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
          }
        }
        PlainText {
          width: parent.width
          text: strings.t("disclaimer")
          font.pixelSize: Style.font.caption
          opacity: 0.8
        }
        ButtonGroup {
          objectName: "pageTabs"
          value: root.selectedTab
          foreground: Commons.Color.popups.text
          background: Commons.Color.popups.background
          options: [
            {value: "daily", label: strings.t("tab.daily")},
            {value: "history", label: strings.t("tab.history")},
            {value: "support", label: strings.t("tab.support")}
          ]
          onChanged: function(value) { root.selectedTab = value }
        }
        Image {
          objectName: "artworkPreview"
          width: parent.width
          height: width * 9 / 16
          source: root.previewEntry ? root.localFile(root.previewEntry.thumbnail) : ""
          fillMode: Image.PreserveAspectFit
          asynchronous: true
          visible: root.selectedTab !== "support" && root.previewEntry !== null
        }
        PlainText {
          width: parent.width
          visible: root.selectedTab !== "support"
          text: root.previewEntry
            ? root.previewEntry.title + " / " + root.dateLabel(root.previewEntry.day)
            : strings.t("history.empty")
          font.bold: true
        }
        Row {
          visible: root.selectedTab !== "support"
          spacing: Style.space(8)
          Button {
            text: strings.t("download")
            bordered: true
            visible: root.selectedTab === "daily"
            enabled: !root.busy
            onClicked: root.invoke(["refresh"])
          }
          Button {
            objectName: "applyHistory"
            text: strings.t("apply")
            bordered: true
            visible: root.selectedTab === "history"
            enabled: !root.busy && root.selectedEntry !== null
            onClicked: root.invoke(["apply", root.selectedId])
          }
        }
        PlainText {
          width: parent.width
          visible: root.busy
          text: strings.t("working")
        }
        PlainText {
          width: parent.width
          visible: root.dirty && root.selectedTab === "daily"
          text: strings.t("settings.unsaved")
          font.pixelSize: Style.font.caption
        }
        PlainText {
          width: parent.width
          visible: text !== ""
          text: root.localError || root.snapshot.last_error || ""
          color: Commons.Color.accent
        }
        Column {
          objectName: "dailyPage"
          width: parent.width
          spacing: Style.space(10)
          visible: root.selectedTab === "daily"

          PlainText {
            width: parent.width
            text: root.snapshot.last_success
              ? strings.t("last.updated").arg(root.dateLabel(root.snapshot.last_success))
              : strings.t("last.never")
            font.pixelSize: Style.font.caption
          }
          PlainText {
            objectName: "themeChangesStatus"
            width: parent.width
            text: strings.t(!root.themeChangesEnabled ? "appearance.paused"
              : root.logosActive ? "appearance.active" : "appearance.waiting")
            font.bold: true
          }
          PlainText {
            width: parent.width
            visible: root.needsRestoreChoice
            text: strings.t("restore.missing")
            font.pixelSize: Style.font.caption
          }
          Dropdown {
            objectName: "restoreThemeChoice"
            width: parent.width
            visible: root.needsRestoreChoice
            enabled: !root.busy
            label: strings.t("restore.target")
            value: root.restoreChoice
            options: root.restoreOptions
            onChanged: function(value) { root.restoreChoice = value }
          }
          Button {
            objectName: "restoreUntilUpdate"
            text: strings.t("restore.once")
            bordered: true
            enabled: !root.busy && root.canRestore && (root.logosActive || !root.themeChangesEnabled)
            onClicked: root.invoke(root.restoreArgs("next-update"))
          }
          Button {
            objectName: "pauseThemeChanges"
            text: strings.t("restore.pause")
            bordered: true
            enabled: !root.busy && root.canRestore && (root.logosActive || root.themeChangesEnabled)
            onClicked: root.invoke(root.restoreArgs("resume"))
          }
          Button {
            objectName: "resumeThemeChanges"
            text: strings.t("restore.resume")
            bordered: true
            visible: !root.logosActive || !root.themeChangesEnabled
            enabled: !root.busy
            onClicked: root.invoke(["resume"])
          }
          PlainText {
            width: parent.width
            text: strings.t("restore.note")
            font.pixelSize: Style.font.caption
            opacity: 0.8
          }
          Row {
            width: parent.width
            spacing: Style.space(8)
            ToggleSwitch {
              checked: root.draftEnabled
              busy: root.busy
              onToggled: { root.draftEnabled = !root.draftEnabled; root.dirty = true }
            }
            PlainText {
              anchors.verticalCenter: parent.verticalCenter
              text: strings.t("schedule.enabled")
            }
          }
          PlainText { text: strings.t("schedule.time") }
          TimePicker {
            width: parent.width
            time: root.draftTime
            enabled: !root.busy
            onTimeSelected: function(value) { root.draftTime = value; root.dirty = true }
          }
          Dropdown {
            objectName: "wallpaperFit"
            width: parent.width
            enabled: !root.busy
            label: strings.t("wallpaper.fit")
            value: root.draftWallpaperFit
            options: [
              {value: "fill", label: strings.t("wallpaper.fill")},
              {value: "fit", label: strings.t("wallpaper.contain")}
            ]
            onChanged: function(value) { root.draftWallpaperFit = value; root.dirty = true }
          }
          PlainText {
            width: parent.width
            text: strings.t("wallpaper.note")
            font.pixelSize: Style.font.caption
            opacity: 0.8
          }
          Dropdown {
            width: parent.width
            enabled: !root.busy
            label: strings.t("retention")
            value: root.draftRetention
            options: [
              {value: "week", label: strings.t("retention.week")},
              {value: "month", label: strings.t("retention.month")},
              {value: "two-months", label: strings.t("retention.two")},
              {value: "three-months", label: strings.t("retention.three")}
            ]
            onChanged: function(value) { root.draftRetention = value; root.dirty = true }
          }
          Button {
            text: strings.t("save")
            bordered: true
            enabled: !root.busy && root.dirty && /^([01][0-9]|2[0-3]):[0-5][0-9]$/.test(root.draftTime)
            onClicked: root.invoke(["configure", "--time", root.draftTime, "--retention", root.draftRetention,
              "--enabled", root.draftEnabled ? "true" : "false", "--wallpaper-fit", root.draftWallpaperFit])
          }
          PlainText {
            width: parent.width
            text: strings.t("schedule.note")
            font.pixelSize: Style.font.caption
            opacity: 0.8
          }
        }
        Column {
          objectName: "supportPage"
          width: parent.width
          spacing: Style.space(10)
          visible: root.selectedTab === "support"

          PlainText {
            objectName: "supportVersion"
            width: parent.width
            text: root.pluginVersion
              ? strings.t("support.version").arg(root.pluginVersion)
              : strings.t("support.versionUnavailable")
            font.bold: true
          }
          PlainText {
            width: parent.width
            text: strings.t("support.note")
          }
          Button {
            objectName: "reportBug"
            text: strings.t("support.bug")
            bordered: true
            enabled: root.pluginVersion !== ""
            onClicked: root.openIssue("bug")
          }
          Button {
            objectName: "requestFeature"
            text: strings.t("support.feature")
            bordered: true
            enabled: root.pluginVersion !== ""
            onClicked: root.openIssue("feature")
          }
          Button {
            text: strings.t("support.repository")
            bordered: true
            onClicked: root.openSupportLink(Support.repositoryUrl)
          }
          PlainText {
            width: parent.width
            text: strings.t("support.privacy")
            font.pixelSize: Style.font.caption
            opacity: 0.8
          }
        }
        Column {
          objectName: "historyPage"
          width: parent.width
          spacing: Style.space(10)
          visible: root.selectedTab === "history"

          PlainText {
            text: strings.t("history.title")
            font.bold: true
          }
          ListView {
            id: historyList
            objectName: "historyList"
            width: parent.width
            height: Math.min(contentHeight, Style.space(250))
            clip: true
            spacing: Style.space(4)
            model: root.snapshot.history
            boundsBehavior: Flickable.StopAtBounds
            QQC.ScrollBar.vertical: QQC.ScrollBar {}
            delegate: Rectangle {
              id: entryRow
              required property var modelData
              width: historyList.width
              height: Style.space(66)
              color: root.selectedId === modelData.id
                ? Style.selectedFillFor(Commons.Color.popups.text, Commons.Color.accent) : "transparent"
              activeFocusOnTab: true
              Keys.onReturnPressed: root.selectedId = modelData.id
              Keys.onSpacePressed: root.selectedId = modelData.id

              Row {
                anchors.fill: parent
                anchors.margins: Style.space(5)
                spacing: Style.space(10)
                Image {
                  width: Style.space(88)
                  height: parent.height
                  source: root.localFile(entryRow.modelData.thumbnail)
                  fillMode: Image.PreserveAspectFit
                  asynchronous: true
                }
                Column {
                  width: parent.width - Style.space(110)
                  anchors.verticalCenter: parent.verticalCenter
                  PlainText {
                    width: parent.width
                    text: entryRow.modelData.title
                    elide: Text.ElideRight
                    maximumLineCount: 1
                  }
                  PlainText {
                    width: parent.width
                    text: strings.t((root.snapshot.active_entry || root.snapshot.active) === entryRow.modelData.id
                      ? "history.currentEntry" : "history.entry")
                      .arg(root.dateLabel(entryRow.modelData.day))
                    font.pixelSize: Style.font.caption
                  }
                }
              }
              MouseArea {
                objectName: "historyEntryMouse"
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.selectedId = entryRow.modelData.id
                onDoubleClicked: {
                  root.selectedId = entryRow.modelData.id
                  root.invoke(["apply", entryRow.modelData.id])
                }
              }
            }
          }
          PlainText {
            width: parent.width
            text: strings.t("retention.note")
            font.pixelSize: Style.font.caption
            opacity: 0.8
          }
        }
      }
    }
  }
}

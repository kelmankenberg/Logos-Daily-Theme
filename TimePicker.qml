import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Row {
  id: root

  property string time: "07:00"
  signal timeSelected(string value)

  spacing: Style.space(10)

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // Dropdown owns its selection, so restore both controls when settings reload.
  function syncTime() {
    if (!hours || !minutes) return
    hours.value = root.time.slice(0, 2)
    minutes.value = root.time.slice(3, 5)
  }
  onTimeChanged: syncTime()
  Component.onCompleted: syncTime()

  function choices(count) {
    var result = []
    for (var i = 0; i < count; i++) {
      result.push({
        value: String(i).padStart(2, "0"),
        label: Commons.I18n.formatNumber(i).padStart(2, Commons.I18n.formatNumber(0))
      })
    }
    return result
  }

  Dropdown {
    id: hours
    objectName: "hours"
    width: (root.width - root.spacing) / 2
    label: strings.t("schedule.hour")
    options: root.choices(24)
    onChanged: function(value) { root.timeSelected(value + ":" + root.time.slice(3, 5)) }
  }

  Dropdown {
    id: minutes
    objectName: "minutes"
    width: (root.width - root.spacing) / 2
    label: strings.t("schedule.minute")
    options: root.choices(60)
    onChanged: function(value) { root.timeSelected(root.time.slice(0, 2) + ":" + value) }
  }
}

import QtQuick
import ".." as Plugin
import "UiChecks.js" as Checks

Item {
  id: root
  width: 440
  height: 140

  Plugin.TimePicker {
    id: picker
    width: parent.width
    time: "07:00"
    onTimeSelected: function(value) { time = value }
  }

  function check(condition, message) {
    Checks.check(condition, message)
  }

  function choose(control, index) {
    control.open()
    check(control.popupOpen, "Picker did not open")
    var list = Checks.find(control, function(item) { return typeof item.selectCurrent === "function" })
    check(list !== null, "Choice list was not found")
    list.currentIndex = index
    list.selectCurrent()
    check(!control.popupOpen, "Picker did not close after selection")
  }

  Timer {
    running: true
    interval: 700
    onTriggered: {
      try {
        var hours = picker.children[0]
        var minutes = picker.children[1]
        check(hours.objectName === "hours" && minutes.objectName === "minutes", "Missing picker controls")
        choose(hours, 8)
        check(picker.time === "08:00", "Hour selection did not preserve minutes")
        choose(minutes, 1)
        check(picker.time === "08:01", "Minute selection did not preserve hours")
        picker.time = "19:45"
        check(hours.value === "19" && minutes.value === "45", "Saved time did not reload")
        picker.time = "00:00"
        choose(minutes, 1)
        check(picker.time === "00:01", "Midnight lost zero padding")
        picker.time = "23:58"
        choose(minutes, 59)
        check(picker.time === "23:59", "Last minute could not be selected")
        console.log("QML_CHECKS_PASS")
      } catch (error) {
        console.error("QML_CHECKS_FAIL " + error)
      }
      Qt.quit()
    }
  }
}

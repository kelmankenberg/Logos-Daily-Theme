import QtQuick
import Quickshell

ShellRoot {
  FloatingWindow {
    implicitWidth: 440
    implicitHeight: 140
    Loader {
      anchors.fill: parent
      source: Quickshell.env("LOGOS_QML_TEST")
    }
  }
}

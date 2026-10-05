import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property bool selected: false
    property bool primary: false
    implicitHeight: 42
    implicitWidth: 180
    hoverEnabled: true
    contentItem: Text {
        text: control.text; color: control.primary ? "#080d15" : control.selected ? "#60d9ee" : "#b3c3d4"
        font.pixelSize: 14; verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        radius: 9; color: control.primary ? "#60d9ee" : control.selected || control.hovered ? "#162638" : "transparent"
        border.color: control.activeFocus || control.selected ? "#60d9ee" : "#233549"
        border.width: control.activeFocus ? 2 : 1
        opacity: control.enabled ? 1 : 0.4
    }
}

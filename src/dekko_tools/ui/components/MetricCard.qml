import QtQuick
import QtQuick.Layouts

Rectangle {
    id: card
    property string label: ""
    property string value: "—"
    property string detail: "Waiting for a live reading"
    property real percentage: -1
    property bool reducedMotion: false
    property bool compact: false
    color: "#101b29"
    border.color: "#233549"
    radius: 16
    implicitHeight: compact ? 136 : 172
    ColumnLayout {
        anchors.fill: parent; anchors.margins: card.compact ? 14 : 22; spacing: card.compact ? 8 : 12
        Text { text: card.label; color: "#9bafc5"; font.pixelSize: 12; font.letterSpacing: 1 }
        Text { text: card.value; color: "#edf5ff"; font.pixelSize: card.compact ? 27 : 34; font.weight: Font.Light; Layout.fillWidth: true; elide: Text.ElideRight }
        Text { text: card.detail; color: "#9bafc5"; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight }
        Rectangle {
            Layout.fillWidth: true; height: 3; radius: 2; color: "#233549"
            Rectangle {
                height: 3; radius: 2; color: "#60d9ee"
                width: parent.width * Math.max(0, Math.min(100, card.percentage)) / 100
                Behavior on width { NumberAnimation { duration: card.reducedMotion ? 0 : 200 } }
            }
        }
    }
}

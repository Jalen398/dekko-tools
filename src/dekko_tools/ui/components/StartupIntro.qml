import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: intro
    property bool reducedMotion: false
    anchors.centerIn: parent
    width: parent.width
    height: parent.height
    padding: 0
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: "#080d15" }
    onOpened: deadline.restart()
    onClosed: deadline.stop()
    Timer { id: deadline; interval: 1800; onTriggered: intro.close() }
    ColumnLayout {
        anchors.centerIn: parent
        spacing: 16
        Item {
            Layout.alignment: Qt.AlignHCenter
            implicitWidth: Math.min(180, intro.height * 0.38)
            implicitHeight: implicitWidth
            Image { anchors.fill: parent; source: "../../assets/dekko.svg"; sourceSize.width: 256; sourceSize.height: 256 }
            Item {
                anchors.fill: parent
                Rectangle { width: 5; height: 5; radius: 3; color: "#b5f9ff"; anchors.horizontalCenter: parent.horizontalCenter }
                RotationAnimator on rotation { from: 0; to: 360; duration: 2400; loops: Animation.Infinite; running: intro.opened && !intro.reducedMotion }
            }
        }
        Text { text: "DEKKO TOOLS"; color: "#edf5ff"; font.pixelSize: 24; font.letterSpacing: 4; Layout.alignment: Qt.AlignHCenter }
        Text { text: "INITIALIZING WORKSPACE"; color: "#60d9ee"; font.pixelSize: 10; font.letterSpacing: 2; Layout.alignment: Qt.AlignHCenter }
        ActionButton { text: "Enter workspace"; Layout.alignment: Qt.AlignHCenter; onClicked: intro.close(); Accessible.name: "Skip intro and enter workspace" }
    }
}

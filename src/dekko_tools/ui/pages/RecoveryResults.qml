import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    required property var recovery
    visible: resultList.count > 0
    implicitHeight: 230; color: "#101b29"; radius: 12; border.color: "#233549"
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 12
        Text { text: "LATEST FILE RESULTS"; color: "#60d9ee" }
        ListView {
            id: resultList; objectName: "recoveryFileResults"
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 8
            model: recovery.resultModel
            ScrollBar.vertical: ScrollBar { }
            delegate: Text {
                required property string path
                required property string status
                required property string reason
                required property string sizeText
                width: resultList.width; wrapMode: Text.Wrap; textFormat: Text.PlainText
                color: "#edf5ff"; text: path + "\n" + status + " · " + sizeText + (reason ? " · " + reason : "")
            }
        }
    }
}

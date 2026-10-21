import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
Rectangle {
    required property var messenger
    color: "#101b29"; radius: 12; implicitHeight: 220
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14
        Text { text: "Batch results · submitted does not mean delivered"; Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#9bafc5" }
        ListView {
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true; model: messenger.resultModel
            ScrollBar.vertical: ScrollBar {}
            delegate: Text {
                required property string name; required property string url; required property string status; required property string reason
                width: ListView.view.width; text: name + " · " + status + "\n" + url + "\n" + reason
                textFormat: Text.PlainText; wrapMode: Text.Wrap; color: status === "uncertain" ? "#e9c88c" : "#edf5ff"; padding: 8
            }
        }
    }
}

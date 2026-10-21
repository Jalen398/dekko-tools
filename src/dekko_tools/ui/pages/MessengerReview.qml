import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"
Rectangle {
    required property var messenger
    visible: messenger.reviewVisible
    implicitHeight: visible ? layout.implicitHeight + 32 : 0
    color: "#101b29"; radius: 12; border.color: "#60d9ee"
    ColumnLayout {
        id: layout; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 16; spacing: 12
        Text { text: "REVIEW · " + messenger.reviewCount + " chats"; color: "#60d9ee" }
        ListView {
            Layout.fillWidth: true; Layout.preferredHeight: 180; clip: true; model: messenger.reviewModel
            ScrollBar.vertical: ScrollBar {}
            delegate: Text {
                required property string name; required property string url
                width: ListView.view.width; text: name + "\n" + url; textFormat: Text.PlainText
                wrapMode: Text.Wrap; color: "#edf5ff"; padding: 8
            }
        }
        ScrollView {
            Layout.fillWidth: true; Layout.preferredHeight: 140; clip: true
            TextArea { text: messenger.reviewMessage || "(Image only)"; readOnly: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; color: "#edf5ff" }
        }
        Text { Layout.fillWidth: true; text: messenger.imageName ? "Image: " + messenger.imageName : "No image"; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: "#edf5ff" }
        Text { Layout.fillWidth: true; text: "Check every recipient. Sending cannot be undone here. An uncertain result will stop the batch without retrying."; wrapMode: Text.Wrap; color: "#e9c88c" }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { text: "Send to " + messenger.reviewCount + " chats"; primary: true; enabled: !messenger.busy; onClicked: messenger.confirmSend() }
            ActionButton { text: "Cancel review"; enabled: !messenger.busy; onClicked: messenger.cancelReview() }
        }
    }
}

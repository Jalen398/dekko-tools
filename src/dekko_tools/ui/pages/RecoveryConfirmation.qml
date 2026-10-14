import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

Rectangle {
    id: panel
    required property var recovery
    visible: recovery.state === "CONFIRM"
    implicitHeight: 380; color: "#101b29"; radius: 12; border.color: "#60d9ee"
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 10
        Text { Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#60d9ee"; text: recovery.action === "purge" ? "CONFIRM PERMANENT DELETION" : recovery.action === "move" ? "MOVE EXACT FILES TO RECOVERY" : "RESTORE EXACT FILES" }
        Text {
            Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#e9c88c"
            text: recovery.action === "purge" ? "These files will not go to the Recycle Bin and cannot be restored by Dekko. Deletion is not secure erasure; logical bytes deleted may differ from space reclaimed." : recovery.action === "move" ? "Files remain on this drive and still use storage. You can restore them from Recovery." : "Restore to the original location only. Existing files will never be overwritten."
        }
        Text { Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#edf5ff"; text: recovery.confirmationCount + " files · " + recovery.confirmationBytesText }
        ListView {
            Layout.fillWidth: true; Layout.fillHeight: true; model: recovery.confirmationModel; clip: true
            ScrollBar.vertical: ScrollBar { }
            delegate: Text { required property string path; required property string sizeText; width: ListView.view.width; text: path + " — " + sizeText; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: "#edf5ff"; padding: 5 }
        }
        CheckBox {
            objectName: "purgeAcknowledgment"
            visible: recovery.action === "purge"
            Layout.fillWidth: true
            contentItem: Text { text: parent.text; color: "#edf5ff"; wrapMode: Text.Wrap; leftPadding: 32; verticalAlignment: Text.AlignVCenter }
            text: "I understand these files will be permanently deleted."
            checked: recovery.purgeAcknowledged; palette.windowText: "#edf5ff"
            onClicked: recovery.setPurgeAcknowledged(checked)
        }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { implicitWidth: Math.min(320, parent.width); implicitHeight: 50; contentItem: Text { text: parent.text; color: "#edf5ff"; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } text: recovery.action === "purge" ? "Permanently delete " + recovery.confirmationCount + " files" : recovery.action === "move" ? "Move to Recovery" : "Restore files"; enabled: recovery.action !== "purge" || recovery.purgeAcknowledged; onClicked: recovery.confirm() }
            ActionButton { text: "Cancel"; onClicked: recovery.cancel() }
        }
    }
}

import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: page
    required property var recovery
    spacing: 12
    component Copy: Text {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#9bafc5"; font.pixelSize: 12
    }
    Copy { text: "RECOVERY"; color: "#60d9ee"; font.pixelSize: 20 }
    Copy { text: "Files remain on this drive and still use storage. Restore them to their original location, or separately confirm permanent deletion to reclaim storage." }
    Copy { text: "Supported: your profile’s local fixed NTFS drive. Other drives remain available for inspection." }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Refresh Recovery"; enabled: recovery.state !== "WORKING" && recovery.state !== "CANCELLING" && recovery.state !== "CONFIRM"; onClicked: recovery.refresh() }
        ActionButton { text: "Acknowledge results"; enabled: recovery.state === "READY"; onClicked: recovery.acknowledge() }
        ActionButton { text: "Cancel after current file"; visible: recovery.state === "WORKING" || recovery.state === "CANCELLING"; onClicked: recovery.cancel() }
    }
    TextField { Layout.fillWidth: true; placeholderText: "Search original name or location"; onTextEdited: recovery.setSearch(text); color: "#edf5ff" }
    Copy { text: recovery.notice; color: "#e9c88c" }
    Copy { text: recovery.progressText }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 320; color: "#101b29"; radius: 12
        ListView {
            id: list; objectName: "recoveryResults"
            anchors.fill: parent; anchors.margins: 12; clip: true; spacing: 6
            model: recovery.model
            ScrollBar.vertical: ScrollBar { }
            delegate: RowLayout {
                required property string entryId
                required property string path
                required property string sizeText
                required property string movedAt
                required property string status
                required property bool checked
                width: list.width; spacing: 8
                CheckBox { checked: parent.checked; enabled: status === "stored" && recovery.state === "READY"; onClicked: recovery.setChecked(entryId, checked) }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 3
                    Copy { text: path; color: "#edf5ff" }
                    Copy { text: sizeText + " · " + status + " · Moved " + movedAt }
                }
            }
        }
    }
    Copy { text: recovery.selectedCount + " selected · " + recovery.selectedBytesText; color: "#7ce5ba" }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Restore selected"; enabled: recovery.canRestore; onClicked: recovery.prepareRestore() }
        ActionButton { text: "Review permanent deletion"; enabled: recovery.canPurge; onClicked: recovery.preparePurge() }
    }
    Copy { text: "Uncertain or conflicting entries are retained. Resolve the original-location conflict, then refresh. Dekko never retries an interrupted operation automatically." }
}

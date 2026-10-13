import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"

ColumnLayout {
    id: page
    required property var storage
    required property var apps
    required property var recovery
    spacing: 14
    component Copy: Text {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#9bafc5"; font.pixelSize: 12
    }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Files & Folders"; primary: storage.viewId === "files"; onClicked: storage.setView("files") }
        ActionButton { text: "Apps"; primary: storage.viewId === "apps"; onClicked: storage.setView("apps") }
        ActionButton { text: "Recovery"; primary: storage.viewId === "recovery"; onClicked: storage.setView("recovery") }
    }
    RecoveryConfirmation { Layout.fillWidth: true; recovery: page.recovery }
    RecoveryResults { Layout.fillWidth: true; recovery: page.recovery }
    Recovery { Layout.fillWidth: true; visible: storage.viewId === "recovery"; recovery: page.recovery }
    InstalledApps { Layout.fillWidth: true; visible: storage.viewId === "apps"; apps: page.apps }
    ColumnLayout {
        Layout.fillWidth: true; visible: storage.viewId === "files"; spacing: 14
        FolderDialog { id: picker; title: "Choose storage to inspect"; onAccepted: storage.setFolderRoot(selectedFolder) }
        Copy { text: "Review exact files before moving them to Recovery. Moving files alone does not free space."; color: "#e9c88c" }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { text: "Discover drives"; enabled: !storage.busy && !storage.projectionBusy; onClicked: storage.refreshDrives() }
            ActionButton { text: "Choose folder"; enabled: !storage.busy && !storage.projectionBusy; onClicked: picker.open() }
            ActionButton { text: "Scan storage"; primary: true; enabled: !storage.busy && !storage.projectionBusy && !storage.activeScanOwner; onClicked: storage.startScan() }
            ActionButton { text: "Cancel scan"; visible: storage.busy; onClicked: storage.cancelScan() }
        }
        Flow {
            Layout.fillWidth: true; spacing: 10
            Repeater {
                model: storage.drives
                CheckBox {
                    required property var modelData
                    text: modelData.label + " (" + modelData.kind + ")"; checked: modelData.selected
                    enabled: modelData.ready && !storage.busy && !storage.projectionBusy
                    palette.windowText: "#edf5ff"
                    onClicked: storage.setDriveSelected(modelData.id, checked)
                }
            }
        }
        Copy { text: storage.state + " · " + storage.summary; color: "#edf5ff" }
        Copy { text: storage.notice; color: "#e9c88c" }
        Copy { visible: !!storage.activeScanOwner && !storage.busy; text: "Active operation: " + storage.activeScanOwner + ". Scanning is unavailable until it finishes." }
        Copy { text: "Double-click a folder to browse; uncheck items to keep them. Sizes are logical usage, not guaranteed reclaimable space." }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { text: "Back"; enabled: !storage.busy && !storage.projectionBusy; onClicked: storage.goBack() }
            Repeater { model: storage.breadcrumbs
                ActionButton { required property var modelData; text: modelData.name; enabled: !storage.busy && !storage.projectionBusy; onClicked: storage.openDirectory(modelData.nodeId) }
            }
        }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 350; color: "#101b29"; radius: 14; border.color: "#233549"
            ListView {
                id: files; objectName: "storageResults"
                anchors.fill: parent; anchors.margins: 14; clip: true; spacing: 5
                model: storage.model; currentIndex: -1
                ScrollBar.vertical: ScrollBar { }
                Keys.onReturnPressed: if (currentItem) storage.openDirectory(currentItem.nodeKey)
                Keys.onSpacePressed: if (currentItem && currentItem.canSelect) storage.setChecked(currentItem.nodeKey, currentItem.stateValue !== 2)
                delegate: Rectangle {
                    required property string nodeId
                    required property string name
                    required property string kind
                    required property string sizeText
                    required property bool eligible
                    required property string coverageText
                    required property int checkState
                    required property int index
                    property string nodeKey: nodeId
                    property bool canSelect: eligible
                    property int stateValue: checkState
                    width: files.width; height: 66; radius: 8; color: "#0b1420"
                    border.color: ListView.isCurrentItem ? "#60d9ee" : "#233549"
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8
                        CheckBox {
                            checked: checkState === 2; tristate: true
                            checkState: parent.parent.checkState === 1 ? Qt.PartiallyChecked : parent.parent.checkState === 2 ? Qt.Checked : Qt.Unchecked
                            enabled: eligible && !storage.busy && !storage.projectionBusy
                            nextCheckState: function() { return checkState === Qt.Checked ? Qt.Unchecked : Qt.Checked }
                            onClicked: storage.setChecked(nodeId, checkState === Qt.Checked)
                        }
                        Item {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            ColumnLayout {
                                anchors.fill: parent; spacing: 3
                                Text { text: (kind === "directory" ? "▸  " : "") + name; textFormat: Text.PlainText; color: "#edf5ff"; elide: Text.ElideRight; Layout.fillWidth: true }
                                Text { text: sizeText + " · " + coverageText; color: "#9bafc5"; font.pixelSize: 11 }
                            }
                            MouseArea {
                                anchors.fill: parent; enabled: !storage.busy && !storage.projectionBusy
                                onClicked: { files.currentIndex = index; files.forceActiveFocus(); inspectDelay.restart() }
                                onDoubleClicked: { inspectDelay.stop(); storage.openDirectory(nodeId) }
                            }
                            Timer { id: inspectDelay; interval: 400; onTriggered: storage.inspectNode(nodeId) }
                        }
                    }
                }
            }
        }
        Copy { text: storage.selectedCount + " files selected · " + storage.selectedBytesText; color: "#7ce5ba"; font.pixelSize: 16 }
        Copy { text: storage.selectedDetails.path || "" }
        Copy { text: storage.selectedDetails.protectionReason || ""; color: "#e9c88c" }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { text: "Prepare move to Recovery"; enabled: recovery.canMove; onClicked: recovery.prepareMove() }
            ActionButton { text: "Review selected files"; enabled: !storage.busy && !storage.projectionBusy && storage.selectedCount > 0; onClicked: storage.showReview() }
            ActionButton { text: "Open folder"; enabled: !!storage.selectedDetails.nodeId && !storage.busy && !storage.projectionBusy; onClicked: storage.openSelectedFolder() }
        }
        Rectangle {
            visible: storage.reviewVisible; Layout.fillWidth: true; implicitHeight: 280; color: "#101b29"; radius: 12; border.color: "#60d9ee"
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 14
                Copy { text: "EXACT PREVIEW · No files will be deleted"; color: "#60d9ee" }
                ListView {
                    Layout.fillWidth: true; Layout.fillHeight: true; model: storage.reviewModel; clip: true
                    ScrollBar.vertical: ScrollBar { }
                    delegate: Text { required property string path; required property string exactBytesText; width: ListView.view.width; text: path + " — " + exactBytesText + " bytes"; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: "#edf5ff"; padding: 6 }
                }
                ActionButton { text: "Close preview"; onClicked: storage.closeReview() }
            }
        }
    }
}

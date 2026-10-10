import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"

ColumnLayout {
    id: page
    required property var files
    signal showActiveTool()
    spacing: 20

    function sizeText(bytes) {
        if (bytes >= 1073741824) return (bytes / 1073741824).toFixed(2) + " GiB";
        if (bytes >= 1048576) return (bytes / 1048576).toFixed(2) + " MiB";
        return bytes.toLocaleString() + " bytes";
    }
    FolderDialog {
        id: folderPicker
        title: "Choose a local folder to inspect"
        onAccepted: files.updateDraft("root", selectedFolder.toString())
    }
    component Copy: Text {
        color: "#9bafc5"; font.pixelSize: 13
        wrapMode: Text.Wrap; Layout.fillWidth: true
    }
    component Field: ColumnLayout {
        required property string label
        required property string fieldKey
        property string hint: ""
        Layout.fillWidth: true; spacing: 7
        Copy { text: label; font.pixelSize: 11 }
        TextField {
            Layout.fillWidth: true; implicitWidth: 100; implicitHeight: 40
            enabled: !files.busy; text: files.draft[fieldKey]; placeholderText: hint
            color: "#edf5ff"; placeholderTextColor: "#8095ad"; leftPadding: 12
            Accessible.name: label
            onTextEdited: files.updateDraft(fieldKey, text)
            background: Rectangle { radius: 7; color: "#0b1420"; border.color: parent.activeFocus ? "#60d9ee" : "#233549" }
        }
    }
    ColumnLayout {
        Layout.fillWidth: true; visible: files.scanBlocked
        Copy { text: "Another scan is active: " + (files.activeScanOwner === "duplicates" ? "Duplicate Finder" : "Large Files"); color: "#e9c88c" }
        ActionButton { text: "View active scan"; onClicked: page.showActiveTool() }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: filters.implicitHeight + 40
        radius: 14; color: "#101b29"; border.color: "#233549"
        ColumnLayout {
            id: filters; anchors.left: parent.left; anchors.right: parent.right
            anchors.top: parent.top; anchors.margins: 20; spacing: 16
            Copy { text: "SCAN SCOPE"; color: "#60d9ee"; font.pixelSize: 11; font.letterSpacing: 1.4 }
            Copy { text: files.displayRoot || "Choose a local folder. Scanning starts only when you ask."; color: "#edf5ff" }
            Flow {
                Layout.fillWidth: true; spacing: 10
                ActionButton { text: "Choose folder"; enabled: !files.busy; onClicked: folderPicker.open() }
                ActionButton {
                    text: files.querySummary ? "Scan again" : "Start scan"; primary: true
                    enabled: !files.busy && !files.scanBlocked && files.draft.root.length > 0
                    onClicked: files.startScan()
                }
                ActionButton { text: "Cancel scan"; visible: files.busy; enabled: files.state !== "CANCELLING"; onClicked: files.cancelScan() }
            }
            GridLayout {
                Layout.fillWidth: true; columns: page.width > 850 ? 4 : 2
                columnSpacing: 14; rowSpacing: 14; uniformCellWidths: true
                Field { label: "Minimum size / MiB"; fieldKey: "minimum"; hint: "1" }
                Field { label: "Maximum size / MiB"; fieldKey: "maximum"; hint: "No upper limit" }
                Field { label: "File extensions"; fieldKey: "extensions"; hint: ".mp4, .zip" }
                Field { label: "Subfolder within scope"; fieldKey: "subfolder"; hint: "All folders" }
                Field { label: "Read budget / GiB"; fieldKey: "readBudgetGiB"; hint: "100" }
            }
            Copy { text: "Exact copies: size → SHA-256 → byte verification. Budget includes hashing and comparison. Protected folders, links and cloud placeholders are skipped."; font.pixelSize: 11 }
        }
    }
    ColumnLayout {
        Layout.fillWidth: true; spacing: 9
        Copy { text: files.state; color: files.busy ? "#60d9ee" : "#7ce5ba"; font.pixelSize: 12; font.letterSpacing: 1.3 }
        Copy { text: files.progressText; color: "#edf5ff"; font.pixelSize: 16 }
        Copy { text: files.querySummary; visible: text.length > 0; font.pixelSize: 11 }
        Copy { text: files.notice; visible: text.length > 0; color: "#e9c88c" }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 370
        radius: 14; color: "#101b29"; border.color: "#233549"
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 16; spacing: 12
            Copy { text: "VERIFIED GROUPS  /  EXPAND TO INSPECT COPIES"; font.pixelSize: 10; font.letterSpacing: 1 }
            ListView {
                id: results; objectName: "duplicateResults"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: files.model; spacing: 5; currentIndex: -1
                activeFocusOnTab: true; keyNavigationEnabled: false
                ScrollBar.vertical: ScrollBar { }
                function moveSelection(delta) {
                    currentIndex = Math.max(0, Math.min(count - 1, currentIndex + delta));
                    positionViewAtIndex(currentIndex, ListView.Contain);
                    if (currentItem && currentItem.rowKind === "member") files.selectKey(currentItem.rowKey);
                }
                Keys.onDownPressed: moveSelection(1)
                Keys.onUpPressed: moveSelection(-1)
                Keys.onReturnPressed: { if (currentItem) currentItem.activate(); }
                Keys.onSpacePressed: { if (currentItem) currentItem.activate(); }
                Connections {
                    target: files.model
                    function onModelReset() {
                        results.currentIndex = files.model.indexForKey(files.selectedDetails.key || "");
                    }
                }
                delegate: ItemDelegate {
                    id: fileRow
                    required property int index
                    required property string rowKind
                    required property string rowKey
                    required property string groupId
                    required property bool expanded
                    required property int copyCount
                    required property var redundantBytes
                    required property string path
                    required property string relativePath
                    required property var logicalBytes
                    required property string modifiedText
                    required property string extension
                    width: results.width - 12; height: rowKind === "group" ? 68 : 64
                    function activate() {
                        if (rowKind === "group") files.toggleGroup(groupId);
                        else files.selectKey(rowKey);
                    }
                    Accessible.name: rowKind === "group" ? copyCount + " copies, " + page.sizeText(redundantBytes) + " redundant, " + (expanded ? "expanded" : "collapsed") : path + ", " + modifiedText
                    onClicked: { results.currentIndex = index; activate(); results.forceActiveFocus(); }
                    background: Rectangle {
                        radius: 8; color: fileRow.rowKind === "group" ? "#162a3a" : fileRow.hovered ? "#192d40" : "#0c1623"
                        border.color: files.selectedDetails.key === fileRow.rowKey || (results.activeFocus && results.currentIndex === fileRow.index) ? "#60d9ee" : "#233549"
                    }
                    contentItem: RowLayout {
                        spacing: 12
                        Text { text: fileRow.rowKind === "group" ? (fileRow.expanded ? "▾" : "▸") : "·"; color: "#60d9ee"; font.pixelSize: 22; Layout.preferredWidth: 22 }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 5
                            Text { text: fileRow.rowKind === "group" ? fileRow.copyCount + " exact copies" : fileRow.relativePath; color: "#edf5ff"; font.pixelSize: 14; Layout.fillWidth: true; elide: Text.ElideMiddle }
                            Text { text: fileRow.rowKind === "group" ? page.sizeText(fileRow.logicalBytes) + " each · " + page.sizeText(fileRow.redundantBytes) + " redundant logical data" : fileRow.modifiedText + " · " + (fileRow.extension || "No extension"); color: "#9bafc5"; font.pixelSize: 11; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                    }
                }
                Text {
                    anchors.centerIn: parent; width: parent.width - 40
                    visible: results.count === 0; horizontalAlignment: Text.AlignHCenter
                    text: files.busy ? "Checking your selected folder…" : files.state === "READY TO SCAN" ? "Find exact copies, then inspect each group.\nNo scan has been performed." : "No verified groups to display.\nCheck the scan status above for incomplete work."
                    color: "#9bafc5"; font.pixelSize: 14; wrapMode: Text.Wrap
                }
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: details.implicitHeight + 40
        radius: 14; color: "#101b29"; border.color: "#233549"
        ColumnLayout {
            id: details; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.margins: 20; spacing: 12
            Copy { text: "INSPECTED COPY"; color: "#60d9ee"; font.pixelSize: 11 }
            Copy { text: files.selectedDetails.path || "Expand a group and select a copy to inspect its full path."; color: "#edf5ff"; wrapMode: Text.WrapAnywhere }
            Copy { visible: files.selectedDetails.path !== undefined; text: (files.selectedDetails.sizeText || "") + " · Modified " + (files.selectedDetails.modifiedText || ""); font.pixelSize: 12 }
            Copy { visible: files.selectedDetails.path !== undefined; text: (files.selectedDetails.exactBytes || "0") + " bytes exactly · Verified at scan time. Files may change afterward."; font.pixelSize: 11 }
            ActionButton { text: "Open folder"; enabled: !files.busy && files.selectedDetails.path !== undefined; onClicked: files.openSelectedFolder() }
        }
    }
    Copy { text: "Preview only. File removal is not available in this build."; color: "#7ce5ba" }
}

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
                    onClicked: files.startScan(files.draft.root, files.draft.minimum, files.draft.maximum,
                                              files.draft.extensions, files.draft.subfolder, files.draft.after, files.draft.before)
                }
                ActionButton { text: "Cancel scan"; visible: files.busy; enabled: files.state !== "CANCELLING"; onClicked: files.cancelScan() }
            }
            GridLayout {
                Layout.fillWidth: true; columns: page.width > 850 ? 4 : 2
                columnSpacing: 14; rowSpacing: 14; uniformCellWidths: true
                Field { label: "Minimum size / MiB"; fieldKey: "minimum"; hint: "100" }
                Field { label: "Maximum size / MiB"; fieldKey: "maximum"; hint: "No upper limit" }
                Field { label: "File extensions"; fieldKey: "extensions"; hint: ".mp4, .zip" }
                Field { label: "Subfolder within scope"; fieldKey: "subfolder"; hint: "All folders" }
                Field { label: "Modified on or after"; fieldKey: "after"; hint: "YYYY-MM-DD" }
                Field { label: "Modified on or before"; fieldKey: "before"; hint: "YYYY-MM-DD" }
            }
            Copy { text: "Dates use local time. Blank filters are unbounded. Protected folders, links and cloud placeholders are skipped."; font.pixelSize: 11 }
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
        Layout.fillWidth: true; implicitHeight: 360
        radius: 14; color: "#101b29"; border.color: "#233549"
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 16; spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Copy { text: "FILE / RELATIVE PATH"; font.pixelSize: 10 }
                Text { text: "LOGICAL SIZE"; color: "#9bafc5"; font.pixelSize: 10; Layout.preferredWidth: 115 }
                Text { visible: page.width > 850; text: "MODIFIED / TYPE"; color: "#9bafc5"; font.pixelSize: 10; Layout.preferredWidth: 160 }
            }
            ListView {
                id: results; objectName: "largeFileResults"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: files.model; spacing: 5; currentIndex: -1
                keyNavigationEnabled: true; activeFocusOnTab: true
                ScrollBar.vertical: ScrollBar { }
                onCurrentIndexChanged: files.selectRow(currentIndex)
                delegate: ItemDelegate {
                    id: fileRow
                    required property int index
                    required property string path
                    required property string relativePath
                    required property var logicalBytes
                    required property string modifiedText
                    required property string extension
                    width: results.width - 12; height: 62
                    Accessible.name: path + ", " + page.sizeText(logicalBytes) + ", " + modifiedText
                    onClicked: { results.currentIndex = index; files.selectRow(index); results.forceActiveFocus(); }
                    background: Rectangle {
                        radius: 8; color: fileRow.hovered ? "#192d40" : "#0c1623"
                        border.color: files.selectedDetails.row === fileRow.index ? "#60d9ee" : "#1b2b3e"
                    }
                    contentItem: RowLayout {
                        spacing: 14
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 5
                            Text { text: fileRow.relativePath; color: "#edf5ff"; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideMiddle }
                            Text { visible: page.width <= 850; text: fileRow.modifiedText + " / " + (fileRow.extension || "No extension"); color: "#9bafc5"; font.pixelSize: 10; Layout.fillWidth: true; elide: Text.ElideRight }
                        }
                        Text { text: page.sizeText(fileRow.logicalBytes); color: "#60d9ee"; font.pixelSize: 13; Layout.preferredWidth: 115 }
                        Text { visible: page.width > 850; text: fileRow.modifiedText + "\n" + (fileRow.extension || "No extension"); color: "#9bafc5"; font.pixelSize: 11; Layout.preferredWidth: 160 }
                    }
                }
                Text {
                    anchors.centerIn: parent; width: parent.width - 40
                    visible: results.count === 0; horizontalAlignment: Text.AlignHCenter
                    text: files.busy ? "Inspecting your selected folder…" : files.state === "READY TO SCAN" ? "Your results will appear here.\nNo scan has been performed." : "No matching files to display.\nCheck the scan status above."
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
            Copy { text: "SELECTED FILE"; color: "#60d9ee"; font.pixelSize: 11 }
            Copy { text: files.selectedDetails.path || "Select a result to see its full path."; color: "#edf5ff"; wrapMode: Text.WrapAnywhere }
            Copy { visible: files.selectedDetails.path !== undefined; text: page.sizeText(files.selectedDetails.bytes || 0) + " logical size. This is not a reclaimable-space estimate."; font.pixelSize: 11 }
            ActionButton { text: "Open folder"; enabled: !files.busy && files.selectedDetails.path !== undefined; onClicked: files.openSelectedFolder() }
        }
    }
    Copy { text: "Preview only. File removal is not available in this build."; color: "#7ce5ba" }
}

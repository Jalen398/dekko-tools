import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: page
    required property var apps
    spacing: 14
    component Copy: Text {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#9bafc5"; font.pixelSize: 12
    }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: apps.busy ? "Working…" : "Refresh apps"; enabled: !apps.busy && !apps.uninstallActive; onClicked: apps.refresh() }
        ActionButton { text: "Cancel discovery"; visible: apps.busy && !apps.uninstallActive; onClicked: apps.cancelRefresh() }
    }
    Copy { text: apps.coverageText }
    Copy { text: apps.notice; color: "#e9c88c"; visible: text.length > 0 }
    Copy { text: "Showing previous results — refresh when available."; visible: apps.stale; color: "#e9c88c" }
    TextField {
        Layout.fillWidth: true; placeholderText: "Search apps or publishers"; color: "#edf5ff"
        placeholderTextColor: "#9bafc5"; implicitHeight: 42; leftPadding: 12
        onTextEdited: apps.setSearch(text)
        background: Rectangle { color: "#101b29"; radius: 8; border.color: "#233549" }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 330; color: "#101b29"; radius: 14; border.color: "#233549"
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 14
            Copy { text: "INSTALLED APPS   /   LARGEST FIRST"; color: "#60d9ee"; font.letterSpacing: 1 }
            ListView {
                id: results; objectName: "appsResults"
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 5
                model: apps.model; currentIndex: -1; keyNavigationEnabled: true
                ScrollBar.vertical: ScrollBar { }
                Keys.onReturnPressed: if (currentItem) apps.selectApp(currentItem.appKey)
                delegate: Rectangle {
                    required property string appId
                    required property string name
                    required property string publisher
                    required property string sizeText
                    required property string lastOpenedText
                    required property int index
                    property string appKey: appId
                    width: results.width; height: 82; radius: 8
                    color: apps.selectedDetails.appId === appId ? "#173143" : "#0b1420"
                    border.color: ListView.isCurrentItem ? "#60d9ee" : "#233549"
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 12; spacing: 12
                        Rectangle { width: 32; height: 32; radius: 8; color: "#183647"
                            Text { anchors.centerIn: parent; text: "A"; color: "#60d9ee"; font.pixelSize: 18 }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 3
                            Text { text: name; textFormat: Text.PlainText; color: "#edf5ff"; elide: Text.ElideRight; Layout.fillWidth: true; font.pixelSize: 14 }
                            Text { text: sizeText; color: "#7ce5ba"; font.pixelSize: 11 }
                            Text { text: lastOpenedText; color: "#9bafc5"; font.pixelSize: 11 }
                        }
                    }
                    MouseArea { anchors.fill: parent; onClicked: { results.currentIndex = index; results.forceActiveFocus(); apps.selectApp(appId) } }
                }
            }
        }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: details.implicitHeight + 28
        color: "#101b29"; radius: 12; border.color: "#233549"
        ColumnLayout {
            id: details; anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 14
            Copy { text: apps.selectedDetails.name || "Select an app to inspect"; color: "#edf5ff"; font.pixelSize: 17 }
            Copy { text: (apps.selectedDetails.publisher || "") + "  " + (apps.selectedDetails.scope || "") }
            Copy { text: apps.selectedDetails.exactBytesText ? "Size: " + apps.selectedDetails.exactBytesText + " bytes (estimate when known)" : "" }
            Copy { text: "Version: " + (apps.selectedDetails.version || "Unknown") + " · " + (apps.selectedDetails.source || ""); visible: !!apps.selectedDetails.appId }
            Copy { text: "Installation: " + (apps.selectedDetails.nativeIdentity || "Unknown"); visible: !!apps.selectedDetails.appId }
            Copy { text: apps.selectedDetails.usageDetails || "" }
            ActionButton { text: "Uninstall…"; enabled: !!apps.selectedDetails.actionAvailable && !apps.busy && !apps.uninstallActive; onClicked: apps.requestUninstall() }
        }
    }
    Rectangle {
        visible: !!apps.confirmationDetails.token
        Layout.fillWidth: true; implicitHeight: confirmation.implicitHeight + 28
        color: "#172936"; radius: 12; border.color: "#60d9ee"
        ColumnLayout {
            id: confirmation; anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right; anchors.margins: 14
            Copy { text: "Confirm: " + (apps.confirmationDetails.name || ""); color: "#edf5ff"; font.pixelSize: 16 }
            Copy { text: "Version: " + (apps.confirmationDetails.version || "Unknown") + " · " + (apps.confirmationDetails.scope || "") + " · " + (apps.confirmationDetails.source || "") }
            Copy { text: "Installation: " + (apps.confirmationDetails.nativeIdentity || "Unknown") }
            Copy { text: apps.confirmationDetails.message || "" }
            Flow { Layout.fillWidth: true; spacing: 10
                ActionButton { text: "Open Windows apps"; enabled: !apps.busy; onClicked: apps.confirmUninstall(apps.confirmationDetails.token) }
                ActionButton { text: "Cancel"; enabled: !apps.busy; onClicked: apps.cancelConfirmation() }
            }
        }
    }
    Copy { visible: apps.uninstallActive; text: "Finish or cancel the external uninstaller before continuing scans. Closing Dekko does not close the external uninstaller."; color: "#e9c88c" }
    ActionButton { visible: apps.uninstallActive; enabled: !apps.busy; text: apps.interrupted ? "Installer finished — acknowledge" : "Installer finished / cancelled — verify"; onClicked: apps.interrupted ? apps.acknowledgeInterruptedFlow() : apps.finishUninstall() }
}

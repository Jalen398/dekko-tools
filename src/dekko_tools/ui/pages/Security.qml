import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "../components"

ColumnLayout {
    id: page; objectName: "securityPage"
    required property var security
    spacing: 14
    Component.onCompleted: security.setVisible(true)
    Component.onDestruction: security.setVisible(false)
    component Copy: Text {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#9bafc5"; font.pixelSize: 13
    }
    Copy { text: "Microsoft Defender"; font.pixelSize: 23; color: "#edf5ff" }
    Copy { text: "Protection information reported by Windows. Review detections and scan your PC in Windows Security." }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: security.busy ? "Refreshing…" : "Refresh"; enabled: !security.busy; onClicked: security.refresh() }
        ActionButton { objectName: "securityOpenWindows"; text: "Open Windows Security"; implicitWidth: 210; primary: true; onClicked: security.openWindowsSecurity() }
    }
    Copy { text: (security.stale && security.snapshot.refreshed !== "Unknown" ? "Previous readings · " : "") + security.notice; color: "#e9c88c" }
    Repeater {
        model: [
            {label: "Defender service", value: security.snapshot.service},
            {label: "Antivirus", value: security.snapshot.antivirus},
            {label: "Real-time protection", value: security.snapshot.realtime},
            {label: "Operating mode", value: security.snapshot.mode},
            {label: "Signatures updated", value: security.snapshot.signatures},
            {label: "Last quick scan completed", value: security.snapshot.quick},
            {label: "Last full scan completed", value: security.snapshot.full}
        ]
        delegate: Rectangle {
            required property var modelData
            Layout.fillWidth: true; implicitHeight: row.implicitHeight + 24
            color: "#101b29"; radius: 10
            ColumnLayout {
                id: row; anchors.left: parent.left; anchors.right: parent.right
                anchors.top: parent.top; anchors.margins: 12; spacing: 4
                Copy { text: modelData.label; font.pixelSize: 11 }
                Copy { text: modelData.value || "Unknown"; color: "#edf5ff"; font.pixelSize: 15 }
            }
        }
    }
    Copy { text: "Last refreshed: " + security.snapshot.refreshed }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { objectName: "securityQuickScan"; text: "Quick scan"; enabled: security.canScan; onClicked: security.requestScan("QuickScan") }
        ActionButton { text: "Full scan"; enabled: security.canScan; onClicked: security.requestScan("FullScan") }
    }
    Copy { text: "Direct scans are available only when this build can verify Windows scan monitoring. You can scan now using Open Windows Security."; visible: !security.canScan }
    ColumnLayout {
        visible: !!security.confirmation.token; Layout.fillWidth: true
        Copy { text: "Start " + (security.confirmation.type === "FullScan" ? "full" : "quick") + " scan?"; color: "#edf5ff" }
        Copy { text: "Defender may quarantine or remove detections according to your Windows settings." }
        Copy { visible: security.confirmation.type === "FullScan"; text: "A full scan can take a long time and use disk and CPU resources." }
        Flow {
            Layout.fillWidth: true; spacing: 10
            ActionButton { text: "Start scan"; enabled: security.canScan; onClicked: security.confirmScan(security.confirmation.token) }
            ActionButton { text: "Cancel"; onClicked: security.cancelConfirmation() }
        }
    }
    BusyIndicator { running: security.observation.state === "requesting" || security.observation.state === "observing"; visible: running }
    Copy { text: security.observation.message }
    Copy { visible: security.observation.elapsed > 0; text: "Observed elapsed time: " + security.observation.elapsed + " seconds" }
    Copy { visible: security.observation.state === "finished" || security.observation.state === "stopped"; text: "Reported end: " + security.observation.ended }
}

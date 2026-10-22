import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "components"
import "pages"

ApplicationWindow {
    id: window
    onClosing: function(close) { close.accepted = backend.requestClose(); }
    Connections { target: backend; function onCloseReady() { window.close(); } }
    Dialog {
        id: securityClose; parent: Overlay.overlay; modal: true; title: "Close Dekko Tools?"
        anchors.centerIn: parent; width: Math.min(430, window.width - 24)
        closePolicy: Popup.NoAutoClose
        visible: backend.securityTools.closeNeedsConfirmation
        contentItem: ColumnLayout {
            Text { text: "Windows may continue scanning after Dekko closes. Review the result in Windows Security."; Layout.fillWidth: true; wrapMode: Text.Wrap; color: "#edf5ff" }
            RowLayout {
                ActionButton { text: "Keep open"; onClicked: backend.cancelClose() }
                ActionButton { text: "Close"; onClicked: backend.securityTools.allowClose() }
            }
        }
        background: Rectangle { color: "#101b29"; radius: 12 }
    }
    width: Math.min(1400, Math.max(1, Screen.desktopAvailableWidth - 48))
    height: Math.min(900, Math.max(1, Screen.desktopAvailableHeight - 64))
    minimumWidth: Math.min(640, Math.max(1, Screen.desktopAvailableWidth - 48))
    minimumHeight: Math.min(340, Math.max(1, Screen.desktopAvailableHeight - 64))
    property bool compact: width < 1200 || height < 800
    readonly property bool introVisible: intro.visible
    function showIntro() { if (!backend.reducedMotion) intro.open(); }
    StartupIntro { id: intro; parent: Overlay.overlay; reducedMotion: backend.reducedMotion }
    visible: true; title: "Dekko Tools"
    color: backend.theme === "Deep Blue" ? "#0b1627" : "#080d15"
    font.family: "Segoe UI"
    function number(value, decimals) { return value === null || value === undefined ? "—" : Number(value).toFixed(decimals); }
    function bytes(value) {
        if (value === null || value === undefined) return "—";
        if (value >= 1073741824) return (value / 1073741824).toFixed(1) + " GB";
        if (value >= 1048576) return (value / 1048576).toFixed(1) + " MB";
        return (value / 1024).toFixed(1) + " KB";
    }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: backend.nextSuite() }
    Shortcut { sequence: "Ctrl+K"; onActivated: command.forceActiveFocus() }
    header: Rectangle {
        height: window.compact ? 52 : 68; color: "#0b121d"
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 24; anchors.rightMargin: 24; spacing: 16
            Text { text: window.width < 1000 ? "D /" : "D / DEKKO"; color: "#60d9ee"; font.pixelSize: 21; Layout.preferredWidth: window.width < 1000 ? 44 : 176 }
            Flickable {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true; contentWidth: tabs.implicitWidth
                Row {
                    id: tabs; anchors.verticalCenter: parent.verticalCenter; spacing: 12
                    Repeater {
                        model: backend.suites
                        ActionButton {
                            required property var modelData
                            text: modelData.title; selected: backend.suiteId === modelData.id
                            onClicked: backend.selectSuite(modelData.id)
                            Accessible.role: Accessible.PageTab
                            Accessible.name: modelData.title
                            Keys.onRightPressed: nextItemInFocusChain().forceActiveFocus()
                            Keys.onLeftPressed: nextItemInFocusChain(false).forceActiveFocus()
                        }
                    }
                }
            }
            Text { text: "WORKSPACE / 0.1"; color: "#9bafc5"; font.pixelSize: 11; visible: window.width > 1100 }
        }
    }
    RowLayout {
        anchors.fill: parent; spacing: 0
        Rectangle {
            visible: backend.suiteId === "pc_tools"; Layout.preferredWidth: window.width < 1000 ? 72 : (window.compact ? 172 : 212); Layout.fillHeight: true; color: "#0b121d"
            ScrollView {
              id: sidebarScroll; anchors.fill: parent; clip: true; contentWidth: availableWidth
              ColumnLayout {
                width: sidebarScroll.availableWidth - 24; x: 12; spacing: 12
                Text { text: window.width < 1000 ? "PC" : "PC TOOLS"; color: "#9bafc5"; font.pixelSize: 11; Layout.topMargin: 22; Layout.bottomMargin: 20 }
                Repeater {
                    model: backend.modules
                    ActionButton {
                        required property var modelData
                        text: window.width < 1000 ? modelData.title.substring(0, 2).toUpperCase() : modelData.title; Accessible.name: modelData.title; ToolTip.visible: hovered; ToolTip.text: modelData.title; selected: backend.moduleId === modelData.id; Layout.fillWidth: true
                        onClicked: backend.selectModule(modelData.id)
                    }
                }
                Item { Layout.fillHeight: true }
                Text { visible: window.width >= 1000; text: "LOCAL WORKSPACE"; color: "#9bafc5"; font.pixelSize: 11 }
                Text { visible: window.width >= 1000; text: "Your PC. Your control."; color: "#9bafc5"; font.pixelSize: 12 }
                Text { visible: window.width >= 1000; text: "DEVELOPMENT BUILD"; color: "#60d9ee"; font.pixelSize: 10; Layout.topMargin: 12 }
              }
            }
        }
        ScrollView {
            id: scroll; objectName: "mainContentScroll"; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            contentWidth: availableWidth
            ColumnLayout {
                width: scroll.availableWidth - (window.compact ? 32 : 56); x: window.compact ? 16 : 28; spacing: window.compact ? 14 : 22
                Item { height: 4 }
                TextField {
                    id: command; Layout.fillWidth: true; implicitHeight: 46; placeholderText: "Search a tool or suite…   Ctrl + K"
                    color: "#edf5ff"; placeholderTextColor: "#9bafc5"; leftPadding: 16
                    background: Rectangle { color: "#101b29"; radius: 10; border.color: command.activeFocus ? "#60d9ee" : "#233549" }
                    onAccepted: { if (backend.runCommand(text)) { text = ""; focus = false; } else placeholderText = "No matching tool. Try Network or Settings." }
                }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text { text: backend.suiteId === "pc_tools" && backend.moduleId === "dashboard" ? "Your system, in focus." : backend.pageTitle; color: "#edf5ff"; font.pixelSize: window.compact ? 24 : 30; font.weight: Font.Light; Layout.fillWidth: true; wrapMode: Text.Wrap }
                        Text { text: backend.suiteId === "pc_tools" ? "Performance, storage and protection. Under your control." : "A separate workspace inside Dekko Tools."; color: "#9bafc5"; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    }
                    Item { Layout.fillWidth: true }
                    Text { visible: backend.suiteId === "pc_tools" && window.width >= 1000; text: "●  " + backend.status; color: backend.status === "SYSTEM READY" ? "#7ce5ba" : "#9bafc5"; font.pixelSize: 11 }
                }
                Loader {
                    Layout.fillWidth: true
                    sourceComponent: backend.suiteId === "messenger" ? messengerPage : backend.suiteId !== "pc_tools" ? futureSuite : backend.moduleId === "dashboard" ? dashboard : backend.moduleId === "large_files" ? largeFilesPage : backend.moduleId === "duplicates" ? duplicatesPage : backend.moduleId === "cleaner" ? cleanerPage : backend.moduleId === "security" ? securityPage : backend.moduleId === "network" ? networkPage : backend.moduleId === "settings" ? settingsPage : upcomingTool
                }
                Text { text: "DEKKO TOOLS  /  LIVE LOCAL READINGS  /  NO AUTOMATIC FILE CHANGES"; color: "#9bafc5"; font.pixelSize: 10; Layout.topMargin: 8; Layout.bottomMargin: 22; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
        }
    }
    component Panel: Rectangle {
        color: "#101b29"; border.color: "#233549"; radius: 16
    }
    Component {
        id: duplicatesPage
        Duplicates { files: backend.duplicateTools; onShowActiveTool: backend.selectModule(backend.duplicateTools.activeScanOwner) }
    }
    Component {
        id: largeFilesPage
        LargeFiles { files: backend.fileTools; onShowActiveTool: backend.selectModule(backend.fileTools.activeScanOwner) }
    }
    Component {
        id: cleanerPage
        StorageCleaner { storage: backend.storageTools; apps: backend.appsTools; recovery: backend.recoveryTools }
    }
    component NetworkPanel: Panel {
        implicitHeight: 270
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 22; spacing: 16
            Text { text: "Network activity"; color: "#edf5ff"; font.pixelSize: 21 }
            Text { text: "LAST 60 SAMPLES   /   TOTAL ACROSS ADAPTERS"; color: "#9bafc5"; font.pixelSize: 10 }
            NetworkGraph { Layout.fillWidth: true; Layout.fillHeight: true; samples: backend.history }
            Text { text: "↓ " + window.bytes(backend.metrics.download) + "/s       ↑ " + window.bytes(backend.metrics.upload) + "/s"; color: "#60d9ee"; font.pixelSize: 13 }
        }
    }
    Component {
        id: dashboard
        ColumnLayout {
            spacing: 22
            GridLayout {
                Layout.fillWidth: true; columns: parent.width > 740 ? 4 : (parent.width > 360 ? 2 : 1); columnSpacing: 16; rowSpacing: 16
                MetricCard { compact: window.compact; Layout.fillWidth: true; label: "CPU LOAD"; value: window.number(backend.metrics.cpu, 0) + "%"; detail: backend.systemInfo.cores + " logical processors"; percentage: backend.metrics.cpu === undefined || backend.metrics.cpu === null ? -1 : backend.metrics.cpu; reducedMotion: backend.reducedMotion }
                MetricCard { compact: window.compact; Layout.fillWidth: true; label: "MEMORY"; value: window.bytes(backend.metrics.memory_used); detail: window.bytes(backend.metrics.memory_total) + " physical memory"; percentage: backend.metrics.memory_percent === undefined ? -1 : backend.metrics.memory_percent; reducedMotion: backend.reducedMotion }
                MetricCard { compact: window.compact; Layout.fillWidth: true; label: "SYSTEM DRIVE"; value: window.number(backend.metrics.disk_percent, 0) + "%"; detail: window.bytes(backend.metrics.disk_free) + " available"; percentage: backend.metrics.disk_percent === undefined ? -1 : backend.metrics.disk_percent; reducedMotion: backend.reducedMotion }
                MetricCard { compact: window.compact; Layout.fillWidth: true; label: "DOWNLOAD"; value: window.bytes(backend.metrics.download) + "/s"; detail: "Upload  " + window.bytes(backend.metrics.upload) + "/s"; reducedMotion: backend.reducedMotion }
            }
            GridLayout {
                columns: parent.width > 820 ? 2 : 1; columnSpacing: 22; rowSpacing: 22; Layout.fillWidth: true
                NetworkPanel { Layout.fillWidth: true; Layout.preferredWidth: 650 }
                Panel {
                    Layout.fillWidth: true; Layout.preferredWidth: 350; implicitHeight: 270
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 22; spacing: 16
                        Text { text: "Protection overview"; color: "#edf5ff"; font.pixelSize: 21 }
                        Text { text: "Defender not connected yet"; color: "#9bafc5"; font.pixelSize: 17; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Text { text: "Security integration is a separate milestone. No protection status is inferred from this dashboard."; color: "#9bafc5"; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Item { Layout.fillHeight: true }
                        ActionButton { text: "Open Security"; Layout.fillWidth: true; onClicked: backend.selectModule("security") }
                    }
                }
                Panel {
                    Layout.fillWidth: true; implicitHeight: 190
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 22; spacing: 12
                        Text { text: "System information"; color: "#edf5ff"; font.pixelSize: 21 }
                        Text { text: backend.systemInfo.os + " / " + backend.systemInfo.architecture; color: "#9bafc5"; font.pixelSize: 13 }
                        Text { text: backend.systemInfo.processor; color: "#9bafc5"; font.pixelSize: 13; Layout.fillWidth: true; elide: Text.ElideRight }
                        Text { text: "Uptime  " + window.number(backend.metrics.uptime === undefined || backend.metrics.uptime === null ? null : backend.metrics.uptime / 3600, 1) + " hours"; color: "#9bafc5"; font.pixelSize: 13 }
                    }
                }
                Panel {
                    Layout.fillWidth: true; implicitHeight: 190
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 22; spacing: 12
                        Text { text: "Recent activity"; color: "#edf5ff"; font.pixelSize: 21 }
                        Repeater {
                            model: backend.activity.slice(0, 3)
                            Text { required property var modelData; text: modelData.time + "   " + modelData.message; color: "#9bafc5"; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.Wrap }
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
            }
        }
    }
    Component {
        id: securityPage
        Security { security: backend.securityTools }
    }
    Component {
        id: networkPage
        ColumnLayout {
            spacing: 22
            NetworkPanel { Layout.fillWidth: true; implicitHeight: 320 }
            Text { text: "Network adapters"; color: "#edf5ff"; font.pixelSize: 22 }
            Repeater {
                model: backend.adapters
                Text { required property var modelData; text: modelData.name + "  /  " + (modelData.connected ? "Connected" : "Disconnected") + "  /  " + modelData.speed + " Mbps link"; color: "#9bafc5"; font.pixelSize: 14; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
            Text { text: "Ping, packet-loss probes and persisted connection history are planned. This version makes no external monitoring requests."; color: "#9bafc5"; font.pixelSize: 13; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
    }
    Component {
        id: settingsPage
        Panel {
            implicitHeight: 350
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 24; spacing: 18
                Text { text: "Appearance"; color: "#edf5ff"; font.pixelSize: 22 }
                CheckBox { id: motion; text: "Reduce animations"; checked: backend.reducedMotion; palette.windowText: "#edf5ff" }
                ComboBox { id: theme; model: ["Midnight", "Deep Blue"]; currentIndex: backend.theme === "Deep Blue" ? 1 : 0; Layout.preferredWidth: 240 }
                ActionButton { text: "Save preferences"; primary: true; onClicked: backend.savePreferences(motion.checked, theme.currentText) }
                Text { text: backend.notice; color: "#7ce5ba"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                Text { text: "Startup registration, exclusions and scan defaults will be enabled with their corresponding services."; color: "#9bafc5"; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 13 }
                Item { Layout.fillHeight: true }
            }
        }
    }
    Component {
        id: messengerPage
        Messenger { messenger: backend.messengerTools }
    }
    Component {
        id: futureSuite
        Panel {
            implicitHeight: 280
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 30; spacing: 20
                Text { text: "WORKSPACE RESERVED"; color: "#60d9ee"; font.pixelSize: 12 }
                Text { text: backend.pageTitle; color: "#edf5ff"; font.pixelSize: 30 }
                Text { text: backend.suiteId === "messenger" ? "Your existing Messenger Sender will be integrated here later. It has not been rebuilt." : "A dedicated home for future Minecraft utilities."; color: "#9bafc5"; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 15 }
                Text { text: "PC Tools keeps its own navigation and continues collecting readings when you switch suites."; color: "#9bafc5"; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 13 }
                Item { Layout.fillHeight: true }
            }
        }
    }
    Component {
        id: upcomingTool
        Panel {
            implicitHeight: 280
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 30; spacing: 20
                Text { text: "NEXT DEVELOPMENT MILESTONE"; color: "#60d9ee"; font.pixelSize: 12 }
                Text { text: backend.pageTitle; color: "#edf5ff"; font.pixelSize: 26 }
                Text { text: backend.moduleId === "security" ? "Microsoft Defender integration will provide real protection status and supported scan actions. This version does not assess or change your security protection." : "This tool is not implemented yet. File scanning, protected-path checks, review and explicit confirmation will be tested before removal actions are enabled."; color: "#9bafc5"; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 15 }
                Text { text: "No scan or deletion has been performed."; color: "#7ce5ba"; font.pixelSize: 13 }
                Item { Layout.fillHeight: true }
            }
        }
    }
}

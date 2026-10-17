import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"

ColumnLayout {
    id: page
    required property var messenger
    spacing: 14
    component Copy: Text {
        Layout.fillWidth: true; wrapMode: Text.Wrap; textFormat: Text.PlainText
        color: "#9bafc5"; font.pixelSize: 13
    }
    Copy { text: "Send your message separately to selected chats. Review every recipient before sending." }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Open Messenger"; enabled: !messenger.busy; onClicked: messenger.openMessenger() }
        ActionButton { text: "Load up to 30 chats"; enabled: !messenger.busy; onClicked: messenger.loadChats() }
        ActionButton { text: "Add current chat"; enabled: !messenger.busy; onClicked: messenger.addCurrentChat() }
        ActionButton { text: "Stop"; visible: messenger.busy; onClicked: messenger.cancel() }
    }
    Copy { text: messenger.state + " · " + messenger.notice; color: "#e9c88c" }
    TextField {
        Layout.fillWidth: true; placeholderText: "Search chats or conversation URLs"
        color: "#edf5ff"; onTextChanged: messenger.setSearch(text)
        background: Rectangle { color: "#101b29"; radius: 8; border.color: "#233549" }
    }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Select visible"; enabled: !messenger.busy; onClicked: messenger.selectVisible(true) }
        ActionButton { text: "Clear visible"; enabled: !messenger.busy; onClicked: messenger.selectVisible(false) }
    }
    Copy { text: messenger.selectedCount + " selected, including any hidden by search. Chats may include individuals; group membership is not verified." }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: 260; color: "#101b29"; radius: 12
        ListView {
            objectName: "messengerResults"; anchors.fill: parent; anchors.margins: 10
            clip: true; model: messenger.chatModel; spacing: 5
            ScrollBar.vertical: ScrollBar {}
            delegate: RowLayout {
                required property string key
                required property string name
                required property string url
                required property bool checked
                width: ListView.view.width; height: 66
                CheckBox { checked: parent.checked; enabled: !messenger.busy; onClicked: messenger.setChecked(key, checked) }
                ColumnLayout {
                    Layout.fillWidth: true
                    Copy { text: name; color: "#edf5ff"; elide: Text.ElideRight; maximumLineCount: 1 }
                    Copy { text: url; font.pixelSize: 11; elide: Text.ElideMiddle; maximumLineCount: 1 }
                }
            }
        }
    }
    TextArea {
        objectName: "messengerMessage"; Layout.fillWidth: true; implicitHeight: 120
        placeholderText: "Write your message (optional when sending an image)"; wrapMode: TextEdit.Wrap
        text: messenger.message; textFormat: TextEdit.PlainText; color: "#edf5ff"; enabled: !messenger.busy
        onTextChanged: if (text !== messenger.message) messenger.setMessage(text)
        background: Rectangle { color: "#101b29"; radius: 8; border.color: "#233549" }
    }
    FileDialog {
        id: imagePicker; title: "Choose one image"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.gif)"]
        onAccepted: messenger.setImage(selectedFile)
    }
    Flow {
        Layout.fillWidth: true; spacing: 10
        ActionButton { text: "Choose image"; enabled: !messenger.busy; onClicked: imagePicker.open() }
        ActionButton { text: "Clear image"; enabled: !messenger.busy && !!messenger.imageName; onClicked: messenger.clearImage() }
        ActionButton { text: "Review recipients and content"; primary: true; enabled: !messenger.busy && messenger.selectedCount > 0; onClicked: messenger.prepareReview() }
    }
    Copy { text: messenger.imageName || "No image selected · up to 20 MiB / 40 megapixels" }
    Image { visible: !!messenger.imagePreview; source: messenger.imagePreview; Layout.fillWidth: true; Layout.preferredHeight: visible ? 160 : 0; fillMode: Image.PreserveAspectFit; sourceSize.width: 800; sourceSize.height: 800 }
    MessengerReview { Layout.fillWidth: true; messenger: page.messenger }
    MessengerResults { Layout.fillWidth: true; messenger: page.messenger }
}

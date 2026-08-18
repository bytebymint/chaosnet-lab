import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    id: root
    ColumnLayout {
        anchors.fill: parent; spacing: 14
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout { Layout.fillWidth: true; spacing: 4; Text { text: "DOWNSTREAM DEVICES"; color: Theme.text; font.pixelSize: 26; font.weight: Font.DemiBold } Text { text: lab.onlineDeviceCount + " online · " + lab.excludedDeviceCount + " excluded · " + (lab.isDemoMode ? "synthetic Demo inventory" : "configured Windows address inventory"); color: Theme.textSecondary; font.pixelSize: 12 } }
            Button { text: "MANAGE GROUPS"; Accessible.name: "Manage saved device groups"; onClicked: groupPopup.open(); contentItem: Text { text: parent.text; color: Theme.textSecondary; font.pixelSize: 9; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { radius: 8; color: "#142630"; border.width: 1; border.color: Theme.borderBright } }
            TextField { id: search; Layout.preferredWidth: 260; placeholderText: "Search devices…"; color: Theme.text; Accessible.name: "Search devices"; background: Rectangle { radius: 9; color: "#10212C"; border.width: 1; border.color: search.activeFocus ? Theme.accent : Theme.border } }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 14
            GlassCard {
                Layout.fillWidth: true; Layout.fillHeight: true
                ColumnLayout {
                    anchors { fill: parent; margins: 12 } spacing: 6
                    RowLayout { Layout.fillWidth: true; Layout.preferredHeight: 32; Text { text: "DEVICE"; color: Theme.textMuted; font.pixelSize: 9; Layout.fillWidth: true } Text { text: "HEALTH"; color: Theme.textMuted; font.pixelSize: 9; Layout.preferredWidth: 64 } Text { text: "TRAFFIC"; color: Theme.textMuted; font.pixelSize: 9; Layout.preferredWidth: 90 } Text { text: "POLICY"; color: Theme.textMuted; font.pixelSize: 9; Layout.preferredWidth: 84 } }
                    ListView {
                        id: list
                        Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 5
                        model: lab.devices.filter(function(item){ return item.name.toLowerCase().indexOf(search.text.toLowerCase()) >= 0 || item.ip.indexOf(search.text) >= 0 })
                        delegate: Rectangle {
                            required property var modelData
                            width: ListView.view.width; height: 66; radius: 10
                            color: lab.selectedDevice.id === modelData.id ? Theme.accentWash : hover.hovered ? "#172B39" : "#0D1C27"
                            border.width: 1; border.color: lab.selectedDevice.id === modelData.id ? Theme.accent : Theme.border
                            HoverHandler { id: hover }
                            RowLayout {
                                anchors { fill: parent; margins: 11 } spacing: 11
                                Rectangle { width: 36; height: 36; radius: 10; color: "#172C38"; LineIcon { anchors.centerIn: parent; name: "devices"; stroke: Theme.textSecondary; width: 19; height: 19 } }
                                ColumnLayout { Layout.fillWidth: true; spacing: 3; Text { text: modelData.name; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold } Text { text: modelData.ip + " · " + modelData.status; color: Theme.textMuted; font.pixelSize: 9 } }
                                ColumnLayout { Layout.preferredWidth: 64; spacing: 2; Text { text: modelData.health; color: modelData.health < 70 ? Theme.warning : Theme.success; font.pixelSize: 15; font.family: "Consolas" } Text { text: modelData.healthState; color: Theme.textMuted; font.pixelSize: 7; elide: Text.ElideRight; Layout.fillWidth: true } }
                                Text { text: modelData.trafficText; color: Theme.textSecondary; font.pixelSize: 10; Layout.preferredWidth: 90 }
                                Button { Layout.preferredWidth: 84; text: modelData.excluded ? "INCLUDE" : "EXCLUDE"; Accessible.name: (modelData.excluded ? "Include " : "Exclude ") + modelData.name; onClicked: lab.toggleDeviceExclusion(modelData.id); contentItem: Text { text: parent.text; color: modelData.excluded ? Theme.success : Theme.textSecondary; font.pixelSize: 8; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter } background: Rectangle { radius: 7; color: "#142630"; border.width: 1; border.color: modelData.excluded ? Theme.success : Theme.borderBright } }
                            }
                            MouseArea { anchors { left: parent.left; right: parent.right; top: parent.top; bottom: parent.bottom; rightMargin: 95 } cursorShape: Qt.PointingHandCursor; onClicked: lab.selectDevice(modelData.id) }
                        }
                    }
                }
            }
            GlassCard {
                Layout.preferredWidth: Math.min(370, root.width * .34); Layout.fillHeight: true; highlighted: true
                ColumnLayout {
                    anchors { fill: parent; margins: 22 } spacing: 13
                    RowLayout { Layout.fillWidth: true; ColumnLayout { Layout.fillWidth: true; Text { text: lab.selectedDevice.name || "SELECT DEVICE"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold } Text { text: (lab.selectedDevice.ip || "Unknown") + " · " + (lab.selectedDevice.status || "Unknown"); color: Theme.textMuted; font.pixelSize: 10 } } StatusPill { text: lab.selectedDevice.healthState || "UNKNOWN"; tone: (lab.selectedDevice.health || 100) < 70 ? Theme.warning : Theme.success } }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                    GridLayout { Layout.fillWidth: true; columns: 2; rowSpacing: 12; columnSpacing: 12
                        MetricCard { Layout.fillWidth: true; label: "HEALTH"; value: (lab.selectedDevice.health || 0) + " / 100"; detail: lab.selectedDevice.recoveryState || "NORMAL" }
                        MetricCard { Layout.fillWidth: true; label: "LATENCY"; value: (lab.selectedDevice.latency || 0).toFixed(1) + " ms"; detail: "Baseline " + (lab.selectedDevice.baselineLatency || 0).toFixed(1) + " ms" }
                        MetricCard { Layout.fillWidth: true; label: "LOSS"; value: (lab.selectedDevice.loss || 0).toFixed(1) + "%"; detail: (lab.selectedDevice.failures || 0) + " observed failures" }
                        MetricCard { Layout.fillWidth: true; label: "TRAFFIC"; value: (lab.selectedDevice.traffic || 0).toFixed(1) + " Mbps"; detail: (lab.selectedDevice.connections || 0) + " connections" }
                    }
                    Text { text: "OBSERVED IMPACT"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .9 }
                    Text { text: lab.selectedDevice.observedImpact || "Unavailable"; color: Theme.textSecondary; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    Text { text: "Detected identity remains separate from any user label. Unknown vendor and MAC fields are not invented."; color: Theme.textMuted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    RowLayout { Layout.fillWidth: true; TextField { id: deviceLabel; Layout.fillWidth: true; placeholderText: "User label (optional)"; color: Theme.text; Accessible.name: "User-defined device label"; background: Rectangle { radius: 8; color: "#10212C"; border.width: 1; border.color: deviceLabel.activeFocus ? Theme.accent : Theme.border } } Button { text: "SAVE"; onClicked: { lab.renameDevice(lab.selectedDevice.id, deviceLabel.text); deviceLabel.text = "" } } }
                    Item { Layout.fillHeight: true }
                    PrimaryButton { Layout.fillWidth: true; text: "TARGET THIS DEVICE"; quiet: true; onClicked: { lab.selectScope("device"); lab.navigate("experiment") } }
                }
            }
        }
    }
    Popup {
        id: groupPopup
        width: 390; height: 390; modal: true; anchors.centerIn: Overlay.overlay
        background: Rectangle { radius: 16; color: "#0D1C27"; border.width: 1; border.color: Theme.borderBright }
        contentItem: ColumnLayout {
            spacing: 12
            Text { text: "SAVED DEVICE GROUPS"; color: Theme.text; font.pixelSize: 18; font.weight: Font.DemiBold }
            Text { text: "Create, rename, remove, and edit membership without changing detected identity."; color: Theme.textMuted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout { Layout.fillWidth: true; TextField { id: newGroupName; Layout.fillWidth: true; placeholderText: "New group name"; color: Theme.text } Button { text: "CREATE"; onClicked: { lab.createDeviceGroup(newGroupName.text); newGroupName.text = "" } } }
            ComboBox { id: groupChoice; Layout.fillWidth: true; model: lab.deviceGroups; textRole: "name"; onActivated: lab.selectGroup(model[index].id) }
            RowLayout { Layout.fillWidth: true; TextField { id: renameGroup; Layout.fillWidth: true; placeholderText: "Rename selected group"; color: Theme.text } Button { text: "RENAME"; enabled: groupChoice.currentIndex >= 0; onClicked: { lab.renameDeviceGroup(groupChoice.model[groupChoice.currentIndex].id, renameGroup.text); renameGroup.text = "" } } }
            Button { Layout.fillWidth: true; enabled: groupChoice.currentIndex >= 0 && !!lab.selectedDevice.id; property bool member: enabled && groupChoice.model[groupChoice.currentIndex].deviceIds.indexOf(lab.selectedDevice.id) >= 0; text: member ? "REMOVE SELECTED DEVICE FROM GROUP" : "ADD SELECTED DEVICE TO GROUP"; onClicked: lab.setDeviceGroupMembership(groupChoice.model[groupChoice.currentIndex].id, lab.selectedDevice.id, !member) }
            Item { Layout.fillHeight: true }
            RowLayout { Layout.fillWidth: true; Button { text: "DELETE GROUP"; enabled: groupChoice.currentIndex >= 0; onClicked: lab.deleteDeviceGroup(groupChoice.model[groupChoice.currentIndex].id) } Item { Layout.fillWidth: true } Button { text: "DONE"; onClicked: groupPopup.close() } }
        }
    }
}

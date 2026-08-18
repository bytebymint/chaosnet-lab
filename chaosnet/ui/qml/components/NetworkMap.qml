import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Item {
    id: root
    property bool interactive: true
    property int nodeLimit: 14
    implicitHeight: 330

    ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 148; Layout.preferredHeight: 34
            radius: 17; color: "#142734"; border.width: 1; border.color: Theme.borderBright
            RowLayout { anchors.centerIn: parent; spacing: 8; Rectangle { width: 7; height: 7; radius: 4; color: Theme.success } Text { text: "INTERNET  HEALTHY"; color: Theme.textSecondary; font.pixelSize: 9; font.weight: Font.DemiBold } }
        }
        Rectangle { Layout.alignment: Qt.AlignHCenter; width: 1; height: 18; color: Theme.borderBright }
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 220; Layout.preferredHeight: 62
            radius: 16; color: lab.isChaosActive ? Theme.dangerWash : Theme.accentWash
            border.width: 1; border.color: lab.isChaosActive ? Theme.danger : Theme.accent
            Behavior on color { ColorAnimation { duration: lab.reducedMotion ? 0 : Theme.medium } }
            RowLayout {
                anchors { fill: parent; margins: 12 } spacing: 12
                Rectangle { width: 36; height: 36; radius: 11; color: "#182D3A"; LineIcon { anchors.centerIn: parent; name: "network"; stroke: lab.isChaosActive ? Theme.danger : Theme.accent; width: 21; height: 21 } }
                ColumnLayout { Layout.fillWidth: true; spacing: 2; Text { text: "CHAOSNET GATEWAY"; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold } Text { text: lab.isChaosActive ? lab.stateLabel : "CONTROLLED PATH"; color: lab.isChaosActive ? Theme.danger : Theme.textMuted; font.pixelSize: 9 } }
                Text { text: lab.networkHealth; color: lab.networkHealth < 70 ? Theme.danger : lab.networkHealth < 90 ? Theme.warning : Theme.success; font.pixelSize: 20; font.family: "Consolas"; font.weight: Font.DemiBold }
            }
        }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: 20
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: Math.min(parent.width * .78, 760); height: 1; y: 8; color: Theme.borderBright }
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; width: 1; height: 9; color: Theme.borderBright }
        }
        GridView {
            id: deviceGrid
            Layout.fillWidth: true; Layout.fillHeight: true
            model: lab.devices.slice(0, root.nodeLimit)
            cellWidth: Math.max(138, width / Math.max(4, Math.floor(width / 145)))
            cellHeight: 78
            interactive: false
            clip: true
            delegate: Item {
                required property var modelData
                width: deviceGrid.cellWidth; height: deviceGrid.cellHeight
                Rectangle {
                    anchors { fill: parent; margins: 5 }
                    radius: 11
                    color: modelData.excluded ? "#10202A" : modelData.health < 40 ? "#2A1820" : modelData.health < 70 ? "#29251C" : "#11242D"
                    border.width: modelData.affected || modelData.excluded ? 1 : 0
                    border.color: modelData.excluded ? Theme.textMuted : modelData.health < 40 ? Theme.danger : modelData.health < 70 ? Theme.warning : Theme.accent
                    opacity: modelData.excluded ? .60 : 1
                    Behavior on color { ColorAnimation { duration: lab.reducedMotion ? 0 : Theme.medium } }
                    HoverHandler { id: nodeHover }
                    ToolTip.visible: nodeHover.hovered
                    ToolTip.text: modelData.ip + "  ·  " + modelData.latency.toFixed(1) + " ms  ·  " + modelData.loss.toFixed(1) + "% loss  ·  " + modelData.traffic.toFixed(1) + " Mbps"
                    RowLayout {
                        anchors { fill: parent; margins: 10 } spacing: 9
                        Rectangle { width: 28; height: 28; radius: 9; color: "#172C38"; LineIcon { anchors.centerIn: parent; name: "devices"; stroke: modelData.health < 40 ? Theme.danger : modelData.health < 70 ? Theme.warning : Theme.textSecondary; width: 16; height: 16 } }
                        ColumnLayout { Layout.fillWidth: true; spacing: 2; Text { text: modelData.name; color: Theme.text; font.pixelSize: 10; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true } Text { text: modelData.excluded ? "EXCLUDED" : modelData.recoveryState; color: modelData.excluded ? Theme.textMuted : modelData.recoveryState === "RECOVERED" ? Theme.success : modelData.recoveryState === "IMPAIRED" ? Theme.danger : Theme.textMuted; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true } }
                        Text { text: modelData.health >= 0 ? modelData.health : "—"; color: modelData.health < 40 ? Theme.danger : modelData.health < 70 ? Theme.warning : Theme.success; font.pixelSize: 16; font.family: "Consolas"; font.weight: Font.DemiBold }
                    }
                    MouseArea { enabled: root.interactive; anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { lab.selectDevice(modelData.id); lab.navigate("devices") } }
                }
            }
        }
        Text { Layout.alignment: Qt.AlignHCenter; text: lab.isDemoMode ? "Representational flow · nodes are synthetic Demo Data, not packet capture" : "Configured topology · metrics come from real forwarded packets; nodes are explicit address mappings"; color: Theme.textMuted; font.pixelSize: 9 }
    }
}

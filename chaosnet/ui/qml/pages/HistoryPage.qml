import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    ColumnLayout {
        anchors.fill: parent; spacing: 18
        RowLayout { Layout.fillWidth: true; Text { text: "EXPERIMENT HISTORY"; color: Theme.text; font.pixelSize: 26; font.weight: Font.DemiBold; Layout.fillWidth: true } PrimaryButton { text: "REPLAY LAST"; quiet: true; enabled: lab.historyItems.length > 0; onClicked: lab.replayLast() } }
        Text { text: "Completed local records. Demo runs remain visibly identified in every export."; color: Theme.textSecondary; font.pixelSize: 13 }
        GlassCard {
            Layout.fillWidth: true; Layout.fillHeight: true
            ListView {
                anchors { fill: parent; margins: 12 }
                model: lab.historyItems; spacing: 8; clip: true
                delegate: Rectangle {
                    required property var modelData
                    width: ListView.view.width; height: 72; radius: 10; color: hover.hovered ? "#172B39" : "#0D1C27"; border.width: 1; border.color: hover.hovered ? Theme.borderBright : Theme.border
                    HoverHandler { id: hover }
                    RowLayout {
                        anchors { fill: parent; margins: 14 } spacing: 16
                        ColumnLayout { Layout.preferredWidth: 118; spacing: 3; Text { text: modelData.id; color: Theme.textMuted; font.pixelSize: 9; font.family: "Consolas" } Text { text: modelData.scopeLabel; color: modelData.scope === "entire_network" ? Theme.accent : Theme.textSecondary; font.pixelSize: 9; font.weight: Font.DemiBold } }
                        ColumnLayout { Layout.fillWidth: true; spacing: 4; Text { text: modelData.profile; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold } Text { text: modelData.devices + " devices  ·  " + modelData.date + "  ·  " + modelData.duration; color: Theme.textMuted; font.pixelSize: 10 } }
                        StatusPill { visible: modelData.demo; text: "DEMO"; tone: Theme.accent }
                        Text { text: modelData.score; color: Theme.success; font.pixelSize: 23; font.family: "Consolas"; font.weight: Font.DemiBold }
                        Text { text: "/ 100"; color: Theme.textMuted; font.pixelSize: 10 }
                    }
                }
                Text { anchors.centerIn: parent; visible: parent.count === 0; text: "No completed experiments yet\nRun a safe demo to create the first record."; color: Theme.textMuted; font.pixelSize: 12; horizontalAlignment: Text.AlignHCenter; lineHeight: 1.5 }
            }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    ScrollView {
        anchors.fill: parent; contentWidth: availableWidth; clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
            width: parent.width; spacing: 18
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout { Layout.fillWidth: true; spacing: 4; Text { text: "NETWORK CONTROL CENTER"; color: Theme.text; font.pixelSize: 26; font.weight: Font.DemiBold } Text { text: lab.isDemoMode ? "The explicitly configured downstream path and its observable Demo devices." : "The authorized Windows forwarded path and its configured downstream addresses."; color: Theme.textSecondary; font.pixelSize: 13 } }
                StatusPill { text: lab.isDemoMode ? "GATEWAY MODE · DEMO" : lab.deploymentMode.toUpperCase() + " · REAL"; tone: lab.isDemoMode ? Theme.accent : Theme.warning }
            }
            GridLayout {
                Layout.fillWidth: true; columns: width > 980 ? 4 : 2; rowSpacing: 12; columnSpacing: 12
                MetricCard { Layout.fillWidth: true; label: "NETWORK HEALTH"; value: lab.networkHealth + " / 100"; detail: lab.networkHealth >= 90 ? "Healthy" : "Degraded"; accent: lab.networkHealth >= 90 ? Theme.success : Theme.warning }
                MetricCard { Layout.fillWidth: true; label: "DEVICES ONLINE"; value: lab.onlineDeviceCount + " / " + lab.devices.length; detail: lab.excludedDeviceCount + " policy exclusions" }
                MetricCard { Layout.fillWidth: true; label: "THROUGHPUT"; value: lab.throughput.toFixed(1) + " Mbps"; detail: lab.isDemoMode ? lab.connections + " active flows" : lab.connections + " packets in latest sample" }
                MetricCard { Layout.fillWidth: true; label: "CURRENT IMPAIRMENT"; value: lab.isChaosActive ? lab.selectedProfile : "NONE"; detail: lab.isChaosActive ? lab.scopeLabel : "Network ready"; accent: lab.isChaosActive ? Theme.danger : Theme.success }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 14
                GlassCard {
                    Layout.fillWidth: true; Layout.preferredHeight: 410; highlighted: true
                    ColumnLayout { anchors { fill: parent; margins: 18 } spacing: 10; RowLayout { Layout.fillWidth: true; Text { text: "LIVE NETWORK MAP"; color: Theme.textSecondary; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.0; Layout.fillWidth: true } Text { text: "KNOWN PATH ONLY"; color: Theme.textMuted; font.pixelSize: 9 } } NetworkMap { Layout.fillWidth: true; Layout.fillHeight: true } }
                }
                GlassCard {
                    Layout.preferredWidth: Math.min(340, parent.width * .30); Layout.preferredHeight: 410
                    ColumnLayout {
                        anchors { fill: parent; margins: 20 } spacing: 15
                        Text { text: "DEPLOYMENT"; color: Theme.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.0 }
                        Repeater { model: [{label:"MODE",value:lab.deploymentMode},{label:"WAN INTERFACE",value:lab.wanInterface},{label:"LAN INTERFACE",value:lab.lanInterface},{label:"DOWNSTREAM",value:lab.downstreamSubnet},{label:"BACKEND",value:lab.backendName}]; delegate: ColumnLayout { required property var modelData; Layout.fillWidth: true; spacing: 3; Text { text: modelData.label; color: Theme.textMuted; font.pixelSize: 8; font.letterSpacing: .8 } Text { text: modelData.value; color: Theme.text; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true } } }
                        Item { Layout.fillHeight: true }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 78; radius: 10; color: "#142A342D"; border.width: 1; border.color: "#3568D9A1"; RowLayout { anchors { fill: parent; margins: 12 } LineIcon { name: "shield"; stroke: Theme.success; width: 20; height: 20 } Text { Layout.fillWidth: true; text: lab.isDemoMode ? "Demo topology only. Bridge Mode is unavailable; no routes or interfaces are changed." : "ChaosNet does not construct the topology. The configured gateway or bridge must already carry forwarded traffic."; color: Theme.textSecondary; font.pixelSize: 10; wrapMode: Text.WordWrap } } }
                    }
                }
            }
            Item { Layout.preferredHeight: 20 }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    ScrollView {
        anchors.fill: parent; contentWidth: availableWidth; clip: true
        ColumnLayout {
            width: parent.width; spacing: 18
            Text { text: "SETTINGS & CAPABILITIES"; color: Theme.text; font.pixelSize: 26; font.weight: Font.DemiBold }
            Text { text: "Capabilities are reported honestly by the active backend. Unverified operations remain unavailable."; color: Theme.textSecondary; font.pixelSize: 13 }
            GlassCard {
                Layout.fillWidth: true; Layout.preferredHeight: 90
                RowLayout {
                    anchors { fill: parent; margins: 18 }
                    LineIcon { name: "settings"; stroke: Theme.accent; width: 24; height: 24 }
                    ColumnLayout { Layout.fillWidth: true; Text { text: "REDUCED MOTION"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold } Text { text: "Disable nonessential fades, pulses, and movement."; color: Theme.textMuted; font.pixelSize: 10 } }
                    Switch { checked: lab.reducedMotion; onToggled: lab.setReducedMotion(checked); Accessible.name: "Reduced motion" }
                }
            }
            GlassCard {
                Layout.fillWidth: true; Layout.preferredHeight: 600
                ColumnLayout {
                    anchors { fill: parent; margins: 20 } spacing: 0
                    RowLayout { Layout.fillWidth: true; Layout.preferredHeight: 44; Text { text: "BACKEND CAPABILITIES"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true } Text { text: "SAFE DEMO"; color: Theme.accent; font.pixelSize: 10; Layout.preferredWidth: 110; horizontalAlignment: Text.AlignHCenter } Text { text: lab.isDemoMode ? "REAL PATH" : "WINDOWS REAL"; color: Theme.warning; font.pixelSize: 10; Layout.preferredWidth: 120; horizontalAlignment: Text.AlignHCenter } Text { text: "LOCAL HOST"; color: Theme.textMuted; font.pixelSize: 10; Layout.preferredWidth: 130; horizontalAlignment: Text.AlignHCenter } }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                    Repeater {
                        model: lab.capabilityRows
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true; Layout.preferredHeight: 42
                            Text { text: modelData.feature; color: Theme.textSecondary; font.pixelSize: 11; Layout.fillWidth: true }
                            Text { text: modelData.demo; color: Theme.success; font.pixelSize: 10; Layout.preferredWidth: 110; horizontalAlignment: Text.AlignHCenter }
                            Text { text: modelData.real; color: modelData.real === "Config-gated" ? Theme.warning : Theme.textMuted; font.pixelSize: 10; Layout.preferredWidth: 120; horizontalAlignment: Text.AlignHCenter }
                            Text { text: modelData.local; color: Theme.textMuted; font.pixelSize: 10; Layout.preferredWidth: 130; horizontalAlignment: Text.AlignHCenter }
                        }
                    }
                    Item { Layout.fillHeight: true }
                    Text { text: lab.isDemoMode ? "On Windows, launch ChaosNet normally to configure the real lab from the in-app network and target setup screen." : (lab.isArpLabMode ? "ACTIVE: isolated, allowlist-only Npcap ARP relay with a hard target count, duration limit, bounded queues, and corrective ARP cleanup." : "ACTIVE: Real Windows NETWORK_FORWARD capture, bounded delay queue, packet loss, bandwidth shaping, blackout, device/group scope, exclusions, and verified cleanup."); color: lab.isDemoMode ? Theme.textMuted : Theme.warning; font.pixelSize: 10; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                }
            }
            Item { Layout.preferredHeight: 20 }
        }
    }
}

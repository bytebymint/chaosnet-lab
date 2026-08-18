import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    id: root
    property string deviceSort: "Most degraded"
    function sortedDevices() {
        var rows = lab.devices.slice()
        if (deviceSort === "Highest latency") return rows.sort(function(a,b){ return b.latency - a.latency })
        if (deviceSort === "Highest loss") return rows.sort(function(a,b){ return b.loss - a.loss })
        if (deviceSort === "Most traffic") return rows.sort(function(a,b){ return b.traffic - a.traffic })
        if (deviceSort === "Slowest recovery") return rows.sort(function(a,b){ return b.recoverySeconds - a.recoverySeconds })
        return rows.sort(function(a,b){ return a.health - b.health })
    }
    property bool activeOrRecovery: lab.state === "RUNNING" || lab.state === "STOPPING" || lab.state === "RECOVERY"
    property color stateTone: lab.state === "RUNNING" ? Theme.danger : lab.state === "RECOVERY" ? Theme.warning : lab.state === "COMPLETE" ? Theme.success : Theme.accent

    ColumnLayout {
        anchors { fill: parent; bottomMargin: root.activeOrRecovery ? 78 : 0 }
        spacing: 13

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 3
                Text { text: lab.scopeLabel + "  /  " + lab.selectedProfile; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold }
                Text { text: lab.scopeTargetLabel + "  ·  " + lab.deploymentMode.toUpperCase() + "  ·  " + lab.dataModeLabel; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .9 }
            }
            StatusPill { text: lab.stateLabel; tone: root.stateTone; pulsing: root.activeOrRecovery }
            Text { text: lab.elapsedText; color: Theme.text; font.pixelSize: 18; font.family: "Consolas"; font.weight: Font.DemiBold }
        }

        GlassCard {
            visible: lab.state === "BASELINING" || lab.state === "READY"
            Layout.fillWidth: true
            Layout.fillHeight: true
            ColumnLayout {
                anchors { fill: parent; margins: 28 }
                spacing: 16
                RowLayout {
                    Layout.fillWidth: true
                    Rectangle {
                        Layout.preferredWidth: 82; Layout.preferredHeight: 82; radius: 41
                        color: Theme.accentWash; border.width: 1; border.color: Theme.borderBright
                        Canvas {
                            id: baselineProgressCanvas
                            anchors.fill: parent
                            onPaint: { const c=getContext("2d");c.reset();c.strokeStyle=Theme.accent;c.lineWidth=3;c.beginPath();c.arc(width/2,height/2,31,-Math.PI/2,-Math.PI/2+Math.PI*2*lab.baselineProgress);c.stroke() }
                            Connections { target: lab; function onChanged(){ if (baselineProgressCanvas.available) baselineProgressCanvas.requestPaint() } }
                        }
                        Text { anchors.centerIn: parent; text: Math.round(lab.baselineProgress * 100) + "%"; color: Theme.text; font.pixelSize: 15; font.family: "Consolas"; font.weight: Font.DemiBold }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 5
                        Text { text: lab.state === "READY" ? "NETWORK BASELINE LOCKED" : "ESTABLISHING NETWORK BASELINE"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold; font.letterSpacing: .8 }
                        Text { text: lab.state === "READY" ? "Network-wide and per-device reference behavior captured." : (lab.baselineRemaining + "  ·  Click START CHAOS NOW to begin immediately.") ; color: Theme.textSecondary; font.pixelSize: 12 }
                        Text { text: lab.onlineDeviceCount + " devices detected  ·  " + lab.onlineDeviceCount + " responding  ·  bounded probe cadence"; color: Theme.accent; font.pixelSize: 10; font.family: "Consolas" }
                    }
                    PrimaryButton { visible: lab.state === "READY" || lab.state === "BASELINING"; Layout.preferredWidth: 200; text: lab.state === "READY" ? "START CHAOS" : "START CHAOS NOW"; onClicked: lab.startChaos() }
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 4; rowSpacing: 10; columnSpacing: 10
                    MetricCard { Layout.fillWidth: true; label: lab.isDemoMode ? "INTERNET LATENCY" : "APPLIED PACKET DELAY"; value: lab.latency.toFixed(1) + " ms"; detail: lab.isDemoMode ? "Synthetic gateway probe" : "Engine-derived delayed-packet average" }
                    MetricCard { Layout.fillWidth: true; label: "JITTER / LOSS"; value: lab.jitter.toFixed(1) + " ms"; detail: lab.loss.toFixed(1) + "% packet loss" }
                    MetricCard { Layout.fillWidth: true; label: "NETWORK THROUGHPUT"; value: lab.throughput.toFixed(1) + " Mbps"; detail: lab.isDemoMode ? "Aggregate Demo traffic" : "Observed forwarded packet bytes" }
                    MetricCard { Layout.fillWidth: true; label: lab.isDemoMode ? "ACTIVE FLOWS" : "PACKETS / SAMPLE"; value: lab.connections.toString(); detail: lab.isDemoMode ? "Across downstream devices" : "Captured in the latest 200 ms sample" }
                }
                RowLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true; spacing: 12
                    GlassCard {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        ColumnLayout { anchors { fill: parent; margins: 16 } spacing: 8; Text { text: "NETWORK LATENCY REFERENCE"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .9 } Sparkline { Layout.fillWidth: true; Layout.fillHeight: true; series: lab.metricSeries; baselineValue: lab.baselineLatency } }
                    }
                    GlassCard {
                        Layout.preferredWidth: Math.min(390, root.width * .36); Layout.fillHeight: true
                        ColumnLayout {
                            anchors { fill: parent; margins: 14 } spacing: 7
                            RowLayout { Layout.fillWidth: true; Text { text: "DEVICE HEALTH"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; Layout.fillWidth: true } Text { text: "HEALTH"; color: Theme.textMuted; font.pixelSize: 8 } }
                            ListView {
                                Layout.fillWidth: true; Layout.fillHeight: true; model: lab.devices; clip: true; spacing: 3
                                delegate: RowLayout {
                                    required property var modelData
                                    width: ListView.view.width; height: 29
                                    Rectangle { width: 6; height: 6; radius: 3; color: modelData.online ? Theme.success : Theme.textMuted }
                                    Text { text: modelData.name; color: Theme.textSecondary; font.pixelSize: 9; Layout.fillWidth: true; elide: Text.ElideRight }
                                    Text { text: modelData.excluded ? "EXCLUDED" : modelData.health; color: modelData.excluded ? Theme.textMuted : Theme.success; font.pixelSize: 9; font.family: "Consolas" }
                                }
                            }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            visible: lab.state === "RUNNING" || lab.state === "RECOVERY"
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 11
            GridLayout {
                Layout.fillWidth: true; columns: 4; rowSpacing: 10; columnSpacing: 10
                MetricCard { Layout.fillWidth: true; label: "NETWORK HEALTH"; value: lab.networkHealth + " / 100"; detail: (lab.networkHealthDelta >= 0 ? "+" : "") + lab.networkHealthDelta + " from baseline"; accent: lab.networkHealth < 70 ? Theme.danger : Theme.warning }
                MetricCard { Layout.fillWidth: true; label: "AVG LATENCY"; value: lab.latency.toFixed(1) + " ms"; detail: (lab.deltaLatency >= 0 ? "+" : "") + lab.deltaLatency.toFixed(1) + " ms"; accent: root.stateTone }
                MetricCard { Layout.fillWidth: true; label: "PACKET LOSS"; value: lab.loss.toFixed(1) + "%"; detail: lab.failures + " network failures"; accent: root.stateTone }
                MetricCard { Layout.fillWidth: true; label: "DEVICE IMPACT"; value: lab.affectedDeviceCount + " affected"; detail: lab.severelyDegradedCount + " severely degraded · " + lab.excludedDeviceCount + " excluded"; accent: root.stateTone }
            }
            RowLayout {
                Layout.fillWidth: true; Layout.fillHeight: true; spacing: 11
                GlassCard {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    ColumnLayout {
                        anchors { fill: parent; margins: 15 } spacing: 8
                        RowLayout { Layout.fillWidth: true; Text { text: "NETWORK METRICS"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .9; Layout.fillWidth: true } Text { text: "BASELINE  ·  CHAOS  ·  RECOVERY"; color: Theme.textMuted; font.pixelSize: 8 } }
                        Sparkline { Layout.fillWidth: true; Layout.fillHeight: true; series: lab.metricSeries; baselineValue: lab.baselineLatency }
                    }
                }
                GlassCard {
                    Layout.preferredWidth: Math.min(690, root.width * .56); Layout.fillHeight: true
                    ColumnLayout {
                        anchors { fill: parent; margins: 13 } spacing: 5
                        RowLayout { Layout.fillWidth: true; Text { text: lab.state === "RECOVERY" ? "DEVICE RECOVERY" : "PER-DEVICE IMPACT"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; Layout.fillWidth: true } ComboBox { Layout.preferredWidth: 142; model: ["Most degraded", "Highest latency", "Highest loss", "Most traffic", "Slowest recovery"]; onActivated: root.deviceSort = currentText; Accessible.name: "Sort devices" } }
                        RowLayout { Layout.fillWidth: true; Text { text: "DEVICE / IP"; color: Theme.textMuted; font.pixelSize: 7; Layout.fillWidth: true } Text { text: "HEALTH  LATENCY  LOSS  TRAFFIC  CONN  FAIL  STATE"; color: Theme.textMuted; font.pixelSize: 7; font.family: "Consolas" } }
                        ListView {
                            Layout.fillWidth: true; Layout.fillHeight: true; model: root.sortedDevices(); clip: true; spacing: 3
                            delegate: Rectangle {
                                required property var modelData
                                width: ListView.view.width; height: 32; radius: 7
                                color: modelData.excluded ? "#0B1821" : modelData.health < 40 ? "#21171D" : "#0D1D27"
                                RowLayout {
                                    anchors { fill: parent; margins: 7 } spacing: 8
                                    ColumnLayout { Layout.fillWidth: true; spacing: 0; Text { text: modelData.name; color: modelData.excluded ? Theme.textMuted : Theme.text; font.pixelSize: 9; Layout.fillWidth: true; elide: Text.ElideRight } Text { text: modelData.ip; color: Theme.textMuted; font.pixelSize: 6; font.family: "Consolas" } }
                                    Text { text: modelData.excluded ? "—" : modelData.health; color: modelData.health < 40 ? Theme.danger : modelData.health < 70 ? Theme.warning : Theme.success; font.pixelSize: 9; font.family: "Consolas"; Layout.preferredWidth: 38 }
                                    Text { text: modelData.latency.toFixed(0) + " ms"; color: Theme.textSecondary; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 52 }
                                    Text { text: modelData.loss.toFixed(1) + "%"; color: Theme.textSecondary; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 40 }
                                    Text { text: modelData.traffic.toFixed(1); color: Theme.textSecondary; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 35 }
                                    Text { text: modelData.connections; color: Theme.textSecondary; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 28 }
                                    Text { text: modelData.failures; color: modelData.failures > 0 ? Theme.warning : Theme.textSecondary; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 24 }
                                    Text { text: modelData.excluded ? "EXCLUDED" : modelData.recoveryState; color: modelData.excluded ? Theme.textMuted : modelData.recoveryState === "RECOVERED" ? Theme.success : modelData.recoveryState === "IMPAIRED" ? Theme.danger : Theme.warning; font.pixelSize: 7; font.weight: Font.DemiBold; Layout.preferredWidth: 72; elide: Text.ElideRight }
                                }
                            }
                        }
                    }
                }
            }
            GlassCard {
                Layout.fillWidth: true; Layout.preferredHeight: 96
                RowLayout {
                    anchors { fill: parent; margins: 12 } spacing: 12
                    Text { text: "LIVE EVENTS"; color: Theme.textMuted; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: .8 }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true; orientation: ListView.Horizontal; model: lab.events; clip: true; spacing: 6; onCountChanged: positionViewAtEnd()
                        delegate: Rectangle {
                            required property string eventTime
                            required property string category
                            required property string message
                            width: 250; height: 60; radius: 8; color: "#0B1A25"
                            ColumnLayout { anchors { fill: parent; margins: 8 } spacing: 3; RowLayout { Text { text: eventTime.substring(0,8); color: Theme.textMuted; font.pixelSize: 8; font.family: "Consolas" } Text { text: category; color: category === "DEVICE" ? Theme.warning : category === "RECOVERY" ? Theme.success : Theme.accent; font.pixelSize: 8; font.weight: Font.DemiBold } } Text { text: message; color: Theme.textSecondary; font.pixelSize: 8; elide: Text.ElideRight; Layout.fillWidth: true } }
                        }
                    }
                }
            }
        }

        GlassCard {
            visible: lab.state === "COMPLETE"
            Layout.fillWidth: true; Layout.fillHeight: true; highlighted: true
            RowLayout {
                anchors { fill: parent; margins: 28 } spacing: 26
                ColumnLayout {
                    Layout.preferredWidth: 270; spacing: 7
                    StatusPill { text: "NETWORK RECOVERED"; tone: Theme.success }
                    Text { text: lab.affectedDeviceCount + " / " + lab.affectedDeviceCount; color: Theme.text; font.pixelSize: 34; font.family: "Consolas"; font.weight: Font.DemiBold }
                    Text { text: "affected devices stabilized"; color: Theme.textSecondary; font.pixelSize: 11 }
                    Text { text: lab.recoveryScore; color: Theme.success; font.pixelSize: 62; font.family: "Consolas"; font.weight: Font.DemiBold }
                    Text { text: "NETWORK RECOVERY SCORE  / 100"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .8 }
                }
                Rectangle { Layout.fillHeight: true; width: 1; color: Theme.border }
                ColumnLayout {
                    Layout.fillWidth: true; Layout.fillHeight: true; spacing: 9
                    RowLayout { Layout.fillWidth: true; Text { text: "RESILIENCE RESULTS"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; Layout.fillWidth: true } Text { text: "RECOVERY  ·  OVERALL SCORE"; color: Theme.textMuted; font.pixelSize: 8 } }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true; model: lab.resilienceRanking; clip: true; spacing: 4
                        delegate: Rectangle {
                            required property var modelData
                            width: ListView.view.width; height: 34; radius: 7; color: "#0D1D27"
                            RowLayout { anchors { fill: parent; margins: 8 } Text { text: modelData.rank; color: Theme.textMuted; font.pixelSize: 9; font.family: "Consolas"; Layout.preferredWidth: 24 } Text { text: modelData.name; color: Theme.text; font.pixelSize: 9; Layout.fillWidth: true } Text { text: modelData.recovery; color: Theme.textMuted; font.pixelSize: 8; font.family: "Consolas"; Layout.preferredWidth: 50 } Text { text: modelData.score; color: modelData.score >= 90 ? Theme.success : modelData.score >= 70 ? Theme.warning : Theme.danger; font.pixelSize: 10; font.family: "Consolas"; font.weight: Font.DemiBold; Layout.preferredWidth: 28 } }
                        }
                    }
                    RowLayout { spacing: 9; PrimaryButton { text: "VIEW REPORT"; onClicked: { lab.exportReport(); lab.navigate("reports") } } PrimaryButton { text: "REPLAY"; quiet: true; onClicked: lab.replayLast() } PrimaryButton { text: "DONE"; quiet: true; onClicked: lab.resetExperiment() } }
                }
            }
        }
    }

    Rectangle {
        visible: root.activeOrRecovery
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 66; radius: Theme.radiusMd; color: "#F10B1822"; border.width: 1; border.color: lab.state === "RUNNING" ? "#62FF6F7D" : Theme.borderBright
        RowLayout {
            anchors { fill: parent; margins: 10 }
            StatusPill { text: lab.scopeLabel; tone: root.stateTone; pulsing: true }
            ColumnLayout { Layout.fillWidth: true; spacing: 2; Text { text: lab.scopeTargetLabel; color: Theme.text; font.pixelSize: 10; font.weight: Font.DemiBold } Text { text: lab.state === "RUNNING" ? "Emergency recovery remains reachable at all times." : (lab.isDemoMode ? "Owned Demo rules removed · every affected device is being observed" : "WinDivert handle closed · affected addresses are being probed"); color: Theme.textMuted; font.pixelSize: 9 } }
            PrimaryButton { visible: lab.state === "RUNNING"; danger: true; text: "■  STOP & RECOVER"; accessibleDescription: "Stop the network experiment and begin recovery"; onClicked: lab.stopAndRecover() }
        }
    }
}

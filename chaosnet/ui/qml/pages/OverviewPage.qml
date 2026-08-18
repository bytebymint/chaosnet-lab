import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    id: root
    property bool hasBaseline: lab.isDemoMode || lab.state !== "IDLE"
    property int fleetColumns: width >= 1120 ? 3 : 2
    property int visibleDeviceCount: Math.min(8, lab.devices.length)

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                Layout.bottomMargin: 2
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Text {
                        text: "OPERATIONS OVERVIEW"
                        color: Theme.text
                        font.pixelSize: 27
                        font.weight: Font.DemiBold
                        font.letterSpacing: .25
                    }
                    Text {
                        text: lab.networkName + "  /  " + lab.dataModeLabel
                        color: Theme.textSecondary
                        font.pixelSize: 11
                    }
                }
                StatusPill {
                    text: lab.isChaosActive ? "CHAOS ACTIVE" : (root.hasBaseline ? lab.stateLabel : "READY TO BASELINE")
                    tone: lab.isChaosActive ? Theme.danger : (root.hasBaseline ? Theme.success : Theme.accent)
                    pulsing: lab.isChaosActive
                }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 4
                columnSpacing: 12
                rowSpacing: 12

                MetricCard {
                    Layout.fillWidth: true
                    label: "LAB STATUS"
                    value: lab.isChaosActive ? "ACTIVE" : "READY"
                    detail: lab.isChaosActive ? lab.selectedProfile : "Controlled Windows path"
                    accent: lab.isChaosActive ? Theme.danger : Theme.accent
                }
                MetricCard {
                    Layout.fillWidth: true
                    label: "SELECTED DEVICES"
                    value: lab.onlineDeviceCount + " / " + lab.devices.length
                    detail: lab.onlineDeviceCount === lab.devices.length ? "Observed on this network" : "Review device presence"
                    accent: Theme.blue
                }
                MetricCard {
                    Layout.fillWidth: true
                    label: "NETWORK HEALTH"
                    value: root.hasBaseline ? lab.networkHealth + " / 100" : "PENDING"
                    detail: root.hasBaseline ? (lab.networkHealthDelta >= 0 ? "+" : "") + lab.networkHealthDelta + " from baseline" : "Run baseline to measure"
                    accent: root.hasBaseline ? (lab.networkHealth < 70 ? Theme.warning : Theme.success) : Theme.warning
                }
                MetricCard {
                    Layout.fillWidth: true
                    label: "ACTIVE IMPAIRMENT"
                    value: lab.isChaosActive ? "ON" : "OFF"
                    detail: lab.isChaosActive ? lab.scopeTargetLabel : "No network changes active"
                    accent: lab.isChaosActive ? Theme.danger : Theme.success
                }
            }

            GlassCard {
                Layout.fillWidth: true
                Layout.preferredHeight: 126
                highlighted: !root.hasBaseline
                glowColor: Theme.accent

                RowLayout {
                    anchors { fill: parent; margins: 20 }
                    spacing: 17
                    Rectangle {
                        width: 50
                        height: 50
                        radius: 15
                        color: Theme.accentWash
                        border.width: 1
                        border.color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, .42)
                        LineIcon { anchors.centerIn: parent; width: 24; height: 24; name: "shield"; stroke: Theme.accent }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        Text {
                            text: root.hasBaseline ? "CONTROLLED NETWORK LAB" : "WINDOWS DEVICE LAB READY"
                            color: Theme.text
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }
                        Text {
                            text: root.hasBaseline
                                ? lab.statusMessage
                                : "The selected devices are loaded. Begin with a clean baseline before applying any impairment."
                            color: Theme.textSecondary
                            font.pixelSize: 10
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                        Text {
                            text: lab.deploymentMode + "  /  " + lab.downstreamSubnet
                            color: Theme.textMuted
                            font.pixelSize: 9
                            font.family: "Consolas"
                        }
                    }
                    PrimaryButton {
                        text: root.hasBaseline ? "NEW EXPERIMENT" : "BEGIN BASELINE"
                        accessibleDescription: text + " from overview"
                        onClicked: lab.navigate("experiment")
                    }
                }
            }

            GlassCard {
                id: fleetCard
                Layout.fillWidth: true
                Layout.preferredHeight: 98 + Math.ceil(Math.max(1, root.visibleDeviceCount) / root.fleetColumns) * 104
                glowColor: Theme.blue

                ColumnLayout {
                    anchors { fill: parent; margins: 18 }
                    spacing: 12

                    RowLayout {
                        Layout.fillWidth: true
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 3
                            Text { text: "SELECTED DEVICE FLEET"; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; font.letterSpacing: .7 }
                            Text { text: "Windows-resolved names are primary; network addresses remain visible for verification."; color: Theme.textMuted; font.pixelSize: 9 }
                        }
                        StatusPill { text: lab.devices.length + " DEVICES"; tone: Theme.blue }
                        PrimaryButton { text: "MANAGE"; quiet: true; onClicked: lab.navigate("devices") }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true

                        ColumnLayout {
                            anchors.centerIn: parent
                            visible: lab.devices.length === 0
                            spacing: 8
                            LineIcon { Layout.alignment: Qt.AlignHCenter; width: 26; height: 26; name: "devices"; stroke: Theme.textMuted }
                            Text { text: "No devices selected"; color: Theme.textSecondary; font.pixelSize: 12 }
                            Text { text: "Open Windows setup to discover and choose lab targets."; color: Theme.textMuted; font.pixelSize: 9 }
                        }

                        GridView {
                            id: fleet
                            anchors.fill: parent
                            visible: lab.devices.length > 0
                            model: lab.devices.slice(0, 8)
                            cellWidth: width / root.fleetColumns
                            cellHeight: 104
                            interactive: false
                            clip: true

                            delegate: GlassCard {
                                required property var modelData
                                width: fleet.cellWidth - 10
                                height: fleet.cellHeight - 10
                                interactive: true
                                highlighted: lab.selectedDevice.id === modelData.id
                                glowColor: modelData.online ? Theme.success : Theme.warning

                                RowLayout {
                                    anchors { fill: parent; margins: 13 }
                                    spacing: 11

                                    Rectangle {
                                        width: 39
                                        height: 39
                                        radius: 12
                                        color: modelData.online ? Qt.rgba(Theme.success.r, Theme.success.g, Theme.success.b, .11) : Theme.surfaceInset
                                        border.width: 1
                                        border.color: modelData.online ? Qt.rgba(Theme.success.r, Theme.success.g, Theme.success.b, .35) : Theme.border
                                        LineIcon { anchors.centerIn: parent; width: 19; height: 19; name: "devices"; stroke: modelData.online ? Theme.success : Theme.textMuted }
                                    }

                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        spacing: 3
                                        Text {
                                            Layout.fillWidth: true
                                            text: modelData.name
                                            color: Theme.text
                                            font.pixelSize: 12
                                            font.weight: Font.DemiBold
                                            elide: Text.ElideRight
                                        }
                                        Text { text: modelData.ip; color: Theme.textSecondary; font.pixelSize: 10; font.family: "Consolas" }
                                        Text {
                                            Layout.fillWidth: true
                                            text: modelData.mac
                                            color: Theme.textMuted
                                            font.pixelSize: 8
                                            font.family: "Consolas"
                                            elide: Text.ElideRight
                                        }
                                    }

                                    ColumnLayout {
                                        Layout.alignment: Qt.AlignVCenter
                                        spacing: 6
                                        StatusPill {
                                            text: modelData.online ? "OBSERVED" : "OFFLINE"
                                            tone: modelData.online ? Theme.success : Theme.warning
                                        }
                                        Text {
                                            Layout.alignment: Qt.AlignHCenter
                                            text: modelData.health < 0 ? "BASELINE PENDING" : modelData.health + " HEALTH"
                                            color: modelData.health < 0 ? Theme.textMuted : (modelData.health < 70 ? Theme.warning : Theme.success)
                                            font.pixelSize: 7
                                            font.weight: Font.DemiBold
                                        }
                                    }
                                }

                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: lab.selectDevice(modelData.id)
                                }
                            }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Text { text: "QUICK CHAOS PROFILES"; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.fillWidth: true }
                Text { text: "Choose now, review all safeguards before launch"; color: Theme.textMuted; font.pixelSize: 9 }
            }

            GridLayout {
                Layout.fillWidth: true
                columns: 3
                columnSpacing: 12
                rowSpacing: 12
                Repeater {
                    model: [
                        { name: "+100 ms Latency", detail: "Introduce bounded delay and jitter", tone: Theme.blue },
                        { name: "Packet Loss 5%", detail: "Drop a controlled share of traffic", tone: Theme.warning },
                        { name: "Unstable Home Network", detail: "Composite network-wide impairment", tone: Theme.violet }
                    ]
                    delegate: GlassCard {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: 122
                        interactive: true
                        glowColor: modelData.tone

                        RowLayout {
                            anchors { fill: parent; margins: 17 }
                            spacing: 13
                            Rectangle {
                                width: 42
                                height: 42
                                radius: 13
                                color: Qt.rgba(modelData.tone.r, modelData.tone.g, modelData.tone.b, .12)
                                border.width: 1
                                border.color: Qt.rgba(modelData.tone.r, modelData.tone.g, modelData.tone.b, .35)
                                LineIcon { anchors.centerIn: parent; width: 20; height: 20; name: "experiment"; stroke: modelData.tone }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 5
                                Text { text: modelData.name; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                                Text { text: modelData.detail; color: Theme.textMuted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            }
                            LineIcon { width: 15; height: 15; name: "chevron"; stroke: modelData.tone }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { lab.selectProfile(modelData.name); lab.navigate("experiment") }
                        }
                    }
                }
            }

            Item { Layout.preferredHeight: 8 }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    id: root

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        RowLayout {
            width: parent.width
            spacing: 20

            ColumnLayout {
                Layout.fillWidth: true
                Layout.maximumWidth: 800
                Layout.alignment: Qt.AlignTop
                spacing: 17

                Text {
                    text: "NEW NETWORK EXPERIMENT"
                    color: Theme.text
                    font.pixelSize: 26
                    font.weight: Font.DemiBold
                }
                Text {
                    text: "Select the authorized scope first, then configure one reusable impairment profile."
                    color: Theme.textSecondary
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
                RowLayout {
                    spacing: 7
                    Repeater {
                        model: ["SCOPE", "PROFILE", "BASELINE", "REVIEW"]
                        delegate: Rectangle {
                            required property string modelData
                            required property int index
                            implicitHeight: 25
                            implicitWidth: stepText.implicitWidth + 18
                            radius: 13
                            color: index <= 1 ? Theme.accentWash : "#10232F"
                            Text {
                                id: stepText
                                anchors.centerIn: parent
                                text: (index + 1) + "  " + modelData
                                color: index <= 1 ? Theme.accent : Theme.textMuted
                                font.pixelSize: 9
                                font.weight: Font.DemiBold
                                font.letterSpacing: .5
                            }
                        }
                    }
                }

                Text {
                    text: "SELECT CHAOS SCOPE"
                    color: Theme.textMuted
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.1
                }

                GlassCard {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 154
                    highlighted: lab.selectedScope === "entire_network"
                    interactive: true
                    RowLayout {
                        anchors { fill: parent; margins: 22 }
                        spacing: 18
                        Rectangle {
                            Layout.preferredWidth: 70
                            Layout.preferredHeight: 70
                            radius: 20
                            color: Theme.accentWash
                            LineIcon {
                                anchors.centerIn: parent
                                name: "network"
                                stroke: Theme.accent
                                width: 34; height: 34
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Text { text: "ENTIRE NETWORK"; color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold; Layout.fillWidth: true }
                                StatusPill { text: "DEFAULT"; tone: Theme.accent }
                            }
                            Text { text: lab.affectedDeviceCount + " downstream devices · " + lab.excludedDeviceCount + " excluded"; color: Theme.accent; font.pixelSize: 11; font.family: "Consolas" }
                            Text { text: lab.isDemoMode ? "Apply the experiment to all authorized downstream traffic traversing the controlled Demo gateway path." : "Apply real impairment to every authorized forwarded address on the configured Windows path."; color: Theme.textSecondary; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                        PrimaryButton { text: lab.selectedScope === "entire_network" ? "SELECTED" : "SELECT"; quiet: lab.selectedScope === "entire_network"; onClicked: lab.selectScope("entire_network") }
                    }
                    MouseArea {
                        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: parent.bottom; rightMargin: 150 }
                        cursorShape: Qt.PointingHandCursor
                        onClicked: lab.selectScope("entire_network")
                    }
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: 3
                    rowSpacing: 10
                    columnSpacing: 10
                    Repeater {
                        model: lab.scopeOptions.slice(1)
                        delegate: GlassCard {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 104
                            highlighted: lab.selectedScope === modelData.value
                            interactive: true
                            ColumnLayout {
                                anchors { fill: parent; margins: 14 }
                                spacing: 5
                                Text { text: modelData.label; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold }
                                Text { text: modelData.description; color: Theme.textMuted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true; Layout.fillHeight: true }
                                Text { text: lab.selectedScope === modelData.value ? "SELECTED" : "SELECT"; color: lab.selectedScope === modelData.value ? Theme.accent : Theme.textSecondary; font.pixelSize: 9; font.weight: Font.DemiBold }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: lab.selectScope(modelData.value) }
                        }
                    }
                }

                GlassCard {
                    visible: lab.selectedScope === "device" || lab.selectedScope === "device_group"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 94
                    RowLayout {
                        anchors { fill: parent; margins: 16 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { text: lab.selectedScope === "device" ? "SELECT DEVICE" : "SELECT SAVED GROUP"; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold }
                            Text { text: lab.isDemoMode ? "Only Demo inventory targets are available in this release." : "Targets are restricted to addresses explicitly mapped in the Windows configuration."; color: Theme.textMuted; font.pixelSize: 9 }
                        }
                        ComboBox {
                            visible: lab.selectedScope === "device"
                            Layout.preferredWidth: 220
                            model: lab.devices
                            textRole: "name"
                            onActivated: lab.selectDevice(model[index].id)
                            Accessible.name: "Selected device"
                        }
                        ComboBox {
                            visible: lab.selectedScope === "device_group"
                            Layout.preferredWidth: 220
                            model: lab.deviceGroups
                            textRole: "name"
                            onActivated: lab.selectGroup(model[index].id)
                            Accessible.name: "Selected device group"
                        }
                    }
                }

                GlassCard {
                    visible: lab.selectedScope === "entire_network"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 184
                    ColumnLayout {
                        anchors { fill: parent; margins: 16 }
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "DEVICE EXCLUSIONS"; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold; Layout.fillWidth: true }
                            Text { text: lab.affectedDeviceCount + " AFFECTED  ·  " + lab.excludedDeviceCount + " EXCLUDED"; color: Theme.accent; font.pixelSize: 9; font.family: "Consolas" }
                        }
                        Text { text: lab.isDemoMode ? "Demo Gateway can enforce exclusions. Unsupported real backends must block activation." : "Excluded and protected addresses bypass every impairment and are reinjected immediately."; color: Theme.textMuted; font.pixelSize: 9 }
                        ListView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            orientation: ListView.Horizontal
                            spacing: 8
                            clip: true
                            model: lab.devices
                            delegate: Button {
                                required property var modelData
                                width: 142; height: 58
                                checkable: true
                                checked: modelData.excluded
                                onClicked: lab.toggleDeviceExclusion(modelData.id)
                                Accessible.name: (checked ? "Include " : "Exclude ") + modelData.name
                                contentItem: ColumnLayout {
                                    Text { text: modelData.name; color: Theme.text; font.pixelSize: 10; elide: Text.ElideRight; Layout.fillWidth: true }
                                    Text { text: modelData.excluded ? "EXCLUDED" : "AFFECTED"; color: modelData.excluded ? Theme.textMuted : Theme.success; font.pixelSize: 8; font.weight: Font.DemiBold }
                                }
                                background: Rectangle { radius: 9; color: modelData.excluded ? "#10202A" : "#122A32"; border.width: 1; border.color: modelData.excluded ? Theme.textMuted : Theme.borderBright }
                            }
                        }
                    }
                }

                Text { text: "SELECT PROFILE"; color: Theme.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    rowSpacing: 10
                    columnSpacing: 10
                    Repeater {
                        model: lab.profileNames
                        delegate: GlassCard {
                            required property string modelData
                            Layout.fillWidth: true
                            Layout.preferredHeight: 90
                            interactive: true
                            highlighted: lab.selectedProfile === modelData
                            RowLayout {
                                anchors { fill: parent; margins: 14 }
                                spacing: 12
                                Rectangle { width: 36; height: 36; radius: 10; color: lab.selectedProfile === modelData ? Theme.accentWash : "#152936"; LineIcon { anchors.centerIn: parent; name: "experiment"; stroke: lab.selectedProfile === modelData ? Theme.accent : Theme.textSecondary; width: 19; height: 19 } }
                                ColumnLayout { Layout.fillWidth: true; spacing: 4; Text { text: modelData; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true } Text { text: modelData === "Unstable Home Network" ? "Network-wide composite profile" : "Reusable bounded impairment"; color: Theme.textMuted; font.pixelSize: 9 } }
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: lab.selectProfile(modelData) }
                        }
                    }
                }

                GlassCard {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 112
                    ColumnLayout {
                        anchors { fill: parent; margins: 16 }
                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout { Layout.fillWidth: true; Text { text: "NETWORK BASELINE DURATION"; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold } Text { text: "Bounded network and per-device sampling."; color: Theme.textMuted; font.pixelSize: 9 } }
                            Text { text: lab.baselineDuration + " seconds"; color: Theme.accent; font.pixelSize: 11; font.family: "Consolas" }
                        }
                        Slider { Layout.fillWidth: true; from: 5; to: 60; stepSize: 5; value: lab.baselineDuration; onMoved: lab.setBaselineDuration(value) }
                    }
                }
                Item { Layout.preferredHeight: 18 }
            }

            GlassCard {
                Layout.preferredWidth: Math.min(360, root.width * .33)
                Layout.minimumWidth: 305
                Layout.fillHeight: true
                Layout.minimumHeight: 560
                Layout.alignment: Qt.AlignTop
                highlighted: true

                ColumnLayout {
                    anchors { fill: parent; margins: 22 }
                    spacing: 15
                    Text { text: "EXPERIMENT REVIEW"; color: Theme.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                    StatusPill { text: lab.scopeLabel; tone: Theme.accent }
                    Text { text: lab.selectedProfile; color: Theme.text; font.pixelSize: 21; font.weight: Font.DemiBold; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    Text { text: lab.selectedProfileDescription; color: Theme.textSecondary; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                    Repeater {
                        model: [
                            { label: "SCOPE", value: lab.scopeTargetLabel },
                            { label: "DEPLOYMENT", value: lab.deploymentMode },
                            { label: "INTERFACE", value: lab.lanInterface },
                            { label: "AFFECTED", value: lab.affectedDeviceCount.toString() },
                            { label: "EXCLUDED", value: lab.excludedDeviceCount.toString() },
                            { label: "BASELINE", value: lab.baselineDuration + " seconds" },
                            { label: "SEED", value: "CN-739201" }
                        ]
                        delegate: RowLayout {
                            required property var modelData
                            Layout.fillWidth: true
                            Text { text: modelData.label; color: Theme.textMuted; font.pixelSize: 8; font.letterSpacing: .8; Layout.fillWidth: true }
                            Text { text: modelData.value; color: Theme.textSecondary; font.pixelSize: 10; horizontalAlignment: Text.AlignRight }
                        }
                    }
                    Item { Layout.fillHeight: true; Layout.maximumHeight: 40 }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 76
                        radius: 10
                        color: "#162C2C25"
                        border.color: "#3568D9A1"
                        RowLayout {
                            anchors { fill: parent; margins: 12 }
                            LineIcon { name: "shield"; stroke: Theme.success; width: 20; height: 20 }
                            Text { Layout.fillWidth: true; text: lab.isDemoMode ? "Safe Demo policy only. No route, bridge, firewall, client, or packet state is modified." : (lab.isArpLabMode ? "REAL ISOLATED ARP RELAY. Only exact configured victim IP/MAC pairs are redirected; Stop restores both ARP peers." : "REAL PACKET PATH. Baseline opens WinDivert with zero impairment; Start Chaos affects authorized forwarded traffic."); color: lab.isDemoMode ? Theme.textSecondary : Theme.warning; font.pixelSize: 9; wrapMode: Text.WordWrap }
                        }
                    }
                    PrimaryButton { Layout.fillWidth: true; text: "BEGIN NETWORK BASELINE"; onClicked: lab.beginBaseline() }
                }
            }
        }
    }
}

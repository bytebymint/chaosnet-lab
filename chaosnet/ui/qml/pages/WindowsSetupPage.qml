import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    id: root

    Timer {
        interval: 2500
        repeat: true
        running: setup.waitingForNpcap
        onTriggered: setup.checkNpcap()
    }

    ScrollView {
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true

        ColumnLayout {
            width: parent.width
            spacing: 16

            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Text {
                        text: "WINDOWS LAB SETUP"
                        color: Theme.text
                        font.pixelSize: 28
                        font.weight: Font.DemiBold
                    }
                    Text {
                        text: "Discover connected devices, choose targets, and let ChaosNet build the real allowlist."
                        color: Theme.textSecondary
                        font.pixelSize: 12
                    }
                }
                StatusPill {
                    text: setup.networkReady ? "NETWORK DETECTED" : "ACTION NEEDED"
                    tone: setup.networkReady ? Theme.success : Theme.warning
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Repeater {
                    model: [
                        { number: "01", label: "CURRENT NETWORK", active: true },
                        { number: "02", label: "SELECT TARGETS", active: setup.selectedCount > 0 },
                        { number: "03", label: "AUTHORIZE & CONFIGURE", active: setup.authorized }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.preferredHeight: 48
                        radius: Theme.radiusSm
                        color: modelData.active ? Theme.accentWash : "#101E29"
                        border.width: 1
                        border.color: modelData.active ? Theme.accent : Theme.border
                        RowLayout {
                            anchors { fill: parent; margins: 12 }
                            Text { text: modelData.number; color: modelData.active ? Theme.accent : Theme.textMuted; font.pixelSize: 10; font.family: "Consolas" }
                            Text { text: modelData.label; color: modelData.active ? Theme.text : Theme.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; Layout.fillWidth: true }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: setup.recoveryPending ? 254 : 224
                spacing: 14

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    highlighted: setup.networkReady
                    ColumnLayout {
                        anchors { fill: parent; margins: 18 }
                        spacing: 9
                        RowLayout {
                            Layout.fillWidth: true
                            LineIcon { name: "network"; stroke: Theme.accent; Layout.preferredWidth: 22; Layout.preferredHeight: 22 }
                            Text { text: "ACTIVE WINDOWS NETWORK"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold; Layout.fillWidth: true }
                            Button {
                                id: refreshButton
                                text: setup.refreshing ? "SCANNING " + setup.discoveryHostCount + " HOSTS..." : "DISCOVER DEVICES"
                                enabled: !setup.refreshing
                                Accessible.name: "Actively discover devices on the current bounded subnet"
                                onClicked: setup.refresh()
                                contentItem: Text { text: refreshButton.text; color: Theme.textSecondary; font.pixelSize: 9; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                background: Rectangle { radius: 7; color: "#162936"; border.width: 1; border.color: Theme.borderBright }
                            }
                        }
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 4
                            columnSpacing: 14
                            rowSpacing: 6
                            Text { text: "ADAPTER"; color: Theme.textMuted; font.pixelSize: 8 }
                            Text { text: "LOCAL IPV4"; color: Theme.textMuted; font.pixelSize: 8 }
                            Text { text: "SUBNET"; color: Theme.textMuted; font.pixelSize: 8 }
                            Text { text: "GATEWAY"; color: Theme.textMuted; font.pixelSize: 8 }
                            Text { text: setup.interfaceName; color: Theme.text; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                            Text { text: setup.localIPv4; color: Theme.text; font.pixelSize: 11; font.family: "Consolas"; Layout.fillWidth: true }
                            Text { text: setup.subnet; color: Theme.text; font.pixelSize: 11; font.family: "Consolas"; Layout.fillWidth: true }
                            Text { text: setup.gateway; color: Theme.text; font.pixelSize: 11; font.family: "Consolas"; Layout.fillWidth: true }
                        }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                        RowLayout {
                            Layout.fillWidth: true
                            BusyIndicator { visible: setup.refreshing; running: visible; Layout.preferredWidth: 24; Layout.preferredHeight: 24; Accessible.name: "Network discovery in progress" }
                            Text {
                                text: setup.refreshing ? "Actively checking each address on the local subnet. This can take a few seconds." : setup.networkMessage
                                color: setup.refreshing ? Theme.accent : setup.networkReady ? Theme.success : Theme.warning
                                font.pixelSize: 10
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                GlassCard {
                    Layout.preferredWidth: 410
                    Layout.fillHeight: true
                    ColumnLayout {
                        anchors { fill: parent; margins: 18 }
                        spacing: 9
                        Text { text: "REAL ENGINE PREREQUISITES"; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        RowLayout { Layout.fillWidth: true; Text { text: "Scapy packet engine"; color: Theme.textSecondary; font.pixelSize: 10; Layout.fillWidth: true } StatusPill { text: setup.scapyReady ? "READY" : "MISSING"; tone: setup.scapyReady ? Theme.success : Theme.warning } }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "Npcap capture driver"; color: Theme.textSecondary; font.pixelSize: 10; Layout.fillWidth: true }
                            Button {
                                id: npcapButton
                                visible: !setup.npcapReady
                                enabled: !setup.npcapInstalling
                                text: setup.npcapInstalling ? "DOWNLOADING..." : "INSTALL NPCAP"
                                Accessible.name: "Download and open the official signed Npcap installer"
                                onClicked: npcapDialog.open()
                                contentItem: Text { text: npcapButton.text; color: Theme.accent; font.pixelSize: 8; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                background: Rectangle { radius: 7; color: Theme.accentWash; border.width: 1; border.color: Theme.accent; opacity: npcapButton.enabled ? 1 : .55 }
                            }
                            StatusPill { visible: setup.npcapReady; text: "READY"; tone: Theme.success }
                        }
                        RowLayout {
                            visible: !setup.npcapReady
                            Layout.fillWidth: true
                            BusyIndicator { visible: setup.npcapInstalling; running: visible; Layout.preferredWidth: 22; Layout.preferredHeight: 22; Accessible.name: "Npcap download in progress" }
                            Text { text: setup.npcapInstallMessage; color: setup.legacyWinPcap ? Theme.warning : Theme.textMuted; font.pixelSize: 9; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Button {
                                text: "OPEN SITE"
                                Accessible.name: "Open the official Npcap download website"
                                onClicked: setup.openNpcapDownload()
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            Text { text: "Administrator access"; color: Theme.textSecondary; font.pixelSize: 10; Layout.fillWidth: true }
                            Button {
                                id: adminButton
                                visible: !setup.administrator
                                text: "RESTART AS ADMIN"
                                Accessible.name: "Restart ChaosNet with administrator access"
                                onClicked: setup.restartElevated()
                                contentItem: Text { text: adminButton.text; color: Theme.warning; font.pixelSize: 8; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                background: Rectangle { radius: 7; color: "#2A2518"; border.width: 1; border.color: Theme.warning }
                            }
                            StatusPill { visible: setup.administrator; text: "READY"; tone: Theme.success }
                        }
                        Button {
                            id: recoveryButton
                            visible: setup.recoveryPending
                            Layout.fillWidth: true
                            text: "RECOVER PREVIOUS SESSION"
                            enabled: setup.scapyReady && setup.npcapReady && setup.administrator
                            Accessible.name: "Recover the previous Windows relay session"
                            onClicked: setup.recoverPreviousSession()
                            contentItem: Text { text: recoveryButton.text; color: Theme.warning; font.pixelSize: 8; font.weight: Font.DemiBold; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            background: Rectangle { radius: 7; color: "#2A2518"; border.width: 1; border.color: Theme.warning; opacity: recoveryButton.enabled ? 1 : .5 }
                        }
                    }
                }
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 420
                spacing: 14

                GlassCard {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    ColumnLayout {
                        anchors { fill: parent; margins: 16 }
                        spacing: 9
                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                Layout.fillWidth: true
                                Text { text: "DEVICES DISCOVERED ON THIS NETWORK"; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                Text { text: "Active bounded discovery plus the Windows neighbor cache. The gateway is visible but protected."; color: Theme.textMuted; font.pixelSize: 9 }
                            }
                            StatusPill { text: setup.devices.length + " FOUND  /  " + setup.selectedCount + " OF 8 SELECTED"; tone: setup.selectedCount > 0 ? Theme.accent : Theme.textMuted }
                        }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                        Item {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            Text {
                                anchors.centerIn: parent
                                visible: deviceList.count === 0
                                text: setup.refreshing ? "Discovering devices on this subnet..." : "No devices answered discovery. Confirm they are awake, on this Wi-Fi, and client isolation is disabled."
                                color: Theme.textMuted
                                font.pixelSize: 10
                                wrapMode: Text.WordWrap
                                horizontalAlignment: Text.AlignHCenter
                                width: parent.width * .72
                            }
                            ListView {
                                id: deviceList
                                anchors.fill: parent
                                clip: true
                                spacing: 5
                                model: setup.devices
                                delegate: Button {
                                    id: deviceButton
                                    required property var modelData
                                    width: ListView.view.width
                                    height: 58
                                    enabled: deviceButton.modelData.targetable
                                    hoverEnabled: true
                                    Accessible.name: deviceButton.modelData.protected ? "Protected default gateway " + deviceButton.modelData.ip : (deviceButton.modelData.selected ? "Remove target " : "Select target ") + deviceButton.modelData.ip
                                    onClicked: setup.toggleTarget(deviceButton.modelData.id)
                                    contentItem: RowLayout {
                                        spacing: 10
                                        Rectangle {
                                            Layout.preferredWidth: 26; Layout.preferredHeight: 26; radius: 7
                                            color: deviceButton.modelData.selected ? Theme.accent : "#172A35"
                                            border.width: 1
                                            border.color: deviceButton.modelData.selected ? Theme.accent : Theme.borderBright
                                            LineIcon { anchors.centerIn: parent; visible: deviceButton.modelData.selected; name: "check"; stroke: "#041015"; width: 16; height: 16 }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 2
                                            Text { text: deviceButton.modelData.name; color: Theme.text; font.pixelSize: 11; font.weight: Font.DemiBold }
                                            Text { text: deviceButton.modelData.ip + "  ·  " + deviceButton.modelData.mac; color: Theme.textMuted; font.pixelSize: 9; font.family: "Consolas" }
                                        }
                                        StatusPill { text: deviceButton.modelData.protected ? "PROTECTED" : deviceButton.modelData.kind.toUpperCase(); tone: deviceButton.modelData.protected ? Theme.warning : Theme.textSecondary }
                                    }
                                    background: Rectangle {
                                        radius: 9
                                        color: deviceButton.modelData.selected ? Theme.accentWash : deviceButton.hovered ? "#172B39" : "#0D1C27"
                                        border.width: 1
                                        border.color: deviceButton.modelData.selected ? Theme.accent : Theme.border
                                        opacity: deviceButton.enabled ? 1 : .7
                                    }
                                }
                            }
                        }
                    }
                }

                GlassCard {
                    Layout.preferredWidth: 410
                    Layout.fillHeight: true
                    highlighted: true
                    ColumnLayout {
                        anchors { fill: parent; margins: 20 }
                        spacing: 12
                        Text { text: "ACTIVATION REVIEW"; color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                        Text { text: "Only the selected addresses will enter the relay. Your PC and default gateway remain protected management endpoints."; color: Theme.textSecondary; font.pixelSize: 10; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border }
                        RowLayout { Layout.fillWidth: true; Text { text: "Selected targets"; color: Theme.textMuted; font.pixelSize: 10; Layout.fillWidth: true } Text { text: setup.selectedCount; color: Theme.text; font.pixelSize: 16; font.family: "Consolas" } }
                        RowLayout { Layout.fillWidth: true; Text { text: "Maximum active time"; color: Theme.textMuted; font.pixelSize: 10; Layout.fillWidth: true } Text { text: setup.maxDuration + " seconds"; color: Theme.text; font.pixelSize: 11; font.family: "Consolas" } }
                        Slider {
                            Layout.fillWidth: true
                            from: 10; to: 600; stepSize: 10
                            value: setup.maxDuration
                            Accessible.name: "Maximum active relay duration in seconds"
                            onMoved: setup.setMaxDuration(Math.round(value))
                        }
                        CheckBox {
                            id: authorization
                            Layout.fillWidth: true
                            checked: setup.authorized
                            Accessible.name: text
                            text: "I confirm this is an isolated network I am authorized to disrupt."
                            onToggled: setup.setAuthorization(checked)
                            contentItem: Text { leftPadding: authorization.indicator.width + authorization.spacing; text: authorization.text; color: Theme.textSecondary; font.pixelSize: 10; wrapMode: Text.WordWrap; verticalAlignment: Text.AlignVCenter }
                        }
                        Item { Layout.fillHeight: true }
                        Text { text: setup.blocker; color: setup.canContinue ? Theme.success : Theme.warning; font.pixelSize: 10; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        PrimaryButton {
                            Layout.fillWidth: true
                            text: "CONFIGURE REAL WINDOWS LAB"
                            enabled: setup.canContinue
                            accessibleDescription: "Configure the real Windows lab for the selected devices"
                            onClicked: setup.configure()
                        }
                        Text { text: "Configuration alone does not redirect traffic. The baseline screen is the final activation step."; color: Theme.textMuted; font.pixelSize: 8; wrapMode: Text.WordWrap; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                    }
                }
            }
            Item { Layout.preferredHeight: 12 }
        }
    }

    Dialog {
        id: npcapDialog
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 64)
        modal: true
        closePolicy: Popup.CloseOnEscape
        padding: 0

        background: GlassCard { highlighted: true; glowColor: Theme.accent }

        contentItem: ColumnLayout {
            spacing: 16
            anchors.margins: 22

            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Rectangle {
                    width: 44; height: 44; radius: 13
                    color: Theme.accentWash
                    border.width: 1; border.color: Theme.accent
                    LineIcon { anchors.centerIn: parent; width: 21; height: 21; name: "shield"; stroke: Theme.accent }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 3
                    Text { text: "INSTALL NPCAP"; color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Text { text: "Required for the real Windows packet relay"; color: Theme.textMuted; font.pixelSize: 10 }
                }
            }

            Text {
                Layout.fillWidth: true
                text: "ChaosNet will download the current official installer directly from npcap.com, verify its Windows Authenticode publisher signature, and open the normal interactive installer. Review and accept Npcap's license in that installer."
                color: Theme.textSecondary
                font.pixelSize: 11
                wrapMode: Text.WordWrap
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                Button { text: "CANCEL"; Accessible.name: "Cancel Npcap installation"; onClicked: npcapDialog.close() }
                Button { text: "OPEN OFFICIAL SITE"; Accessible.name: "Open official Npcap website"; onClicked: { npcapDialog.close(); setup.openNpcapDownload() } }
                Item { Layout.fillWidth: true }
                PrimaryButton {
                    text: "DOWNLOAD & OPEN"
                    accessibleDescription: "Download and open the signed official Npcap installer"
                    onClicked: { npcapDialog.close(); setup.installNpcap() }
                }
            }
        }
    }
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "."
import "components"
import "pages"

ApplicationWindow {
    id: window
    width: 1440
    height: 900
    minimumWidth: 1120
    minimumHeight: 700
    visible: true
    title: "ChaosNet — Network Chaos & Recovery Laboratory"
    color: Theme.canvas

    Shortcut { sequence: "Ctrl+P"; onActivated: lab.toggleCommandPalette() }
    Shortcut { sequence: "Ctrl+N"; onActivated: lab.navigate("experiment") }
    Shortcut { sequence: "Ctrl+E"; onActivated: lab.exportReport() }
    Shortcut { sequence: "Ctrl+R"; onActivated: lab.replayLast() }
    Shortcut { sequence: "Escape"; onActivated: lab.closeCommandPalette() }

    Canvas {
        anchors.fill: parent
        onPaint: {
            const ctx=getContext("2d");ctx.reset();ctx.fillStyle=Theme.canvas;ctx.fillRect(0,0,width,height)
            let g=ctx.createRadialGradient(width*.80,height*.06,0,width*.80,height*.06,width*.54);g.addColorStop(0,"#3659A6FF");g.addColorStop(.28,"#242E72B8");g.addColorStop(.62,"#10152E54");g.addColorStop(1,"#00030812");ctx.fillStyle=g;ctx.fillRect(0,0,width,height)
            let a=ctx.createRadialGradient(width*.08,height*.92,0,width*.08,height*.92,width*.46);a.addColorStop(0,"#2A35C9D4");a.addColorStop(.4,"#14317A8A");a.addColorStop(1,"#00030812");ctx.fillStyle=a;ctx.fillRect(0,0,width,height)
            let v=ctx.createRadialGradient(width*.46,height*.52,0,width*.46,height*.52,width*.34);v.addColorStop(0,"#174F46A4");v.addColorStop(1,"#00030812");ctx.fillStyle=v;ctx.fillRect(0,0,width,height)
            ctx.strokeStyle="#102B4A5F";ctx.lineWidth=1
            for(let x=0;x<width;x+=64){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,height);ctx.stroke()}
            for(let y=0;y<height;y+=64){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke()}
        }
    }

    RowLayout {
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: sidebar
            property bool compact: window.width < 1250
            visible: lab.page !== "setup"
            Layout.preferredWidth: compact ? 78 : 222
            Layout.fillHeight: true
            color: "#B70A1522"
            border.width: 1
            border.color: Theme.border

            ColumnLayout {
                anchors { fill: parent; margins: 14 }
                spacing: 7
                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 64
                    spacing: 12
                    Rectangle {
                        Layout.preferredWidth: 42; Layout.preferredHeight: 42; radius: 13
                        color: Theme.accentWash; border.width: 1; border.color: "#435ED5E8"
                        Canvas {
                            anchors.fill: parent
                            onPaint: { const c=getContext("2d");c.reset();c.strokeStyle=Theme.accent;c.lineWidth=2;c.lineCap="round";c.beginPath();c.moveTo(7,22);c.lineTo(14,22);c.lineTo(18,12);c.lineTo(24,31);c.lineTo(28,20);c.lineTo(35,20);c.stroke() }
                        }
                    }
                    ColumnLayout {
                        visible: !sidebar.compact; spacing: 0; Layout.fillWidth: true
                        Text { text: "CHAOSNET"; color: Theme.text; font.pixelSize: 16; font.weight: Font.Bold; font.letterSpacing: 1.2 }
                        Text { text: "RECOVERY LAB"; color: Theme.textMuted; font.pixelSize: 8; font.weight: Font.DemiBold; font.letterSpacing: 1.3 }
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border; Layout.topMargin: 2; Layout.bottomMargin: 10 }
                SideNavButton { compact: sidebar.compact; text: "Overview"; iconName: "overview"; selected: lab.page === "overview"; onClicked: lab.navigate("overview") }
                SideNavButton { compact: sidebar.compact; text: "Network"; iconName: "network"; selected: lab.page === "network"; onClicked: lab.navigate("network") }
                SideNavButton { compact: sidebar.compact; text: "Devices"; iconName: "devices"; selected: lab.page === "devices"; onClicked: lab.navigate("devices") }
                SideNavButton { compact: sidebar.compact; text: "Experiments"; iconName: "experiment"; selected: lab.page === "experiment"; onClicked: lab.navigate("experiment") }
                SideNavButton { compact: sidebar.compact; text: "Live Lab"; iconName: "live"; selected: lab.page === "live"; onClicked: lab.navigate("live") }
                SideNavButton { compact: sidebar.compact; text: "History"; iconName: "history"; selected: lab.page === "history"; onClicked: lab.navigate("history") }
                SideNavButton { compact: sidebar.compact; text: "Reports"; iconName: "report"; selected: lab.page === "reports"; onClicked: lab.navigate("reports") }
                Item { Layout.fillHeight: true }
                Rectangle {
                    visible: !sidebar.compact
                    Layout.fillWidth: true; Layout.preferredHeight: 92; radius: 12; color: "#121F303B"; border.width: 1; border.color: Theme.border
                    ColumnLayout { anchors { fill: parent; margins: 12 } spacing: 4; RowLayout { Rectangle { width: 7; height: 7; radius: 4; color: Theme.success } Text { text: "BACKEND READY"; color: Theme.success; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .7 } } Text { text: lab.backendName; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold } Text { text: lab.backendSafetyLabel; color: Theme.textMuted; font.pixelSize: 9 } }
                }
                SideNavButton { compact: sidebar.compact; text: "Settings"; iconName: "settings"; selected: lab.page === "settings"; onClicked: lab.navigate("settings") }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 68
                color: "#8F0A1522"
                border.width: 1
                border.color: Theme.border
                RowLayout {
                    anchors { fill: parent; leftMargin: 26; rightMargin: 26 }
                    spacing: 16
                    Text { text: "DEGRADE"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                    Text { text: "→"; color: Theme.borderBright; font.pixelSize: 12 }
                    Text { text: "OBSERVE"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                    Text { text: "→"; color: Theme.borderBright; font.pixelSize: 12 }
                    Text { text: "RECOVER"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.1 }
                    Item { Layout.fillWidth: true }
                    Button {
                        id: commandButton
                        visible: lab.page !== "setup"
                        implicitWidth: 216; implicitHeight: 36; hoverEnabled: true
                        Accessible.name: "Open command deck"
                        contentItem: RowLayout { LineIcon { name: "search"; width: 17; height: 17 } Text { text: "Command deck"; color: Theme.textSecondary; font.pixelSize: 11; Layout.fillWidth: true } Rectangle { width: 48; height: 22; radius: 6; color: "#172A36"; border.width: 1; border.color: Theme.border; Text { anchors.centerIn: parent; text: "Ctrl P"; color: Theme.textMuted; font.pixelSize: 8 } } }
                        background: Rectangle { radius: 9; color: commandButton.hovered ? "#172B38" : "#0D1C26"; border.width: 1; border.color: commandButton.activeFocus ? Theme.accent : Theme.border }
                        onClicked: lab.toggleCommandPalette()
                    }
                    StatusPill { text: lab.page === "setup" ? "SETUP REQUIRED" : lab.stateLabel; tone: lab.page === "setup" ? Theme.warning : lab.state === "RUNNING" ? Theme.danger : lab.state === "RECOVERY" ? Theme.warning : lab.state === "COMPLETE" ? Theme.success : Theme.accent; pulsing: lab.isChaosActive }
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Loader {
                    id: pageLoader
                    anchors { fill: parent; margins: window.width < 1250 ? 20 : 26 }
                    sourceComponent: lab.page === "setup" ? windowsSetupPage : lab.page === "overview" ? overviewPage : lab.page === "network" ? networkPage : lab.page === "devices" ? devicesPage : lab.page === "experiment" ? configurePage : lab.page === "live" ? livePage : lab.page === "history" ? historyPage : lab.page === "reports" ? reportsPage : settingsPage
                    opacity: 1
                    Behavior on opacity { NumberAnimation { duration: lab.reducedMotion ? 0 : Theme.fast; easing.type: Easing.OutCubic } }
                }
                Component { id: windowsSetupPage; WindowsSetupPage {} }
                Component { id: overviewPage; OverviewPage {} }
                Component { id: networkPage; NetworkPage {} }
                Component { id: devicesPage; DevicesPage {} }
                Component { id: configurePage; ConfigurePage {} }
                Component { id: livePage; LiveLabPage {} }
                Component { id: historyPage; HistoryPage {} }
                Component { id: reportsPage; ReportsPage {} }
                Component { id: settingsPage; SettingsPage {} }
            }

            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 30
                color: "#D607131C"
                border.width: 1
                border.color: Theme.border
                RowLayout {
                    anchors { fill: parent; leftMargin: 18; rightMargin: 18 }
                    Rectangle { width: 6; height: 6; radius: 3; color: lab.page === "setup" ? Theme.warning : Theme.success }
                    Text { text: lab.statusMessage; color: Theme.textMuted; font.pixelSize: 9; elide: Text.ElideRight; Layout.fillWidth: true }
                    Text { text: lab.dataModeLabel; color: Theme.accent; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: .8 }
                    Text { text: "v0.1.0"; color: Theme.textMuted; font.pixelSize: 9 }
                }
            }
        }
    }

    Rectangle {
        id: paletteOverlay
        visible: lab.commandPaletteOpen
        anchors.fill: parent
        color: "#A000070C"
        z: 100
        MouseArea { anchors.fill: parent; onClicked: lab.closeCommandPalette() }
        GlassCard {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: parent.top
            anchors.topMargin: 110
            width: Math.min(620, parent.width - 80)
            height: 450
            highlighted: true
            MouseArea { anchors.fill: parent; acceptedButtons: Qt.NoButton }
            ColumnLayout {
                anchors { fill: parent; margins: 18 }
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    LineIcon { name: "search"; stroke: Theme.accent; width: 21; height: 21 }
                    TextField {
                        id: commandSearch
                        Layout.fillWidth: true
                        placeholderText: "Type a command…"
                        color: Theme.text
                        font.pixelSize: 15
                        focus: paletteOverlay.visible
                        background: Rectangle { color: "transparent" }
                        onTextChanged: commandList.currentIndex = 0
                    }
                    Rectangle { width: 36; height: 24; radius: 6; color: "#182A36"; Text { anchors.centerIn: parent; text: "ESC"; color: Theme.textMuted; font.pixelSize: 8 } }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: Theme.border }
                Text { text: "COMMANDS"; color: Theme.textMuted; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 1.0; Layout.topMargin: 4 }
                ListView {
                    id: commandList
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 5
                    model: ["New Experiment", "Open Network", "Open Devices", "Start Baseline", "Stop & Recover", "Open History", "Replay Last Experiment", "Export Report", "Open Settings"].filter(function(item){ return item.toLowerCase().indexOf(commandSearch.text.toLowerCase()) >= 0 })
                    currentIndex: 0
                    Keys.onReturnPressed: if (currentItem) lab.executeCommand(currentItem.command)
                    delegate: Rectangle {
                        required property string modelData
                        property string command: modelData
                        width: ListView.view.width; height: 44; radius: 9
                        color: ListView.isCurrentItem ? Theme.accentWash : hover.hovered ? "#162A38" : "transparent"
                        HoverHandler { id: hover }
                        RowLayout { anchors { fill: parent; margins: 11 } Text { text: modelData; color: Theme.text; font.pixelSize: 12; Layout.fillWidth: true } LineIcon { name: "chevron"; stroke: Theme.textMuted; width: 15; height: 15 } }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: lab.executeCommand(modelData) }
                    }
                }
                Text { text: "↑↓ navigate  ·  Enter run  ·  Esc close"; color: Theme.textMuted; font.pixelSize: 9 }
            }
        }
    }
}

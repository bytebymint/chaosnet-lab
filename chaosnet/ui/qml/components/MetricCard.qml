import QtQuick
import ".."

GlassCard {
    id: root
    property string label: "LATENCY"
    property string value: "—"
    property string detail: ""
    property color accent: Theme.accent
    implicitHeight: 114
    glowColor: root.accent
    Rectangle {
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; leftMargin: 1; topMargin: 18; bottomMargin: 18 }
        width: 3
        radius: 2
        color: root.accent
        opacity: .82
    }
    Column {
        anchors { left: parent.left; right: parent.right; top: parent.top; leftMargin: 21; rightMargin: 18; topMargin: 18 }
        spacing: 8
        Text { text: root.label; color: Theme.textMuted; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1.2 }
        Text { text: root.value; color: Theme.text; font.pixelSize: 27; font.weight: Font.DemiBold; font.family: "Consolas" }
        Text { text: root.detail; color: root.accent; font.pixelSize: 11 }
    }
}

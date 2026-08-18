import QtQuick
import QtQuick.Controls
import ".."

Button {
    id: root
    property bool danger: false
    property bool quiet: false
    property string accessibleDescription: text
    implicitHeight: 46
    implicitWidth: Math.max(132, label.implicitWidth + 42)
    hoverEnabled: true
    Accessible.name: accessibleDescription
    Accessible.role: Accessible.Button

    contentItem: Text {
        id: label
        text: root.text
        color: !root.enabled ? Theme.textMuted : root.quiet ? Theme.textSecondary : (root.danger ? "#16090C" : "#041015")
        font.pixelSize: 12
        font.weight: Font.DemiBold
        font.letterSpacing: 0.8
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }

    background: Rectangle {
        radius: Theme.radiusSm
        color: !root.enabled ? "#172732" : root.quiet ? (root.hovered ? "#263B4B" : "#182A37") : root.danger ? (root.down ? "#E95A69" : Theme.danger) : (root.down ? Theme.accent : Theme.accentStrong)
        border.width: root.quiet || root.activeFocus ? 1 : 0
        border.color: root.activeFocus ? Theme.accent : Theme.borderBright
        opacity: root.enabled ? 1 : 0.52
        Behavior on color { ColorAnimation { duration: lab.reducedMotion ? 0 : Theme.fast } }
    }
}


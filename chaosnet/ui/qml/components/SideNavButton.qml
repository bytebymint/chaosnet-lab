import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."

Button {
    id: root
    property string iconName: "overview"
    property bool compact: false
    property bool selected: false
    implicitHeight: 46
    implicitWidth: compact ? 52 : 180
    hoverEnabled: true
    Accessible.name: text
    ToolTip.visible: compact && hovered
    ToolTip.text: text
    contentItem: RowLayout {
        spacing: 13
        LineIcon { name: root.iconName; stroke: root.selected ? Theme.accent : Theme.textSecondary; Layout.preferredWidth: 20; Layout.preferredHeight: 20 }
        Text { visible: !root.compact; text: root.text; color: root.selected ? Theme.text : Theme.textSecondary; font.pixelSize: 13; font.weight: root.selected ? Font.DemiBold : Font.Normal; Layout.fillWidth: true }
        Rectangle { visible: root.selected && !root.compact; width: 3; height: 18; radius: 2; color: Theme.accent }
    }
    background: Rectangle {
        radius: Theme.radiusSm
        color: root.selected ? Theme.accentWash : root.hovered ? "#162A38" : "transparent"
        border.width: root.activeFocus ? 1 : 0
        border.color: Theme.accent
        Behavior on color { ColorAnimation { duration: lab.reducedMotion ? 0 : Theme.fast } }
    }
}


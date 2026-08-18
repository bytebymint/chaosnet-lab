import QtQuick
import ".."

Rectangle {
    id: root
    property bool interactive: false
    property bool highlighted: false
    property color glowColor: Theme.accent
    default property alias contentData: content.data
    radius: Theme.radiusLg
    color: "transparent"
    clip: true
    gradient: Gradient {
        orientation: Gradient.Vertical
        GradientStop {
            position: 0
            color: root.highlighted
                ? Qt.rgba(root.glowColor.r, root.glowColor.g, root.glowColor.b, .18)
                : (hover.hovered && root.interactive ? Theme.surfaceHover : Theme.glassTop)
        }
        GradientStop { position: .48; color: root.highlighted ? Theme.surfaceStrong : Theme.surface }
        GradientStop { position: 1; color: Theme.glassBottom }
    }
    border.width: 1
    border.color: highlighted || (hover.hovered && interactive)
        ? Qt.rgba(glowColor.r, glowColor.g, glowColor.b, .62)
        : Theme.border
    scale: hover.hovered && interactive ? 1.006 : 1.0
    antialiasing: true

    Rectangle {
        anchors { right: parent.right; top: parent.top; rightMargin: -root.width * .08; topMargin: -root.width * .20 }
        width: Math.max(120, root.width * .48)
        height: width
        radius: width / 2
        color: Qt.rgba(root.glowColor.r, root.glowColor.g, root.glowColor.b, root.highlighted ? .13 : .055)
    }

    Rectangle {
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 }
        height: 1
        radius: parent.radius
        color: "#70FFFFFF"
    }

    Rectangle {
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; margins: 1 }
        width: 1
        radius: parent.radius
        color: "#28FFFFFF"
    }

    Item { id: content; anchors.fill: parent; z: 2 }
    HoverHandler { id: hover; enabled: root.interactive }
    Behavior on border.color { ColorAnimation { duration: lab.reducedMotion ? 0 : Theme.fast } }
    Behavior on scale { NumberAnimation { duration: lab.reducedMotion ? 0 : Theme.fast; easing.type: Easing.OutCubic } }
}

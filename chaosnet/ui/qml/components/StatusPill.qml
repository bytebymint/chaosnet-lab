import QtQuick
import QtQuick.Layouts
import ".."

Rectangle {
    id: root
    property string text: "READY"
    property color tone: Theme.success
    property bool pulsing: false
    implicitWidth: row.implicitWidth + 22
    implicitHeight: 30
    radius: 15
    color: Qt.rgba(tone.r, tone.g, tone.b, 0.10)
    border.color: Qt.rgba(tone.r, tone.g, tone.b, 0.35)
    border.width: 1
    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 8
        Rectangle {
            width: 7; height: 7; radius: 4; color: root.tone
            SequentialAnimation on opacity {
                running: root.pulsing && !lab.reducedMotion
                loops: Animation.Infinite
                NumberAnimation { to: .35; duration: 700; easing.type: Easing.InOutSine }
                NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
            }
        }
        Text { text: root.text; color: root.tone; font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: .7 }
    }
}


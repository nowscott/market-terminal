import QtQuick
import "../theme.js" as T

Rectangle {
    id: root
    property string text: ""
    property color fg: T.colors.secondary
    property color bg: T.hexA(T.colors.neutral, 0.10)
    property color borderColor: "transparent"
    property int fontSize: 11
    property int hPad: 9
    property int vPad: 4
    implicitWidth: label.implicitWidth + hPad * 2
    implicitHeight: label.implicitHeight + vPad * 2
    width: implicitWidth
    height: implicitHeight
    radius: 6
    color: bg
    border.width: borderColor.a > 0 ? 1 : 0
    border.color: borderColor

    Text {
        id: label
        anchors.centerIn: parent
        text: root.text
        color: root.fg
        font.family: T.fonts.ui
        font.pixelSize: root.fontSize
        font.weight: Font.Medium
        renderType: Text.QtRendering
    }
}

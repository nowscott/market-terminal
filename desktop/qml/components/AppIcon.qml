import QtQuick
import "../theme.js" as T

Text {
    id: root
    property string name: ""
    property string glyph: ""
    property color tint: T.colors.secondary
    property real iconSize: 18

    text: glyph !== "" ? glyph : T.icon(name)
    color: tint
    font.family: T.fonts.icon
    font.pixelSize: iconSize
    font.weight: Font.Normal
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
    renderType: Text.QtRendering
    antialiasing: true
    Accessible.name: name
}

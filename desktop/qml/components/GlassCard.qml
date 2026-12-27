import QtQuick
import "../theme.js" as T

Rectangle {
    id: card
    property bool interactive: false
    property bool hovered: false
    property color accent: T.colors.accent
    property color topColor: "#141414"
    property color bottomColor: "#0E0E0E"
    property real corner: 20
    property color stroke: T.colors.border

    radius: corner
    color: "transparent"
    border.width: 1
    border.color: hovered && interactive ? T.colors.borderHi : stroke
    gradient: Gradient {
        GradientStop { position: 0.0; color: card.topColor }
        GradientStop { position: 1.0; color: card.bottomColor }
    }
    antialiasing: true

    HoverHandler {
        enabled: card.interactive
        cursorShape: card.interactive ? Qt.PointingHandCursor : Qt.ArrowCursor
        onHoveredChanged: card.hovered = hovered
    }
    Behavior on border.color { ColorAnimation { duration: 160 } }
}

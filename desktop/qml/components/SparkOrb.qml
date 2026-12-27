import QtQuick
import "../theme.js" as T

Item {
    id: root
    property color orbColor: T.colors.accent
    property real orbSize: 200
    property bool animated: true
    implicitWidth: orbSize
    implicitHeight: orbSize

    Canvas {
        id: canvas
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            var w = width
            var h = height
            ctx.clearRect(0, 0, w, h)
            var cx = w / 2
            var cy = h / 2
            var c = root.orbColor
            var rad = ctx.createRadialGradient(cx, cy, 0, cx, cy, w * 0.5)
            rad.addColorStop(0.0, T.rgba(c, 0.24))
            rad.addColorStop(0.36, T.rgba(c, 0.10))
            rad.addColorStop(0.72, T.rgba(c, 0.025))
            rad.addColorStop(1.0, T.rgba(c, 0.0))
            ctx.fillStyle = rad
            ctx.beginPath()
            ctx.arc(cx, cy, w * 0.5, 0, Math.PI * 2)
            ctx.fill()
            ctx.lineWidth = 1
            for (var i = 0; i < 3; i++) {
                ctx.beginPath()
                ctx.arc(cx, cy, w * (0.22 + i * 0.09), 0, Math.PI * 2)
                ctx.strokeStyle = T.rgba(c, 0.15 - i * 0.035)
                ctx.stroke()
            }
            function star(px, py, r, alpha) {
                ctx.strokeStyle = T.rgba(c, alpha)
                ctx.lineWidth = 1.2
                ctx.beginPath()
                ctx.moveTo(px - r, py)
                ctx.lineTo(px + r, py)
                ctx.moveTo(px, py - r)
                ctx.lineTo(px, py + r)
                ctx.stroke()
                ctx.beginPath()
                ctx.arc(px, py, 1.6, 0, Math.PI * 2)
                ctx.fillStyle = T.rgba(c, alpha + 0.2)
                ctx.fill()
            }
            star(cx + w * 0.19, cy - h * 0.23, 8, 0.65)
            star(cx - w * 0.27, cy + h * 0.14, 5, 0.45)
            star(cx + w * 0.08, cy + h * 0.29, 4, 0.38)
            star(cx - w * 0.11, cy - h * 0.26, 3.5, 0.36)
        }
    }
    RotationAnimator {
        target: canvas
        from: 0
        to: 360
        duration: 110000
        loops: Animation.Infinite
        running: root.animated && root.visible
    }
    onOrbColorChanged: canvas.requestPaint()
}

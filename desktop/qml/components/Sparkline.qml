import QtQuick
import "../theme.js" as T

Item {
    id: root
    property var points: []
    property string colorHex: T.colors.silver
    property bool fill: true
    property real strokeWidth: 1.8

    Canvas {
        id: canvas
        anchors.fill: parent
        opacity: (root.points && root.points.length > 1) ? 1 : 0
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var pts = root.points || []
            if (pts.length < 2) return
            var lo = Math.min.apply(null, pts)
            var hi = Math.max.apply(null, pts)
            if (hi === lo) { hi += 1; lo -= 1 }
            var pad = 3
            var w = width
            var h = height
            var count = pts.length
            function px(i) { return i / (count - 1) * w }
            function py(v) { return pad + (hi - v) / (hi - lo) * (h - pad * 2) }
            if (root.fill) {
                ctx.beginPath()
                ctx.moveTo(px(0), py(pts[0]))
                for (var i = 1; i < count; i++) ctx.lineTo(px(i), py(pts[i]))
                ctx.lineTo(w, h)
                ctx.lineTo(0, h)
                ctx.closePath()
                var grad = ctx.createLinearGradient(0, 0, 0, h)
                grad.addColorStop(0.0, T.rgba(root.colorHex, 0.22))
                grad.addColorStop(1.0, T.rgba(root.colorHex, 0.0))
                ctx.fillStyle = grad
                ctx.fill()
            }
            ctx.beginPath()
            ctx.moveTo(px(0), py(pts[0]))
            for (var j = 1; j < count; j++) ctx.lineTo(px(j), py(pts[j]))
            ctx.strokeStyle = root.colorHex
            ctx.lineWidth = root.strokeWidth
            ctx.lineJoin = "round"
            ctx.lineCap = "round"
            ctx.stroke()
            ctx.beginPath()
            ctx.arc(px(count - 1), py(pts[count - 1]), 2.0, 0, Math.PI * 2)
            ctx.fillStyle = root.colorHex
            ctx.fill()
        }
    }
    onPointsChanged: canvas.requestPaint()
    onColorHexChanged: canvas.requestPaint()
}

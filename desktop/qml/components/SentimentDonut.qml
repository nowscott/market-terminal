import QtQuick
import "../theme.js" as T

Item {
    id: root
    property real positive: 0
    property real neutral: 0
    property real negative: 0
    property real total: positive + neutral + negative
    property real thickness: 12

    Canvas {
        id: canvas
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var cx = width / 2
            var cy = height / 2
            var radius = Math.min(width, height) / 2 - root.thickness / 2 - 2
            ctx.lineWidth = root.thickness
            ctx.beginPath()
            ctx.arc(cx, cy, radius, 0, Math.PI * 2)
            ctx.strokeStyle = "rgba(255,255,255,0.06)"
            ctx.stroke()
            var total = Math.max(0.0001, root.positive + root.neutral + root.negative)
            var segs = [
                [root.positive, T.colors.up],
                [root.neutral, "#909090"],
                [root.negative, T.colors.down]
            ]
            var start = -Math.PI / 2
            var gap = segs.filter(function(s) { return s[0] > 0 }).length > 1 ? 0.035 : 0
            for (var i = 0; i < segs.length; i++) {
                var frac = segs[i][0] / total
                if (frac <= 0) continue
                var end = start + Math.PI * 2 * frac
                ctx.beginPath()
                ctx.arc(cx, cy, radius, start + gap / 2, end - gap / 2, false)
                ctx.strokeStyle = segs[i][1]
                ctx.lineWidth = root.thickness
                ctx.lineCap = "butt"
                ctx.stroke()
                start = end
            }
        }
    }
    onPositiveChanged: canvas.requestPaint()
    onNeutralChanged: canvas.requestPaint()
    onNegativeChanged: canvas.requestPaint()
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: -5
        text: Math.round(root.total)
        color: T.colors.text
        font.family: T.fonts.num
        font.pixelSize: 24
        font.weight: Font.DemiBold
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.verticalCenter: parent.verticalCenter
        anchors.verticalCenterOffset: 17
        text: "篇情报"
        color: T.colors.muted
        font.family: T.fonts.ui
        font.pixelSize: 10
    }
}

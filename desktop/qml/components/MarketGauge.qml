import QtQuick
import "../theme.js" as T

Item {
    id: root
    property real value: 50
    property string label: "中性"
    property real displayValue: value
    property color levelColor: T.tempColor(value)

    Behavior on displayValue { NumberAnimation { duration: 900; easing.type: Easing.OutCubic } }

    Canvas {
        id: canvas
        anchors.fill: parent
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections {
            target: root
            function onDisplayValueChanged() { canvas.requestPaint() }
            function onLevelColorChanged() { canvas.requestPaint() }
        }
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var cx = width / 2
            var cy = height * 0.64
            var radius = Math.min(width / 2 - 30, height * 0.46)
            var start = Math.PI * 0.79
            var sweep = Math.PI * 1.42
            function angle(v) { return start + sweep * T.clamp(v, 0, 100) / 100 }
            ctx.lineWidth = 9
            ctx.lineCap = "round"
            ctx.beginPath()
            ctx.arc(cx, cy, radius, start, start + sweep, false)
            ctx.strokeStyle = "rgba(255,255,255,0.06)"
            ctx.stroke()
            var grad = ctx.createLinearGradient(cx - radius, 0, cx + radius, 0)
            grad.addColorStop(0.0, T.colors.silver)
            grad.addColorStop(0.55, T.colors.accent)
            grad.addColorStop(1.0, T.colors.up)
            ctx.beginPath()
            ctx.arc(cx, cy, radius, start, angle(root.displayValue), false)
            ctx.strokeStyle = grad
            ctx.lineWidth = 9
            ctx.stroke()
            // 末端光点
            var a = angle(root.displayValue)
            var ex = cx + radius * Math.cos(a)
            var ey = cy + radius * Math.sin(a)
            ctx.beginPath()
            ctx.arc(ex, ey, 5.2, 0, Math.PI * 2)
            ctx.fillStyle = "#121212"
            ctx.fill()
            ctx.beginPath()
            ctx.arc(ex, ey, 2.6, 0, Math.PI * 2)
            ctx.fillStyle = root.levelColor
            ctx.fill()
            // 刻度
            for (var k = 0; k <= 10; k++) {
                var aa = start + sweep * k / 10
                var r1 = radius + 12
                var r2 = radius + (k % 5 === 0 ? 16 : 14)
                ctx.beginPath()
                ctx.moveTo(cx + r1 * Math.cos(aa), cy + r1 * Math.sin(aa))
                ctx.lineTo(cx + r2 * Math.cos(aa), cy + r2 * Math.sin(aa))
                ctx.strokeStyle = k % 5 === 0 ? "rgba(255,255,255,0.28)" : "rgba(255,255,255,0.13)"
                ctx.lineWidth = 1
                ctx.stroke()
            }
        }
    }
    Text {
        id: big
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.64 - 49
        text: Math.round(root.displayValue)
        color: T.colors.text
        font.family: T.fonts.num
        font.pixelSize: 54
        font.weight: Font.DemiBold
        renderType: Text.QtRendering
    }
    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height * 0.64 + 18
        text: "/ 100  ·  " + root.label
        color: root.levelColor
        font.family: T.fonts.ui
        font.pixelSize: 12
        font.weight: Font.Medium
    }
    Text {
        anchors.left: parent.left
        anchors.leftMargin: 10
        y: parent.height * 0.64 + 40
        text: "0"
        color: T.colors.muted
        font.family: T.fonts.num
        font.pixelSize: 10
    }
    Text {
        anchors.right: parent.right
        anchors.rightMargin: 8
        y: parent.height * 0.64 + 40
        text: "100"
        color: T.colors.muted
        font.family: T.fonts.num
        font.pixelSize: 10
    }
}

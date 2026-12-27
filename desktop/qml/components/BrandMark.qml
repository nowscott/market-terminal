import QtQuick
import "../theme.js" as T

Item {
    id: root
    property real markSize: 40
    implicitWidth: markSize
    implicitHeight: markSize

    // 纯黑白的三根上升 K 线：不依赖文字也能辨认的行情终端标记。
    Rectangle {
        anchors.fill: parent
        radius: root.markSize * 0.32
        antialiasing: true
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#FFFFFF" }
            GradientStop { position: 0.55; color: "#ECECEC" }
            GradientStop { position: 1.0; color: "#CFCFCF" }
        }
        border.width: 1
        border.color: T.hexA("#FFFFFF", 0.86)

        Canvas {
            anchors.fill: parent
            anchors.margins: root.markSize * 0.20
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            onPaint: {
                var ctx = getContext("2d")
                var w = width
                var h = height
                ctx.clearRect(0, 0, w, h)
                var ink = "#141414"
                var centers = [w * 0.18, w * 0.50, w * 0.82]
                var wickTop = [h * 0.34, h * 0.20, h * 0.08]
                var wickBottom = [h * 0.94, h * 0.82, h * 0.66]
                var bodyTop = [h * 0.50, h * 0.34, h * 0.18]
                var bodyBottom = [h * 0.80, h * 0.68, h * 0.50]
                var bodyW = Math.max(2.2, w * 0.23)
                ctx.strokeStyle = ink
                ctx.fillStyle = ink
                ctx.lineWidth = Math.max(1.2, w * 0.055)
                ctx.lineCap = "round"
                for (var i = 0; i < 3; i++) {
                    var x = centers[i]
                    ctx.beginPath()
                    ctx.moveTo(x, wickTop[i])
                    ctx.lineTo(x, wickBottom[i])
                    ctx.stroke()
                    ctx.fillRect(x - bodyW / 2, bodyTop[i], bodyW, Math.max(2, bodyBottom[i] - bodyTop[i]))
                }
            }
        }
    }
}

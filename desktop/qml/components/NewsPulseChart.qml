import QtQuick
import "../theme.js" as T

Item {
    id: root
    property var daily: []
    property int hoverIndex: -1
    property real padLeft: 30
    property real padRight: 8
    property real padTop: 8
    property real padBottom: 20

    function indexAt(mx, my) {
        var n = (daily || []).length
        if (n <= 0) return -1
        var plotW = width - padLeft - padRight
        if (mx < padLeft || mx > width - padRight) return -1
        return T.clamp(Math.floor((mx - padLeft) / (plotW / n)), 0, n - 1)
    }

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
            var rows = root.daily || []
            var n = rows.length
            if (n === 0) return
            var plotW = w - root.padLeft - root.padRight
            var plotH = h - root.padTop - root.padBottom
            var base = h - root.padBottom
            var maxCount = 1
            for (var a = 0; a < n; a++) maxCount = Math.max(maxCount, Number(rows[a].count || 0))
            ctx.font = "10px Bahnschrift"
            ctx.textAlign = "right"
            ctx.textBaseline = "middle"
            ctx.fillStyle = "rgba(218,218,218,0.36)"
            for (var g = 0; g <= 2; g++) {
                var gy = root.padTop + plotH * g / 2
                ctx.beginPath()
                ctx.moveTo(root.padLeft, gy + 0.5)
                ctx.lineTo(w - root.padRight, gy + 0.5)
                ctx.strokeStyle = "rgba(255,255,255,0.045)"
                ctx.lineWidth = 1
                ctx.stroke()
                ctx.fillText(String(Math.round(maxCount * (1 - g / 2))), root.padLeft - 1, gy)
            }
            var slot = plotW / n
            var barW = Math.max(2, Math.min(12, slot * 0.62))
            for (var i = 0; i < n; i++) {
                var r = rows[i]
                var x = root.padLeft + (i + 0.5) * slot - barW / 2
                var y = base
                var parts = [
                    [Number(r.negative || 0), T.colors.down, 0.84],
                    [Number(r.neutral || 0), "#8C8C8C", 0.62],
                    [Number(r.positive || 0), T.colors.up, 0.82]
                ]
                for (var p = 0; p < parts.length; p++) {
                    var cnt = parts[p][0]
                    if (cnt <= 0) continue
                    var segH = cnt / maxCount * plotH
                    ctx.fillStyle = T.rgba(parts[p][1], parts[p][2])
                    ctx.fillRect(x, y - segH, barW, segH)
                    y -= segH
                }
                if (i === root.hoverIndex) {
                    ctx.strokeStyle = T.rgba(T.colors.accent, 0.7)
                    ctx.lineWidth = 1
                    ctx.strokeRect(x - 1.5, root.padTop, barW + 3, plotH)
                }
            }
            ctx.font = "10px Bahnschrift"
            ctx.fillStyle = "rgba(196,196,196,0.44)"
            ctx.textBaseline = "alphabetic"
            var step = Math.max(1, Math.ceil(n / 6))
            for (var l = 0; l < n - 1; l += step) {
                if (n - 1 - l < step * 0.65) break
                var lx = root.padLeft + (l + 0.5) * slot
                ctx.textAlign = "center"
                ctx.fillText(rows[l].date, lx, h - 4)
            }
            if (n > 0) {
                ctx.textAlign = "right"
                ctx.fillText(rows[n - 1].date, w - root.padRight, h - 4)
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        onPositionChanged: {
            var idx = root.indexAt(mouseX, mouseY)
            if (idx !== root.hoverIndex) {
                root.hoverIndex = idx
                canvas.requestPaint()
            }
        }
        onExited: {
            root.hoverIndex = -1
            canvas.requestPaint()
        }
    }
    onDailyChanged: { hoverIndex = -1; canvas.requestPaint() }

    Rectangle {
        visible: root.hoverIndex >= 0 && root.hoverIndex < (root.daily || []).length
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.rightMargin: 4
        anchors.topMargin: 2
        width: hoverText.implicitWidth + 18
        height: hoverText.implicitHeight + 10
        radius: 7
        color: T.hexA("#090909", 0.92)
        border.color: T.colors.borderHi
        border.width: 1
        property var row: (root.hoverIndex >= 0 && root.hoverIndex < (root.daily || []).length) ? root.daily[root.hoverIndex] : ({})
        Text {
            id: hoverText
            anchors.centerIn: parent
            font.family: T.fonts.ui
            font.pixelSize: 10
            color: T.colors.textSoft
            text: {
                var r = hoverText.parent.row
                return (r.date_iso || r.date || "") + "  共 " + (r.count || 0) + " 篇 · 正 " + (r.positive || 0)
                    + " / 负 " + (r.negative || 0) + " · 均分 " + (r.score === undefined ? "—" : Number(r.score).toFixed(2))
            }
        }
    }
}

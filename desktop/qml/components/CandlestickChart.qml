import QtQuick
import "../theme.js" as T

Item {
    id: root
    property var candles: []
    property int visibleCount: 60
    property int hoverIndex: -1
    property real hoverY: -1
    property var shown: (candles && candles.length) ? candles.slice(Math.max(0, candles.length - visibleCount)) : []
    property real padLeft: 8
    property real padRight: 54
    property real padTop: 10
    property real padBottom: 20
    readonly property real plotW: Math.max(1, width - padLeft - padRight)

    function clearHover() {
        hoverIndex = -1
        hoverY = -1
    }
    function updateHover(mx, my) {
        var n = shown.length
        if (n <= 0 || mx < padLeft || mx > width - padRight) {
            clearHover()
            return
        }
        var idx = Math.floor((mx - padLeft) / ((width - padLeft - padRight) / n))
        idx = T.clamp(idx, 0, n - 1)
        hoverIndex = idx
        hoverY = my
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
            var data = root.shown || []
            var n = data.length
            if (n === 0) {
                ctx.fillStyle = "rgba(255,255,255,0.28)"
                ctx.font = "13px \"Microsoft YaHei UI\""
                ctx.textAlign = "center"
                ctx.textBaseline = "middle"
                ctx.fillText("K 线数据准备中…", w / 2, h / 2)
                return
            }
            var pl = root.padLeft
            var pr = w - root.padRight
            var pt = root.padTop
            var usable = h - pt - root.padBottom
            if (usable < 60) return
            var priceH = Math.floor(usable * 0.72)
            var gap = 10
            var volTop = pt + priceH + gap
            var volH = Math.max(14, usable - priceH - gap - 4)
            var volBottom = volTop + volH
            var plotW = pr - pl
            var slot = plotW / n
            var bodyW = Math.max(1.5, Math.min(9, slot * 0.62))

            var lo = Number(data[0].low)
            var hi = Number(data[0].high)
            for (var a = 1; a < n; a++) {
                lo = Math.min(lo, Number(data[a].low))
                hi = Math.max(hi, Number(data[a].high))
                var mas = ["ma5", "ma20", "ma60"]
                for (var m = 0; m < mas.length; m++) {
                    var mv = data[a][mas[m]]
                    if (mv !== null && mv !== undefined) {
                        lo = Math.min(lo, Number(mv))
                        hi = Math.max(hi, Number(mv))
                    }
                }
            }
            if (!(hi > lo)) { hi = lo + Math.max(1, Math.abs(lo) * 0.02); lo -= Math.max(1, Math.abs(lo) * 0.02) }
            var span = hi - lo
            var top = hi + span * 0.035
            var bottom = lo - span * 0.035
            function yOf(v) { return pt + (top - v) / (top - bottom) * priceH }
            function xOf(i) { return pl + (i + 0.5) * slot }
            var lastClose = Number(data[n - 1].close)
            var lastTagY = yOf(lastClose)

            // 价格网格与右侧坐标
            ctx.font = "11px Bahnschrift"
            ctx.textBaseline = "middle"
            ctx.textAlign = "left"
            for (var g = 0; g <= 3; g++) {
                var val = top - (top - bottom) * g / 3
                var gy = pt + priceH * g / 3
                ctx.beginPath()
                ctx.moveTo(pl, gy + 0.5)
                ctx.lineTo(pr, gy + 0.5)
                ctx.strokeStyle = "rgba(255,255,255,0.048)"
                ctx.lineWidth = 1
                ctx.stroke()
                if (Math.abs(gy - lastTagY) > 16) {
                    ctx.fillStyle = "rgba(218,218,218,0.44)"
                    ctx.fillText(T.fmtPrice(val, 2), pr + 8, gy)
                }
            }
            // 成交量区域底
            ctx.beginPath()
            ctx.moveTo(pl, volBottom + 0.5)
            ctx.lineTo(pr, volBottom + 0.5)
            ctx.strokeStyle = "rgba(255,255,255,0.06)"
            ctx.stroke()

            // K 线
            var maxVol = 0.000001
            for (var vI = 0; vI < n; vI++) maxVol = Math.max(maxVol, Number(data[vI].volume || 0))
            for (var i = 0; i < n; i++) {
                var r = data[i]
                var o = Number(r.open)
                var c = Number(r.close)
                var hh = Number(r.high)
                var ll = Number(r.low)
                var up = c >= o
                var col = up ? T.colors.up : T.colors.down
                var x = xOf(i)
                ctx.beginPath()
                ctx.moveTo(Math.round(x) + 0.5, yOf(hh))
                ctx.lineTo(Math.round(x) + 0.5, yOf(ll))
                ctx.strokeStyle = T.rgba(col, 0.78)
                ctx.lineWidth = 1
                ctx.stroke()
                var yo = yOf(o)
                var yc = yOf(c)
                var bh = Math.max(1.3, Math.abs(yc - yo))
                ctx.fillStyle = col
                ctx.fillRect(x - bodyW / 2, Math.min(yo, yc), bodyW, bh)
                // 成交量
                var vh = Number(r.volume || 0) / maxVol * volH
                ctx.fillStyle = T.rgba(col, up ? 0.34 : 0.42)
                ctx.fillRect(x - bodyW / 2, volBottom - vh, bodyW, Math.max(0.7, vh))
            }

            // 均线
            var lines = [["ma5", T.colors.accent], ["ma20", T.colors.ash], ["ma60", T.colors.smoke]]
            ctx.lineWidth = 1.25
            ctx.lineJoin = "round"
            for (var li = 0; li < lines.length; li++) {
                var key = lines[li][0]
                ctx.beginPath()
                var started = false
                for (var mi = 0; mi < n; mi++) {
                    var value = data[mi][key]
                    if (value === null || value === undefined) continue
                    var mx = xOf(mi)
                    var my = yOf(Number(value))
                    if (!started) { ctx.moveTo(mx, my); started = true }
                    else ctx.lineTo(mx, my)
                }
                ctx.strokeStyle = T.rgba(lines[li][1], 0.82)
                ctx.stroke()
            }

            // 最新价虚线
            var last = data[n - 1]
            var lastY = lastTagY
            var lastCol = T.changeColor(last.change_pct)
            ctx.save()
            ctx.setLineDash([3, 4])
            ctx.beginPath()
            ctx.moveTo(pl, lastY)
            ctx.lineTo(pr, lastY)
            ctx.strokeStyle = T.rgba(lastCol, 0.38)
            ctx.lineWidth = 1
            ctx.stroke()
            ctx.restore()
            ctx.fillStyle = lastCol
            ctx.fillRect(pr + 2, lastY - 9, 50, 18)
            ctx.fillStyle = "#080808"
            ctx.font = "600 11px Bahnschrift"
            ctx.textAlign = "center"
            ctx.textBaseline = "middle"
            ctx.fillText(T.fmtPrice(last.close, 2), pr + 27, lastY + 0.5)

            // 日期刻度
            ctx.font = "10px Bahnschrift"
            ctx.fillStyle = "rgba(196,196,196,0.44)"
            ctx.textBaseline = "alphabetic"
            var tickCount = 4
            for (var t = 0; t < tickCount; t++) {
                var idx = Math.round((n - 1) * t / (tickCount - 1))
                var tx = xOf(idx)
                if (t === 0) { ctx.textAlign = "left"; tx = pl + 2 }
                else if (t === tickCount - 1) { ctx.textAlign = "right"; tx = pr }
                else ctx.textAlign = "center"
                ctx.fillText(T.fmtDate(data[idx].date), tx, h - 4)
            }

            // 十字光标
            if (root.hoverIndex >= 0 && root.hoverIndex < n) {
                var hx = xOf(root.hoverIndex)
                ctx.save()
                ctx.setLineDash([4, 4])
                ctx.strokeStyle = "rgba(255,255,255,0.34)"
                ctx.lineWidth = 1
                ctx.beginPath()
                ctx.moveTo(hx, pt)
                ctx.lineTo(hx, volBottom)
                ctx.stroke()
                if (root.hoverY >= pt && root.hoverY <= pt + priceH) {
                    ctx.beginPath()
                    ctx.moveTo(pl, root.hoverY)
                    ctx.lineTo(pr, root.hoverY)
                    ctx.stroke()
                }
                ctx.restore()
                ctx.beginPath()
                ctx.arc(hx, yOf(Number(data[root.hoverIndex].close)), 3, 0, Math.PI * 2)
                ctx.fillStyle = T.colors.accentSoft
                ctx.fill()
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.CrossCursor
        onPositionChanged: root.updateHover(mouseX, mouseY)
        onExited: root.clearHover()
    }

    Rectangle {
        id: tip
        visible: root.hoverIndex >= 0 && root.hoverIndex < root.shown.length
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.leftMargin: root.padLeft + 6
        anchors.topMargin: root.padTop + 4
        width: tipText.implicitWidth + 22
        height: tipText.implicitHeight + 14
        radius: 8
        color: T.hexA("#090909", 0.94)
        border.width: 1
        border.color: T.hexA(T.colors.accent, 0.24)
        z: 5
        property var row: (root.hoverIndex >= 0 && root.hoverIndex < root.shown.length) ? root.shown[root.hoverIndex] : ({})
        Text {
            id: tipText
            anchors.centerIn: parent
            color: T.colors.textSoft
            font.family: T.fonts.ui
            font.pixelSize: 11
            lineHeight: 1.35
            text: {
                var r = tip.row
                return (r.date || "") + "   开 " + T.fmtPrice(r.open) + "  收 " + T.fmtPrice(r.close)
                    + "\n高 " + T.fmtPrice(r.high) + "  低 " + T.fmtPrice(r.low) + "  涨跌 " + T.fmtPct(r.change_pct)
                    + "   量 " + T.fmtVolume(r.volume)
            }
        }
    }

    onShownChanged: canvas.requestPaint()
    onHoverIndexChanged: canvas.requestPaint()
    onHoverYChanged: canvas.requestPaint()
}

import QtQuick
import "../theme.js" as T

Item {
    id: root
    property var sectors: []
    property int hoverIndex: -1
    property var rectsCache: []
    signal sectorClicked(var sector)

    function layout(items, x, y, w, h) {
        if (!items || items.length === 0) return []
        if (items.length === 1) {
            return [{ sector: items[0].sector, x: x, y: y, w: w, h: h }]
        }
        var total = 0
        for (var i = 0; i < items.length; i++) total += items[i].weight
        if (total <= 0) total = 1
        var bestK = 1
        var bestDiff = Number.MAX_VALUE
        var acc = 0
        for (var k = 1; k < items.length; k++) {
            acc += items[k - 1].weight
            var diff = Math.abs(acc / total - 0.5)
            if (diff < bestDiff) { bestDiff = diff; bestK = k }
        }
        var left = items.slice(0, bestK)
        var right = items.slice(bestK)
        var leftSum = 0
        for (var j = 0; j < left.length; j++) leftSum += left[j].weight
        var ratio = leftSum / total
        if (w >= h) {
            var wl = w * ratio
            return layout(left, x, y, wl, h).concat(layout(right, x + wl, y, w - wl, h))
        }
        var hl = h * ratio
        return layout(left, x, y, w, hl).concat(layout(right, x, y + hl, w, h - hl))
    }

    function fitText(ctx, text, maxWidth) {
        var t = String(text || "")
        if (ctx.measureText(t).width <= maxWidth) return t
        while (t.length > 1 && ctx.measureText(t + "…").width > maxWidth) t = t.slice(0, -1)
        return t + "…"
    }

    function indexAt(mx, my) {
        for (var i = 0; i < rectsCache.length; i++) {
            var r = rectsCache[i]
            if (mx >= r.x && mx <= r.x + r.w && my >= r.y && my <= r.y + r.h) return i
        }
        return -1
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
            var list = root.sectors || []
            if (!list.length) {
                root.rectsCache = []
                ctx.fillStyle = "rgba(255,255,255,0.28)"
                ctx.font = "13px \"Microsoft YaHei UI\""
                ctx.textAlign = "center"
                ctx.textBaseline = "middle"
                ctx.fillText("行业热度数据准备中…", w / 2, h / 2)
                return
            }
            var items = []
            for (var i = 0; i < list.length; i++) {
                var s = list[i]
                var wt = Number(s.amount || 0)
                if (!(wt > 0)) wt = 1 + Math.abs(Number(s.change_pct || 0)) * 1e8
                items.push({ sector: s, weight: wt })
            }
            items.sort(function(a, b) { return b.weight - a.weight })
            var rects = root.layout(items, 0, 0, w, h)
            root.rectsCache = rects
            for (var r = 0; r < rects.length; r++) {
                var it = rects[r]
                var sec = it.sector
                var rx = it.x + 2
                var ry = it.y + 2
                var rw = Math.max(0, it.w - 4)
                var rh = Math.max(0, it.h - 4)
                if (rw < 2 || rh < 2) continue
                var pct = Number(sec.change_pct || 0)
                var tone = pct >= 0 ? T.colors.up : T.colors.down
                var target = pct >= 0 ? "#79343E" : "#164B39"
                var t = T.clamp(0.16 + Math.abs(pct) / 5.5 * 0.76, 0.15, 0.92)
                var fill = T.mix("#1C1C1C", target, t)
                var grad = ctx.createLinearGradient(rx, ry, rx + rw, ry + rh)
                grad.addColorStop(0.0, T.mix(fill, "#FFFFFF", 0.075))
                grad.addColorStop(1.0, T.mix(fill, "#000000", 0.18))
                ctx.fillStyle = grad
                ctx.fillRect(rx, ry, rw, rh)
                if (r === root.hoverIndex) {
                    ctx.fillStyle = "rgba(255,255,255,0.055)"
                    ctx.fillRect(rx, ry, rw, rh)
                }
                ctx.strokeStyle = r === root.hoverIndex ? T.colors.accent : "rgba(255,255,255,0.075)"
                ctx.lineWidth = r === root.hoverIndex ? 1.6 : 1
                ctx.strokeRect(rx + 0.5, ry + 0.5, rw - 1, rh - 1)
                if (rw < 44 || rh < 30) continue
                var areaClass = Math.min(rw, rh)
                var nameSize = areaClass > 110 ? 15 : (areaClass > 68 ? 13 : 11)
                var pctSize = areaClass > 110 ? 21 : (areaClass > 68 ? 17 : 14)
                ctx.textAlign = "left"
                ctx.textBaseline = "top"
                ctx.font = "600 " + nameSize + "px \"Microsoft YaHei UI\""
                ctx.fillStyle = "rgba(244,244,244,0.94)"
                var name = root.fitText(ctx, sec.name, rw - 22)
                ctx.fillText(name, rx + 12, ry + 10)
                ctx.font = "600 " + pctSize + "px Bahnschrift"
                ctx.fillStyle = pct >= 0 ? "#FFD7DB" : "#C7F2DA"
                ctx.fillText(T.fmtPct(sec.change_pct), rx + 12, ry + 12 + nameSize + 5)
                if (rh > 88 && rw > 112) {
                    ctx.font = "11px \"Microsoft YaHei UI\""
                    ctx.fillStyle = "rgba(255,255,255,0.58)"
                    var leader = sec.leader ? "领涨 " + sec.leader + " " + T.fmtPct(sec.leader_pct) : T.fmtAmount(sec.amount)
                    ctx.fillText(root.fitText(ctx, leader, rw - 24), rx + 12, ry + 12 + nameSize + pctSize + 12)
                }
                if (it.w > 150 && rh > 127) {
                    ctx.font = "10px \"Microsoft YaHei UI\""
                    ctx.fillStyle = "rgba(255,255,255,0.36)"
                    ctx.fillText("成交额 " + T.fmtAmount(sec.amount), rx + 12, ry + rh - 24)
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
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
        onClicked: {
            var idx = root.indexAt(mouseX, mouseY)
            if (idx >= 0 && root.rectsCache[idx]) root.sectorClicked(root.rectsCache[idx].sector)
        }
    }
    onSectorsChanged: canvas.requestPaint()
}

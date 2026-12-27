import QtQuick
import "../theme.js" as T

Text {
    id: root
    property string markdown: ""
    property color baseColor: T.colors.textSoft
    property int fontPx: 13

    width: parent ? parent.width : implicitWidth
    textFormat: Text.RichText
    wrapMode: Text.Wrap
    color: baseColor
    font.family: T.fonts.ui
    font.pixelSize: fontPx
    lineHeight: 1.55
    lineHeightMode: Text.ProportionalHeight
    renderType: Text.QtRendering
    text: toHtml(markdown)

    function esc(s) {
        return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    }
    function inline(s) {
        var t = s
        t = t.replace(/`([^`]+)`/g, "<span style=\"font-family:Bahnschrift,'Microsoft YaHei UI'; color:#DCDCDC;\">$1</span>")
        t = t.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
        t = t.replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, "<span style=\"color:#E0E0E0;\">$1</span>")
        t = t.replace(/\[(\d{1,2})\]/g, "<sup style=\"color:#F2F2F2;\">[$1]</sup>")
        return t
    }
    function toHtml(md) {
        if (!md) return ""
        var lines = String(md).replace(/\r/g, "").split("\n")
        var out = []
        for (var i = 0; i < lines.length; i++) {
            var raw = lines[i]
            var line = raw.trim()
            if (!line) {
                if (out.length > 0 && out[out.length - 1] !== "<p style=\"margin:0; height:5px;\"></p>")
                    out.push("<p style=\"margin:0; height:5px;\"></p>")
                continue
            }
            if (line === "---" || line === "***" || line === "___") continue
            if (/^#{1,6}\s/.test(line)) {
                var heading = esc(line.replace(/^#{1,6}\s+/, ""))
                out.push("<p style=\"margin-top:4px; margin-bottom:3px;\"><span style=\"color:#F2F2F2; font-weight:700;\">" + inline(heading) + "</span></p>")
                continue
            }
            if (line.indexOf("&gt;") === 0) {
                out.push("<p style=\"color:#929292;\">" + inline(esc(line.replace(/^>\s?/, ""))) + "</p>")
                continue
            }
            if (line.indexOf(">") === 0) {
                out.push("<p style=\"color:#929292;\">" + inline(esc(line.replace(/^>\s?/, ""))) + "</p>")
                continue
            }
            if (/^[-*•]\s+/.test(line)) {
                out.push("<p style=\"margin-bottom:2px;\"><span style=\"color:#F2F2F2;\">•</span> " + inline(esc(line.replace(/^[-*•]\s+/, ""))) + "</p>")
                continue
            }
            if (/^\d+[.)、]\s*/.test(line)) {
                out.push("<p style=\"margin-bottom:2px;\">" + inline(esc(line)) + "</p>")
                continue
            }
            out.push("<p style=\"margin-bottom:4px;\">" + inline(esc(line)) + "</p>")
        }
        return out.join("")
    }
}

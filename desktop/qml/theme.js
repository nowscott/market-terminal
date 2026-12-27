.pragma library

var colors = {
    // 界面仅使用中性黑白灰；红涨、绿跌与热力图是唯一允许的彩色语义。
    bg: "#0A0A0A",
    bgDeep: "#060606",
    sidebar: "#0C0C0C",
    surface: "#111111",
    surface2: "#171717",
    surface3: "#1E1E1E",
    surfaceGlass: "#141414",
    border: "#242424",
    borderHi: "#3C3C3C",
    text: "#F4F4F4",
    textSoft: "#D6D6D6",
    secondary: "#A4A4A4",
    muted: "#787878",
    faint: "#4A4A4A",
    accent: "#F2F2F2",
    accentSoft: "#FFFFFF",
    accentDeep: "#A8A8A8",
    silver: "#ADADAD",
    ash: "#C7C7C7",
    smoke: "#888888",
    up: "#F06472",
    down: "#2BBE8A",
    neutral: "#929292",
    notice: "#DADADA",
    danger: "#F06472",
    white: "#FFFFFF"
}

var fonts = {
    ui: "Microsoft YaHei UI",
    uiLight: "Microsoft YaHei UI Light",
    num: "Bahnschrift",
    icon: "Segoe Fluent Icons",
    symbol: "Segoe UI Symbol"
}

var icons = {
    dashboard: "\ue8a9",
    market: "\ue9d2",
    news: "\ue8a5",
    ai: "\ue8bd",
    settings: "\ue713",
    search: "\ue721",
    refresh: "\ue72c",
    plus: "\ue710",
    close: "\ue711",
    minimize: "\ue921",
    maximize: "\ue922",
    restore: "\ue923",
    send: "\ue724",
    check: "\ue73e",
    chevronDown: "\ue70d",
    chevronRight: "\ue76c",
    chevronLeft: "\ue76b",
    chevronUp: "\ue70e",
    external: "\ue8a7",
    star: "\ue734",
    starFill: "\ue735",
    info: "\ue946",
    warning: "\ue7ba",
    lock: "\ue72e",
    unlock: "\ue785",
    history: "\ue81c",
    report: "\ue9f9",
    filter: "\ue71c",
    list: "\ue8fd",
    edit: "\ue70f",
    remove: "\ue738",
    lineChart: "\ue9d2",
    area: "\ue9d5",
    shield: "\ue83d",
    bulb: "\ue8c9"
}

function icon(name) {
    return icons[name] !== undefined ? icons[name] : ""
}

function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v))
}

function isNum(v) {
    return v !== null && v !== undefined && v !== "" && isFinite(Number(v))
}

function groupFixed(v, digits) {
    var d = digits === undefined ? 2 : digits
    if (!isNum(v)) return "—"
    var n = Number(v)
    if (Math.abs(n) < Math.pow(10, -d - 1)) n = 0
    var fixed = n.toFixed(d)
    var parts = fixed.split(".")
    var sign = ""
    if (parts[0].charAt(0) === "-") {
        sign = "-"
        parts[0] = parts[0].slice(1)
    }
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",")
    return sign + parts.join(".")
}

function fmtPrice(v, digits) {
    return groupFixed(v, digits === undefined ? 2 : digits)
}

function fmtPct(v, digits) {
    var d = digits === undefined ? 2 : digits
    if (!isNum(v)) return "—"
    var n = Number(v)
    if (Math.abs(n) < Math.pow(10, -d - 1)) n = 0
    return (n > 0 ? "+" : "") + n.toFixed(d) + "%"
}

function fmtSigned(v, digits) {
    var d = digits === undefined ? 2 : digits
    if (!isNum(v)) return "—"
    var n = Number(v)
    if (Math.abs(n) < Math.pow(10, -d - 1)) n = 0
    return (n > 0 ? "+" : "") + groupFixed(n, d)
}

function fmtAmount(v) {
    if (!isNum(v)) return "—"
    var n = Number(v)
    var a = Math.abs(n)
    if (a >= 1e12) return (n / 1e12).toFixed(2) + " 万亿"
    if (a >= 1e8) return (n / 1e8).toFixed(a >= 1e11 ? 1 : 2) + " 亿"
    if (a >= 1e4) return (n / 1e4).toFixed(1) + " 万"
    return n.toFixed(0)
}

function fmtVolume(v) {
    if (!isNum(v)) return "—"
    var n = Number(v)
    var a = Math.abs(n)
    if (a >= 1e8) return (n / 1e8).toFixed(2) + " 亿手"
    if (a >= 1e4) return (n / 1e4).toFixed(1) + " 万手"
    return n.toFixed(0) + " 手"
}

function fmtCount(v) {
    if (!isNum(v)) return "0"
    var n = Number(v)
    if (n >= 1e8) return (n / 1e8).toFixed(1) + " 亿"
    if (n >= 1e4) return (n / 1e4).toFixed(1) + " 万"
    return String(Math.round(n))
}

function changeColor(v) {
    if (!isNum(v)) return colors.neutral
    var n = Number(v)
    return n > 0 ? colors.up : (n < 0 ? colors.down : colors.neutral)
}

function changeBg(v) {
    if (!isNum(v)) return hexA(colors.neutral, 0.10)
    var n = Number(v)
    return n > 0 ? hexA(colors.up, 0.13) : (n < 0 ? hexA(colors.down, 0.12) : hexA(colors.neutral, 0.10))
}

function arrow(v) {
    if (!isNum(v)) return "•"
    var n = Number(v)
    return n > 0 ? "▲" : (n < 0 ? "▼" : "•")
}

function hexToRgb(hex) {
    var h = String(hex || "").replace("#", "")
    if (h.length === 3) h = h.charAt(0) + h.charAt(0) + h.charAt(1) + h.charAt(1) + h.charAt(2) + h.charAt(2)
    return [parseInt(h.substr(0, 2), 16), parseInt(h.substr(2, 2), 16), parseInt(h.substr(4, 2), 16)]
}

function rgba(hex, alpha) {
    var c = hexToRgb(hex)
    return "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + alpha + ")"
}

function hexA(hex, alpha) {
    // QML 的 color 属性使用 #AARRGGBB；Canvas 的 fillStyle 使用 rgba() 字符串
    var c = hexToRgb(hex)
    var a = Math.round(clamp(alpha, 0, 1) * 255)
    var ah = a.toString(16)
    if (ah.length < 2) ah = "0" + ah
    var out = "#" + ah
    for (var i = 0; i < 3; i++) {
        var s = c[i].toString(16)
        if (s.length < 2) s = "0" + s
        out += s
    }
    return out
}

function mix(c1, c2, t) {
    var a = hexToRgb(c1)
    var b = hexToRgb(c2)
    var u = clamp(t, 0, 1)
    var out = "#"
    for (var i = 0; i < 3; i++) {
        var n = Math.round(a[i] + (b[i] - a[i]) * u)
        var s = n.toString(16)
        if (s.length < 2) s = "0" + s
        out += s
    }
    return out
}

function parseDate(iso) {
    if (!iso) return null
    var d = new Date(iso)
    if (isNaN(d.getTime())) return null
    return d
}

function pad2(n) {
    return n < 10 ? "0" + n : String(n)
}

function fmtDate(iso) {
    var d = parseDate(iso)
    if (!d) return String(iso || "").slice(5, 10)
    return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate())
}

function fmtDateTime(iso) {
    var d = parseDate(iso)
    if (!d) return String(iso || "").slice(0, 16)
    return pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) + " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes())
}

function fmtClock(iso) {
    var d = parseDate(iso)
    if (!d) return ""
    return pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds())
}

function fmtDay(iso) {
    var d = parseDate(iso)
    return d ? pad2(d.getDate()) : "--"
}

function fmtMonth(iso) {
    var d = parseDate(iso)
    return d ? (d.getFullYear() + "年" + pad2(d.getMonth() + 1) + "月") : ""
}

function relTime(iso) {
    var d = parseDate(iso)
    if (!d) return ""
    var diff = (Date.now() - d.getTime()) / 1000
    if (diff < 0) diff = 0
    if (diff < 60) return "刚刚"
    if (diff < 3600) return Math.floor(diff / 60) + " 分钟前"
    if (diff < 86400) return Math.floor(diff / 3600) + " 小时前"
    if (diff < 86400 * 30) return Math.floor(diff / 86400) + " 天前"
    return fmtDate(iso)
}

function sentimentLabel(s) {
    return s === "positive" ? "偏正面" : (s === "negative" ? "偏负面" : "中性")
}

function sentimentColor(s) {
    return s === "positive" ? colors.up : (s === "negative" ? colors.down : colors.neutral)
}

function sentimentBg(s) {
    return s === "positive" ? hexA(colors.up, 0.12) : (s === "negative" ? hexA(colors.down, 0.12) : hexA(colors.neutral, 0.10))
}

function kindLabel(k) {
    return k === "announcement" ? "公告" : (k === "research" ? "研报" : "资讯")
}

function kindIcon(k) {
    return k === "announcement" ? icons.news : (k === "research" ? icons.report : icons.news)
}

function modeLabel(mode) {
    if (mode === "api") return "自定义 AI"
    if (mode === "local_fallback") return "本地回退"
    if (mode === "local") return "本地分析引擎"
    if (mode === "error") return "调用异常"
    return ""
}

function modeColor(mode) {
    if (mode === "api") return colors.accent
    if (mode === "local_fallback") return colors.notice
    if (mode === "error") return colors.danger
    return colors.silver
}

function fmtDuration(ms) {
    if (!isNum(ms)) return ""
    var n = Number(ms)
    return n >= 1000 ? (n / 1000).toFixed(1) + " s" : Math.round(n) + " ms"
}

function truncate(s, n) {
    var t = String(s || "")
    return t.length > n ? t.slice(0, Math.max(0, n - 1)) + "…" : t
}

function tempColor(score) {
    if (!isNum(score)) return colors.accent
    var n = Number(score)
    if (n <= 35) return colors.silver
    if (n >= 65) return colors.up
    return colors.accent
}

function heroTitle(score) {
    if (!isNum(score)) return "市场脉搏"
    if (score >= 65) return "热度上升"
    if (score <= 35) return "情绪偏冷"
    return "多空均衡"
}

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme.js" as T
import "../components"

Item {
    id: page
    property var nav
    property int period: 66

    readonly property bool hasDetail: bridge.detail && bridge.detail.target !== undefined
    readonly property var d: hasDetail ? bridge.detail : null
    readonly property var target: d ? (d.target || {}) : ({})
    readonly property var quote: d ? (d.quote || {}) : ({})
    readonly property var kline: d ? (d.kline || {}) : ({})
    readonly property var candles: kline.items || []
    readonly property var ind: d ? (d.indicators || {}) : ({})
    readonly property var brief: d ? (d.ai_brief || {}) : ({})
    readonly property var news: d ? (d.news_top || []) : []
    readonly property var docs: d ? (d.documents || []) : []
    readonly property var stats: d ? (d.news_stats || {}) : ({})
    readonly property var meta: d ? (d.meta || {}) : ({})
    readonly property var comps: d ? (d.components || []) : []
    readonly property var market: (bridge.dashboard && bridge.dashboard.market) ? bridge.dashboard.market : ({})
    readonly property bool isStock: target.kind === "stock"
    readonly property bool synthetic: kline.synthetic === true
    readonly property bool isAvg: quote.price_kind === "avg_price"
    readonly property bool hasError: bridge.detailError !== "" && !bridge.detailLoading
    readonly property real chartRowH: 402
    readonly property real lowerRowH: 382
    readonly property int chartPeriods: period
    readonly property var newsItems: {
        var arr = []
        for (var i = 0; i < news.length; i++) if (news[i].kind === "news") arr.push(news[i])
        return arr.slice(0, 6)
    }
    readonly property var newsCompact: news.slice(0, 3)
    readonly property real rsiValue: ind.rsi14 === undefined || ind.rsi14 === null ? 50 : ind.rsi14

    function stockMetrics() {
        var q = quote
        return [
            { label: "今开", value: T.fmtPrice(q.open, 2), color: T.colors.textSoft },
            { label: "最高", value: T.fmtPrice(q.high, 2), color: T.colors.up },
            { label: "最低", value: T.fmtPrice(q.low, 2), color: T.colors.down },
            { label: "成交额", value: T.fmtAmount(q.amount), color: T.colors.textSoft },
            { label: "换手率", value: q.turnover === null || q.turnover === undefined ? "—" : T.fmtPrice(q.turnover, 2) + "%", color: T.colors.textSoft },
            { label: "PE (TTM)", value: T.fmtPrice(q.pe_ttm !== null && q.pe_ttm !== undefined ? q.pe_ttm : q.pe_dynamic, 2), color: T.colors.accent }
        ]
    }
    function industryMetrics() {
        var q = quote
        return [
            { label: "上涨家数", value: (q.up_count === null || q.up_count === undefined) ? "—" : q.up_count + " 家", color: T.colors.up },
            { label: "下跌家数", value: (q.down_count === null || q.down_count === undefined) ? "—" : q.down_count + " 家", color: T.colors.down },
            { label: "成交额", value: T.fmtAmount(q.amount), color: T.colors.textSoft },
            { label: "换手率", value: (q.turnover === null || q.turnover === undefined) ? "—" : T.fmtPrice(q.turnover, 2) + "%", color: T.colors.textSoft },
            { label: "领涨股", value: q.leader || "—", color: T.colors.textSoft },
            { label: "领涨涨幅", value: T.fmtPct(q.leader_pct), color: T.colors.up }
        ]
    }
    function techMetrics() {
        var i = ind
        var macd = i.macd || {}
        var hist = macd.hist
        return [
            { label: "均线结构", value: i.trend_label || "—", color: i.trend === "bull" ? T.colors.up : (i.trend === "bear" ? T.colors.down : T.colors.textSoft) },
            { label: "MACD 柱", value: T.fmtPrice(hist, 3), color: hist > 0 ? T.colors.up : T.colors.down },
            { label: "近 20 日涨跌", value: T.fmtPct(i.return20), color: T.changeColor(i.return20) },
            { label: "年化波动率", value: i.volatility === null || i.volatility === undefined ? "—" : T.fmtPrice(i.volatility, 1) + "%", color: T.colors.textSoft },
            { label: "60 日最大回撤", value: i.max_drawdown === null || i.max_drawdown === undefined ? "—" : T.fmtPrice(i.max_drawdown, 1) + "%", color: T.colors.down },
            { label: synthetic ? "合成支撑 / 压力" : "支撑 / 压力", value: T.fmtPrice(i.support, 1) + " / " + T.fmtPrice(i.resistance, 1), color: T.colors.textSoft }
        ]
    }
    function tradeLine() {
        var dstr = meta.last_trade_date || ind.last_date || ""
        var status = market.status || ""
        var src = quote.source || ""
        var s = "数据截至 " + dstr
        if (status) s += " · " + status
        if (src) s += " · " + src
        return s
    }
    function rsiStateColor(state) {
        if (state === "超买区" || state === "偏强") return T.colors.up
        if (state === "超卖区" || state === "偏弱") return T.colors.down
        return T.colors.accent
    }

    Connections {
        target: bridge
        function onCurrentTargetChanged() {
            page.period = 66
            detailFlick.contentY = 0
        }
    }

    Flickable {
        id: detailFlick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, contentCol.implicitHeight + 40)
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
            id: contentCol
            x: 24; y: 20
            width: detailFlick.width - 48
            spacing: 14

            // ================= 标的头部 =================
            GlassCard {
                width: contentCol.width
                height: 194
                topColor: "#191919"
                bottomColor: "#0F0F0F"
                corner: 22
                clip: true
                Canvas {
                    anchors.fill: parent
                    onWidthChanged: requestPaint()
                    onHeightChanged: requestPaint()
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.clearRect(0, 0, width, height)
                        var g = ctx.createRadialGradient(width - 120, -30, 0, width - 120, -30, 460)
                        g.addColorStop(0, T.rgba(page.isStock ? T.colors.accent : T.colors.silver, 0.10))
                        g.addColorStop(1, T.rgba(page.isStock ? T.colors.accent : T.colors.silver, 0.0))
                        ctx.fillStyle = g
                        ctx.fillRect(0, 0, width, height)
                    }
                }
                Row {
                    x: 22; y: 15; spacing: 8
                    Badge {
                        text: page.isStock ? "个股" : "行业板块"
                        fg: page.isStock ? T.colors.accent : T.colors.silver
                        bg: T.hexA(page.isStock ? T.colors.accent : T.colors.silver, 0.10)
                        fontSize: 10
                    }
                    Text {
                        text: (page.target.code || "") + ((page.isStock && page.target.market) ? "  ·  " + page.target.market : "")
                        color: T.colors.muted
                        font.family: T.fonts.num
                        font.pixelSize: 11
                        font.letterSpacing: 0.6
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                Text {
                    x: 22; y: 38
                    width: Math.min(parent.width * 0.52, 520)
                    text: page.target.name || "—"
                    color: T.colors.text
                    font.family: T.fonts.ui
                    font.pixelSize: 26
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Text {
                    x: 22; y: 79
                    width: Math.min(parent.width * 0.54, 540)
                    text: page.tradeLine()
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                    elide: Text.ElideRight
                }
                // 操作按钮
                Row {
                    x: 22; y: 104; spacing: 9
                    Rectangle {
                        width: 102; height: 30; radius: 9
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#FAFAFA" }
                            GradientStop { position: 1; color: "#D2D2D2" }
                        }
                        Row {
                            anchors.centerIn: parent
                            spacing: 5
                            AppIcon { name: "ai"; tint: "#111111"; iconSize: 12; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "AI 研判"; color: "#111111"; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.nav.ask("", page.nav.targetScope())
                        }
                    }
                    Rectangle {
                        visible: page.isStock
                        width: 114; height: 30; radius: 9
                        color: (page.d && page.d.is_favorite) ? T.hexA(T.colors.accent, 0.15) : T.hexA("#FFFFFF", 0.04)
                        border.width: 1
                        border.color: (page.d && page.d.is_favorite) ? T.hexA(T.colors.accent, 0.48) : T.hexA("#FFFFFF", 0.10)
                        Row {
                            anchors.centerIn: parent
                            spacing: 4
                            AppIcon {
                                name: (page.d && page.d.is_favorite) ? "check" : "plus"
                                tint: (page.d && page.d.is_favorite) ? T.colors.accentSoft : T.colors.textSoft
                                iconSize: 10
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            Text {
                                text: (page.d && page.d.is_favorite) ? "已加入自选" : "加入自选"
                                color: (page.d && page.d.is_favorite) ? T.colors.accentSoft : T.colors.textSoft
                                font.family: T.fonts.ui
                                font.pixelSize: 11
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: bridge.toggleFavorite()
                        }
                    }
                    Rectangle {
                        visible: !page.isStock
                        width: 108; height: 30; radius: 9
                        color: T.hexA("#FFFFFF", 0.04)
                        border.width: 1
                        border.color: T.hexA("#FFFFFF", 0.10)
                        Text { anchors.centerIn: parent; text: "查看相关情报  ›"; color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 11 }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: { bridge.loadNewsScope("target"); page.nav.goPage("news") }
                        }
                    }
                }
                // 右侧价格
                Text {
                    anchors.right: parent.right; anchors.rightMargin: 24
                    y: 17
                    text: page.isStock ? "最新价" : (page.isAvg ? "板块均价" : "板块指数")
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                }
                Text {
                    anchors.right: parent.right; anchors.rightMargin: 24
                    y: 34
                    text: T.fmtPrice(page.quote.price, 2)
                    color: page.isStock || page.isAvg ? T.colors.text : T.colors.text
                    font.family: T.fonts.num
                    font.pixelSize: 41
                    font.weight: Font.DemiBold
                    renderType: Text.QtRendering
                }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 24
                    y: 91
                    spacing: 6
                    Text { text: T.arrow(page.quote.change_pct); color: T.changeColor(page.quote.change_pct); font.family: T.fonts.symbol; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: T.fmtPct(page.quote.change_pct); color: T.changeColor(page.quote.change_pct); font.family: T.fonts.num; font.pixelSize: 16; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: T.fmtSigned(page.quote.change_amt); color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 12; anchors.verticalCenter: parent.verticalCenter }
                }
                // 底部指标条
                Rectangle {
                    x: 22; anchors.bottom: parent.bottom; anchors.bottomMargin: 56
                    width: parent.width - 44; height: 1
                    color: T.hexA("#FFFFFF", 0.06)
                }
                Row {
                    id: heroMetricsRow
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.leftMargin: 22; anchors.rightMargin: 22; anchors.bottomMargin: 10
                    height: 42
                    spacing: 0
                    Repeater {
                        model: page.isStock ? page.stockMetrics() : page.industryMetrics()
                        delegate: Item {
                            width: heroMetricsRow.width / 6
                            height: heroMetricsRow.height
                            property var m: modelData
                            Text {
                                x: 0; y: 4
                                text: m.label
                                color: T.colors.muted
                                font.family: T.fonts.ui
                                font.pixelSize: 10
                            }
                            Text {
                                x: 0; y: 21
                                width: parent.width - 8
                                text: m.value
                                color: m.color
                                font.family: T.fonts.num
                                font.pixelSize: 14
                                font.weight: Font.Medium
                                elide: Text.ElideRight
                                renderType: Text.QtRendering
                            }
                        }
                    }
                }
            }

            // ================= 口径提示 =================
            Rectangle {
                visible: page.synthetic
                width: contentCol.width
                height: page.synthetic ? 38 : 0
                radius: 11
                color: T.hexA(T.colors.notice, 0.075)
                border.width: 1
                border.color: T.hexA(T.colors.notice, 0.22)
                Row {
                    x: 14; anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    AppIcon { name: "info"; tint: T.colors.notice; iconSize: 13; anchors.verticalCenter: parent.verticalCenter }
                    Text {
                        width: contentCol.width - 60
                        text: (page.kline.synthetic_note || "行业走势为成分股等权合成代理，非官方指数。") + "  K 线与技术指标请按合成口径理解。"
                        color: T.colors.notice
                        font.family: T.fonts.ui
                        font.pixelSize: 11
                        elide: Text.ElideRight
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }

            // ================= K 线 + 技术画像 =================
            Row {
                id: chartRow
                width: contentCol.width
                height: page.chartRowH
                spacing: 14
                GlassCard {
                    id: klineCard
                    width: chartRow.width - 330 - 14
                    height: chartRow.height
                    topColor: "#161616"
                    RowLayout {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.leftMargin: 18; anchors.rightMargin: 16; anchors.topMargin: 14
                        height: 26; spacing: 9
                        Text {
                            text: "日 K 线"
                            color: T.colors.text
                            font.family: T.fonts.ui
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                            Layout.alignment: Qt.AlignVCenter
                        }
                        Badge {
                            visible: page.synthetic
                            text: "等权合成"
                            fg: T.colors.notice
                            bg: T.hexA(T.colors.notice, 0.10)
                            fontSize: 10
                            Layout.alignment: Qt.AlignVCenter
                        }
                        Row {
                            Layout.alignment: Qt.AlignVCenter
                            spacing: 11
                            Repeater {
                                model: [
                                    { label: "MA5", color: T.colors.accent },
                                    { label: "MA20", color: T.colors.ash },
                                    { label: "MA60", color: T.colors.smoke }
                                ]
                                delegate: Row {
                                    spacing: 4
                                    Rectangle { width: 12; height: 2; radius: 1; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                                    Text { text: modelData.label; color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Row {
                            spacing: 3
                            Repeater {
                                model: [{ label: "1月", n: 22 }, { label: "3月", n: 66 }, { label: "6月", n: 132 }]
                                delegate: Rectangle {
                                    property bool on: page.period === modelData.n
                                    width: 40; height: 24; radius: 7
                                    color: on ? T.hexA(T.colors.accent, 0.15) : (periodMa.containsMouse ? T.hexA("#FFFFFF", 0.045) : "transparent")
                                    border.width: on ? 1 : 0
                                    border.color: T.hexA(T.colors.accent, 0.34)
                                    Text {
                                        anchors.centerIn: parent
                                        text: modelData.label
                                        color: on ? T.colors.accentSoft : T.colors.secondary
                                        font.family: T.fonts.ui
                                        font.pixelSize: 10
                                        font.weight: on ? Font.Medium : Font.Normal
                                    }
                                    MouseArea {
                                        id: periodMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.period = modelData.n
                                    }
                                }
                            }
                        }
                    }
                    CandlestickChart {
                        anchors.left: parent.left; anchors.right: parent.right
                        anchors.top: parent.top; anchors.bottom: parent.bottom
                        anchors.leftMargin: 14; anchors.rightMargin: 12
                        anchors.topMargin: 46; anchors.bottomMargin: 12
                        candles: page.candles
                        visibleCount: page.period
                    }
                }
                Column {
                    width: 330; height: chartRow.height; spacing: 12
                    GlassCard {
                        width: parent.width; height: 252
                        topColor: "#161616"
                        RowLayout {
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.leftMargin: 18; anchors.rightMargin: 16; anchors.topMargin: 14
                            height: 22; spacing: 8
                            Text { text: "技术画像"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                            Item { Layout.fillWidth: true }
                            Badge {
                                text: page.ind.trend_label || "均线交织"
                                fg: page.ind.trend === "bull" ? T.colors.up : (page.ind.trend === "bear" ? T.colors.down : T.colors.accent)
                                bg: page.ind.trend === "bull" ? T.hexA(T.colors.up, 0.11) : (page.ind.trend === "bear" ? T.hexA(T.colors.down, 0.11) : T.hexA(T.colors.accent, 0.10))
                                fontSize: 10
                                Layout.alignment: Qt.AlignVCenter
                            }
                        }
                        Row {
                            x: 18; y: 42; spacing: 8
                            Text { text: "RSI14"; color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 11; anchors.bottom: parent.bottom; anchors.bottomMargin: 7 }
                            Text { text: T.fmtPrice(page.ind.rsi14, 1); color: page.rsiStateColor(page.ind.rsi_state); font.family: T.fonts.num; font.pixelSize: 30; font.weight: Font.DemiBold; anchors.bottom: parent.bottom }
                            Text { text: page.ind.rsi_state || "—"; color: page.rsiStateColor(page.ind.rsi_state); font.family: T.fonts.ui; font.pixelSize: 11; anchors.bottom: parent.bottom; anchors.bottomMargin: 7 }
                        }
                        Item {
                            id: rsiTrack
                            x: 18; y: 90
                            width: parent.width - 36; height: 30
                            Rectangle { x: 0; y: 4; width: parent.width * 0.3; height: 6; radius: 3; color: T.hexA(T.colors.down, 0.55) }
                            Rectangle { x: parent.width * 0.3; y: 4; width: parent.width * 0.4; height: 6; color: T.hexA(T.colors.neutral, 0.27) }
                            Rectangle { x: parent.width * 0.7; y: 4; width: parent.width * 0.3; height: 6; radius: 3; color: T.hexA(T.colors.up, 0.55) }
                            Text { x: 0; y: 16; text: "超卖 30"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9 }
                            Text { x: parent.width * 0.7; y: 16; text: "超买 70"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9 }
                            Rectangle {
                                width: 10; height: 16; radius: 5; y: 0
                                x: Math.max(0, Math.min(rsiTrack.width - 10, rsiTrack.width * T.clamp(page.rsiValue, 0, 100) / 100 - 5))
                                color: T.colors.text
                                border.width: 2
                                border.color: T.colors.surface
                            }
                        }
                        Grid {
                            id: techGrid
                            x: 18; y: 128
                            width: parent.width - 36
                            columns: 2; columnSpacing: 12; rowSpacing: 7
                            Repeater {
                                model: page.techMetrics()
                                delegate: Item {
                                    width: (techGrid.width - 12) / 2
                                    height: 32
                                    property var m: modelData
                                    Text { x: 0; y: 0; text: m.label; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                                    Text { x: 0; y: 15; width: parent.width; text: m.value; color: m.color; font.family: T.fonts.num; font.pixelSize: 13; font.weight: Font.Medium; elide: Text.ElideRight }
                                }
                            }
                        }
                    }
                    GlassCard {
                        width: parent.width; height: Math.max(122, chartRow.height - 264)
                        topColor: "#141414"
                        bottomColor: "#101010"
                        stroke: T.hexA(T.colors.accent, 0.20)
                        clip: true
                        SparkOrb {
                            width: 140; height: 140; orbSize: 140
                            anchors.right: parent.right; anchors.top: parent.top
                            anchors.rightMargin: -46; anchors.topMargin: -46
                            orbColor: T.colors.accent
                            opacity: 0.7
                        }
                        Row {
                            x: 16; y: 12; spacing: 7
                            AppIcon { name: "bulb"; tint: T.colors.accent; iconSize: 13; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "行情速览"; color: T.colors.accent; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Text {
                            x: 16; y: 34
                            width: parent.width - 32
                            text: page.brief.headline || ""
                            color: T.colors.text
                            font.family: T.fonts.ui
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            elide: Text.ElideRight
                        }
                        Text {
                            x: 16; y: 56
                            width: parent.width - 32
                            height: Math.max(24, parent.height - 66)
                            text: page.brief.summary || ""
                            color: T.colors.secondary
                            font.family: T.fonts.ui
                            font.pixelSize: 11
                            lineHeight: 1.42
                            wrapMode: Text.WrapAnywhere
                            maximumLineCount: 4
                            elide: Text.ElideRight
                        }
                    }
                }
            }

            // ================= 底部：相关情报 / 公告与研报 / 板块成分 =================
            Row {
                id: lowerRow
                width: contentCol.width
                height: page.lowerRowH
                spacing: 14
                GlassCard {
                    visible: page.isStock
                    width: lowerRow.width - 330 - 14
                    height: lowerRow.height
                    topColor: "#161616"
                    RowLayout {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 14
                        height: 24; spacing: 9
                        Text { text: "相关情报"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                        Badge { text: "近 30 日"; fg: T.colors.accent; bg: T.hexA(T.colors.accent, 0.10); fontSize: 10; Layout.alignment: Qt.AlignVCenter }
                        Text {
                            text: (page.stats.total || 0) + " 篇  ·  " + (page.stats.media_count || 0) + " 个来源  ·  正面 " + (page.stats.positive_pct || 0) + "% / 负面 " + (page.stats.negative_pct || 0) + "%"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                            Layout.fillWidth: true; Layout.alignment: Qt.AlignVCenter; elide: Text.ElideRight
                        }
                        Text {
                            text: "查看全部  ›"; color: T.colors.accent; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium; Layout.alignment: Qt.AlignVCenter
                            MouseArea { anchors.fill: parent; anchors.leftMargin: -8; anchors.rightMargin: -8; cursorShape: Qt.PointingHandCursor; onClicked: { bridge.loadNewsScope("target"); page.nav.goPage("news") } }
                        }
                    }
                    Grid {
                        id: stockNewsGrid
                        x: 18; y: 48
                        width: parent.width - 36
                        columns: 2; columnSpacing: 12; rowSpacing: 8
                        Repeater {
                            model: page.newsItems
                            delegate: Rectangle {
                                id: relNewsCell
                                property var it: modelData
                                width: (stockNewsGrid.width - 12) / 2
                                height: 92
                                radius: 10
                                color: relMa.containsMouse ? T.hexA("#FFFFFF", 0.035) : "transparent"
                                border.width: 1
                                border.color: relMa.containsMouse ? T.hexA("#FFFFFF", 0.08) : T.hexA("#FFFFFF", 0.045)
                                Behavior on color { ColorAnimation { duration: 120 } }
                                Column {
                                    x: 12; y: 9; width: parent.width - 24; spacing: 4
                                    Row {
                                        spacing: 6
                                        Badge {
                                            text: T.sentimentLabel(relNewsCell.it.sentiment)
                                            fg: T.sentimentColor(relNewsCell.it.sentiment)
                                            bg: T.sentimentBg(relNewsCell.it.sentiment)
                                            fontSize: 9; hPad: 6; vPad: 2
                                        }
                                        Text {
                                            text: (relNewsCell.it.source || "") + "  ·  " + T.relTime(relNewsCell.it.published_at)
                                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                                            anchors.verticalCenter: parent.verticalCenter
                                        }
                                    }
                                    Text {
                                        width: parent.width
                                        text: relNewsCell.it.title
                                        color: relMa.containsMouse ? T.colors.accentSoft : T.colors.textSoft
                                        font.family: T.fonts.ui
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        wrapMode: Text.WrapAnywhere
                                        maximumLineCount: 2
                                        elide: Text.ElideRight
                                        lineHeight: 1.25
                                    }
                                }
                                MouseArea {
                                    id: relMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: bridge.openExternal(relNewsCell.it.url || "")
                                }
                            }
                        }
                    }
                    Text {
                        visible: page.newsItems.length === 0
                        anchors.centerIn: parent
                        text: "近 30 日暂无相关资讯"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                    }
                }
                // 行业成分股表
                GlassCard {
                    visible: !page.isStock
                    width: lowerRow.width - 330 - 14
                    height: lowerRow.height
                    topColor: "#161616"
                    RowLayout {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 14
                        height: 24; spacing: 9
                        Text { text: "板块成分股"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                        Badge { text: "涨幅榜 · 前 " + page.comps.length + " 只"; fg: T.colors.silver; bg: T.hexA(T.colors.silver, 0.10); fontSize: 10; Layout.alignment: Qt.AlignVCenter }
                        Text { text: "板块共 " + (page.d ? page.d.components_total : 0) + " 只成分股 · 点击查看个股详情"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; Layout.fillWidth: true; Layout.alignment: Qt.AlignVCenter; elide: Text.ElideRight }
                    }
                    Item {
                        x: 18; y: 46; width: parent.width - 36; height: 26
                        Text { x: 8; text: "股票"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Text { anchors.right: pctHeader.left; anchors.rightMargin: 28; text: "最新价"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Text { id: pctHeader; anchors.right: amtHeader.left; anchors.rightMargin: 22; text: "涨跌幅"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Text { id: amtHeader; anchors.right: turnHeader.left; anchors.rightMargin: 20; text: "成交额"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Text { id: turnHeader; anchors.right: parent.right; anchors.rightMargin: 10; text: "换手率"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: T.hexA("#FFFFFF", 0.055) }
                    }
                    Column {
                        id: compColumn
                        x: 18; y: 76; width: parent.width - 36; spacing: 0
                        Repeater {
                            model: page.comps.slice(0, 10)
                            delegate: Rectangle {
                                id: compRow
                                property var it: modelData
                                width: compColumn.width; height: 29
                                radius: 7
                                color: compMa.containsMouse ? T.hexA("#FFFFFF", 0.035) : "transparent"
                                Row {
                                    x: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 7
                                    Text { text: compRow.it.name; color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 12; font.weight: Font.Medium }
                                    Text { text: compRow.it.code; color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                                }
                                Text {
                                    id: priceCell
                                    anchors.right: pctCell.left; anchors.rightMargin: 24
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 72; horizontalAlignment: Text.AlignRight
                                    text: T.fmtPrice(compRow.it.price, 2)
                                    color: T.colors.text; font.family: T.fonts.num; font.pixelSize: 12
                                }
                                Text {
                                    id: pctCell
                                    anchors.right: amtCell.left; anchors.rightMargin: 18
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 68; horizontalAlignment: Text.AlignRight
                                    text: T.fmtPct(compRow.it.change_pct)
                                    color: T.changeColor(compRow.it.change_pct); font.family: T.fonts.num; font.pixelSize: 12; font.weight: Font.Medium
                                }
                                Text {
                                    id: amtCell
                                    anchors.right: turnCell.left; anchors.rightMargin: 14
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 82; horizontalAlignment: Text.AlignRight
                                    text: T.fmtAmount(compRow.it.amount)
                                    color: T.colors.secondary; font.family: T.fonts.num; font.pixelSize: 12
                                }
                                Text {
                                    id: turnCell
                                    anchors.right: parent.right; anchors.rightMargin: 10
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 58; horizontalAlignment: Text.AlignRight
                                    text: compRow.it.turnover === null || compRow.it.turnover === undefined ? "—" : T.fmtPrice(compRow.it.turnover, 2) + "%"
                                    color: T.colors.secondary; font.family: T.fonts.num; font.pixelSize: 12
                                }
                                MouseArea {
                                    id: compMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: page.nav.goTarget("stock", compRow.it.code, compRow.it.secid || "", compRow.it.name || "")
                                }
                            }
                        }
                    }
                    Text {
                        visible: page.comps.length === 0
                        anchors.centerIn: parent
                        text: "成分股数据暂不可用，请稍后刷新"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                    }
                }
                // 右侧：公告与研报（个股）/ 相关情报（行业）
                GlassCard {
                    width: 330; height: lowerRow.height
                    topColor: "#161616"
                    RowLayout {
                        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                        anchors.leftMargin: 18; anchors.rightMargin: 16; anchors.topMargin: 14
                        height: 24; spacing: 8
                        AppIcon { name: page.isStock ? "report" : "news"; tint: T.colors.accent; iconSize: 13; Layout.alignment: Qt.AlignVCenter }
                        Text { text: page.isStock ? "公告与研报" : "相关情报"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                        Item { Layout.fillWidth: true }
                        Text { visible: page.isStock; text: "交易所 · 机构"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; Layout.alignment: Qt.AlignVCenter }
                    }
                    Column {
                        x: 16; y: 48
                        width: parent.width - 32
                        spacing: 10
                        Repeater {
                            model: page.isStock ? page.docs.slice(0, 4) : page.newsCompact
                            delegate: Rectangle {
                                id: docRow
                                property var it: modelData
                                width: parent.width
                                height: page.isStock ? 70 : 88
                                radius: 9
                                color: docMa.containsMouse ? T.hexA("#FFFFFF", 0.035) : "transparent"
                                Row {
                                    x: 4; y: 5; spacing: 6
                                    Badge {
                                        text: docRow.it.kind === "research" ? ("研报" + (docRow.it.rating ? " · " + docRow.it.rating : "")) : (docRow.it.kind === "announcement" ? "公告" : T.sentimentLabel(docRow.it.sentiment))
                                        fg: docRow.it.kind === "research" ? T.colors.accent : (docRow.it.kind === "announcement" ? T.colors.ash : T.sentimentColor(docRow.it.sentiment))
                                        bg: docRow.it.kind === "research" ? T.hexA(T.colors.accent, 0.10) : (docRow.it.kind === "announcement" ? T.hexA(T.colors.ash, 0.10) : T.sentimentBg(docRow.it.sentiment))
                                        fontSize: 9; hPad: 6; vPad: 2
                                    }
                                    Text {
                                        text: (docRow.it.source || "") + " · " + T.fmtDate(docRow.it.published_at)
                                        color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                }
                                Text {
                                    x: 4; y: 29
                                    width: parent.width - 8
                                    text: docRow.it.title
                                    color: docMa.containsMouse ? T.colors.accentSoft : T.colors.textSoft
                                    font.family: T.fonts.ui
                                    font.pixelSize: 12
                                    wrapMode: Text.WrapAnywhere
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    lineHeight: 1.3
                                }
                                MouseArea { id: docMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.openExternal(docRow.it.url || "") }
                            }
                        }
                    }
                    Text {
                        visible: (page.isStock ? page.docs.length : page.newsCompact.length) === 0
                        width: parent.width - 48
                        anchors.centerIn: parent
                        horizontalAlignment: Text.AlignHCenter
                        text: page.isStock ? "近 30 日暂未抓取到公告或券商研报。\n可稍后刷新，或前往情报中心查看全部资讯。" : "近 30 日暂无相关行业情报。"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                        wrapMode: Text.WrapAnywhere
                        lineHeight: 1.5
                    }
                }
            }
        }
    }

    // 加载 / 错误覆盖层
    Rectangle {
        visible: !page.hasDetail
        anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
        color: T.hexA(T.colors.bg, 0.66)
        z: 20
        LoadingPane {
            anchors.centerIn: parent
            width: Math.min(520, parent.width - 100)
            height: 220
            failed: page.hasError
            title: page.hasError ? "未能加载该标的" : "正在研判 " + (bridge.currentTarget.name || "标的")
            subtitle: page.hasError ? bridge.detailError : "正在聚合行情、K 线、技术指标与近 30 日资讯，随后即可进入深度分析。"
            onRetry: bridge.retryCurrentTarget()
        }
    }
}

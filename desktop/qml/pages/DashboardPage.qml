import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme.js" as T
import "../components"

Item {
    id: page
    property var nav

    readonly property bool hasData: bridge.dashboard && bridge.dashboard.market !== undefined
    readonly property var d: hasData ? bridge.dashboard : null
    readonly property var indices: d ? (d.indices || []) : []
    readonly property var sectors: d ? (d.sectors || []) : []
    readonly property var market: d ? (d.market || {}) : ({})
    readonly property var watchlist: d ? (d.watchlist || []) : []
    readonly property var newsList: d ? (d.news || []) : []
    readonly property var newsStats: d ? (d.news_stats || {}) : ({})
    readonly property var brief: d ? (d.ai_brief || {}) : ({})
    readonly property var meta: d ? (d.meta || {}) : ({})
    readonly property var ai: (bridge.settings && bridge.settings.ai) ? bridge.settings.ai : ({})
    readonly property bool remoteReady: ai.effective_mode === "api"
    readonly property bool compact: height < 745
    readonly property real row1H: compact ? 92 : 104
    readonly property real row2H: compact ? 296 : 326
    readonly property real row3H: Math.max(236, height - row1H - row2H - 64)
    readonly property real row3Y: 22 + row1H + 28 + row2H
    readonly property bool aiBullets: !compact && row3H >= 345
    readonly property bool hasError: bridge.dashboardError !== "" && !bridge.dashboardLoading

    Flickable {
        id: flick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, page.row3Y + page.row3H + 14)
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Item {
            id: content
            width: flick.width
            height: flick.contentHeight

            // ================= 指数卡片 =================
            Row {
                id: indicesRow
                x: 24
                y: 22
                width: content.width - 48
                height: page.row1H
                spacing: 14
                Repeater {
                    model: page.indices
                    delegate: GlassCard {
                        id: idxCard
                        property var it: modelData
                        width: (indicesRow.width - 42) / 4
                        height: indicesRow.height
                        topColor: "#161616"
                        bottomColor: "#0F0F0F"
                        readonly property real sparkW: width > 265 ? 96 : 66
                        Text {
                            x: 16; y: page.compact ? 10 : 12
                            text: idxCard.it.name
                            color: T.colors.textSoft
                            font.family: T.fonts.ui
                            font.pixelSize: 12
                            font.weight: Font.Medium
                        }
                        Text {
                            anchors.right: parent.right; anchors.rightMargin: 16
                            y: page.compact ? 11 : 13
                            text: idxCard.it.short || idxCard.it.code
                            color: T.colors.muted
                            font.family: T.fonts.num
                            font.pixelSize: 10
                            font.letterSpacing: 1.3
                        }
                        Text {
                            x: 16; y: page.compact ? 28 : 34
                            text: T.fmtPrice(idxCard.it.price, 2)
                            color: T.colors.text
                            font.family: T.fonts.num
                            font.pixelSize: page.compact ? 26 : 29
                            font.weight: Font.DemiBold
                            renderType: Text.QtRendering
                        }
                        Row {
                            x: 16; y: parent.height - (page.compact ? 24 : 26)
                            spacing: 5
                            Text {
                                text: T.arrow(idxCard.it.change_pct)
                                color: T.changeColor(idxCard.it.change_pct)
                                font.family: T.fonts.symbol
                                font.pixelSize: 9
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            Text {
                                text: T.fmtPct(idxCard.it.change_pct)
                                color: T.changeColor(idxCard.it.change_pct)
                                font.family: T.fonts.num
                                font.pixelSize: 12
                                font.weight: Font.Medium
                            }
                            Text {
                                text: T.fmtSigned(idxCard.it.change_amt)
                                color: T.colors.muted
                                font.family: T.fonts.num
                                font.pixelSize: 11
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        Sparkline {
                            width: idxCard.sparkW
                            height: page.compact ? 26 : 32
                            anchors.right: parent.right
                            anchors.rightMargin: 14
                            y: page.compact ? 37 : 41
                            points: idxCard.it.sparkline || []
                            colorHex: T.changeColor(idxCard.it.change_pct)
                        }
                        Rectangle {
                            anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                            anchors.leftMargin: 20; anchors.rightMargin: 20; height: 1
                            color: T.hexA(T.changeColor(idxCard.it.change_pct), 0.16)
                        }
                    }
                }
            }

            // ================= 市场温度 =================
            GlassCard {
                id: pulseCard
                x: 24; y: 22 + page.row1H + 14
                width: 310; height: page.row2H
                topColor: "#161616"
                Text {
                    x: 18; y: 15
                    text: "市场温度"
                    color: T.colors.text
                    font.family: T.fonts.ui
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
                Row {
                    anchors.right: parent.right; anchors.rightMargin: 16; y: 15; spacing: 6
                    Rectangle {
                        width: 5; height: 5; radius: 3
                        anchors.verticalCenter: parent.verticalCenter
                        color: T.tempColor(page.market.temperature)
                    }
                    Text {
                        text: "量价广度合成"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 10
                    }
                }
                MarketGauge {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: page.compact ? 38 : 42
                    width: Math.min(290, parent.width - 16)
                    height: page.compact ? 146 : 160
                    value: page.market.temperature === undefined ? 50 : page.market.temperature
                    label: page.market.label || "中性"
                }
                Text {
                    id: pulseSummary
                    anchors.left: parent.left; anchors.right: parent.right
                    anchors.leftMargin: 18; anchors.rightMargin: 16
                    y: page.compact ? 186 : 202
                    text: page.market.summary || (page.brief.summary || "")
                    color: T.colors.secondary
                    font.family: T.fonts.ui
                    font.pixelSize: 12
                    lineHeight: 1.42
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Row {
                    id: pulseRow
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.bottomMargin: page.compact ? 12 : 15
                    height: 44
                    spacing: 0
                    Repeater {
                        model: [
                            { label: "上涨行业", value: (page.market.up_boards || 0) + " 个", color: T.colors.up },
                            { label: "下跌行业", value: (page.market.down_boards || 0) + " 个", color: T.colors.down },
                            { label: "平均涨跌", value: T.fmtPct(page.market.avg_change_pct), color: T.changeColor(page.market.avg_change_pct) }
                        ]
                        delegate: Item {
                            width: pulseRow.width / 3
                            height: pulseRow.height
                            property var st: modelData
                            Rectangle {
                                x: 0; y: 8; width: 1; height: parent.height - 16
                                color: index === 0 ? "transparent" : T.colors.border
                            }
                            Column {
                                anchors.centerIn: parent
                                spacing: 2
                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: st.value
                                    color: st.color
                                    font.family: T.fonts.num
                                    font.pixelSize: 17
                                    font.weight: Font.DemiBold
                                }
                                Text {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    text: st.label
                                    color: T.colors.muted
                                    font.family: T.fonts.ui
                                    font.pixelSize: 10
                                }
                            }
                        }
                    }
                }
            }

            // ================= 行业热力图 =================
            GlassCard {
                id: sectorCard
                x: pulseCard.x + pulseCard.width + 14
                y: pulseCard.y
                width: content.width - 48 - 310 - 14 - 296 - 14
                height: page.row2H
                topColor: "#161616"
                RowLayout {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.leftMargin: 18; anchors.rightMargin: 16; anchors.topMargin: 15
                    height: 24; spacing: 9
                    Text {
                        text: "行业热力"
                        color: T.colors.text
                        font.family: T.fonts.ui
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                        Layout.alignment: Qt.AlignVCenter
                    }
                    Text {
                        text: "面积 = 成交额  ·  红涨绿跌"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 11
                        Layout.alignment: Qt.AlignVCenter
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Text {
                        visible: page.market.top_industry !== undefined && page.market.top_industry !== null
                        text: page.market.top_industry ? ("领涨 " + page.market.top_industry.name) : ""
                        color: T.colors.accent
                        font.family: T.fonts.ui
                        font.pixelSize: 11
                        font.weight: Font.Medium
                        Layout.alignment: Qt.AlignVCenter
                    }
                }
                SectorTreemap {
                    anchors.left: parent.left; anchors.right: parent.right
                    anchors.top: parent.top; anchors.bottom: parent.bottom
                    anchors.leftMargin: 10; anchors.rightMargin: 10
                    anchors.topMargin: 46; anchors.bottomMargin: 10
                    sectors: page.sectors
                    onSectorClicked: function(sector) {
                        page.nav.goTarget("industry", sector.code, sector.secid || "", sector.name)
                    }
                }
            }

            // ================= 自选聚焦 =================
            GlassCard {
                id: watchCard
                x: sectorCard.x + sectorCard.width + 14
                y: pulseCard.y
                width: 296; height: page.row2H
                topColor: "#161616"
                Text {
                    x: 18; y: 15
                    text: "自选聚焦"
                    color: T.colors.text
                    font.family: T.fonts.ui
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
                Text {
                    anchors.right: parent.right; anchors.rightMargin: 16; y: 17
                    text: page.watchlist.length + " 只"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                }
                Column {
                    id: watchColumn
                    property int maxRows: page.compact ? 5 : 6
                    property real rowH: Math.max(36, (watchCard.height - 50 - 10) / Math.max(1, Math.min(maxRows, page.watchlist.length)))
                    x: 10; y: page.compact ? 40 : 44
                    width: watchCard.width - 20
                    spacing: 0
                    Repeater {
                        model: page.watchlist.slice(0, watchColumn.maxRows)
                        delegate: Rectangle {
                            id: watchRow
                            property var it: modelData
                            width: watchColumn.width
                            height: watchColumn.rowH
                            radius: 9
                            color: watchMa.containsMouse ? T.hexA("#FFFFFF", 0.035) : "transparent"
                            Behavior on color { ColorAnimation { duration: 120 } }
                            Column {
                                x: 8; anchors.verticalCenter: parent.verticalCenter; spacing: 1
                                Text {
                                    text: watchRow.it.name
                                    color: watchRow.it.price === null ? T.colors.muted : T.colors.textSoft
                                    font.family: T.fonts.ui
                                    font.pixelSize: 13
                                    font.weight: Font.Medium
                                }
                                Text {
                                    text: watchRow.it.code
                                    color: T.colors.muted
                                    font.family: T.fonts.num
                                    font.pixelSize: 10
                                    font.letterSpacing: 0.6
                                }
                            }
                            Sparkline {
                                width: 52; height: 25
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.horizontalCenterOffset: 8
                                anchors.verticalCenter: parent.verticalCenter
                                points: watchRow.it.sparkline || []
                                colorHex: T.changeColor(watchRow.it.change_pct)
                                fill: false
                                strokeWidth: 1.5
                            }
                            Column {
                                anchors.right: parent.right; anchors.rightMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 1
                                Text {
                                    anchors.right: parent.right
                                    text: T.fmtPrice(watchRow.it.price, 2)
                                    color: T.colors.text
                                    font.family: T.fonts.num
                                    font.pixelSize: 14
                                    font.weight: Font.Medium
                                }
                                Text {
                                    anchors.right: parent.right
                                    text: T.fmtPct(watchRow.it.change_pct)
                                    color: T.changeColor(watchRow.it.change_pct)
                                    font.family: T.fonts.num
                                    font.pixelSize: 12
                                }
                            }
                            MouseArea {
                                id: watchMa
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.nav.goTarget("stock", watchRow.it.code, watchRow.it.secid || "", watchRow.it.name)
                            }
                        }
                    }
                }
                Text {
                    visible: page.watchlist.length === 0
                    anchors.centerIn: parent
                    text: "在个股详情页加入自选"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 12
                }
            }

            // ================= 市场情报 =================
            GlassCard {
                id: newsCard
                x: 24; y: page.row3Y
                width: content.width - 48 - 360 - 14
                height: page.row3H
                topColor: "#161616"
                RowLayout {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.topMargin: 14
                    height: 24; spacing: 9
                    Text {
                        text: "市场情报"
                        color: T.colors.text
                        font.family: T.fonts.ui
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                        Layout.alignment: Qt.AlignVCenter
                    }
                    Badge {
                        text: "近 30 日"
                        fg: T.colors.accent
                        bg: T.hexA(T.colors.accent, 0.10)
                        fontSize: 10
                        Layout.alignment: Qt.AlignVCenter
                    }
                    Text {
                        text: (page.newsStats.total || 0) + " 篇  ·  " + (page.newsStats.media_count || 0) + " 个来源  ·  深读 " + (page.newsStats.deep_read || 0) + " 篇"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 11
                        Layout.alignment: Qt.AlignVCenter
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Text {
                        text: "全部情报  ›"
                        color: T.colors.accent
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                        font.weight: Font.Medium
                        Layout.alignment: Qt.AlignVCenter
                        MouseArea {
                            anchors.fill: parent
                            anchors.leftMargin: -8; anchors.rightMargin: -8
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.nav.goPage("news")
                        }
                    }
                }
                Item {
                    id: newsArea
                    anchors.left: parent.left; anchors.right: parent.right
                    anchors.top: parent.top; anchors.bottom: parent.bottom
                    anchors.leftMargin: 18; anchors.rightMargin: 14
                    anchors.topMargin: 46; anchors.bottomMargin: 8
                    property var shownNews: (page.newsList || []).slice(0, 5)
                    Column {
                        anchors.fill: parent
                        Repeater {
                            model: newsArea.shownNews
                            delegate: Rectangle {
                                id: dashNewsRow
                                property var it: modelData
                                width: newsArea.width
                                height: newsArea.height / Math.max(1, newsArea.shownNews.length)
                                color: newsMa.containsMouse ? T.hexA("#FFFFFF", 0.03) : "transparent"
                                radius: 8
                                Behavior on color { ColorAnimation { duration: 110 } }
                                Text {
                                    x: 0; anchors.verticalCenter: parent.verticalCenter
                                    text: (index + 1 < 10 ? "0" : "") + (index + 1)
                                    color: T.hexA(T.colors.accent, 0.70)
                                    font.family: T.fonts.num
                                    font.pixelSize: 11
                                }
                                Column {
                                    x: 28
                                    width: parent.width - 106
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 4
                                    Text {
                                        width: parent.width
                                        text: dashNewsRow.it.title
                                        color: newsMa.containsMouse ? T.colors.accentSoft : T.colors.textSoft
                                        font.family: T.fonts.ui
                                        font.pixelSize: 13
                                        font.weight: Font.Medium
                                        elide: Text.ElideRight
                                        maximumLineCount: 1
                                    }
                                    Text {
                                        width: parent.width
                                        text: (dashNewsRow.it.source || "") + "  ·  " + T.relTime(dashNewsRow.it.published_at) + "  ·  " + T.kindLabel(dashNewsRow.it.kind)
                                        color: T.colors.muted
                                        font.family: T.fonts.ui
                                        font.pixelSize: 11
                                        elide: Text.ElideRight
                                    }
                                }
                                Badge {
                                    anchors.right: parent.right; anchors.rightMargin: 4
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: T.sentimentLabel(dashNewsRow.it.sentiment)
                                    fg: T.sentimentColor(dashNewsRow.it.sentiment)
                                    bg: T.sentimentBg(dashNewsRow.it.sentiment)
                                    fontSize: 10
                                }
                                Rectangle {
                                    visible: index < newsArea.shownNews.length - 1
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                    height: 1; color: T.hexA("#FFFFFF", 0.04)
                                }
                                MouseArea {
                                    id: newsMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: bridge.openExternal(dashNewsRow.it.url || "")
                                }
                            }
                        }
                    }
                }
            }

            // ================= AI 研判 =================
            GlassCard {
                id: aiCard
                x: newsCard.x + newsCard.width + 14
                y: page.row3Y
                width: 360; height: page.row3H
                topColor: "#161616"
                bottomColor: "#101010"
                stroke: T.hexA(T.colors.accent, 0.22)
                clip: true
                SparkOrb {
                    width: 240; height: 240
                    orbSize: 240
                    anchors.right: parent.right; anchors.top: parent.top
                    anchors.rightMargin: -78; anchors.topMargin: -92
                    orbColor: T.colors.accent
                    opacity: 0.92
                }
                RowLayout {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.leftMargin: 18; anchors.rightMargin: 16; anchors.topMargin: 14
                    height: 24; spacing: 8
                    AppIcon { name: "ai"; tint: T.colors.accent; iconSize: 15; Layout.alignment: Qt.AlignVCenter }
                    Text {
                        text: "AI 研判"
                        color: T.colors.text
                        font.family: T.fonts.ui
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                        Layout.alignment: Qt.AlignVCenter
                    }
                    Item { Layout.fillWidth: true }
                    Badge {
                        text: page.remoteReady ? "自定义 AI 已接入" : "本地分析引擎"
                        fg: page.remoteReady ? T.colors.accent : T.colors.silver
                        bg: page.remoteReady ? T.hexA(T.colors.accent, 0.11) : T.hexA(T.colors.silver, 0.10)
                        fontSize: 10
                        Layout.alignment: Qt.AlignVCenter
                    }
                }
                Text {
                    x: 18; y: 47
                    width: parent.width - 36
                    text: page.brief.headline || "从数据出发，读懂市场"
                    color: T.colors.text
                    font.family: T.fonts.ui
                    font.pixelSize: 19
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Text {
                    x: 18; y: 79
                    width: parent.width - 36
                    text: page.brief.summary || page.market.summary || ""
                    color: T.colors.secondary
                    font.family: T.fonts.ui
                    font.pixelSize: 12
                    lineHeight: 1.45
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Column {
                    visible: page.aiBullets
                    x: 18; y: 126
                    width: parent.width - 36
                    spacing: 6
                    Repeater {
                        model: page.aiBullets ? ((page.brief.bullets || []).slice(0, 3)) : []
                        delegate: Row {
                            width: parent.width
                            spacing: 7
                            Rectangle {
                                width: 4; height: 4; radius: 2
                                color: T.colors.accent
                                anchors.top: parent.top; anchors.topMargin: 6
                            }
                            Text {
                                width: parent.width - 12
                                text: modelData
                                color: T.colors.textSoft
                                font.family: T.fonts.ui
                                font.pixelSize: 11
                                elide: Text.ElideRight
                                maximumLineCount: 1
                            }
                        }
                    }
                }
                // 底部快速提问
                Row {
                    id: aiQuickRow
                    visible: !page.compact && page.row3H >= 345
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: aiAskButton.top
                    anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.bottomMargin: 9
                    height: 28; spacing: 8
                    Repeater {
                        model: [
                            { label: "总结当前主线", prompt: "总结当前市场的核心矛盾与主线机会。" },
                            { label: "有哪些风险？", prompt: "当前市场有哪些需要警惕的风险信号？" }
                        ]
                        delegate: Rectangle {
                            property var q: modelData
                            width: (aiQuickRow.width - 8) / 2
                            height: 28
                            radius: 9
                            color: chipMa.containsMouse ? T.hexA("#FFFFFF", 0.09) : T.hexA("#FFFFFF", 0.045)
                            border.color: T.hexA("#FFFFFF", 0.06)
                            border.width: 1
                            Behavior on color { ColorAnimation { duration: 120 } }
                            Text {
                                anchors.centerIn: parent
                                text: q.label
                                color: T.colors.textSoft
                                font.family: T.fonts.ui
                                font.pixelSize: 11
                            }
                            MouseArea {
                                id: chipMa
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.nav.ask(q.prompt, page.nav.marketScope())
                            }
                        }
                    }
                }
                Rectangle {
                    id: aiAskButton
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.leftMargin: 18; anchors.rightMargin: 18; anchors.bottomMargin: 15
                    height: 38; radius: 11
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: askMa.containsMouse ? "#FFFFFF" : "#F0F0F0" }
                        GradientStop { position: 1.0; color: askMa.containsMouse ? "#DADADA" : "#CFCFCF" }
                    }
                    Row {
                        anchors.centerIn: parent
                        spacing: 8
                        Text {
                            text: "开启 AI 深度对话"
                            color: "#111111"
                            font.family: T.fonts.ui
                            font.pixelSize: 13
                            font.weight: Font.DemiBold
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: "→"
                            color: "#111111"
                            font.family: T.fonts.symbol
                            font.pixelSize: 16
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                    MouseArea {
                        id: askMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: page.nav.ask("", page.nav.marketScope())
                    }
                }
            }
        }
    }

    // 首次加载 / 失败重试
    Rectangle {
        visible: !page.hasData
        anchors.fill: parent
        color: T.hexA(T.colors.bg, 0.62)
        z: 10
        LoadingPane {
            anchors.centerIn: parent
            width: Math.min(520, parent.width - 80)
            height: 210
            failed: page.hasError
            title: page.hasError ? "暂时未能获取市场数据" : "正在汇集市场脉搏…"
            subtitle: page.hasError ? bridge.dashboardError : "正在同步指数、行业板块、自选与近 30 日市场情报，通常只需几秒。"
            onRetry: {
                if (bridge.backendOnline) bridge.reloadDashboard(true)
                else bridge.boot()
            }
        }
    }
}

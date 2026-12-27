import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme.js" as T
import "../components"

Item {
    id: page
    property var nav

    readonly property bool hasBundle: bridge.newsCenter && bridge.newsCenter.stats !== undefined
    readonly property var bundle: (bridge.newsCenter && bridge.newsCenter.stats) ? bridge.newsCenter : null
    readonly property var stats: (bridge.newsCenter && bridge.newsCenter.stats) ? (bridge.newsCenter.stats || {}) : ({})
    readonly property var articles: (bridge.newsCenter && bridge.newsCenter.articles) ? (bridge.newsCenter.articles || []) : []
    readonly property var target: (bridge.newsCenter && bridge.newsCenter.target) ? (bridge.newsCenter.target || {}) : ({})
    readonly property bool compact: height < 760
    readonly property real overviewH: compact ? 164 : 180
    readonly property real listY: 20 + overviewH + 14 + 50 + 14
    readonly property var channelNames: (stats.channels || []).map(function(c) { return c.name })
    property string sentimentFilter: "all"
    property string channelFilter: "all"
    property string queryText: ""
    readonly property var filtered: filteredArticles()
    readonly property bool isTargetScope: bridge.newsScope === "target"
    readonly property var currentTarget: bridge.currentTarget || {}
    readonly property bool overlayVisible: bridge.newsLoading || bridge.newsError !== "" || !hasBundle
    readonly property bool overlayFailed: bridge.newsError !== "" && !bridge.newsLoading

    function filteredArticles() {
        var arr = articles || []
        var out = []
        var query = (queryText || "").trim().toLowerCase()
        for (var i = 0; i < arr.length; i++) {
            var a = arr[i]
            if (sentimentFilter !== "all" && a.sentiment !== sentimentFilter) continue
            if (channelFilter !== "all") {
                var ch = a.channels || [a.channel]
                if (ch.indexOf(channelFilter) < 0 && a.channel !== channelFilter) continue
            }
            if (query.length > 0) {
                var hay = ((a.title || "") + " " + (a.summary || "") + " " + (a.keywords || []).join(" ") + " " + (a.source || "")).toLowerCase()
                if (hay.indexOf(query) < 0) continue
            }
            out.push(a)
        }
        return out
    }
    function setScope(scope) {
        if (bridge.newsLoading) return
        page.sentimentFilter = "all"
        page.channelFilter = "all"
        page.queryText = ""
        filterSearch.text = ""
        bridge.loadNewsScope(scope)
    }
    function clearFilters() {
        page.sentimentFilter = "all"
        page.channelFilter = "all"
        page.queryText = ""
        filterSearch.text = ""
    }
    function scopeTitle() {
        if (page.isTargetScope && page.target && page.target.name) return page.target.name + " · " + (page.target.code || "")
        return "全市场"
    }
    function channelLabel() {
        return page.channelFilter === "all" ? "全部来源" : T.truncate(page.channelFilter, 8)
    }
    function keywordTone(s) {
        if (s === undefined || s === null) return T.colors.accent
        var v = Number(s)
        if (v > 0.12) return T.colors.up
        if (v < -0.12) return T.colors.down
        return T.colors.accent
    }

    Connections {
        target: bridge
        function onNewsScopeChanged() {
            page.sentimentFilter = "all"
            page.channelFilter = "all"
            page.queryText = ""
            filterSearch.text = ""
        }
    }

    // ===================== 顶部概览 =====================
    Row {
        id: overviewRow
        x: 24; y: 20
        width: page.width - 48
        height: page.overviewH
        spacing: 14
        GlassCard {
            id: sentimentCard
            width: 320; height: overviewRow.height
            topColor: "#161616"
            RowLayout {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.topMargin: 13
                height: 24; spacing: 8
                Text { text: "情绪透视"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                Item { Layout.fillWidth: true }
                Badge { text: "财经词典评分"; fg: T.colors.muted; bg: T.hexA("#FFFFFF", 0.045); fontSize: 9; hPad: 7; vPad: 3; Layout.alignment: Qt.AlignVCenter }
            }
            SentimentDonut {
                id: donut
                x: 14; y: page.compact ? 42 : 47
                width: page.compact ? 108 : 122
                height: width
                thickness: page.compact ? 11 : 13
                positive: page.stats.positive || 0
                neutral: page.stats.neutral || 0
                negative: page.stats.negative || 0
            }
            Column {
                x: 148; y: page.compact ? 44 : 49
                width: sentimentCard.width - 164
                spacing: page.compact ? 7 : 9
                Repeater {
                    model: [
                        { key: "positive", label: "偏正面", color: T.colors.up, value: page.stats.positive || 0, pct: page.stats.positive_pct || 0 },
                        { key: "neutral", label: "中性", color: "#909090", value: page.stats.neutral || 0, pct: page.stats.neutral_pct || 0 },
                        { key: "negative", label: "偏负面", color: T.colors.down, value: page.stats.negative || 0, pct: page.stats.negative_pct || 0 }
                    ]
                    delegate: RowLayout {
                        width: parent.width; height: 20; spacing: 6
                        Rectangle { width: 6; height: 6; radius: 3; color: modelData.color; Layout.alignment: Qt.AlignVCenter }
                        Text { text: modelData.label; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; Layout.alignment: Qt.AlignVCenter }
                        Item { Layout.fillWidth: true }
                        Text { text: modelData.value + " 篇"; color: T.colors.textSoft; font.family: T.fonts.num; font.pixelSize: 11; Layout.alignment: Qt.AlignVCenter }
                        Text { text: modelData.pct.toFixed(1) + "%"; color: modelData.color; font.family: T.fonts.num; font.pixelSize: 11; Layout.alignment: Qt.AlignVCenter; Layout.preferredWidth: 44; horizontalAlignment: Text.AlignRight }
                    }
                }
                Text {
                    width: parent.width
                    text: "平均情绪分 " + Number(page.stats.avg_sentiment || 0).toFixed(2) + "  ·  样本 " + (page.stats.total || 0) + " 篇"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 10
                    elide: Text.ElideRight
                }
            }
        }
        GlassCard {
            id: pulseCard
            width: overviewRow.width - 320 - 306 - 28
            height: overviewRow.height
            topColor: "#161616"
            RowLayout {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.topMargin: 13
                height: 24; spacing: 8
                Text { text: "30 日情报脉冲"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                Text { text: "按日堆叠 · 悬停查看明细"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; Layout.alignment: Qt.AlignVCenter }
                Item { Layout.fillWidth: true }
                Row {
                    spacing: 10; Layout.alignment: Qt.AlignVCenter
                    Repeater {
                        model: [{ c: T.colors.up, t: "偏正面" }, { c: "#909090", t: "中性" }, { c: T.colors.down, t: "偏负面" }]
                        delegate: Row {
                            spacing: 4
                            Rectangle { width: 6; height: 6; radius: 3; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: modelData.t; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; anchors.verticalCenter: parent.verticalCenter }
                        }
                    }
                }
            }
            NewsPulseChart {
                x: 16; y: 42
                width: parent.width - 32
                height: parent.height - 54
                daily: page.stats.daily || []
            }
        }
        GlassCard {
            id: topicsCard
            width: 306; height: overviewRow.height
            topColor: "#161616"
            RowLayout {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.topMargin: 13
                height: 24; spacing: 8
                Text { text: "热点议题"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                Item { Layout.fillWidth: true }
                Text { text: "高频词 × 篇数"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; Layout.alignment: Qt.AlignVCenter }
            }
            Flow {
                x: 16; y: 43
                width: parent.width - 32
                spacing: 7
                Repeater {
                    model: (page.stats.keywords || []).slice(0, page.compact ? 6 : 9)
                    delegate: Rectangle {
                        property var kw: modelData
                        height: 25; radius: 8
                        width: kwText.implicitWidth + 20
                        color: T.hexA(page.keywordTone(kw.sentiment), 0.085)
                        border.width: 1
                        border.color: T.hexA(page.keywordTone(kw.sentiment), 0.16)
                        Text {
                            id: kwText
                            anchors.centerIn: parent
                            text: kw.word + "  " + kw.count
                            color: page.keywordTone(kw.sentiment)
                            font.family: T.fonts.ui
                            font.pixelSize: 10
                        }
                    }
                }
                Text {
                    visible: (page.stats.keywords || []).length === 0
                    text: "暂无集中议题"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                }
            }
            Text {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.bottomMargin: 12
                text: (page.stats.channels || []).length + " 个来源渠道  ·  " + (page.stats.media_count || 0) + " 个独立来源  ·  深读 " + (page.stats.deep_read || 0) + " 篇"
                color: T.colors.muted
                font.family: T.fonts.ui
                font.pixelSize: 10
                elide: Text.ElideRight
            }
        }
    }

    // ===================== 筛选栏 =====================
    GlassCard {
        id: filterBar
        x: 24; y: 20 + page.overviewH + 14
        width: page.width - 48
        height: 50
        topColor: "#131313"
        bottomColor: "#111111"
        Row {
            x: 12; y: 9
            height: 32; spacing: 8
            // 范围切换
            Rectangle {
                width: 74; height: 32; radius: 9
                color: bridge.newsScope === "market" ? T.hexA(T.colors.accent, 0.16) : (scopeMarketMa.containsMouse ? T.hexA("#FFFFFF", 0.045) : "transparent")
                Text { anchors.centerIn: parent; text: "全市场"; color: bridge.newsScope === "market" ? T.colors.accentSoft : T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: bridge.newsScope === "market" ? Font.DemiBold : Font.Normal }
                MouseArea { id: scopeMarketMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.setScope("market") }
            }
            Rectangle {
                width: 142; height: 32; radius: 9
                color: bridge.newsScope === "target" ? T.hexA(T.colors.accent, 0.16) : (scopeTargetMa.containsMouse ? T.hexA("#FFFFFF", 0.045) : "transparent")
                Text {
                    anchors.centerIn: parent
                    width: parent.width - 12
                    horizontalAlignment: Text.AlignHCenter
                    text: "当前标的 · " + T.truncate((page.currentTarget.name || "未选择"), 6)
                    color: bridge.newsScope === "target" ? T.colors.accentSoft : T.colors.secondary
                    font.family: T.fonts.ui; font.pixelSize: 11; font.weight: bridge.newsScope === "target" ? Font.DemiBold : Font.Normal
                    elide: Text.ElideRight
                }
                MouseArea { id: scopeTargetMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.setScope("target") }
            }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: T.hexA("#FFFFFF", 0.07) }
            // 本地搜索
            Rectangle {
                width: 188; height: 32; radius: 9
                color: T.hexA("#FFFFFF", 0.04)
                border.width: 1; border.color: filterSearch.activeFocus ? T.hexA(T.colors.accent, 0.42) : T.hexA("#FFFFFF", 0.07)
                AppIcon { x: 10; anchors.verticalCenter: parent.verticalCenter; name: "search"; tint: T.colors.muted; iconSize: 11 }
                TextInput {
                    id: filterSearch
                    anchors.left: parent.left; anchors.leftMargin: 28; anchors.right: parent.right; anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    height: 26
                    verticalAlignment: TextInput.AlignVCenter
                    color: T.colors.textSoft
                    font.family: T.fonts.ui; font.pixelSize: 11
                    selectionColor: T.hexA(T.colors.accent, 0.35)
                    selectedTextColor: T.colors.text
                    selectByMouse: true
                    clip: true
                    onTextEdited: page.queryText = text
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: filterSearch.text.length === 0
                        text: "筛选标题、来源或关键词…"
                        color: T.colors.muted
                        font.family: T.fonts.ui; font.pixelSize: 10
                    }
                }
            }
            Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: T.hexA("#FFFFFF", 0.07) }
            // 情绪筛选
            Repeater {
                model: [{ key: "all", label: "全部情绪" }, { key: "positive", label: "偏正面" }, { key: "neutral", label: "中性" }, { key: "negative", label: "偏负面" }]
                delegate: Rectangle {
                    property bool on: page.sentimentFilter === modelData.key
                    width: modelData.key === "all" ? 64 : 50
                    height: 28; radius: 8
                    anchors.verticalCenter: parent.verticalCenter
                    color: on ? T.hexA(modelData.key === "all" ? T.colors.accent : (modelData.key === "positive" ? T.colors.up : (modelData.key === "negative" ? T.colors.down : T.colors.neutral)), 0.15) : (sentMa.containsMouse ? T.hexA("#FFFFFF", 0.045) : "transparent")
                    Text {
                        anchors.centerIn: parent
                        text: modelData.label
                        color: on ? (modelData.key === "all" ? T.colors.accentSoft : T.sentimentColor(modelData.key)) : T.colors.secondary
                        font.family: T.fonts.ui; font.pixelSize: 10; font.weight: on ? Font.Medium : Font.Normal
                    }
                    MouseArea { id: sentMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.sentimentFilter = modelData.key }
                }
            }
        }
        // 右侧：来源筛选 / 刷新 / 数量
        Row {
            anchors.right: parent.right; anchors.rightMargin: 12; y: 9
            height: 32; spacing: 8
            Text {
                anchors.verticalCenter: parent.verticalCenter
                visible: parent.width > 0
                text: page.filtered.length + " / " + page.articles.length + " 篇"
                color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 10
            }
            Rectangle {
                id: channelButton
                width: 126; height: 30; radius: 9
                color: channelMa.containsMouse || channelMenu.opened ? T.hexA("#FFFFFF", 0.065) : T.hexA("#FFFFFF", 0.04)
                border.width: 1; border.color: T.hexA("#FFFFFF", 0.07)
                Text { x: 10; anchors.verticalCenter: parent.verticalCenter; width: parent.width - 32; text: page.channelLabel(); color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 10; elide: Text.ElideRight }
                AppIcon { anchors.right: parent.right; anchors.rightMargin: 9; anchors.verticalCenter: parent.verticalCenter; name: channelMenu.opened ? "chevronUp" : "chevronDown"; tint: T.colors.muted; iconSize: 9 }
                MouseArea { id: channelMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: channelMenu.opened ? channelMenu.close() : channelMenu.open() }
                Popup {
                    id: channelMenu
                    x: 0; y: channelButton.height + 4
                    width: 236
                    padding: 6
                    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
                    background: Rectangle { radius: 11; color: "#181818"; border.width: 1; border.color: T.colors.borderHi }
                    contentItem: Column {
                        id: channelMenuColumn
                        spacing: 2
                        Repeater {
                            model: ["all"].concat(page.channelNames)
                            delegate: Rectangle {
                                width: channelMenu.availableWidth; height: 31; radius: 7
                                color: (index === 0 && page.channelFilter === "all") || (index > 0 && page.channelFilter === modelData) ? T.hexA(T.colors.accent, 0.13) : (chOptMa.containsMouse ? T.hexA("#FFFFFF", 0.05) : "transparent")
                                Text { x: 10; anchors.verticalCenter: parent.verticalCenter; text: index === 0 ? "全部来源" : modelData; color: index === 0 || (page.channelFilter === "all") ? T.colors.textSoft : T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11 }
                                MouseArea { id: chOptMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { page.channelFilter = index === 0 ? "all" : modelData; channelMenu.close() } }
                            }
                        }
                    }
                }
            }
            Rectangle {
                width: 30; height: 30; radius: 9
                color: refreshNewsMa.containsMouse ? T.hexA("#FFFFFF", 0.06) : "transparent"
                AppIcon { anchors.centerIn: parent; name: "refresh"; tint: T.colors.muted; iconSize: 13; rotation: bridge.newsLoading ? 180 : 0; Behavior on rotation { NumberAnimation { duration: 350 } } }
                MouseArea { id: refreshNewsMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.loadNewsCenter(bridge.newsScope, true) }
            }
        }
    }

    // ===================== 情报列表 =====================
    ListView {
        id: newsList
        x: 24; y: page.listY
        width: page.width - 48
        height: Math.max(100, page.height - page.listY - 12)
        clip: true
        model: page.filtered
        spacing: 0
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: 600
        ScrollBar.vertical: ScrollBar {
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle { implicitWidth: 5; radius: 2; color: T.hexA(T.colors.accent, 0.32); opacity: parent.active ? 1 : 0.3 }
            background: Item {}
        }
        delegate: Rectangle {
            id: newsRow
            property var it: modelData
            width: newsList.width
            height: 98
            radius: 13
            color: rowMa.containsMouse ? T.hexA("#FFFFFF", 0.035) : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
            Rectangle { x: 14; y: 0; width: parent.width - 28; height: 1; color: T.hexA("#FFFFFF", 0.05) }
            // 日期
            Column {
                x: 16; y: 14; width: 48; spacing: 0
                Text { text: T.fmtDay(newsRow.it.published_at); color: T.colors.text; font.family: T.fonts.num; font.pixelSize: 22; font.weight: Font.DemiBold }
                Text { text: T.fmtClock(newsRow.it.published_at).slice(0, 5); color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 9 }
            }
            // 主体
            Column {
                x: 78; y: 10
                width: parent.width - 78 - 62
                spacing: 4
                Row {
                    width: parent.width
                    height: 20
                    clip: true
                    spacing: 6
                    Badge {
                        text: T.sentimentLabel(newsRow.it.sentiment)
                        fg: T.sentimentColor(newsRow.it.sentiment)
                        bg: T.sentimentBg(newsRow.it.sentiment)
                        fontSize: 9; hPad: 7; vPad: 2
                    }
                    Badge {
                        visible: newsRow.it.kind !== "news"
                        text: T.kindLabel(newsRow.it.kind)
                        fg: newsRow.it.kind === "research" ? T.colors.accent : T.colors.ash
                        bg: T.hexA(newsRow.it.kind === "research" ? T.colors.accent : T.colors.ash, 0.10)
                        fontSize: 9; hPad: 7; vPad: 2
                    }
                    Badge {
                        visible: newsRow.it.deep === true
                        text: "正文深读"
                        fg: T.colors.silver
                        bg: T.hexA(T.colors.silver, 0.09)
                        fontSize: 9; hPad: 7; vPad: 2
                    }
                    Text {
                        text: (newsRow.it.source || "") + "  ·  " + (newsRow.it.channel || "") + "  ·  " + T.fmtDateTime(newsRow.it.published_at)
                        color: T.colors.muted
                        font.family: T.fonts.ui; font.pixelSize: 10
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideRight
                        width: 360
                    }
                }
                Text {
                    width: parent.width
                    text: newsRow.it.title
                    color: rowMa.containsMouse ? T.colors.accentSoft : T.colors.textSoft
                    font.family: T.fonts.ui; font.pixelSize: 13; font.weight: Font.Medium
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
                Text {
                    width: parent.width
                    text: newsRow.it.excerpt || newsRow.it.summary || ""
                    color: T.colors.secondary
                    font.family: T.fonts.ui; font.pixelSize: 11
                    lineHeight: 1.35
                    wrapMode: Text.WrapAnywhere
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
            }
            Column {
                anchors.right: parent.right; anchors.rightMargin: 18
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5
                Text { anchors.right: parent.right; text: "重要度 " + Math.round(newsRow.it.importance || 0); color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 9 }
                AppIcon { anchors.right: parent.right; name: "external"; tint: rowMa.containsMouse ? T.colors.accent : T.colors.muted; iconSize: 13 }
            }
            MouseArea {
                id: rowMa
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: bridge.openExternal(newsRow.it.url || "")
            }
        }
        footer: Item {
            width: newsList.width; height: 42
            Text {
                anchors.centerIn: parent
                text: page.filtered.length > 0 ? "已展示全部 " + page.filtered.length + " 篇 · 点击资讯跳转至原始来源 · 按综合重要度排序" : ""
                color: T.colors.muted
                font.family: T.fonts.ui
                font.pixelSize: 10
            }
        }
    }
    // 空态 / 筛选无结果
    Column {
        visible: !page.overlayVisible && page.filtered.length === 0
        anchors.horizontalCenter: parent.horizontalCenter
        y: page.listY + 100
        spacing: 10
        AppIcon { anchors.horizontalCenter: parent.horizontalCenter; name: "search"; tint: T.colors.muted; iconSize: 26 }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: page.articles.length === 0 ? "该范围内暂未抓取到相关情报" : "没有符合当前筛选条件的情报"; color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 13 }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: page.articles.length === 0 ? "试试切换范围或点击刷新" : "清除关键词、情绪与来源筛选后再试"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 11 }
        Rectangle {
            visible: page.articles.length > 0
            anchors.horizontalCenter: parent.horizontalCenter
            width: 82; height: 30; radius: 9
            color: T.hexA(T.colors.accent, 0.12); border.color: T.hexA(T.colors.accent, 0.32); border.width: 1
            Text { anchors.centerIn: parent; text: "清除筛选"; color: T.colors.accent; font.family: T.fonts.ui; font.pixelSize: 11 }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.clearFilters() }
        }
    }

    // ===================== 载入 / 失败覆盖层 =====================
    Rectangle {
        visible: page.overlayVisible
        anchors.fill: parent
        color: T.hexA(T.colors.bg, 0.74)
        z: 30
        LoadingPane {
            anchors.centerIn: parent
            width: Math.min(540, parent.width - 80)
            height: 220
            failed: page.overlayFailed
            title: page.overlayFailed ? "情报暂时无法加载" : (bridge.newsLoading ? "正在汇集近 30 日情报…" : "正在准备情报中心")
            subtitle: page.overlayFailed ? bridge.newsError : "并行检索资讯搜索、财经快讯、公司公告与券商研报，对重要文章进行正文深读、去重、情绪与主题识别。"
            onRetry: bridge.loadNewsCenter(bridge.newsScope || "market", true)
        }
    }
}

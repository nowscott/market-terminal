import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "theme.js" as T
import "components"
import "pages"

Window {
    id: window
    width: 1480
    height: 940
    minimumWidth: 1240
    minimumHeight: 780
    visible: true
    title: "行情研判终端"
    color: "transparent"
    flags: Qt.Window | Qt.FramelessWindowHint

    property string currentPage: "dashboard"
    property string toastText: ""
    property bool searchOpen: false
    property bool suppressAiEnter: false
    readonly property bool maximized: visibility === Window.Maximized
    readonly property int frameRadius: maximized ? 0 : 22
    readonly property int sidebarW: 212
    readonly property int topbarH: 68
    readonly property var navItems: [
        { key: "dashboard", label: "市场总览", icon: "dashboard" },
        { key: "market", label: "行情洞察", icon: "market" },
        { key: "news", label: "情报中心", icon: "news" },
        { key: "ai", label: "AI 研判", icon: "ai" },
        { key: "settings", label: "系统设置", icon: "settings" }
    ]

    function pageIndex(p) {
        if (p === "market") return 1
        if (p === "news") return 2
        if (p === "ai") return 3
        if (p === "settings") return 4
        return 0
    }
    function titleFor(p) {
        if (p === "market") return "行情洞察"
        if (p === "news") return "情报中心"
        if (p === "ai") return "AI 研判"
        if (p === "settings") return "系统设置"
        return "市场总览"
    }
    function subtitleFor(p) {
        if (p === "market") return "从价格、趋势与信息流，读懂一只标的的分量"
        if (p === "news") return "近 30 日多源网页聚合 · 去重 · 情绪与主题识别"
        if (p === "ai") return "让被采集的行情与情报，成为可以对话的研究上下文"
        if (p === "settings") return "连接你的专属 AI，管理数据与刷新偏好"
        return "指数、行业、个股与资讯，一屏掌握"
    }
    function marketScope() {
        return { kind: "market", code: "market", secid: null, name: "全市场" }
    }
    function targetScope() {
        var t = bridge.currentTarget || {}
        if ((t.kind === "stock" || t.kind === "industry") && t.code && bridge.detail && bridge.detail.target)
            return { kind: t.kind, code: t.code, secid: t.secid || null, name: t.name || t.code }
        return marketScope()
    }
    function applyPageEffects(p) {
        if (p === "ai") {
            if (window.suppressAiEnter) {
                window.suppressAiEnter = false
            } else {
                bridge.enterAi()
            }
        } else if (p === "news") {
            var nc = bridge.newsCenter || {}
            if (!nc.stats && !bridge.newsLoading) bridge.loadNewsCenter(bridge.newsScope || "market", false)
        }
    }
    function goPage(p) {
        var same = p === currentPage
        suppressAiEnter = false
        currentPage = p
        closeSearch()
        if (same) applyPageEffects(p)
    }
    function goTarget(kind, code, secid, name) {
        closeSearch()
        bridge.openTarget(kind, code, secid || "", name || "")
        currentPage = "market"
    }
    function ask(prompt, scope) {
        if (bridge.chatStreaming) {
            showToast("正在生成上一个回复，请稍候")
            return
        }
        var enteringAi = currentPage !== "ai"
        if (enteringAi) suppressAiEnter = true
        if (scope) bridge.startNewChatWithScope(scope)
        else bridge.startNewChat()
        currentPage = "ai"
        closeSearch()
        if (prompt && String(prompt).length > 0) bridge.sendMessage(prompt)
    }
    function showToast(text) {
        if (!text) return
        toastText = String(text)
        toastTimer.restart()
    }
    function closeSearch() {
        searchOpen = false
        searchInput.focus = false
    }
    function toggleMax() {
        if (maximized) window.showNormal()
        else window.showMaximized()
    }
    onCurrentPageChanged: applyPageEffects(currentPage)

    Timer {
        id: toastTimer
        interval: 3600
        onTriggered: window.toastText = ""
    }
    Timer {
        id: searchDebounce
        interval: 320
        onTriggered: bridge.search(searchInput.text)
    }
    Connections {
        target: bridge
        function onToastRequested(message) { window.showToast(message) }
    }
    Shortcut {
        sequences: ["Ctrl+K"]
        onActivated: {
            searchInput.forceActiveFocus()
            searchInput.selectAll()
            if (searchInput.text.length > 0) window.searchOpen = true
        }
    }

    Rectangle {
        id: appFrame
        anchors.fill: parent
        radius: window.frameRadius
        color: T.colors.bg
        clip: true
        antialiasing: true

        Item {
            id: rootContent
            anchors.fill: parent

            // ===================== 原生窗口背景 =====================
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#0B0B0B" }
                    GradientStop { position: 0.55; color: "#080808" }
                    GradientStop { position: 1.0; color: "#060606" }
                }
            }
            Canvas {
                anchors.fill: parent
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    var g1 = ctx.createRadialGradient(width - 180, 40, 0, width - 180, 40, 480)
                    g1.addColorStop(0.0, "rgba(255,255,255,0.055)")
                    g1.addColorStop(0.45, "rgba(255,255,255,0.018)")
                    g1.addColorStop(1.0, "rgba(255,255,255,0.0)")
                    ctx.fillStyle = g1
                    ctx.fillRect(0, 0, width, height)
                    var g2 = ctx.createRadialGradient(width * 0.46, height * 0.75, 0, width * 0.46, height * 0.75, 640)
                    g2.addColorStop(0.0, "rgba(255,255,255,0.022)")
                    g2.addColorStop(0.5, "rgba(255,255,255,0.010)")
                    g2.addColorStop(1.0, "rgba(255,255,255,0.0)")
                    ctx.fillStyle = g2
                    ctx.fillRect(0, 0, width, height)
                }
            }

            // ===================== 页面栈 =====================
            StackLayout {
                id: pageStack
                x: window.sidebarW
                y: window.topbarH
                width: window.width - window.sidebarW
                height: window.height - window.topbarH
                currentIndex: window.pageIndex(window.currentPage)
                z: 1
                DashboardPage { nav: window }
                MarketPage { nav: window }
                NewsPage { nav: window }
                AiPage { nav: window }
                SettingsPage { nav: window }
            }

            // 搜索展开时，点击页面区域关闭
            MouseArea {
                visible: window.searchOpen
                anchors.fill: parent
                z: 12
                onClicked: window.closeSearch()
            }

            // ===================== 侧边栏 =====================
            Rectangle {
                id: sidebar
                width: window.sidebarW
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                anchors.left: parent.left
                z: 25
                color: T.colors.sidebar
                gradient: Gradient {
                    GradientStop { position: 0.0; color: "#0C0C0C" }
                    GradientStop { position: 0.55; color: "#0A0A0A" }
                    GradientStop { position: 1.0; color: "#090909" }
                }
                Rectangle {
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: 1
                    color: T.hexA("#FFFFFF", 0.055)
                }
                Row {
                    x: 20; y: 20; spacing: 11
                    BrandMark { markSize: 37; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        Text {
                            text: "行情研判终端"
                            color: T.colors.text
                            font.family: T.fonts.ui
                            font.pixelSize: 18
                            font.weight: Font.DemiBold
                            font.letterSpacing: 0.8
                        }
                        Text {
                            text: "MARKET TERMINAL"
                            color: T.colors.muted
                            font.family: T.fonts.num
                            font.pixelSize: 9
                            font.letterSpacing: 1.2
                        }
                    }
                }
                Text {
                    x: 24; y: 100
                    text: "工作空间"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 10
                    font.letterSpacing: 2
                }
                Column {
                    x: 12; y: 124
                    width: window.sidebarW - 24
                    spacing: 5
                    Repeater {
                        model: window.navItems
                        delegate: Rectangle {
                            id: navItem
                            property var it: modelData
                            readonly property bool selected: window.currentPage === it.key
                            width: parent.width
                            height: 44
                            radius: 13
                            color: selected ? T.hexA(T.colors.accent, 0.105) : (navMa.containsMouse ? T.hexA("#FFFFFF", 0.032) : "transparent")
                            Behavior on color { ColorAnimation { duration: 150 } }
                            Rectangle {
                                visible: navItem.selected
                                width: 3; height: 18; radius: 2
                                x: 0; anchors.verticalCenter: parent.verticalCenter
                                color: T.colors.accent
                            }
                            AppIcon {
                                x: 18; anchors.verticalCenter: parent.verticalCenter
                                name: navItem.it.icon
                                tint: navItem.selected ? T.colors.accent : (navMa.containsMouse ? T.colors.textSoft : T.colors.secondary)
                                iconSize: 17
                            }
                            Text {
                                x: 48; anchors.verticalCenter: parent.verticalCenter
                                text: navItem.it.label
                                color: navItem.selected ? T.colors.accentSoft : (navMa.containsMouse ? T.colors.text : T.colors.secondary)
                                font.family: T.fonts.ui
                                font.pixelSize: 14
                                font.weight: navItem.selected ? Font.DemiBold : Font.Normal
                                font.letterSpacing: 0.4
                            }
                            MouseArea {
                                id: navMa
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: window.goPage(navItem.it.key)
                            }
                        }
                    }
                }
                // 侧栏底部：服务状态 / AI 引擎 / 免责声明
                Column {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.leftMargin: 16; anchors.rightMargin: 16; anchors.bottomMargin: 18
                    spacing: 10
                    Row {
                        spacing: 7
                        Rectangle {
                            width: 6; height: 6; radius: 3
                            anchors.verticalCenter: parent.verticalCenter
                            color: bridge.backendOnline ? T.colors.silver : (bridge.booting ? T.colors.notice : T.colors.danger)
                        }
                        Text {
                            text: bridge.backendOnline ? "本地数据服务在线" : (bridge.booting ? "正在连接数据服务…" : "数据服务未连接")
                            color: T.colors.muted
                            font.family: T.fonts.ui
                            font.pixelSize: 11
                        }
                    }
                    Rectangle {
                        width: parent.width; height: 80; radius: 13
                        color: T.hexA("#FFFFFF", 0.028)
                        border.width: 1
                        border.color: T.hexA(T.colors.accent, 0.14)
                        Row {
                            x: 12; y: 12; spacing: 9
                            Rectangle {
                                width: 28; height: 28; radius: 9
                                color: T.hexA(T.colors.accent, 0.12)
                                AppIcon {
                                    anchors.centerIn: parent
                                    name: "ai"
                                    tint: T.colors.accent
                                    iconSize: 14
                                }
                            }
                            Column {
                                spacing: 2
                                Text {
                                    text: "AI 引擎"
                                    color: T.colors.muted
                                    font.family: T.fonts.ui
                                    font.pixelSize: 10
                                }
                                Text {
                                    width: window.sidebarW - 100
                                    text: {
                                        var s = bridge.settings.ai || {}
                                        if (s.mode === "local") return "本地分析引擎"
                                        if (s.effective_mode === "api") return s.model || "自定义 AI"
                                        return "本地分析引擎"
                                    }
                                    color: T.colors.textSoft
                                    font.family: T.fonts.ui
                                    font.pixelSize: 12
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                }
                            }
                        }
                        Rectangle {
                            x: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 11
                            width: parent.width - 24; height: 1
                            color: T.hexA("#FFFFFF", 0.055)
                        }
                        Text {
                            x: 12; y: 52
                            text: (bridge.settings.ai || {}).effective_mode === "api" ? "自定义接口已配置  ·  点击管理" : "点击接入自定义 AI API"
                            color: T.colors.accent
                            font.family: T.fonts.ui
                            font.pixelSize: 10
                        }
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: window.goPage("settings")
                        }
                    }
                    Text {
                        width: parent.width
                        text: "数据仅供研究参考，不构成投资建议\nMARKET TERMINAL v" + ((bridge.settings.meta || {}).version || "2.0.0")
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 10
                        lineHeight: 1.5
                    }
                }
            }

            // ===================== 顶栏 =====================
            Item {
                id: topbar
                x: window.sidebarW; y: 0
                width: window.width - window.sidebarW
                height: window.topbarH
                z: 20
                MouseArea {
                    anchors.fill: parent
                    onPressed: function(mouse) {
                        if (mouse.button === Qt.LeftButton) window.startSystemMove()
                    }
                    onDoubleClicked: window.toggleMax()
                }
                Column {
                    x: 24; y: 12; spacing: 3
                    Text {
                        text: window.titleFor(window.currentPage)
                        color: T.colors.text
                        font.family: T.fonts.ui
                        font.pixelSize: 20
                        font.weight: Font.DemiBold
                        font.letterSpacing: 0.6
                    }
                    Text {
                        text: window.subtitleFor(window.currentPage)
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 11
                        font.letterSpacing: 0.2
                    }
                }
                // 刷新按钮
                Rectangle {
                    id: refreshBtn
                    anchors.right: winBtns.left
                    anchors.rightMargin: 9
                    y: 17
                    width: 34; height: 34; radius: 10
                    color: refreshMa.containsMouse ? "rgba(255,255,255,0.06)" : "transparent"
                    AppIcon {
                        anchors.centerIn: parent
                        name: "refresh"
                        tint: bridge.refreshing ? T.colors.accent : T.colors.secondary
                        iconSize: 16
                        rotation: bridge.refreshing ? 180 : 0
                        Behavior on rotation { NumberAnimation { duration: 500; easing.type: Easing.OutCubic } }
                    }
                    MouseArea {
                        id: refreshMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: bridge.refreshAll(true)
                    }
                }
                // 窗口按钮
                Row {
                    id: winBtns
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    y: 18
                    spacing: 0
                    Repeater {
                        model: [
                            { action: "min", icon: "minimize", hover: T.hexA("#FFFFFF", 0.06), fg: T.colors.secondary },
                            { action: "max", icon: "maximize", hover: T.hexA("#FFFFFF", 0.06), fg: T.colors.secondary },
                            { action: "close", icon: "close", hover: T.hexA(T.colors.up, 0.82), fg: T.colors.secondary }
                        ]
                        delegate: Rectangle {
                            id: winBtn
                            property var b: modelData
                            width: 38; height: 32; radius: 9
                            color: winMa.containsMouse ? b.hover : "transparent"
                            Behavior on color { ColorAnimation { duration: 120 } }
                            AppIcon {
                                anchors.centerIn: parent
                                glyph: (winBtn.b.action === "max" && window.maximized) ? T.icon("restore") : T.icon(winBtn.b.icon)
                                tint: (winBtn.b.action === "close" && winMa.containsMouse) ? "#FFFFFF" : T.colors.secondary
                                iconSize: winBtn.b.action === "min" ? 13 : 14
                            }
                            MouseArea {
                                id: winMa
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: {
                                    if (winBtn.b.action === "min") window.showMinimized()
                                    else if (winBtn.b.action === "max") window.toggleMax()
                                    else window.close()
                                }
                            }
                        }
                    }
                }
                // 搜索框
                Rectangle {
                    id: searchField
                    anchors.right: refreshBtn.left
                    anchors.rightMargin: 15
                    y: 15
                    width: Math.min(332, Math.max(220, topbar.width * 0.28))
                    height: 38
                    radius: 13
                    color: T.hexA("#FFFFFF", 0.038)
                    border.width: 1
                    border.color: searchInput.activeFocus ? T.hexA(T.colors.accent, 0.55) : T.hexA("#FFFFFF", 0.075)
                    Behavior on border.color { ColorAnimation { duration: 150 } }
                    AppIcon {
                        x: 12; anchors.verticalCenter: parent.verticalCenter
                        name: "search"
                        tint: searchInput.activeFocus ? T.colors.accent : T.colors.muted
                        iconSize: 14
                    }
                    TextInput {
                        id: searchInput
                        objectName: "globalSearchInput"
                        anchors.left: parent.left; anchors.right: clearBtn.left
                        anchors.leftMargin: 36; anchors.rightMargin: 4
                        anchors.verticalCenter: parent.verticalCenter
                        height: parent.height - 8
                        verticalAlignment: TextInput.AlignVCenter
                        color: T.colors.text
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                        selectionColor: T.hexA(T.colors.accent, 0.35)
                        selectedTextColor: T.colors.text
                        selectByMouse: true
                        clip: true
                        activeFocusOnPress: true
                        onTextEdited: {
                            window.searchOpen = text.trim().length > 0
                            searchDebounce.restart()
                            if (text.trim().length === 0) bridge.search("")
                        }
                        onActiveFocusChanged: {
                            if (activeFocus && text.trim().length > 0) window.searchOpen = true
                        }
                        Keys.onPressed: function(event) {
                            if (event.key === Qt.Key_Escape) {
                                window.closeSearch()
                                event.accepted = true
                            } else if (event.key === Qt.Key_Down) {
                                // 保持焦点在输入框，用户可用鼠标点击结果
                                event.accepted = false
                            } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                var r = bridge.searchResults || {}
                                if (r.stocks && r.stocks.length > 0) {
                                    var s = r.stocks[0]
                                    window.goTarget("stock", s.code, s.secid || "", s.name || "")
                                } else if (r.industries && r.industries.length > 0) {
                                    var ind = r.industries[0]
                                    window.goTarget("industry", ind.code, ind.secid || "", ind.name || "")
                                }
                                event.accepted = true
                            }
                        }
                    }
                    Text {
                        anchors.left: parent.left; anchors.leftMargin: 36
                        anchors.right: clearBtn.left; anchors.rightMargin: 4
                        anchors.verticalCenter: parent.verticalCenter
                        visible: searchInput.text.length === 0 && !searchInput.activeFocus
                        text: "搜索股票代码、名称或行业…"
                        color: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                        elide: Text.ElideRight
                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.IBeamCursor
                            onClicked: searchInput.forceActiveFocus()
                        }
                    }
                    Rectangle {
                        id: clearBtn
                        visible: searchInput.text.length > 0
                        anchors.right: parent.right; anchors.rightMargin: 9
                        anchors.verticalCenter: parent.verticalCenter
                        width: 20; height: 20; radius: 10
                        color: clearMa.containsMouse ? "rgba(255,255,255,0.08)" : "transparent"
                        AppIcon { anchors.centerIn: parent; name: "close"; tint: T.colors.muted; iconSize: 9 }
                        MouseArea {
                            id: clearMa
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                searchInput.text = ""
                                bridge.search("")
                                window.searchOpen = false
                                bridge.search("")
                            }
                        }
                    }
                    Rectangle {
                        visible: searchInput.text.length === 0 && searchInput.activeFocus
                        anchors.right: parent.right; anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        width: 26; height: 20; radius: 5
                        color: T.hexA("#FFFFFF", 0.05)
                        Text {
                            anchors.centerIn: parent
                            text: "/"
                            color: T.colors.muted
                            font.family: T.fonts.num
                            font.pixelSize: 10
                        }
                    }
                }

                // 搜索下拉面板
                GlassCard {
                    id: searchPanel
                    visible: window.searchOpen
                    z: 40
                    anchors.right: searchField.right
                    anchors.top: searchField.bottom
                    anchors.topMargin: 10
                    width: 448
                    height: Math.min(448, searchPanelContent.implicitHeight + 24)
                    corner: 18
                    topColor: "#181818"
                    bottomColor: "#0D0D0D"
                    stroke: T.colors.borderHi
                    clip: true
                    MouseArea {
                        anchors.fill: parent
                        acceptedButtons: Qt.AllButtons
                        onWheel: function(wheel) { wheel.accepted = true }
                    }
                    Item {
                        id: searchPanelContent
                        x: 10; y: 12
                        width: parent.width - 20
                        implicitHeight: searchInner.implicitHeight + 4
                        Column {
                            id: searchInner
                            width: parent.width
                            spacing: 3
                            Row {
                                x: 6; width: parent.width - 12; height: 26; spacing: 8
                                Text {
                                    text: "搜索结果"
                                    color: T.colors.textSoft
                                    font.family: T.fonts.ui
                                    font.pixelSize: 11
                                    font.weight: Font.DemiBold
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                Text {
                                    text: "股票  ·  行业"
                                    color: T.colors.muted
                                    font.family: T.fonts.ui
                                    font.pixelSize: 10
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                Item { width: parent.width - 204; height: 1 }
                                Text {
                                    text: "Enter 选择首项"
                                    color: T.colors.muted
                                    font.family: T.fonts.num
                                    font.pixelSize: 9
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                            Text {
                                visible: bridge.searchLoading
                                x: 8; y: 6
                                text: "正在搜索…"
                                color: T.colors.muted
                                font.family: T.fonts.ui
                                font.pixelSize: 12
                            }
                            Rectangle {
                                x: 6; visible: bridge.searchLoading
                                width: parent.width - 12; height: 2; radius: 1
                                color: T.hexA(T.colors.accent, 0.12)
                                Rectangle {
                                    width: parent.width * 0.35; height: parent.height; radius: 1
                                    color: T.colors.accent
                                    SequentialAnimation on x {
                                        loops: Animation.Infinite
                                        NumberAnimation { from: 0; to: searchPanelContent.width - 20; duration: 900; easing.type: Easing.InOutQuad }
                                    }
                                }
                            }
                            Text {
                                visible: !bridge.searchLoading && (bridge.searchResults.error !== undefined) && (bridge.searchResults.error !== "")
                                x: 8; text: "搜索失败：" + (bridge.searchResults.error || "")
                                color: T.colors.danger
                                font.family: T.fonts.ui
                                font.pixelSize: 12
                                wrapMode: Text.WrapAnywhere
                                width: parent.width - 16
                            }
                            Text {
                                visible: !bridge.searchLoading && !(bridge.searchResults.error) && !((bridge.searchResults.stocks || []).length + (bridge.searchResults.industries || []).length > 0)
                                x: 8; y: 8
                                text: bridge.searchResults.query ? ("未找到与“" + bridge.searchResults.query + "”相关的股票或行业") : "输入代码、名称或行业开始搜索"
                                color: T.colors.muted
                                font.family: T.fonts.ui
                                font.pixelSize: 12
                                wrapMode: Text.WrapAnywhere
                                width: parent.width - 16
                            }
                            // 股票结果
                            Repeater {
                                model: (bridge.searchResults.stocks || []).slice(0, 6)
                                delegate: Rectangle {
                                    id: searchRow
                                    property var it: modelData
                                    x: 4; width: parent.width - 8; height: 48; radius: 9
                                    color: srowMa.containsMouse ? "rgba(255,255,255,0.045)" : "transparent"
                                    Text {
                                        x: 8; anchors.verticalCenter: parent.verticalCenter
                                        text: "股"
                                        color: T.colors.silver
                                        font.family: T.fonts.ui
                                        font.pixelSize: 11
                                        font.weight: Font.Medium
                                    }
                                    Column {
                                        x: 34; anchors.verticalCenter: parent.verticalCenter; spacing: 1
                                        Text {
                                            text: searchRow.it.name
                                            color: T.colors.textSoft
                                            font.family: T.fonts.ui
                                            font.pixelSize: 13
                                            font.weight: Font.Medium
                                        }
                                        Text {
                                            text: searchRow.it.code + "  ·  " + (searchRow.it.market || "A股")
                                            color: T.colors.muted
                                            font.family: T.fonts.num
                                            font.pixelSize: 10
                                        }
                                    }
                                    Column {
                                        anchors.right: parent.right; anchors.rightMargin: 10
                                        anchors.verticalCenter: parent.verticalCenter
                                        spacing: 1
                                        Text {
                                            anchors.right: parent.right
                                            text: T.fmtPrice(searchRow.it.price, 2)
                                            color: T.colors.text
                                            font.family: T.fonts.num
                                            font.pixelSize: 13
                                        }
                                        Text {
                                            anchors.right: parent.right
                                            text: T.fmtPct(searchRow.it.change_pct)
                                            color: T.changeColor(searchRow.it.change_pct)
                                            font.family: T.fonts.num
                                            font.pixelSize: 11
                                        }
                                    }
                                    MouseArea {
                                        id: srowMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: window.goTarget("stock", searchRow.it.code, searchRow.it.secid || "", searchRow.it.name || "")
                                    }
                                }
                            }
                            // 行业结果
                            Repeater {
                                model: (bridge.searchResults.industries || []).slice(0, 5)
                                delegate: Rectangle {
                                    id: searchIndRow
                                    property var it: modelData
                                    x: 4; width: parent.width - 8; height: 44; radius: 9
                                    color: srowIndMa.containsMouse ? "rgba(255,255,255,0.045)" : "transparent"
                                    Text {
                                        x: 8; anchors.verticalCenter: parent.verticalCenter
                                        text: "行"
                                        color: T.colors.accent
                                        font.family: T.fonts.ui
                                        font.pixelSize: 11
                                        font.weight: Font.Medium
                                    }
                                    Text {
                                        x: 34; anchors.verticalCenter: parent.verticalCenter
                                        text: searchIndRow.it.name
                                        color: T.colors.textSoft
                                        font.family: T.fonts.ui
                                        font.pixelSize: 13
                                        font.weight: Font.Medium
                                    }
                                    Text {
                                        anchors.right: parent.right; anchors.rightMargin: 10
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: T.fmtPct(searchIndRow.it.change_pct)
                                        color: T.changeColor(searchIndRow.it.change_pct)
                                        font.family: T.fonts.num
                                        font.pixelSize: 13
                                    }
                                    MouseArea {
                                        id: srowIndMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: window.goTarget("industry", searchIndRow.it.code, searchIndRow.it.secid || "", searchIndRow.it.name || "")
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // ===================== 离线 / 启动覆盖层 =====================
            Rectangle {
                visible: !bridge.backendOnline
                anchors.left: parent.left; anchors.top: parent.top
                anchors.leftMargin: window.sidebarW; anchors.topMargin: window.topbarH
                anchors.right: parent.right; anchors.bottom: parent.bottom
                color: T.hexA("#080808", 0.86)
                z: 70
                LoadingPane {
                    anchors.centerIn: parent
                    width: Math.min(560, parent.width - 100)
                    height: 240
                    failed: bridge.bootError !== "" && !bridge.booting
                    title: bridge.bootError !== "" ? "无法连接本地数据服务" : "正在启动行情研判终端…"
                    subtitle: bridge.bootError !== "" ? bridge.bootError + "\n请先运行 run.bat / run.ps1；若后端已启动，请检查 8765 端口。" : "正在连接本机数据服务，并准备市场总览、标的行情与近 30 日资讯。"
                    onRetry: bridge.boot()
                }
            }

            // ===================== Toast =====================
            Rectangle {
                id: toast
                visible: window.toastText !== ""
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 26
                z: 110
                width: Math.min(640, toastLabel.implicitWidth + 44)
                height: 38
                radius: 12
                color: "#1C1C1C"
                border.width: 1
                border.color: T.colors.borderHi
                opacity: visible ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 180 } }
                AppIcon { x: 14; anchors.verticalCenter: parent.verticalCenter; name: "info"; tint: T.colors.accent; iconSize: 13 }
                Text {
                    id: toastLabel
                    anchors.centerIn: parent
                    anchors.horizontalCenterOffset: 7
                    width: Math.min(implicitWidth, 590)
                    text: window.toastText
                    color: T.colors.textSoft
                    font.family: T.fonts.ui
                    font.pixelSize: 12
                    elide: Text.ElideRight
                }
            }

            // ===================== 无边框窗口边缘缩放 =====================
            Repeater {
                model: [
                    { edges: Qt.LeftEdge, cursor: Qt.SizeHorCursor, mode: "left" },
                    { edges: Qt.RightEdge, cursor: Qt.SizeHorCursor, mode: "right" },
                    { edges: Qt.TopEdge, cursor: Qt.SizeVerCursor, mode: "top" },
                    { edges: Qt.BottomEdge, cursor: Qt.SizeVerCursor, mode: "bottom" }
                ]
                delegate: Item {
                    id: resizeHandle
                    property var h: modelData
                    visible: !window.maximized
                    z: 200
                    width: h.mode === "left" || h.mode === "right" ? 4 : window.width
                    height: h.mode === "top" || h.mode === "bottom" ? 4 : window.height
                    x: h.mode === "left" ? 0 : (h.mode === "right" ? window.width - 4 : 0)
                    y: h.mode === "top" ? 0 : (h.mode === "bottom" ? window.height - 4 : 0)
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: resizeHandle.h.cursor
                        onClicked: {}
                        onPressed: window.startSystemResize(resizeHandle.h.edges)
                    }
                }
            }
        }

        // 细描边压在全部内容之上，边框跟随窗口圆角与最大化状态。
        Rectangle {
            id: windowOutline
            anchors.fill: parent
            radius: window.frameRadius
            color: "transparent"
            border.width: window.maximized ? 0 : 1
            border.color: T.hexA("#FFFFFF", 0.13)
            antialiasing: true
            z: 300
        }
    }
}

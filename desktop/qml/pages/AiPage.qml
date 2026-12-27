import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme.js" as T
import "../components"

Item {
    id: page
    property var nav

    readonly property var settings: bridge.settings || ({})
    readonly property var aiSettings: settings.ai || ({})
    readonly property var scopeInfo: bridge.aiScope || ({ kind: "market", code: "market", name: "全市场" })
    readonly property var ctx: bridge.aiContext || ({})
    readonly property bool ctxAvailable: ctx.available === true
    readonly property var ctxScope: ctx.scope || scopeInfo
    readonly property var ctxBrief: ctx.brief || ({})
    readonly property var ctxStats: ctx.news_stats || ({})
    readonly property var ctxQuote: ctx.quote || null
    readonly property var ctxMarket: ctx.market || null
    readonly property bool scopeIsMarket: scopeInfo.kind === "market"
    readonly property int conversationCount: (bridge.conversations || []).length
    readonly property bool hasHistoryConversations: conversationCount > 0
    readonly property bool emptyChat: (bridge.chatMessages || []).length === 0 && !bridge.chatStreaming

    function activeMode() {
        if (bridge.chatMode && bridge.chatMode.length > 0) return bridge.chatMode
        var a = page.aiSettings
        if (a.effective_mode === "api") return "api"
        return "local"
    }
    function activeModeLabel() { return T.modeLabel(page.activeMode()) || "本地分析引擎" }
    function activeModeColor() { return T.modeColor(page.activeMode()) }
    function quickPrompts() {
        if (page.scopeIsMarket) {
            return [
                "总结当前市场的核心矛盾与主线机会",
                "当前市场情绪与资金偏好如何？",
                "哪些行业正在走强，哪些需要回避？",
                "有哪些需要警惕的风险信号？"
            ]
        }
        return [
            "用三点概括当前的核心矛盾",
            "最近一个月的资讯情绪如何？",
            "技术面处于什么位置，关键价位在哪？",
            "有哪些需要警惕的风险信号？"
        ]
    }
    function submitted(prompt) {
        if (bridge.chatStreaming) {
            page.nav.showToast("正在生成回复，请稍候")
            return
        }
        var t = String(prompt || "").trim()
        if (!t) return
        chatInput.text = ""
        bridge.sendMessage(t)
    }
    function submit() { page.submitted(chatInput.text) }
    function injectedText() {
        if (bridge.aiContextLoading) return "正在装载研究上下文…"
        if (bridge.aiContext && bridge.aiContext.available === false) return "研究上下文尚未就绪"
        var n = page.ctxStats.total || 0
        if (page.ctxScope.kind === "market") return "已注入指数、行业广度与近 30 日 " + n + " 篇资讯"
        return "已注入行情快照、技术指标与近 30 日 " + n + " 篇资讯"
    }
    function scopeKindLabel(k) { return k === "stock" ? "个股" : (k === "industry" ? "行业" : "全市场") }
    function providerText() {
        if (page.activeMode() === "api") return (page.aiSettings.model || "自定义模型") + " · 已配置"
        return "本地分析引擎 · 无需密钥"
    }
    function contextTime() {
        if (!ctx.news_fetched_at) return ""
        return T.fmtDateTime(ctx.news_fetched_at)
    }

    Connections {
        target: bridge
        function onChatMessagesChanged() {
            Qt.callLater(chatList.positionViewAtEnd)
        }
        function onChatDraftChanged() {
            if (bridge.chatStreaming) Qt.callLater(chatList.positionViewAtEnd)
        }
        function onChatStreamingChanged() {
            if (bridge.chatStreaming) Qt.callLater(chatList.positionViewAtEnd)
        }
    }

    Row {
        id: mainRow
        x: 24; y: 20
        width: page.width - 48
        height: page.height - 36
        spacing: 14

        // ===================== 左：会话记录 =====================
        GlassCard {
            id: historyPanel
            width: 224; height: mainRow.height
            clip: true
            topColor: "#141414"
            bottomColor: "#0B0B0B"
            RowLayout {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 15; anchors.rightMargin: 14; anchors.topMargin: 14
                height: 22; spacing: 8
                Text { text: "会话记录"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                Item { Layout.fillWidth: true }
                Text { text: page.conversationCount + " 条"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; Layout.alignment: Qt.AlignVCenter }
            }
            Rectangle {
                id: newChatBtn
                x: 14; y: 45; width: parent.width - 28; height: 34; radius: 10
                color: newChatMa.containsMouse ? T.hexA(T.colors.accent, 0.19) : T.hexA(T.colors.accent, 0.11)
                border.width: 1; border.color: T.hexA(T.colors.accent, 0.30)
                Row {
                    anchors.centerIn: parent
                    spacing: 6
                    AppIcon { name: "plus"; tint: T.colors.accent; iconSize: 11; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: "新建对话"; color: T.colors.accentSoft; font.family: T.fonts.ui; font.pixelSize: 12; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                }
                MouseArea {
                    id: newChatMa
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        bridge.startNewChat()
                        chatInput.forceActiveFocus()
                    }
                }
            }
            ListView {
                id: convList
                x: 8; y: 90
                width: historyPanel.width - 16
                height: Math.max(60, historyPanel.height - 90 - 12)
                clip: true
                model: bridge.conversations
                spacing: 4
                boundsBehavior: Flickable.StopAtBounds
                cacheBuffer: 300
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                    contentItem: Rectangle { implicitWidth: 4; radius: 2; color: T.hexA(T.colors.accent, 0.30); opacity: parent.active ? 1 : 0.25 }
                    background: Item {}
                }
                delegate: Rectangle {
                    id: convRow
                    property var c: modelData
                    readonly property bool active: bridge.activeConversationId === c.id
                    width: convList.width - 2; height: 58; radius: 9
                    color: active ? T.hexA(T.colors.accent, 0.09) : (convMa.containsMouse ? T.hexA("#FFFFFF", 0.03) : "transparent")
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Rectangle { visible: convRow.active; x: 0; y: 11; width: 2; height: 36; radius: 1; color: T.colors.accent }
                    Column {
                        x: 11; y: 9
                        width: parent.width - 42
                        spacing: 4
                        Text { width: parent.width; text: convRow.c.title || "新对话"; color: convRow.active ? T.colors.accentSoft : T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 12; font.weight: Font.Medium; elide: Text.ElideRight; maximumLineCount: 1 }
                        Text { width: parent.width; text: T.truncate(convRow.c.scope_name || "全市场", 10) + "  ·  " + T.relTime(convRow.c.updated_at) + "  ·  " + (convRow.c.message_count || 0) + " 则"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; elide: Text.ElideRight }
                    }
                    Rectangle {
                        anchors.right: parent.right; anchors.rightMargin: 5; anchors.top: parent.top; anchors.topMargin: 7
                        width: 24; height: 24; radius: 7
                        color: deleteMa.containsMouse ? T.hexA(T.colors.danger, 0.16) : "transparent"
                        opacity: convMa.containsMouse ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        AppIcon { anchors.centerIn: parent; name: "remove"; tint: T.colors.muted; iconSize: 10 }
                        MouseArea { id: deleteMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.deleteConversation(convRow.c.id) }
                    }
                    MouseArea { id: convMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: bridge.loadConversation(convRow.c.id) }
                }
                Text {
                    visible: !page.hasHistoryConversations
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 30
                    width: parent.width - 20
                    horizontalAlignment: Text.AlignHCenter
                    text: "还没有历史会话\n在右侧输入你的第一个问题"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                    lineHeight: 1.6
                    wrapMode: Text.WrapAnywhere
                }
            }
            Text {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                anchors.leftMargin: 15; anchors.rightMargin: 10; anchors.bottomMargin: 10
                text: "会话与数据仅保存在本机"
                color: T.colors.faint
                font.family: T.fonts.ui
                font.pixelSize: 9
            }
        }

        // ===================== 中：对话 =====================
        GlassCard {
            id: chatPanel
            width: mainRow.width - 224 - 304 - 28
            height: mainRow.height
            clip: true
            topColor: "#121212"
            bottomColor: "#0B0B0B"

            Item {
                id: chatHeader
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                height: 56
                RowLayout {
                    anchors.left: parent.left; anchors.right: parent.right
                    anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 12
                    height: 30; spacing: 8
                    BrandMark { markSize: 24; Layout.alignment: Qt.AlignVCenter }
                    Text { text: "AI 分析师"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                    Badge {
                        text: page.activeModeLabel()
                        fg: page.activeModeColor()
                        bg: T.hexA(page.activeModeColor(), 0.10)
                        fontSize: 9; hPad: 7; vPad: 3
                        Layout.alignment: Qt.AlignVCenter
                    }
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        height: 28; radius: 9
                        width: scopeRow.implicitWidth + 20
                        color: T.hexA("#FFFFFF", 0.038)
                        border.width: 1; border.color: T.hexA("#FFFFFF", 0.065)
                        Layout.alignment: Qt.AlignVCenter
                        Row {
                            id: scopeRow
                            anchors.centerIn: parent
                            spacing: 6
                            AppIcon { name: page.scopeIsMarket ? "dashboard" : (page.scopeInfo.kind === "stock" ? "market" : "news"); tint: T.colors.accent; iconSize: 11; anchors.verticalCenter: parent.verticalCenter }
                            Text {
                                text: "对象  " + T.truncate(page.scopeInfo.name || "全市场", 10)
                                color: T.colors.textSoft
                                font.family: T.fonts.ui
                                font.pixelSize: 10
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                    }
                }
                Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 1; color: T.hexA("#FFFFFF", 0.055) }
            }

            Item {
                id: chatBody
                anchors.left: parent.left; anchors.right: parent.right
                anchors.top: chatHeader.bottom; anchors.bottom: composer.top

                ListView {
                    id: chatList
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                    anchors.leftMargin: 14; anchors.rightMargin: 10
                    clip: true
                    visible: !page.emptyChat
                    model: bridge.chatMessages
                    spacing: 14
                    boundsBehavior: Flickable.StopAtBounds
                    cacheBuffer: 800
                    header: Item { width: chatList.width; height: 14 }
                    footer: Item {
                        width: chatList.width
                        height: footerCol.implicitHeight + 14
                        Column {
                            id: footerCol
                            width: parent.width
                            spacing: 10
                            ChatBubble {
                                visible: bridge.chatStreaming
                                availableWidth: chatList.width
                                streaming: true
                                streamText: bridge.chatStatus
                                message: ({
                                    role: "assistant",
                                    content: bridge.chatDraft || "",
                                    meta: { mode: bridge.chatMode || page.activeMode(), model: bridge.chatModel, sources: [] }
                                })
                            }
                            Rectangle {
                                visible: bridge.chatWarning !== ""
                                width: parent.width; height: warnText.implicitHeight + 18; radius: 10
                                color: T.hexA(T.colors.notice, 0.08); border.width: 1; border.color: T.hexA(T.colors.notice, 0.20)
                                Text {
                                    id: warnText
                                    x: 12; y: 9
                                    width: parent.width - 24
                                    text: bridge.chatWarning || ""
                                    color: T.colors.notice
                                    font.family: T.fonts.ui; font.pixelSize: 11
                                    wrapMode: Text.WrapAnywhere
                                }
                            }
                        }
                    }
                    delegate: ChatBubble {
                        availableWidth: chatList.width
                        message: modelData
                    }
                    ScrollBar.vertical: ScrollBar {
                        policy: ScrollBar.AsNeeded
                        contentItem: Rectangle { implicitWidth: 5; radius: 2; color: T.hexA(T.colors.accent, 0.30); opacity: parent.active ? 1 : 0.25 }
                        background: Item {}
                    }
                }

                // 空会话：欢迎与快捷提问
                Item {
                    visible: page.emptyChat
                    anchors.fill: parent
                    Column {
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.verticalCenterOffset: -4
                        width: Math.min(parent.width - 64, 520)
                        spacing: 9
                        SparkOrb {
                            anchors.horizontalCenter: parent.horizontalCenter
                            orbSize: page.height < 760 ? 112 : 132
                            width: orbSize; height: orbSize
                            orbColor: T.colors.accent
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            text: page.scopeIsMarket ? "读懂市场，从一个好问题开始" : "从数据出发，问出你的判断"
                            color: T.colors.text
                            font.family: T.fonts.ui
                            font.pixelSize: 21
                            font.weight: Font.DemiBold
                        }
                        Text {
                            anchors.horizontalCenter: parent.horizontalCenter
                            width: parent.width
                            horizontalAlignment: Text.AlignHCenter
                            text: "终端已将「" + (page.ctxScope.name || page.scopeInfo.name || "全市场") + "」的行情、技术指标与近 30 日资讯整理为可对话的研究上下文。"
                            color: T.colors.secondary
                            font.family: T.fonts.ui
                            font.pixelSize: 12
                            wrapMode: Text.WrapAnywhere
                            lineHeight: 1.5
                        }
                        Item { height: 4; width: 1 }
                        Grid {
                            id: promptGrid
                            anchors.horizontalCenter: parent.horizontalCenter
                            width: parent.width
                            columns: 2
                            columnSpacing: 10; rowSpacing: 10
                            Repeater {
                                model: page.quickPrompts()
                                delegate: Rectangle {
                                    property string promptText: modelData
                                    width: (promptGrid.width - 10) / 2
                                    height: 54
                                    radius: 11
                                    color: promptMa.containsMouse ? T.hexA(T.colors.accent, 0.09) : T.hexA("#FFFFFF", 0.032)
                                    border.width: 1; border.color: promptMa.containsMouse ? T.hexA(T.colors.accent, 0.30) : T.hexA("#FFFFFF", 0.065)
                                    Behavior on color { ColorAnimation { duration: 130 } }
                                    Row {
                                        anchors.fill: parent
                                        anchors.leftMargin: 12; anchors.rightMargin: 10
                                        spacing: 8
                                        Rectangle { width: 4; height: 4; radius: 2; color: T.colors.accent; anchors.verticalCenter: parent.verticalCenter }
                                        Text {
                                            width: parent.width - 24
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: promptText
                                            color: T.colors.textSoft
                                            font.family: T.fonts.ui
                                            font.pixelSize: 11
                                            wrapMode: Text.WrapAnywhere
                                            lineHeight: 1.35
                                            maximumLineCount: 2
                                            elide: Text.ElideRight
                                        }
                                    }
                                    MouseArea {
                                        id: promptMa
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: page.submitted(promptText)
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // 输入区
            Rectangle {
                id: composer
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                height: inputBox.y + inputBox.height + 12
                color: T.hexA("#FFFFFF", 0.018)
                Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; height: 1; color: T.hexA("#FFFFFF", 0.06) }
                RowLayout {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 8
                    height: 16; spacing: 8
                    AppIcon { name: "info"; tint: T.colors.accent; iconSize: 10; Layout.alignment: Qt.AlignVCenter }
                    Text { text: page.injectedText(); color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; Layout.fillWidth: true; elide: Text.ElideRight; Layout.alignment: Qt.AlignVCenter }
                    Text { text: "Enter 发送 · Shift+Enter 换行"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; Layout.alignment: Qt.AlignVCenter }
                }
                // AI 内容风险提示：固定在输入框上方，不随消息滚动，也不可关闭
                Rectangle {
                    id: aiRiskNotice
                    x: 14; y: 30
                    width: parent.width - 28
                    height: aiRiskText.implicitHeight + 16
                    radius: 10
                    color: T.hexA(T.colors.notice, 0.055)
                    border.width: 1
                    border.color: T.hexA(T.colors.notice, 0.16)
                    Text {
                        id: aiRiskText
                        x: 10; y: 8
                        width: parent.width - 20
                        text: "⚠️ AI 生成内容仅供学习研究，不构成投资建议。AI 可能产生错误或幻觉，关键数据请以官方行情为准。"
                        color: T.colors.notice
                        font.family: T.fonts.ui
                        font.pixelSize: 10
                        lineHeight: 1.35
                        wrapMode: Text.WrapAnywhere
                    }
                }
                Rectangle {
                    id: inputBox
                    x: 14; y: aiRiskNotice.y + aiRiskNotice.height + 8
                    width: parent.width - 14 - 14 - 36 - 8
                    height: 54
                    radius: 13
                    color: T.hexA("#FFFFFF", 0.045)
                    border.width: 1
                    border.color: chatInput.activeFocus ? T.hexA(T.colors.accent, 0.45) : T.hexA("#FFFFFF", 0.075)
                    Behavior on border.color { ColorAnimation { duration: 140 } }
                    TextArea {
                        id: chatInput
                        anchors.fill: parent
                        anchors.leftMargin: 3; anchors.rightMargin: 3
                        leftPadding: 13; rightPadding: 13; topPadding: 8; bottomPadding: 8
                        background: Item {}
                        color: T.colors.text
                        placeholderText: "输入你的研究问题…"
                        placeholderTextColor: T.colors.muted
                        font.family: T.fonts.ui
                        font.pixelSize: 12
                        wrapMode: TextEdit.WrapAnywhere
                        selectByMouse: true
                        selectionColor: T.hexA(T.colors.accent, 0.35)
                        selectedTextColor: T.colors.text
                        Keys.onPressed: function(event) {
                            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                if ((event.modifiers & Qt.ShiftModifier) !== 0) {
                                    event.accepted = false
                                } else {
                                    page.submit()
                                    event.accepted = true
                                }
                            }
                        }
                    }
                }
                Rectangle {
                    id: sendBtn
                    x: inputBox.x + inputBox.width + 8
                    y: inputBox.y + (inputBox.height - height) / 2
                    width: 36; height: 36; radius: 18
                    property bool canSend: chatInput.text.trim().length > 0 && !bridge.chatStreaming && bridge.backendOnline
                    color: canSend ? "#F2F2F2" : T.hexA("#FFFFFF", 0.06)
                    opacity: bridge.chatStreaming ? 0.55 : 1
                    Behavior on color { ColorAnimation { duration: 140 } }
                    AppIcon { anchors.centerIn: parent; name: "send"; tint: sendBtn.canSend ? "#111111" : T.colors.muted; iconSize: 15 }
                    MouseArea { anchors.fill: parent; cursorShape: sendBtn.canSend ? Qt.PointingHandCursor : Qt.ArrowCursor; onClicked: page.submit() }
                }
            }
        }

        // ===================== 右：研究上下文 =====================
        GlassCard {
            id: contextPanel
            width: 304; height: mainRow.height
            clip: true
            topColor: "#161616"
            bottomColor: "#0D0D0D"
            RowLayout {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                anchors.leftMargin: 16; anchors.rightMargin: 14; anchors.topMargin: 14
                height: 22; spacing: 7
                AppIcon { name: "shield"; tint: T.colors.accent; iconSize: 13; Layout.alignment: Qt.AlignVCenter }
                Text { text: "研究上下文"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; Layout.alignment: Qt.AlignVCenter }
                Item { Layout.fillWidth: true }
                Badge { text: "自动注入"; fg: T.colors.silver; bg: T.hexA(T.colors.silver, 0.09); fontSize: 9; hPad: 7; vPad: 3; Layout.alignment: Qt.AlignVCenter }
            }
            Rectangle { x: 16; y: 49; width: parent.width - 32; height: 1; color: T.hexA("#FFFFFF", 0.055) }

            Flickable {
                id: ctxFlick
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                anchors.topMargin: 54
                clip: true
                visible: !bridge.aiContextLoading && page.ctxAvailable
                contentWidth: width
                contentHeight: ctxCol.implicitHeight + 24
                boundsBehavior: Flickable.StopAtBounds
                interactive: contentHeight > height
                ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                    contentItem: Rectangle { implicitWidth: 4; radius: 2; color: T.hexA(T.colors.accent, 0.30); opacity: parent.active ? 1 : 0.25 }
                    background: Item {}
                }
                Column {
                    id: ctxCol
                    x: 16; y: 4
                    width: ctxFlick.width - 32
                    spacing: 11
                    // 对象概览
                    Row {
                        width: parent.width
                        spacing: 10
                        Rectangle {
                            width: 36; height: 36; radius: 11
                            color: T.hexA(page.ctxScope.kind === "stock" ? T.colors.accent : (page.ctxScope.kind === "industry" ? T.colors.silver : T.colors.ash), 0.12)
                            Text {
                                anchors.centerIn: parent
                                text: page.scopeKindLabel(page.ctxScope.kind).charAt(0)
                                color: page.ctxScope.kind === "stock" ? T.colors.accent : (page.ctxScope.kind === "industry" ? T.colors.silver : T.colors.ash)
                                font.family: T.fonts.ui
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                        }
                        Column {
                            width: parent.width - 46
                            spacing: 3
                            Text { width: parent.width; text: page.ctxScope.name || "全市场"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 15; font.weight: Font.DemiBold; elide: Text.ElideRight }
                            Text {
                                width: parent.width
                                text: page.scopeIsMarket ? ("市场温度 " + ((page.ctxMarket && page.ctxMarket.temperature) || 50) + " / 100 · " + (page.ctxMarket ? page.ctxMarket.label || "中性" : "—")) : (page.ctxScope.code || "") + "  ·  " + page.scopeKindLabel(page.ctxScope.kind)
                                color: T.colors.muted
                                font.family: T.fonts.num
                                font.pixelSize: 10
                                elide: Text.ElideRight
                            }
                        }
                    }
                    // 价格 / 指数摘要
                    Rectangle {
                        width: parent.width; height: page.scopeIsMarket ? marketMini.height + 20 : priceMini.height + 18
                        radius: 11
                        color: T.hexA("#FFFFFF", 0.028)
                        border.width: 1; border.color: T.hexA("#FFFFFF", 0.055)
                        Row {
                            id: priceMini
                            visible: !page.scopeIsMarket
                            x: 12; y: 9; spacing: 8
                            Text { text: page.ctxQuote ? T.fmtPrice(page.ctxQuote.price, 2) : "—"; color: T.colors.text; font.family: T.fonts.num; font.pixelSize: 22; font.weight: Font.DemiBold }
                            Text { text: page.ctxQuote ? T.fmtPct(page.ctxQuote.change_pct) : ""; color: T.changeColor(page.ctxQuote ? page.ctxQuote.change_pct : null); font.family: T.fonts.num; font.pixelSize: 12; anchors.bottom: parent.bottom; anchors.bottomMargin: 4 }
                            Text { text: page.ctxQuote ? (page.ctxQuote.market || "") : ""; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; anchors.bottom: parent.bottom; anchors.bottomMargin: 4 }
                        }
                        Column {
                            id: marketMini
                            visible: page.scopeIsMarket
                            x: 12; y: 9; width: parent.width - 24; spacing: 5
                            Repeater {
                                model: (page.ctx.indices || []).slice(0, 4)
                                delegate: Row {
                                    width: marketMini.width; height: 20
                                    spacing: 6
                                    Text { width: 90; text: modelData.name; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight }
                                    Text { width: 72; text: T.fmtPrice(modelData.price, 2); color: T.colors.textSoft; font.family: T.fonts.num; font.pixelSize: 11; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight }
                                    Text { width: marketMini.width - 90 - 72 - 12; text: T.fmtPct(modelData.change_pct); color: T.changeColor(modelData.change_pct); font.family: T.fonts.num; font.pixelSize: 11; anchors.verticalCenter: parent.verticalCenter; horizontalAlignment: Text.AlignRight }
                                }
                            }
                        }
                    }
                    // 本地速览
                    Text { text: "核心速览"; color: T.colors.accent; font.family: T.fonts.ui; font.pixelSize: 10; font.weight: Font.Medium; font.letterSpacing: 1 }
                    Text { width: parent.width; text: page.ctxBrief.headline || "—"; color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 13; font.weight: Font.DemiBold; wrapMode: Text.WrapAnywhere }
                    Text { width: parent.width; text: page.ctxBrief.summary || ""; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; lineHeight: 1.45; wrapMode: Text.WrapAnywhere; maximumLineCount: 6; elide: Text.ElideRight }
                    Column {
                        width: parent.width; spacing: 6
                        Repeater {
                            model: (page.ctxBrief.bullets || []).slice(0, 2)
                            delegate: Row {
                                width: ctxCol.width; spacing: 6
                                Rectangle { width: 4; height: 4; radius: 2; color: T.colors.accent; anchors.top: parent.top; anchors.topMargin: 5 }
                                Text { width: parent.width - 12; text: modelData; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 10; lineHeight: 1.45; wrapMode: Text.WrapAnywhere; maximumLineCount: 3; elide: Text.ElideRight }
                            }
                        }
                    }
                    // 注入数据计数
                    Grid {
                        width: parent.width
                        columns: 2; columnSpacing: 8; rowSpacing: 8
                        Repeater {
                            model: [
                                { label: "近 30 日资讯", value: page.ctxStats.total || 0, suffix: " 篇", color: T.colors.accent },
                                { label: "独立来源", value: page.ctxStats.media_count || 0, suffix: " 个", color: T.colors.silver },
                                { label: "已深读正文", value: page.ctxStats.deep_read || 0, suffix: " 篇", color: T.colors.ash },
                                { label: "已接入数据通道", value: page.ctxStats.source_count || 0, suffix: " 个", color: T.colors.secondary }
                            ]
                            delegate: Rectangle {
                                width: (ctxCol.width - 8) / 2; height: 50; radius: 10
                                color: T.hexA("#FFFFFF", 0.028); border.width: 1; border.color: T.hexA("#FFFFFF", 0.055)
                                Text { x: 10; y: 8; text: modelData.label; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9 }
                                Row {
                                    x: 10; y: 23; spacing: 3
                                    Text { text: modelData.value; color: modelData.color; font.family: T.fonts.num; font.pixelSize: 18; font.weight: Font.DemiBold }
                                    Text { text: modelData.suffix; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; anchors.bottom: parent.bottom; anchors.bottomMargin: 3 }
                                }
                            }
                        }
                    }
                    // 热点议题
                    Item {
                        visible: (page.ctxStats.keywords || []).length > 0
                        width: parent.width; height: keywordsCol.implicitHeight
                        Column {
                            id: keywordsCol
                            width: parent.width; spacing: 6
                            Text { text: "议题词"; color: T.colors.accent; font.family: T.fonts.ui; font.pixelSize: 10; font.weight: Font.Medium; font.letterSpacing: 1 }
                            Flow {
                                width: parent.width; spacing: 6
                                Repeater {
                                    model: (page.ctxStats.keywords || []).slice(0, 6)
                                    delegate: Rectangle {
                                        height: 23; radius: 7; width: kwMiniText.implicitWidth + 16
                                        color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: T.hexA("#FFFFFF", 0.06)
                                        Text { id: kwMiniText; anchors.centerIn: parent; text: modelData.word; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 9 }
                                    }
                                }
                            }
                        }
                    }
                    // 数据状态与 AI 接口
                    Rectangle {
                        width: parent.width; height: providerCol.implicitHeight + 22; radius: 11
                        color: T.hexA(T.colors.accent, 0.055)
                        border.width: 1; border.color: T.hexA(T.colors.accent, 0.16)
                        Column {
                            id: providerCol
                            x: 11; y: 11; width: parent.width - 22; spacing: 4
                            Row {
                                spacing: 6
                                Rectangle { width: 6; height: 6; radius: 3; color: page.activeModeColor(); anchors.verticalCenter: parent.verticalCenter }
                                Text { text: page.providerText(); color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter; width: providerCol.width - 16; elide: Text.ElideRight }
                            }
                            Text {
                                width: parent.width
                                text: "上下文时间 " + page.contextTime() + "  ·  " + (page.ctxStats.channels ? page.ctxStats.channels.length : 0) + " 个来源渠道\n点击前往设置，配置任意 OpenAI 兼容接口"
                                color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 9; lineHeight: 1.5; wrapMode: Text.WrapAnywhere
                            }
                        }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: page.nav.goPage("settings") }
                    }
                    Text {
                        width: parent.width
                        text: "AI 仅基于所注入的公开数据进行分析与推理，结果不构成投资建议；引用来源可在回答下方展开查看。"
                        color: T.colors.faint; font.family: T.fonts.ui; font.pixelSize: 9; lineHeight: 1.5; wrapMode: Text.WrapAnywhere
                    }
                }
            }
            // 上下文加载 / 错误
            Item {
                visible: bridge.aiContextLoading || !page.ctxAvailable
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
                anchors.topMargin: 54
                LoadingPane {
                    anchors.centerIn: parent
                    width: parent.width - 28
                    height: 230
                    failed: !bridge.aiContextLoading && page.ctx.error !== undefined && page.ctx.error !== ""
                    title: bridge.aiContextLoading ? "正在整理研究上下文…" : (!page.ctxAvailable && page.ctx.error ? "上下文准备失败" : "准备研究上下文")
                    subtitle: page.ctx.error ? String(page.ctx.error) : "正在汇集行情、技术指标与近 30 日资讯。"
                    onRetry: bridge.reloadAiContext()
                }
            }
        }
    }
}

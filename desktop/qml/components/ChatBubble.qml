import QtQuick
import QtQuick.Controls
import "../theme.js" as T

Item {
    id: root
    property var message: ({})
    property real availableWidth: 600
    property bool streaming: false
    property string streamText: ""
    property bool showSources: false

    readonly property bool isUser: (message.role || "assistant") === "user"
    readonly property var meta: message.meta || ({})
    readonly property var sources: meta.sources || []
    readonly property string mode: meta.mode || ""
    width: availableWidth
    height: isUser ? userWrap.height : aiWrap.height

    // ---------------- 用户消息 ----------------
    Item {
        id: userWrap
        visible: root.isUser
        anchors.right: parent.right
        width: userBubble.width
        height: userBubble.height
        TextMetrics {
            id: userMetrics
            text: root.message.content || ""
            font: userText.font
        }
        Rectangle {
            id: userBubble
            width: Math.min(root.availableWidth * 0.78, Math.max(68, userMetrics.width + 46))
            height: userText.implicitHeight + 26
            radius: 15
            color: T.hexA(T.colors.silver, 0.115)
            border.width: 1
            border.color: T.hexA(T.colors.silver, 0.19)
            Text {
                id: userText
                x: 16; y: 12
                width: parent.width - 32
                text: root.message.content || ""
                color: T.colors.text
                font.family: T.fonts.ui
                font.pixelSize: 13
                lineHeight: 1.45
                wrapMode: Text.WrapAnywhere
                textFormat: Text.PlainText
            }
        }
    }

    // ---------------- AI 回复 ----------------
    Item {
        id: aiWrap
        visible: !root.isUser
        x: 0; y: 0
        width: root.availableWidth
        height: aiCol.implicitHeight
        BrandMark {
            x: 0; y: 2
            markSize: 26
        }
        Column {
            id: aiCol
            x: 38
            width: parent.width - 38
            spacing: 6
            Row {
                id: aiHead
                width: parent.width
                height: 22
                spacing: 6
                clip: true
                Text {
                    text: root.streaming ? "AI · 分析中" : "AI 分析师"
                    color: T.colors.accent
                    font.family: T.fonts.ui
                    font.pixelSize: 11
                    font.weight: Font.Medium
                    anchors.verticalCenter: parent.verticalCenter
                }
                Badge {
                    visible: root.mode !== ""
                    text: T.modeLabel(root.mode)
                    fg: T.modeColor(root.mode)
                    bg: T.hexA(T.modeColor(root.mode), 0.10)
                    fontSize: 9; hPad: 6; vPad: 2
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    visible: root.mode === "api" && root.meta.model
                    text: root.meta.model || ""
                    color: T.colors.muted
                    font.family: T.fonts.num
                    font.pixelSize: 9
                    anchors.verticalCenter: parent.verticalCenter
                    elide: Text.ElideRight
                    width: Math.min(implicitWidth, Math.max(40, aiHead.width - 190))
                }
                Text {
                    visible: !root.streaming && root.meta.duration_ms !== undefined && root.meta.duration_ms !== null
                    text: T.fmtDuration(root.meta.duration_ms)
                    color: T.colors.muted
                    font.family: T.fonts.num
                    font.pixelSize: 9
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            Rectangle {
                id: bubble
                width: parent.width
                height: bubbleCol.implicitHeight + 26
                radius: 14
                color: root.mode === "error" ? T.hexA(T.colors.danger, 0.075) : "#161616"
                border.width: 1
                border.color: root.mode === "error" ? T.hexA(T.colors.danger, 0.24) : T.hexA("#FFFFFF", 0.065)
                Column {
                    id: bubbleCol
                    x: 16; y: 13
                    width: parent.width - 32
                    spacing: 2
                    MarkdownText {
                        id: md
                        width: parent.width
                        visible: !(root.streaming && (root.message.content || "").length === 0)
                        markdown: root.message.content || ""
                        fontPx: 13
                    }
                    Row {
                        visible: root.streaming && (root.message.content || "").length === 0
                        height: 22
                        spacing: 5
                        Repeater {
                            model: 3
                            delegate: Rectangle {
                                width: 5; height: 5; radius: 3
                                color: T.colors.accent
                                opacity: index === 0 ? 0.95 : (index === 1 ? 0.55 : 0.28)
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        Text {
                            text: root.streamText || "正在准备分析上下文…"
                            color: T.colors.muted
                            font.family: T.fonts.ui
                            font.pixelSize: 11
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                }
            }
            // 流式生成中的状态提示
            Row {
                visible: root.streaming && (root.message.content || "").length > 0
                spacing: 6
                height: 20
                Rectangle { width: 5; height: 5; radius: 3; color: T.colors.accent; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    text: root.streamText || "正在生成分析…"
                    color: T.colors.muted
                    font.family: T.fonts.ui
                    font.pixelSize: 10
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            // 参考资讯
            Column {
                id: sourcesArea
                visible: !root.streaming && root.sources.length > 0
                width: parent.width
                spacing: 4
                Rectangle {
                    width: srcToggleRow.implicitWidth + 22
                    height: 26
                    radius: 8
                    color: srcMa.containsMouse ? T.hexA(T.colors.accent, 0.12) : T.hexA(T.colors.accent, 0.06)
                    border.width: 1
                    border.color: T.hexA(T.colors.accent, 0.16)
                    Row {
                        id: srcToggleRow
                        anchors.centerIn: parent
                        spacing: 5
                        AppIcon { name: "list"; tint: T.colors.accent; iconSize: 10; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            text: "参考 " + root.sources.length + " 篇资讯"
                            color: T.colors.accent
                            font.family: T.fonts.ui
                            font.pixelSize: 10
                            font.weight: Font.Medium
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: root.showSources ? "收起 ▴" : "展开 ▾"
                            color: T.colors.muted
                            font.family: T.fonts.ui
                            font.pixelSize: 9
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                    MouseArea {
                        id: srcMa
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.showSources = !root.showSources
                    }
                }
                Item {
                    visible: root.showSources
                    width: parent.width
                    height: srcList.implicitHeight
                    clip: true
                    Column {
                        id: srcList
                        width: parent.width
                        spacing: 3
                        Repeater {
                            model: root.sources
                            delegate: Rectangle {
                                id: srcItem
                                property var src: modelData
                                width: srcList.width
                                height: 24
                                radius: 6
                                color: srcLinkMa.containsMouse ? T.hexA("#FFFFFF", 0.045) : "transparent"
                                Text {
                                    x: 4; anchors.verticalCenter: parent.verticalCenter
                                    text: "[" + (index + 1) + "]"
                                    color: T.colors.accent
                                    font.family: T.fonts.num
                                    font.pixelSize: 9
                                }
                                Text {
                                    x: 30; anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - 58
                                    text: (srcItem.src.title || "") + "  ·  " + (srcItem.src.source || "")
                                    color: T.colors.secondary
                                    font.family: T.fonts.ui
                                    font.pixelSize: 10
                                    elide: Text.ElideRight
                                }
                                AppIcon {
                                    anchors.right: parent.right; anchors.rightMargin: 8
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: "external"; tint: T.colors.muted; iconSize: 10
                                }
                                MouseArea {
                                    id: srcLinkMa
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: bridge.openExternal(srcItem.src.url || "")
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    onMessageChanged: showSources = false
}

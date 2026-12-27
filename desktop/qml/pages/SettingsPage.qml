import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme.js" as T
import "../components"

Item {
    id: page
    property var nav

    readonly property var appSettings: bridge.settings || ({})
    readonly property var ai: appSettings.ai || ({})
    readonly property var general: appSettings.general || ({})
    readonly property var appMeta: appSettings.meta || ({})
    readonly property var presets: appMeta.ai_presets || []
    readonly property var dashSources: (bridge.dashboard && bridge.dashboard.source_status) || []
    readonly property real leftW: Math.round((width - 48) * 0.575)
    readonly property real rightW: width - 48 - leftW - 16

    property string formMode: "auto"
    property string formBaseUrl: ""
    property string formModel: ""
    property string formKey: ""
    property bool formShowKey: false
    property real formTemp: 0.35
    property int formMaxTokens: 1400
    property string formPresetId: ""
    property string formRefresh: "30"
    property bool loadedOnce: false

    Component.onCompleted: loadFromSettings()
    Connections {
        target: bridge
        function onSettingsChanged() { page.loadFromSettings() }
    }

    function loadFromSettings() {
        if (!baseField || !modelField || !keyField) return
        var a = (bridge.settings && bridge.settings.ai) ? bridge.settings.ai : {}
        var g = (bridge.settings && bridge.settings.general) ? bridge.settings.general : {}
        page.formMode = a.mode || "auto"
        page.formBaseUrl = a.base_url || ""
        page.formModel = a.model || ""
        page.formKey = ""
        page.formShowKey = false
        page.formTemp = a.temperature === undefined ? 0.35 : Number(a.temperature)
        page.formMaxTokens = a.max_tokens || 1400
        page.formRefresh = String(g.auto_refresh_minutes || 30)
        baseField.text = page.formBaseUrl
        modelField.text = page.formModel
        keyField.text = ""
        maxTokensField.text = String(page.formMaxTokens)
        var ps = (bridge.settings && bridge.settings.meta && bridge.settings.meta.ai_presets) ? bridge.settings.meta.ai_presets : []
        page.formPresetId = ""
        for (var i = 0; i < ps.length; i++) {
            if (ps[i].base_url === page.formBaseUrl && ps[i].model === page.formModel) {
                page.formPresetId = ps[i].id
                break
            }
        }
        page.loadedOnce = true
    }
    function applyPreset(pr) {
        page.formPresetId = pr.id
        page.formBaseUrl = pr.base_url
        page.formModel = pr.model
        baseField.text = pr.base_url
        modelField.text = pr.model
    }
    function draftPayload() {
        var p = {
            mode: page.formMode,
            base_url: page.formBaseUrl.trim(),
            model: page.formModel.trim(),
            temperature: Number(page.formTemp),
            max_tokens: Number(page.formMaxTokens) || 1400
        }
        var k = page.formKey.trim()
        if (k.length > 0) p.api_key = k
        return p
    }
    function modeHint() {
        if (page.formMode === "api") return "强制使用自定义 OpenAI 兼容接口；远程地址必须使用 HTTPS 并填写 API Key，本机 Ollama 回环端点可免 Key。"
        if (page.formMode === "local") return "完全离线：不调用外部大模型，基于已抓取的数据进行规则化分析，仍然可进行行情与资讯问答。"
        return "自动选择：已有可用 API Key（或本机端点）时调用自定义 AI，否则使用本地规则分析引擎。"
    }
    function effectiveText() {
        if (page.ai.effective_mode === "api") return (page.ai.model || "自定义 AI") + " 已就绪"
        if (page.ai.mode === "api" && !page.ai.has_api_key) return "等待填写 API Key"
        return "本地分析引擎"
    }
    function saveGeneral() {
        bridge.saveGeneralSettings({ auto_refresh_minutes: Number(page.formRefresh), news_days: 30 })
    }

    Flickable {
        id: settingsFlick
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: Math.max(height, cols.height + 44)
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height
        ScrollBar.vertical: ScrollBar {
            policy: ScrollBar.AsNeeded
            contentItem: Rectangle { implicitWidth: 5; radius: 2; color: T.hexA(T.colors.accent, 0.30); opacity: parent.active ? 1 : 0.25 }
            background: Item {}
        }

        Row {
            id: cols
            x: 24; y: 20
            width: settingsFlick.width - 48
            spacing: 16
            height: Math.max(leftCol.implicitHeight, rightCol.implicitHeight)

            // ===================== 左：AI 接口配置 =====================
            Column {
                id: leftCol
                width: page.leftW
                spacing: 14
                GlassCard {
                    width: parent.width
                    height: aiCol.implicitHeight + 38
                    topColor: "#161616"
                    bottomColor: "#0F0F0F"
                    Column {
                        id: aiCol
                        x: 20; y: 18
                        width: parent.width - 40
                        spacing: 10
                        Row {
                            spacing: 9
                            Rectangle {
                                width: 34; height: 34; radius: 10
                                color: T.hexA(T.colors.accent, 0.12)
                                AppIcon { anchors.centerIn: parent; name: "ai"; tint: T.colors.accent; iconSize: 16 }
                            }
                            Column {
                                spacing: 2
                                Text { text: "AI 接口配置"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 16; font.weight: Font.DemiBold }
                                Text { text: "接入任意 OpenAI 兼容的 Chat Completions 接口"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 11 }
                            }
                        }
                        Rectangle {
                            width: parent.width; height: 1; color: T.hexA("#FFFFFF", 0.055)
                        }
                        // 模式
                        Text { text: "调用模式"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                        Row {
                            id: modeRow
                            width: parent.width; spacing: 7
                            Repeater {
                                model: [
                                    { key: "auto", label: "自动（推荐）" },
                                    { key: "api", label: "自定义 API" },
                                    { key: "local", label: "本地分析引擎" }
                                ]
                                delegate: Rectangle {
                                    property bool on: page.formMode === modelData.key
                                    width: (modeRow.width - 14) / 3; height: 36; radius: 10
                                    color: on ? T.hexA(T.colors.accent, 0.15) : (modeMa.containsMouse ? T.hexA("#FFFFFF", 0.055) : T.hexA("#FFFFFF", 0.032))
                                    border.width: 1; border.color: on ? T.hexA(T.colors.accent, 0.40) : T.hexA("#FFFFFF", 0.065)
                                    Text {
                                        anchors.centerIn: parent
                                        text: modelData.label
                                        color: on ? T.colors.accentSoft : T.colors.secondary
                                        font.family: T.fonts.ui; font.pixelSize: 11; font.weight: on ? Font.Medium : Font.Normal
                                    }
                                    MouseArea { id: modeMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.formMode = modelData.key }
                                }
                            }
                        }
                        Text {
                            width: parent.width
                            text: page.modeHint()
                            color: T.colors.muted
                            font.family: T.fonts.ui; font.pixelSize: 11
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.4
                        }
                        // 预设
                        Row {
                            spacing: 8; height: 16
                            Text { text: "快速预设"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                            Text { text: "选择后自动填入 Base URL 与模型名，仍可手动修改"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Flow {
                            id: presetFlow
                            width: parent.width
                            spacing: 7
                            Repeater {
                                model: page.presets
                                delegate: Rectangle {
                                    id: presetChip
                                    property var pr: modelData
                                    property bool on: page.formPresetId === pr.id
                                    height: 28; radius: 8
                                    width: presetName.implicitWidth + 24
                                    color: on ? T.hexA(T.colors.accent, 0.16) : (presetMa.containsMouse ? T.hexA("#FFFFFF", 0.06) : T.hexA("#FFFFFF", 0.035))
                                    border.width: 1; border.color: on ? T.hexA(T.colors.accent, 0.40) : T.hexA("#FFFFFF", 0.065)
                                    Text { id: presetName; anchors.centerIn: parent; text: pr.name; color: presetChip.on ? T.colors.accentSoft : T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11 }
                                    MouseArea { id: presetMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.applyPreset(presetChip.pr) }
                                }
                            }
                        }
                        // Base URL
                        Text { text: "Base URL"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                        TextField {
                            id: baseField
                            width: parent.width; height: 40
                            placeholderText: "https://api.example.com/v1"
                            color: T.colors.text; placeholderTextColor: T.colors.muted
                            font.family: T.fonts.num; font.pixelSize: 12
                            selectionColor: T.hexA(T.colors.accent, 0.35); selectedTextColor: T.colors.text
                            leftPadding: 13; rightPadding: 13; topPadding: 9; bottomPadding: 9
                            background: Rectangle { radius: 10; color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: baseField.activeFocus ? T.hexA(T.colors.accent, 0.45) : T.hexA("#FFFFFF", 0.08) }
                            onTextEdited: { page.formBaseUrl = text; page.formPresetId = "" }
                        }
                        Text { text: "模型名称"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                        TextField {
                            id: modelField
                            width: parent.width; height: 40
                            placeholderText: "例如 deepseek-chat / gpt-4o-mini / qwen-plus"
                            color: T.colors.text; placeholderTextColor: T.colors.muted
                            font.family: T.fonts.ui; font.pixelSize: 12
                            selectionColor: T.hexA(T.colors.accent, 0.35); selectedTextColor: T.colors.text
                            leftPadding: 13; rightPadding: 13; topPadding: 9; bottomPadding: 9
                            background: Rectangle { radius: 10; color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: modelField.activeFocus ? T.hexA(T.colors.accent, 0.45) : T.hexA("#FFFFFF", 0.08) }
                            onTextEdited: { page.formModel = text; page.formPresetId = "" }
                        }
                        // API Key
                        Row {
                            width: parent.width; height: 16
                            Text { text: "API Key"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                            Item { width: parent.width - keyLabel.implicitWidth - clearKeyLabel.implicitWidth - 36; height: 1 }
                            Text { id: keyLabel; text: page.ai.has_api_key ? "已保存 " + (page.ai.api_key_masked || "••••••••") : "尚未保存"; color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 10 }
                            Text {
                                id: clearKeyLabel
                                visible: page.ai.has_api_key === true
                                text: "  清除已保存的 Key"
                                color: T.colors.danger
                                font.family: T.fonts.ui; font.pixelSize: 10
                                anchors.verticalCenter: parent.verticalCenter
                                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: bridge.clearAiKey() }
                            }
                        }
                        Row {
                            width: parent.width; spacing: 8
                            TextField {
                                id: keyField
                                width: parent.width - 46; height: 40
                                placeholderText: page.ai.has_api_key ? "留空保留当前 Key；更换 Base URL 后需重新输入" : "sk-…（仅保存在本机）"
                                echoMode: page.formShowKey ? TextInput.Normal : TextInput.Password
                                color: T.colors.text; placeholderTextColor: T.colors.muted
                                font.family: T.fonts.num; font.pixelSize: 12
                                selectionColor: T.hexA(T.colors.accent, 0.35); selectedTextColor: T.colors.text
                                leftPadding: 13; rightPadding: 13; topPadding: 9; bottomPadding: 9
                                background: Rectangle { radius: 10; color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: keyField.activeFocus ? T.hexA(T.colors.accent, 0.45) : T.hexA("#FFFFFF", 0.08) }
                                onTextEdited: page.formKey = text
                            }
                            Rectangle {
                                width: 38; height: 40; radius: 10
                                color: showKeyMa.containsMouse ? T.hexA("#FFFFFF", 0.07) : T.hexA("#FFFFFF", 0.035)
                                border.width: 1; border.color: T.hexA("#FFFFFF", 0.065)
                                AppIcon { anchors.centerIn: parent; name: page.formShowKey ? "lock" : "unlock"; tint: T.colors.muted; iconSize: 14 }
                                MouseArea { id: showKeyMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.formShowKey = !page.formShowKey }
                            }
                        }
                        // 温度与最大输出
                        Row {
                            width: parent.width; spacing: 18
                            Item {
                                width: (parent.width - 18) / 2; height: 60
                                Column {
                                    width: parent.width
                                    spacing: 3
                                    Row {
                                        width: parent.width
                                        Text { text: "温度"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                                        Item { width: parent.width - 100; height: 1 }
                                        Text { text: Number(page.formTemp).toFixed(2); color: T.colors.accent; font.family: T.fonts.num; font.pixelSize: 11 }
                                    }
                                    Slider {
                                        id: tempSlider
                                        width: parent.width; height: 26
                                        from: 0.0; to: 1.0; stepSize: 0.05
                                        value: page.formTemp
                                        onMoved: page.formTemp = value
                                        background: Rectangle {
                                            x: tempSlider.leftPadding; y: tempSlider.topPadding + tempSlider.availableHeight / 2 - height / 2
                                            width: tempSlider.availableWidth; height: 4; radius: 2
                                            color: T.hexA("#FFFFFF", 0.09)
                                            Rectangle { width: parent.width * tempSlider.visualPosition; height: parent.height; radius: 2; color: T.colors.accent }
                                        }
                                        handle: Rectangle {
                                            x: tempSlider.leftPadding + tempSlider.visualPosition * (tempSlider.availableWidth - width)
                                            y: tempSlider.topPadding + tempSlider.availableHeight / 2 - height / 2
                                            width: 15; height: 15; radius: 8; color: T.colors.accent
                                            border.width: 2; border.color: T.colors.surface
                                        }
                                    }
                                }
                            }
                            Item {
                                width: (parent.width - 18) / 2; height: 60
                                Column {
                                    width: parent.width
                                    spacing: 5
                                    Text { text: "最大输出 tokens"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                                    TextField {
                                        id: maxTokensField
                                        width: parent.width; height: 36
                                        color: T.colors.text; placeholderTextColor: T.colors.muted
                                        font.family: T.fonts.num; font.pixelSize: 12
                                        leftPadding: 13; rightPadding: 13; topPadding: 7; bottomPadding: 7
                                        inputMethodHints: Qt.ImhDigitsOnly
                                        validator: IntValidator { bottom: 128; top: 8000 }
                                        background: Rectangle { radius: 10; color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: maxTokensField.activeFocus ? T.hexA(T.colors.accent, 0.45) : T.hexA("#FFFFFF", 0.08) }
                                        onTextEdited: { var v = parseInt(text); if (!isNaN(v)) page.formMaxTokens = Math.max(128, Math.min(8000, v)) }
                                    }
                                }
                            }
                        }
                        // 测试结果
                        Rectangle {
                            id: resultBanner
                            visible: bridge.aiTesting || (bridge.aiTestResult && bridge.aiTestResult.message !== undefined)
                            width: parent.width
                            height: resultCol.implicitHeight + 20
                            radius: 10
                            property bool ok: bridge.aiTestResult && bridge.aiTestResult.ok === true
                            color: ok ? T.hexA(T.colors.silver, 0.07) : T.hexA(bridge.aiTesting ? T.colors.accent : T.colors.danger, 0.07)
                            border.width: 1
                            border.color: ok ? T.hexA(T.colors.silver, 0.25) : T.hexA(bridge.aiTesting ? T.colors.accent : T.colors.danger, 0.22)
                            Column {
                                id: resultCol
                                x: 12; y: 10; width: parent.width - 24; spacing: 3
                                Row {
                                    spacing: 6
                                    AppIcon { name: bridge.aiTesting ? "refresh" : (resultBanner.ok ? "check" : "warning"); tint: bridge.aiTesting ? T.colors.accent : (resultBanner.ok ? T.colors.silver : T.colors.danger); iconSize: 12; anchors.verticalCenter: parent.verticalCenter }
                                    Text {
                                        text: bridge.aiTesting ? "正在测试接口连接…" : (bridge.aiTestResult.ok ? "连接测试成功" : "连接测试未通过")
                                        color: bridge.aiTesting ? T.colors.accent : (bridge.aiTestResult.ok ? T.colors.silver : T.colors.danger)
                                        font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium
                                        anchors.verticalCenter: parent.verticalCenter
                                    }
                                }
                                Text {
                                    width: parent.width
                                    text: bridge.aiTesting ? "正在向所填接口发送一条极短的测试请求，最长等待约 90 秒。" : (bridge.aiTestResult.message || "")
                                    color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11
                                    wrapMode: Text.WrapAnywhere; lineHeight: 1.4
                                }
                            }
                        }
                        // 操作按钮
                        Item {
                            width: parent.width; height: 38
                            Rectangle {
                                x: 0; y: 0; width: 108; height: 36; radius: 10
                                color: testAiMa.containsMouse ? T.hexA("#FFFFFF", 0.07) : T.hexA("#FFFFFF", 0.04)
                                border.width: 1; border.color: T.hexA("#FFFFFF", 0.10)
                                opacity: bridge.aiTesting ? 0.6 : 1
                                Row { anchors.centerIn: parent; spacing: 5; AppIcon { name: "refresh"; tint: T.colors.textSoft; iconSize: 11; anchors.verticalCenter: parent.verticalCenter } Text { text: bridge.aiTesting ? "测试中…" : "测试连接"; color: T.colors.textSoft; font.family: T.fonts.ui; font.pixelSize: 11; anchors.verticalCenter: parent.verticalCenter } }
                                MouseArea { id: testAiMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !bridge.aiTesting; onClicked: bridge.testAiSettings(page.draftPayload()) }
                            }
                            Rectangle {
                                anchors.right: parent.right; y: 0; width: 118; height: 36; radius: 10
                                gradient: Gradient { GradientStop { position: 0; color: saveAiMa.containsMouse ? "#FFFFFF" : "#F2F2F2" } GradientStop { position: 1; color: saveAiMa.containsMouse ? "#DCDCDC" : "#CFCFCF" } }
                                opacity: bridge.settingsSaving ? 0.6 : 1
                                Row { anchors.centerIn: parent; spacing: 5; AppIcon { name: "check"; tint: "#111111"; iconSize: 11; anchors.verticalCenter: parent.verticalCenter } Text { text: bridge.settingsSaving ? "保存中…" : "保存配置"; color: "#111111"; font.family: T.fonts.ui; font.pixelSize: 12; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter } }
                                MouseArea { id: saveAiMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !bridge.settingsSaving; onClicked: bridge.saveAiSettings(page.draftPayload()) }
                            }
                        }
                        Text {
                            width: parent.width
                            text: "支持任意 OpenAI Chat Completions 兼容接口（DeepSeek / OpenAI / Moonshot / 硅基流动 / 通义 / Ollama 等）。API Key 在 Windows 下使用当前用户 DPAPI 加密后保存于本机 SQLite，由桌面端直连所配置的接口；本应用没有云端中转服务器。"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.5
                        }
                    }
                }
            }

            // ===================== 右：状态与说明 =====================
            Column {
                id: rightCol
                width: page.rightW
                spacing: 14
                GlassCard {
                    width: parent.width
                    height: engineCol.implicitHeight + 34
                    topColor: "#161616"
                    Column {
                        id: engineCol
                        x: 18; y: 16
                        width: parent.width - 36
                        spacing: 9
                        Row {
                            width: parent.width; spacing: 8
                            Text { text: "当前引擎"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold }
                            Item { width: parent.width - 190; height: 1 }
                            Badge {
                                text: page.ai.effective_mode === "api" ? "自定义 AI 已就绪" : "本地分析引擎"
                                fg: page.ai.effective_mode === "api" ? T.colors.accent : T.colors.silver
                                bg: T.hexA(page.ai.effective_mode === "api" ? T.colors.accent : T.colors.silver, 0.10)
                                fontSize: 9; hPad: 7; vPad: 3
                            }
                        }
                        Row {
                            spacing: 8
                            Rectangle { width: 7; height: 7; radius: 4; color: page.ai.effective_mode === "api" ? T.colors.accent : T.colors.silver; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: page.effectiveText(); color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Text { width: parent.width; text: (page.ai.model || "未设置模型") + "  ·  " + (page.ai.base_url || "—"); color: T.colors.muted; font.family: T.fonts.num; font.pixelSize: 10; elide: Text.ElideRight }
                        Rectangle { width: parent.width; height: 1; color: T.hexA("#FFFFFF", 0.055) }
                        Row {
                            width: parent.width; spacing: 6
                            Text { text: page.ai.has_api_key ? "API Key：" + (page.ai.api_key_masked || "已保存") : "API Key：未保存（本地模式无需 Key）"; color: page.ai.has_api_key ? T.colors.silver : T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        }
                        Text {
                            width: parent.width
                            text: "当前对话会在每次提问时携带所选对象的行情快照、技术指标与近 30 日资讯摘要；本地引擎不调用外部模型，自定义 AI 模式会将这些公开数据发送至你配置的接口。"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 11
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.5
                        }
                    }
                }
                GlassCard {
                    width: parent.width
                    height: generalCol.implicitHeight + 34
                    topColor: "#161616"
                    Column {
                        id: generalCol
                        x: 18; y: 16
                        width: parent.width - 36
                        spacing: 8
                        Row {
                            width: parent.width; spacing: 8
                            AppIcon { name: "clock"; glyph: "\ue81c"; tint: T.colors.accent; iconSize: 13; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "数据与刷新"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Text { width: parent.width; text: "后台自动刷新间隔（分钟）"; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11 }
                        Row {
                            id: refreshRow
                            width: parent.width; spacing: 6
                            Repeater {
                                model: ["15", "30", "60", "120"]
                                delegate: Rectangle {
                                    property bool on: page.formRefresh === modelData
                                    width: (refreshRow.width - 18) / 4; height: 32; radius: 9
                                    color: on ? T.hexA(T.colors.accent, 0.15) : (refMa.containsMouse ? T.hexA("#FFFFFF", 0.06) : T.hexA("#FFFFFF", 0.035))
                                    border.width: 1; border.color: on ? T.hexA(T.colors.accent, 0.36) : T.hexA("#FFFFFF", 0.065)
                                    Text { anchors.centerIn: parent; text: modelData + " 分钟"; color: on ? T.colors.accentSoft : T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: on ? Font.Medium : Font.Normal }
                                    MouseArea { id: refMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: page.formRefresh = modelData }
                                }
                            }
                        }
                        Text {
                            width: parent.width
                            text: "资讯窗口固定为近 30 日；每次抓取会并行访问资讯搜索、财经快讯、公告与研报，并对重点文章进行正文深读。行情快照有 45 秒缓存，估值、成交与涨跌会根据最新公开数据刷新。"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 11
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.5
                        }
                        Rectangle {
                            width: 124; height: 34; radius: 9
                            color: saveGenMa.containsMouse ? T.hexA(T.colors.accent, 0.20) : T.hexA(T.colors.accent, 0.12)
                            border.width: 1; border.color: T.hexA(T.colors.accent, 0.30)
                            opacity: bridge.settingsSaving ? 0.6 : 1
                            Text { anchors.centerIn: parent; text: "保存刷新偏好"; color: T.colors.accentSoft; font.family: T.fonts.ui; font.pixelSize: 11; font.weight: Font.Medium }
                            MouseArea { id: saveGenMa; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; enabled: !bridge.settingsSaving; onClicked: page.saveGeneral() }
                        }
                    }
                }
                GlassCard {
                    width: parent.width
                    height: sourcesCol.implicitHeight + 34
                    topColor: "#161616"
                    Column {
                        id: sourcesCol
                        x: 18; y: 16
                        width: parent.width - 36
                        spacing: 7
                        Row {
                            width: parent.width; spacing: 8
                            AppIcon { name: "shield"; tint: T.colors.accent; iconSize: 13; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: "数据来源与状态"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold; anchors.verticalCenter: parent.verticalCenter }
                            Item { width: parent.width - 200; height: 1 }
                            Text { text: page.dashSources.length + " 个通道"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10; anchors.verticalCenter: parent.verticalCenter }
                        }
                        Repeater {
                            model: page.dashSources
                            delegate: Row {
                                width: sourcesCol.width; height: 20; spacing: 6
                                Rectangle { width: 6; height: 6; radius: 3; color: modelData.ok ? T.colors.silver : T.colors.danger; anchors.verticalCenter: parent.verticalCenter }
                                Text { text: modelData.name; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 11; anchors.verticalCenter: parent.verticalCenter }
                                Item { width: 6; height: 1 }
                                Text { text: modelData.ok ? ("已连接 · " + modelData.count + " 条原始记录") : "失败：" + T.truncate(modelData.error || "暂时不可用", 22); color: modelData.ok ? T.colors.muted : T.colors.danger; font.family: T.fonts.ui; font.pixelSize: 10; elide: Text.ElideRight; width: sourcesCol.width - 170; anchors.verticalCenter: parent.verticalCenter }
                            }
                        }
                        Text { visible: page.dashSources.length === 0; text: "暂无来源状态 · 可点击右上角刷新"; color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                        Text {
                            width: parent.width
                            text: "行情主源：东方财富；备用：腾讯行情、 新浪行业。资讯：东方财富站内搜索（聚合多家媒体）、新浪财经快讯、上市公司公告、券商研报；重点文章会抓取公开网页正文。"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.5
                        }
                    }
                }
                GlassCard {
                    width: parent.width
                    height: aboutCol.implicitHeight + 34
                    topColor: "#161616"
                    bottomColor: "#0E0E0E"
                    stroke: T.hexA(T.colors.accent, 0.16)
                    Column {
                        id: aboutCol
                        x: 18; y: 16
                        width: parent.width - 36
                        spacing: 8
                        Row {
                            spacing: 10
                            BrandMark { markSize: 32; anchors.verticalCenter: parent.verticalCenter }
                            Column {
                                spacing: 2
                                Text { text: "行情研判终端"; color: T.colors.text; font.family: T.fonts.ui; font.pixelSize: 14; font.weight: Font.DemiBold }
                                Text { text: "MARKET TERMINAL · v" + ((page.appMeta.version) || "2.0.0"); color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10 }
                            }
                        }
                        Flow {
                            width: parent.width; spacing: 6
                            Repeater {
                                model: ["PySide6 · QML 原生渲染", "FastAPI 本地后端", "SQLite 本地存储", "OpenAI 兼容接口"]
                                delegate: Rectangle {
                                    height: 24; radius: 7; width: stackText.implicitWidth + 16
                                    color: T.hexA("#FFFFFF", 0.04); border.width: 1; border.color: T.hexA("#FFFFFF", 0.06)
                                    Text { id: stackText; anchors.centerIn: parent; text: modelData; color: T.colors.secondary; font.family: T.fonts.ui; font.pixelSize: 10 }
                                }
                            }
                        }
                        Text {
                            width: parent.width
                            text: "本工具聚合公开行情与网页资讯，仅用于信息整理与研究辅助，不构成任何投资建议。市场有风险，投资需独立判断。"
                            color: T.colors.muted; font.family: T.fonts.ui; font.pixelSize: 10
                            wrapMode: Text.WrapAnywhere; lineHeight: 1.5
                        }
                    }
                }
            }
        }
    }
}

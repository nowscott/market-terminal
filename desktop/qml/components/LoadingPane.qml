import QtQuick
import "../theme.js" as T

Item {
    id: root
    property string title: "正在加载"
    property string subtitle: ""
    property bool failed: false
    property string actionLabel: "重试"
    signal retry()

    Column {
        anchors.centerIn: parent
        spacing: 12
        width: Math.min(parent.width - 40, 460)
        Item {
            width: 34
            height: 34
            anchors.horizontalCenter: parent.horizontalCenter
            Canvas {
                id: ring
                anchors.fill: parent
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.lineWidth = 2.4
                    ctx.lineCap = "round"
                    ctx.beginPath()
                    ctx.arc(width / 2, height / 2, width / 2 - 4, 0, Math.PI * 2)
                    ctx.strokeStyle = "rgba(255,255,255,0.08)"
                    ctx.stroke()
                    ctx.beginPath()
                    ctx.arc(width / 2, height / 2, width / 2 - 4, -Math.PI * 0.45, Math.PI * 0.35)
                    ctx.strokeStyle = root.failed ? T.colors.danger : T.colors.accent
                    ctx.stroke()
                }
            }
            RotationAnimator {
                target: ring
                from: 0
                to: 360
                duration: 1100
                loops: Animation.Infinite
                running: !root.failed
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: root.title
            color: T.colors.textSoft
            font.family: T.fonts.ui
            font.pixelSize: 14
            font.weight: Font.Medium
            wrapMode: Text.WrapAnywhere
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width
            visible: root.subtitle !== ""
            horizontalAlignment: Text.AlignHCenter
            text: root.subtitle
            color: T.colors.muted
            font.family: T.fonts.ui
            font.pixelSize: 12
            wrapMode: Text.WrapAnywhere
            lineHeight: 1.35
        }
        Rectangle {
            visible: root.failed
            anchors.horizontalCenter: parent.horizontalCenter
            width: 86
            height: 32
            radius: 9
            color: T.hexA(T.colors.accent, 0.12)
            border.color: T.hexA(T.colors.accent, 0.35)
            border.width: 1
            Text {
                anchors.centerIn: parent
                text: root.actionLabel
                color: T.colors.accent
                font.family: T.fonts.ui
                font.pixelSize: 12
                font.weight: Font.Medium
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.PointingHandCursor
                onClicked: root.retry()
            }
        }
    }
}

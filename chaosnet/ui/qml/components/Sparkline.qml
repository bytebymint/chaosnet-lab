import QtQuick
import ".."

Item {
    id: root
    property var series: []
    property real baselineValue: 10
    property color lineColor: Theme.accent
    property string emptyText: "Collecting telemetry…"
    onSeriesChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        antialiasing: true
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.fillStyle = "#061019"
            ctx.fillRect(0,0,width,height)
            ctx.strokeStyle = Theme.grid
            ctx.lineWidth = 1
            for (let i=1;i<5;i++){const y=i*height/5;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke()}
            if (!root.series || root.series.length < 2) return
            let maxValue = Math.max(root.baselineValue * 2, 40)
            for (let i=0;i<root.series.length;i++) maxValue=Math.max(maxValue,Number(root.series[i].latency))
            const pad=8, usableW=width-pad*2, usableH=height-pad*2
            const baselineY=pad+usableH-(root.baselineValue/maxValue)*usableH
            ctx.setLineDash([5,5]);ctx.strokeStyle=Theme.textMuted;ctx.beginPath();ctx.moveTo(pad,baselineY);ctx.lineTo(width-pad,baselineY);ctx.stroke();ctx.setLineDash([])
            const gradient=ctx.createLinearGradient(0,0,0,height);gradient.addColorStop(0,"#405ED5E8");gradient.addColorStop(1,"#005ED5E8")
            ctx.beginPath()
            for(let i=0;i<root.series.length;i++){
                const x=pad+(i/(root.series.length-1))*usableW
                const y=pad+usableH-(Number(root.series[i].latency)/maxValue)*usableH
                if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y)
            }
            ctx.lineTo(width-pad,height-pad);ctx.lineTo(pad,height-pad);ctx.closePath();ctx.fillStyle=gradient;ctx.fill()
            ctx.beginPath()
            for(let j=0;j<root.series.length;j++){
                const px=pad+(j/(root.series.length-1))*usableW
                const py=pad+usableH-(Number(root.series[j].latency)/maxValue)*usableH
                if(j===0)ctx.moveTo(px,py);else ctx.lineTo(px,py)
            }
            ctx.strokeStyle=root.lineColor;ctx.lineWidth=2;ctx.stroke()
        }
    }

    Text {
        visible: !root.series || root.series.length < 2
        anchors.centerIn: parent
        text: root.emptyText
        color: Theme.textMuted
        font.pixelSize: 12
    }
}

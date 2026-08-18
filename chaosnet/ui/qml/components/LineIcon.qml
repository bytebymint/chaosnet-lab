import QtQuick
import ".."

Canvas {
    id: root
    property string name: "overview"
    property color stroke: Theme.textSecondary
    implicitWidth: 22
    implicitHeight: 22
    onNameChanged: requestPaint()
    onStrokeChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.strokeStyle = stroke
        ctx.lineWidth = 1.7
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        const w = width, h = height
        function line(points) {
            ctx.beginPath()
            ctx.moveTo(points[0][0] * w, points[0][1] * h)
            for (let i = 1; i < points.length; i++) ctx.lineTo(points[i][0] * w, points[i][1] * h)
            ctx.stroke()
        }
        if (name === "overview") {
            ctx.strokeRect(w*.14,h*.14,w*.26,h*.26); ctx.strokeRect(w*.60,h*.14,w*.26,h*.26)
            ctx.strokeRect(w*.14,h*.60,w*.26,h*.26); ctx.strokeRect(w*.60,h*.60,w*.26,h*.26)
        } else if (name === "experiment") {
            line([[.12,.55],[.28,.55],[.38,.24],[.52,.8],[.65,.42],[.88,.42]])
        } else if (name === "live") {
            ctx.beginPath(); ctx.arc(w*.5,h*.5,w*.32,0,Math.PI*2); ctx.stroke();
            ctx.beginPath(); ctx.arc(w*.5,h*.5,w*.09,0,Math.PI*2); ctx.fillStyle=stroke; ctx.fill()
        } else if (name === "history") {
            ctx.beginPath(); ctx.arc(w*.5,h*.52,w*.34,-Math.PI*.4,Math.PI*1.55); ctx.stroke()
            line([[.5,.28],[.5,.54],[.68,.64]])
        } else if (name === "report") {
            ctx.strokeRect(w*.22,h*.12,w*.56,h*.76); line([[.34,.35],[.66,.35]]); line([[.34,.52],[.66,.52]]); line([[.34,.69],[.58,.69]])
        } else if (name === "settings") {
            ctx.beginPath(); ctx.arc(w*.5,h*.5,w*.16,0,Math.PI*2); ctx.stroke();
            for (let i=0;i<8;i++){const a=i*Math.PI/4; line([[.5+Math.cos(a)*.24,.5+Math.sin(a)*.24],[.5+Math.cos(a)*.38,.5+Math.sin(a)*.38]])}
        } else if (name === "search") {
            ctx.beginPath(); ctx.arc(w*.43,h*.43,w*.25,0,Math.PI*2); ctx.stroke(); line([[.61,.61],[.86,.86]])
        } else if (name === "chevron") {
            line([[.35,.2],[.65,.5],[.35,.8]])
        } else if (name === "shield") {
            line([[.5,.1],[.82,.23],[.78,.62],[.5,.88],[.22,.62],[.18,.23],[.5,.1]])
        } else if (name === "network") {
            ctx.beginPath(); ctx.arc(w*.5,h*.2,w*.08,0,Math.PI*2); ctx.stroke(); ctx.beginPath(); ctx.arc(w*.2,h*.78,w*.08,0,Math.PI*2); ctx.stroke(); ctx.beginPath(); ctx.arc(w*.8,h*.78,w*.08,0,Math.PI*2); ctx.stroke(); line([[.46,.28],[.24,.70]]); line([[.54,.28],[.76,.70]]); line([[.29,.78],[.71,.78]])
        } else if (name === "devices") {
            ctx.strokeRect(w*.20,h*.16,w*.60,h*.45); line([[.12,.78],[.88,.78]]); line([[.38,.61],[.34,.78]]); line([[.62,.61],[.66,.78]])
        } else if (name === "check") {
            line([[.16,.52],[.40,.75],[.84,.24]])
        } else {
            line([[.12,.5],[.88,.5]])
        }
    }
}

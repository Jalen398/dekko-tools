import QtQuick

Canvas {
    id: chart
    property var samples: []
    onSamplesChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        let ctx = getContext("2d"); ctx.reset();
        ctx.strokeStyle = "#233549"; ctx.lineWidth = 1;
        for (let y = 0; y < 4; y++) { ctx.beginPath(); ctx.moveTo(0, y * height / 3); ctx.lineTo(width, y * height / 3); ctx.stroke(); }
        let maxRate = 1024;
        for (let s of samples) maxRate = Math.max(maxRate, s.download || 0, s.upload || 0);
        for (let key of ["download", "upload"]) {
            ctx.strokeStyle = key === "download" ? "#60d9ee" : "#789fff"; ctx.lineWidth = 2; ctx.beginPath();
            let started = false;
            for (let i = 0; i < samples.length; i++) {
                let value = samples[i][key];
                if (value === null || value === undefined) { started = false; continue; }
                let x = width * i / 59; let y = height - 5 - value / maxRate * (height - 10);
                if (!started) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                started = true;
            }
            ctx.stroke();
        }
    }
}

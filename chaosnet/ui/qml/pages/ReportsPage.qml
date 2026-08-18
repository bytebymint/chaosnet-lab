import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import ".."
import "../components"

Item {
    ColumnLayout {
        anchors.fill: parent; spacing: 18
        Text { text: "REPORTS"; color: Theme.text; font.pixelSize: 26; font.weight: Font.DemiBold }
        Text { text: "HTML, Markdown, and JSON reports distinguish configured conditions from measured impact."; color: Theme.textSecondary; font.pixelSize: 13 }
        GlassCard {
            Layout.fillWidth: true; Layout.preferredHeight: 210; highlighted: true
            RowLayout {
                anchors { fill: parent; margins: 26 } spacing: 24
                Rectangle { width: 72; height: 72; radius: 20; color: Theme.accentWash; LineIcon { anchors.centerIn: parent; name: "report"; stroke: Theme.accent; width: 34; height: 34 } }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 8
                    Text { text: "LOCAL-FIRST EXPERIMENT REPORT"; color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Text { text: lab.lastReportPath.length > 0 ? lab.lastReportPath : "Complete an experiment to generate a verified report."; color: lab.lastReportPath.length > 0 ? Theme.accent : Theme.textMuted; font.pixelSize: 11; wrapMode: Text.WrapAnywhere; Layout.fillWidth: true }
                    Text { text: "Includes baseline, configured chaos, peak degradation, recovery timing, score methodology, cleanup verification, and " + (lab.isDemoMode ? "Demo Data disclosure." : "real-engine data provenance."); color: Theme.textSecondary; font.pixelSize: 11; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                }
                PrimaryButton { text: "EXPORT LATEST"; enabled: lab.state === "COMPLETE"; onClicked: lab.exportReport() }
            }
        }
        Item { Layout.fillHeight: true }
    }
}

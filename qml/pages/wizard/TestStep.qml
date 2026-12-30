import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    stepId: "test"
    title: qsTr("Try it out")

    InfoLabel {
        font.pixelSize: Theme.fontSizeMedium
        color: Theme.primaryColor
        text: qsTr("Ask someone to send this SMS to your number:")
    }
    InfoLabel {
        textFormat: Text.PlainText
        font.pixelSize: Theme.fontSizeExtraLarge
        font.family: "monospace"
        color: Theme.highlightColor
        text: "RING <PIN>"
    }
    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        textFormat: Text.PlainText
        text: qsTr("Replace <PIN> with your SMS PIN. The phone should ring and show a "
                 + "notification. A test from this phone to itself is not possible.")
    }
    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        text: qsTr("Afterwards the SMS with your PIN is stored on the other phone. If you do "
                 + "not trust it, change the PIN after the test.")
    }
}

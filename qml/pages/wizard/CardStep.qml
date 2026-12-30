import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    stepId: "card"
    title: qsTr("Your emergency card")

    onFirstShown: card.load()
    onAccepted: {
        card.save();
        Bridge.finishOnboarding();
    }

    EmergencyCard { id: card }
    InfoLabel {
        text: qsTr("You can find this card again in the settings under Status.")
    }
}

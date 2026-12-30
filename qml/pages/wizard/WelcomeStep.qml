import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "welcome"
    title: qsTr("Welcome to Radar")
    cancelText: qsTr("Skip")

    property bool afterUpdate: false
    onFirstShown: Bridge.call("get_settings", [], function (data) {
        step.afterUpdate = !!data && data.onboarding_done === "update";
    })

    // It can be started again from the pull-down menu.
    onRejected: Bridge.finishOnboarding()

    InfoLabel {
        visible: step.afterUpdate
        font.pixelSize: Theme.fontSizeMedium
        color: Theme.highlightColor
        text: qsTr("This assistant is new. Your settings are kept, and you can skip it.")
    }
    InfoLabel {
        font.pixelSize: Theme.fontSizeMedium
        color: Theme.primaryColor
        text: qsTr("If you lose your phone, you send an SMS from any other phone, and "
                 + "Radar replies with the location, lets the phone ring or locks it.")
    }
    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        text: qsTr("You need neither a server nor a second Sailfish phone for this. The "
                 + "setup takes a few minutes, and you can change everything later in "
                 + "the settings.")
    }
}

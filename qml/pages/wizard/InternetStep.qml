import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "internet"
    title: qsTr("Optional: find and control over the internet")

    // Ids of the channels that are set up already.
    property var configured: ({})
    function refresh() {
        Bridge.call("get_settings", [], function (data) {
            if (data)
                step.configured = {
                    "channel-mqtt": data.mqtt_enabled === "1" && !!data.mqtt_server
                };
        });
    }
    // Also after coming back from the settings.
    onStatusChanged: if (status === PageStatus.Active) refresh()

    // One entry per channel.
    readonly property var options: [
        { title: qsTr("MQTT (advanced)"),
          text: qsTr("Shows the location on a map all the time, sends commands without "
                   + "SMS, connects other devices, your home automation or your own "
                   + "client. It needs an MQTT broker, either your own or a hosted one."),
          target: "channel-mqtt",
          help: "https://github.com/Dominik-h-hub/harbour-find-my-device/blob/main/docs/USER-GUIDE.md#internet-connection" }
    ]

    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.primaryColor
        text: qsTr("You do not need this to find your phone via SMS. Just continue if you are not sure.")
    }
    Repeater {
        model: step.options
        delegate: Column {
            width: parent.width
            spacing: Theme.paddingMedium

            SectionHeader { text: modelData.title }
            InfoLabel {
                visible: !!step.configured[modelData.target]
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.highlightColor
                text: qsTr("Already set up.")
            }
            InfoLabel {
                font.pixelSize: Theme.fontSizeSmall
                text: modelData.text
            }
            ButtonLayout {
                Button {
                    text: qsTr("Open settings")
                    onClicked: Bridge.openTarget(modelData.target)
                }
                Button {
                    text: qsTr("User Manual")
                    onClicked: Qt.openUrlExternally(modelData.help)
                }
            }
        }
    }
}

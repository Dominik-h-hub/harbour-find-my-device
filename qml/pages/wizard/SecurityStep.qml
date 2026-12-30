import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "security"
    title: qsTr("Optional: more security")

    property var cfg: ({})

    canAccept: !whitelistSwitch.checked || whitelistField.text.trim() !== ""

    onFirstShown: Bridge.call("get_settings", [], function (data) {
        if (!data) return;
        step.cfg = data;
        whitelistField.text = data.sms_whitelist || "";
        whitelistSwitch.checked = data.sms_whitelist_enabled === "1";
    })

    onAccepted: {
        var enabled = whitelistSwitch.checked ? "1" : "0";
        if (enabled !== cfg.sms_whitelist_enabled || whitelistField.text !== cfg.sms_whitelist)
            save({ sms_whitelist_enabled: enabled, sms_whitelist: whitelistField.text });
    }

    TextSwitch {
        id: whitelistSwitch
        text: qsTr("Accept SMS commands only from certain numbers")
        description: qsTr("Then you cannot use a borrowed phone. Without this list the PIN alone protects your phone.")
    }
    TextArea {
        id: whitelistField
        width: parent.width
        visible: whitelistSwitch.checked
        placeholderText: "+4915123456789"
        label: qsTr("Allowed numbers, one per line")
        inputMethodHints: Qt.ImhNoPredictiveText
    }
}

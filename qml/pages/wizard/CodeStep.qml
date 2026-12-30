import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "code"
    title: qsTr("Set your SMS PIN")

    property var cfg: ({})
    property int backupCodes: 0
    property bool hadCode: false
    property bool skipped: false
    readonly property bool hasCode: pinField.pinSet || pinField.complete
        || (totpSwitch.checked && totp.secret !== "") || backupCodes > 0

    canAccept: pinField.error === "" && (hasCode || skipped)

    onFirstShown: Bridge.call("get_settings", [], function (data) {
        if (!data) return;
        step.cfg = data;
        step.backupCodes = data.backup_codes_unused || 0;
        totp.secret = data.totp_secret || "";
        totp.uri = data.totp_uri || "";
        totpSwitch.checked = data.sms_totp_enabled === "1";
        step.hadCode = pinField.pinSet || step.backupCodes > 0
            || (totpSwitch.checked && totp.secret !== "");
    })

    onAccepted: {
        // Setting up a code is meant to be used, so it switches SMS on. With an
        // existing code the user's own choice stays (switch in the next step).
        if ((pinField.complete && !pinField.pinSet) || (hasCode && !hadCode))
            save({ sms_remote_enabled: "1" });
        if (pinField.complete)
            Bridge.call("set_sms_pin", [pinField.text]);
        var totpValue = totpSwitch.checked ? "1" : "0";
        if (totpValue !== cfg.sms_totp_enabled)
            save({ sms_totp_enabled: totpValue });
    }

    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.primaryColor
        text: qsTr("Every SMS command ends with this PIN, so that nobody else can control "
                 + "your phone. Choose one that you can remember without your phone.")
    }
    SmsPinField {
        id: pinField
        authState: step.cfg.sms_auth || ({})
        remotePin: step.cfg.pin || ""
        onUpdated: {
            step.cfg.sms_auth = result.state;
            step.cfgChanged();
        }
    }

    SectionHeader { text: qsTr("Optional: more codes") }
    TextSwitch {
        id: totpSwitch
        text: qsTr("I also have an authenticator app")
        description: qsTr("Its codes on another device are accepted in addition to the PIN.")
        onClicked: if (checked && totp.secret === "") totp.generate()
    }
    TotpSetup {
        id: totp
        visible: totpSwitch.checked
    }
    Button {
        anchors.horizontalCenter: parent.horizontalCenter
        text: qsTr("Create backup codes")
        onClicked: Bridge.call("regenerate_backup_codes", [], function (codes) {
            if (!codes) return;
            step.backupCodes = codes.length;
            pageStack.push(Qt.resolvedUrl("../BackupCodesPage.qml"), { codes: codes });
        })
    }
    InfoLabel {
        text: step.backupCodes > 0
              ? qsTr("Unused backup codes: %1. New ones replace them.").arg(step.backupCodes)
              : qsTr("Each backup code works once, for example from a piece of paper in your wallet.")
    }
    Button {
        visible: !step.hasCode
        anchors.horizontalCenter: parent.horizontalCenter
        text: qsTr("Continue without SMS")
        onClicked: {
            pinField.text = "";
            step.skipped = true;
            step.accept();
        }
    }
}

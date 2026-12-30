import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "commands"
    title: qsTr("What may be done remotely?")

    property bool loaded: false
    property bool smsPossible: false

    canAccept: loaded

    onFirstShown: Bridge.call("get_settings", [], function (data) {
        if (!data) return;
        // Only a new installation gets suggestions; later the own choice counts.
        // "update": set up before the assistant existed.
        var first = data.onboarding_done !== "1" && data.onboarding_done !== "update";
        gpsSwitch.checked = first || data.sms_gps_enabled === "1";
        ringSwitch.checked = first || data.ring_enabled === "1";
        lockSwitch.checked = first || data.lock_enabled === "1";
        cameraSwitch.checked = data.camera_enabled === "1";
        deleteSwitch.checked = data.delete_enabled === "1";
        var auth = data.sms_auth || {};
        step.smsPossible = !!(auth.pin_set || auth.totp || auth.backup_codes);
        smsSwitch.checked = data.sms_remote_enabled === "1";
        step.loaded = true;
    })

    onAccepted: {
        var values = {
            sms_gps_enabled: gpsSwitch.checked ? "1" : "0",
            ring_enabled: ringSwitch.checked ? "1" : "0",
            lock_enabled: lockSwitch.checked ? "1" : "0",
            camera_enabled: cameraSwitch.checked ? "1" : "0",
            delete_enabled: deleteSwitch.checked ? "1" : "0"
        };
        if (smsPossible)
            values.sms_remote_enabled = smsSwitch.checked ? "1" : "0";
        save(values);
    }

    TextSwitch {
        id: smsSwitch
        visible: step.smsPossible
        text: qsTr("Remote control via SMS")
        description: qsTr("Off: the commands below do not work via SMS.")
    }
    TextSwitch {
        id: gpsSwitch
        text: qsTr("GPS")
        description: qsTr("Replies with the location of this phone. SMS costs may apply.")
    }
    TextSwitch {
        id: ringSwitch
        text: qsTr("RING")
        description: qsTr("Rings for 60 seconds at full volume, even if the phone is muted.")
    }
    TextSwitch {
        id: lockSwitch
        text: qsTr("LOCK")
        description: qsTr("Locks the screen.")
    }
    TextSwitch {
        id: cameraSwitch
        text: qsTr("CAMERA")
        description: qsTr("Takes a photo and uploads it. Needs a WebDAV folder (settings, section Advanced).")
    }
    TextSwitch {
        id: deleteSwitch
        text: qsTr("DELETE")
        description: qsTr("Deletes all user data on this phone.")
        automaticCheck: false
        onClicked: {
            if (checked) {
                checked = false;
                return;
            }
            pageStack.push(Qt.resolvedUrl("../DeleteWarningDialog.qml"))
                .accepted.connect(function () { deleteSwitch.checked = true; });
        }
    }
}

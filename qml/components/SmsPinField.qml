import QtQuick 2.0
import Sailfish.Silica 1.0
import "."

// The SMS PIN with validation, state and the security note. The page saves a
// changed PIN (api.set_sms_pin). Same rules as fmd/auth.py.
Column {
    id: root

    property alias text: field.text
    // "sms_auth" part of api.get_settings().
    property var authState: ({})
    // The remote (MQTT) PIN as currently entered; the two must differ.
    property string remotePin: ""

    // The PIN was unlocked here; `result` as from api.set_sms_pin().
    signal updated(var result)

    readonly property string savedPin: authState.pin || ""
    onSavedPinChanged: field.text = savedPin

    readonly property bool pinSet: !!authState.pin_set
    readonly property bool locked: pinSet && !!authState.pin_locked
    readonly property string error: validate(text)
    // A new PIN was typed and can be saved. An unchanged one is not saved again,
    // because that would unlock it.
    readonly property bool complete: text !== "" && error === "" && text.trim() !== savedPin

    width: parent.width

    function normalized(pin) { return pin.trim().toUpperCase(); }

    function validate(pin) {
        if (pin === "" && !pinSet) return "";
        var p = normalized(pin);
        if (p.length < 4) return qsTr("At least 4 characters");
        if (!/^[A-Z0-9]+$/.test(p)) return qsTr("Only letters (A-Z) and digits");
        if (remotePin !== "" && p === normalized(remotePin))
            return qsTr("Must differ from the remote PIN");
        return "";
    }

    function focusField() { field.forceActiveFocus(); }

    PasswordField {
        id: field
        width: parent.width
        label: root.error !== "" ? root.error
             : qsTr("SMS PIN")
        placeholderText: qsTr("SMS PIN (not set)")
        errorHighlight: root.error !== ""
        inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
        EnterKey.iconSource: "image://theme/icon-m-enter-close"
        EnterKey.onClicked: focus = false
    }

    InfoLabel {
        warning: true
        visible: root.locked
        text: qsTr("Locked after too many wrong attempts. Unlock it or enter a new PIN.")
    }
    Button {
        visible: root.locked
        anchors.horizontalCenter: parent.horizontalCenter
        text: qsTr("Unlock SMS PIN")
        onClicked: Bridge.call("set_sms_pin", [root.savedPin], function (result) {
            if (result) root.updated(result);
        })
    }
    InfoLabel {
        warning: true
        visible: root.pinSet && !root.locked && (root.authState.pin_failed_attempts || 0) > 0
        text: qsTr("%1 of %2 wrong attempts").arg(root.authState.pin_failed_attempts || 0)
                                             .arg(root.authState.pin_max_attempts || 0)
    }
    InfoLabel {
        text: qsTr("Anyone who knows your SMS PIN can send commands to your device "
                 + "from any phone and request its location. Choose a long PIN that you "
                 + "do not use anywhere else, and change it after you have used it. "
                 + "After 10 wrong attempts it is locked until you unlock it here.")
    }
}

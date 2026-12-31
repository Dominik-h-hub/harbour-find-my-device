import QtQuick 2.0
import QtMultimedia 5.6
import Sailfish.Silica 1.0
import "../components"
import "../components/BackendStrings.js" as BackendStrings

// Sections follow what the user wants to do, not the technology behind it.
// Secrets (PINs, passwords) are obfuscated by the backend.
Dialog {
    id: dialog
    objectName: "settingsPage"
    allowedOrientations: Orientation.Portrait

    // Jump target to open (see openTarget), "" for none.
    property string target: ""

    property var cfg: ({})
    property var readiness: ({ items: [], summary: "" })
    // Daemon status is derived from DB heartbeats (api.get_daemon_status).
    property var daemonStatus: ({ gps: "unknown", cmd: "unknown",
                                  installed: true, bundled_available: false,
                                  bundled_version: "", daemon_version: "",
                                  update_available: false })
    // Id of the section that is currently unfolded, "" for none.
    property string openSection: "status"

    property int backupCount: 0
    // Any code that an SMS command could carry, including unsaved input.
    readonly property bool hasCode: smsPinField.pinSet || smsPinField.complete
        || (totpSwitch.checked && totpSetup.secret !== "") || backupCount > 0
    // Tried to switch SMS on without a code.
    property bool codeMissing: false

    property string remotePinError: ""
    canAccept: loaded && remotePinError === "" && !pinCheckTimer.running
               && smsPinField.error === ""
    property bool loaded: false

    ListModel { id: ringToneModel }

    // Ringtone preview plays in QML: the python backend runs sandboxed
    Audio { id: previewPlayer }

    Component.onCompleted: {
        Bridge.call("get_settings", [], function (data) {
            cfg = data || {};
            loadFields();
            loaded = true;
            if (target !== "") openTarget(target);
        });
        loadRingTones();
    }

    // Stop any preview that is still playing when leaving the page.
    Component.onDestruction: previewPlayer.stop()

    // --- jump targets -------------------------------------------------------
    // Fixed ids, used by notifications, checklist and setup assistant. A new
    // channel adds "channel-<name>".
    function openTarget(id) {
        var places = {
            "status":        [statusSection, null],
            "commands":      [commandsSection, null],
            "sms":           [smsSection, null],
            "sms-pin":       [smsSection, smsPinField],
            "sms-totp":      [smsSection, totpSwitch],
            "sms-backup":    [smsSection, backupHeader],
            "sms-whitelist": [smsSection, whitelistHeader],
            "internet":      [internetSection, null],
            "remote-pin":    [internetSection, pinField],
            "background":    [internetSection, backgroundSwitch],
            "channel-mqtt":  [internetSection, mqttHeader]
        };
        var place = places[id];
        if (!place) {
            console.log("unknown jump target " + id);
            return;
        }
        column.forceActiveFocus();   // closes the keyboard
        openSection = place[0].sectionId;
        scrollTimer.item = place[1] || place[0];
        scrollTimer.restart();
    }

    // Scrolls once the sections have finished folding.
    Timer {
        id: scrollTimer
        property Item item
        interval: 300
        onTriggered: {
            // The dialog header stays on top of the content.
            var y = item.mapToItem(column, 0, 0).y - Theme.itemSizeMedium;
            flickable.contentY = Math.max(0, Math.min(y, flickable.contentHeight - flickable.height));
            if (item === smsPinField) smsPinField.focusField();
            else if (item === pinField) pinField.forceActiveFocus();
        }
    }

    // --- remote PIN ---------------------------------------------------------
    // The backend checks it against the stored PINs: an old short one may stay.
    function checkRemotePin() {
        if (loaded) pinCheckTimer.restart();
    }
    Timer {
        id: pinCheckTimer
        interval: 400
        onTriggered: {
            var checked = pinField.text;
            Bridge.call("check_remote_pin", [checked], function (error) {
                if (checked !== pinField.text) return;
                dialog.remotePinError = error === "too_short" ? qsTr("At least 4 characters")
                                      : error === "same_as_sms" ? qsTr("Must differ from the SMS PIN")
                                      : "";
            });
        }
    }

    function applyAuthState(result) {
        if (!result || !result.state) return;
        var updated = cfg;
        updated.sms_auth = result.state;
        cfg = updated;
        cfgChanged();
        refreshStatus();
    }

    function refreshStatus() {
        Bridge.call("get_daemon_status", [], function (s) {
            if (s) daemonStatus = s;
        });
        Bridge.call("get_readiness", [], function (r) {
            // Unchanged lists are not assigned: that would rebuild the entries.
            if (r && JSON.stringify(r) !== JSON.stringify(readiness)) readiness = r;
        });
    }

    // Poll while the page is visible: the daemons report their state through
    // DB heartbeats, so a state change after a save (or the service showing up
    // at all) only reaches the UI when we look. A few small SELECTs on a WAL
    // database -- cheap enough to run every two seconds.
    Timer {
        interval: 2000
        repeat: true
        triggeredOnStart: true
        running: dialog.status === PageStatus.Active && Qt.application.active
        onTriggered: dialog.refreshStatus()
    }

    function daemonStateText(s) {
        //: shows status of background daemon on settings page; s is one of "unknown", "running", "deactivated", "applying"
        if (s === "running") return qsTr("running");
        if (s === "deactivated") return qsTr("deactivated");
        // Heartbeat is fresh but predates the last save: the daemon is still
        // napping, so its reported state would be misleading.
        if (s === "applying") return qsTr("applying…");
        return qsTr("not installed");
    }

    // Degraded mode: daemon-dependent switches don't toggle while the service
    // is missing -- a tap offers the install flow instead. Stored flags remain
    // untouched and apply as soon as the daemon runs.
    function toggleOrInstall(sw) {
        if (daemonStatus.installed) {
            sw.checked = !sw.checked;
            return;
        }
        if (daemonStatus.bundled_available)
            serviceInstaller.install();
    }

    function loadRingTones() {
        Bridge.call("list_ring_tones", [], function (res) {
            ringToneModel.clear();
            var tones = (res && res.tones) ? res.tones : [];
            var cur = (res && res.current) ? res.current : "";
            var sel = 0;
            for (var i = 0; i < tones.length; i++) {
                ringToneModel.append({ name: tones[i].name, path: tones[i].path });
                if (tones[i].path === cur)
                    sel = i;
            }
            if (ringToneModel.count > 0)
                ringToneCombo.currentIndex = sel;
        });
    }

    function loadFields() {
        ownIdLabel.value = cfg.own_device_id || "";
        intervalField.text = "" + (cfg.gps_interval_min || "5");
        autoLocSwitch.checked = cfg.auto_enable_location === "1";
        autoDataSwitch.checked = cfg.auto_enable_mobile_data === "1";
        fixedWifiField.text = cfg.fixed_location_wifi || "";
        fixedCoordsField.text = cfg.fixed_location_coords || "";

        mqttSwitch.checked = cfg.mqtt_enabled === "1";
        serverField.text = cfg.mqtt_server || "";
        tlsSwitch.checked = cfg.mqtt_tls === "1";
        mqttUserField.text = cfg.mqtt_username || "";
        mqttPassField.text = cfg.mqtt_password || "";
        portField.text = "" + (cfg.mqtt_port || "8883");
        backgroundSwitch.checked = cfg.background_enabled === "1";

        ringSwitch.checked = cfg.ring_enabled === "1";
        lockSwitch.checked = cfg.lock_enabled === "1";
        deleteSwitch.checked = cfg.delete_enabled === "1";
        pinField.text = cfg.pin || "";

        cameraSwitch.checked = cfg.camera_enabled === "1";
        webdavUrlField.text = cfg.webdav_url || "";
        webdavUserField.text = cfg.webdav_username || "";
        webdavPassField.text = cfg.webdav_password || "";

        smsRemoteSwitch.checked = cfg.sms_remote_enabled === "1";
        smsGpsSwitch.checked = cfg.sms_gps_enabled === "1";
        whitelistField.text = cfg.sms_whitelist || "";

        providerCombo.currentIndex = (cfg.tile_provider === "geoapify") ? 1 : 0;
        geoapifyKeyField.text = cfg.geoapify_key || "";

        totpSetup.secret = cfg.totp_secret || "";
        totpSetup.uri = cfg.totp_uri || "";
        totpSwitch.checked = cfg.sms_totp_enabled === "1";
        whitelistSwitch.checked = cfg.sms_whitelist_enabled === "1";
        backupCount = cfg.backup_codes_unused || 0;
    }

    onAccepted: {
        var values = {
            gps_interval_min: intervalField.text,
            auto_enable_location: autoLocSwitch.checked ? "1" : "0",
            auto_enable_mobile_data: autoDataSwitch.checked ? "1" : "0",
            fixed_location_wifi: fixedWifiField.text.trim(),
            fixed_location_coords: fixedCoordsField.text.trim(),
            mqtt_enabled: mqttSwitch.checked ? "1" : "0",
            mqtt_server: serverField.text,
            mqtt_tls: tlsSwitch.checked ? "1" : "0",
            mqtt_username: mqttUserField.text,
            mqtt_password: mqttPassField.text,
            mqtt_port: portField.text,
            background_enabled: backgroundSwitch.checked ? "1" : "0",
            ring_enabled: ringSwitch.checked ? "1" : "0",
            lock_enabled: lockSwitch.checked ? "1" : "0",
            delete_enabled: deleteSwitch.checked ? "1" : "0",
            pin: pinField.text,
            camera_enabled: cameraSwitch.checked ? "1" : "0",
            webdav_url: webdavUrlField.text,
            webdav_username: webdavUserField.text,
            webdav_password: webdavPassField.text,
            sms_remote_enabled: smsRemoteSwitch.checked ? "1" : "0",
            sms_gps_enabled: smsGpsSwitch.checked ? "1" : "0",
            sms_whitelist: whitelistField.text,
            sms_whitelist_enabled: whitelistSwitch.checked ? "1" : "0",
            sms_totp_enabled: totpSwitch.checked ? "1" : "0",
            tile_provider: providerCombo.currentIndex === 1 ? "geoapify" : "osm",
            geoapify_key: geoapifyKeyField.text
        };
        var ri = ringToneCombo.currentIndex;
        if (ri >= 0 && ri < ringToneModel.count)
            values.ring_tone = ringToneModel.get(ri).path;
        previewPlayer.stop();
        var b = Bridge;
        // First, so that the remote PIN is checked against the new SMS PIN.
        if (smsPinField.complete)
            b.call("set_sms_pin", [smsPinField.text, pinField.text]);
        b.call("save_settings", [values], function () {
            b.refreshMapConfig();
        });
    }

    SilicaFlickable {
        id: flickable
        anchors.fill: parent
        contentHeight: column.height

        VerticalScrollDecorator {}

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingSmall

            DialogHeader {
                title: qsTr("Settings")
            }

            SettingsSection {
                id: statusSection
                title: qsTr("Status")
                sectionId: "status"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                InfoLabel {
                    visible: dialog.readiness.summary !== ""
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.highlightColor
                    text: BackendStrings.translate(dialog.readiness.summary)
                }
                ReadinessList {
                    items: dialog.readiness.items
                    onActivated: dialog.openTarget(target)
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Show emergency card")
                    onClicked: pageStack.push(Qt.resolvedUrl("EmergencyCardPage.qml"))
                }
                SectionHeader { text: qsTr("Background services") }
                Column {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    spacing: Theme.paddingSmall

                    Item {
                        width: parent.width
                        height: gpsNameLabel.implicitHeight
                        Label {
                            id: gpsNameLabel
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("GPS service")
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.primaryColor
                        }
                        Label {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: dialog.daemonStateText(dialog.daemonStatus.gps)
                            font.pixelSize: Theme.fontSizeSmall
                            color: dialog.daemonStatus.gps === "running"
                                   ? Theme.highlightColor : Theme.secondaryColor
                        }
                    }

                    Item {
                        width: parent.width
                        height: cmdNameLabel.implicitHeight
                        Label {
                            id: cmdNameLabel
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Command service")
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.primaryColor
                        }
                        Label {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: dialog.daemonStateText(dialog.daemonStatus.cmd)
                            font.pixelSize: Theme.fontSizeSmall
                            color: dialog.daemonStatus.cmd === "running"
                                   ? Theme.highlightColor : Theme.secondaryColor
                        }
                    }

                    Button {
                        id: statusBtn
                        text: qsTr("Refresh")
                        highlighted: true
                        onClicked: dialog.refreshStatus()
                        anchors.horizontalCenter: parent.horizontalCenter
                    }

                    ServiceInstaller {
                        id: serviceInstaller
                        x: -parent.x
                        width: parent.width + 2 * parent.x
                        daemonStatus: dialog.daemonStatus
                    }

                    // Two separate labels so each line is its own translation unit and
                    // the command-service note always starts on a new line.
                    Label {
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                        text: qsTr("GPS service: Activated when you turn the switch 'Background activity' on.")
                    }
                    Label {
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                        text: qsTr("Command service: Activated when you turn min. one remote action or SMS action on.")
                    }
                }
            }

            SettingsSection {
                id: commandsSection
                title: qsTr("Allowed commands")
                sectionId: "commands"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                InfoLabel {
                    text: qsTr("Commands this phone accepts from others, no matter whether they arrive by SMS or over the internet.")
                }
                TextSwitch {
                    id: smsGpsSwitch
                    text: qsTr("Allow command GPS")
                    description: qsTr("Sends the current GPS coordinates, by SMS to the sender or over the internet. The SMS will NOT be shown under sent messages, but a notification will. ATTENTION: SMS costs may apply.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: dialog.toggleOrInstall(smsGpsSwitch)
                }
                TextSwitch {
                    id: ringSwitch
                    text: qsTr("Allow command RING")
                    description: qsTr("Device will ring for 60 seconds the below defined tone.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: dialog.toggleOrInstall(ringSwitch)
                }
                // Ringtone picker for the RING sound. Plays the chosen file on a loop
                ComboBox {
                    id: ringToneCombo
                    width: parent.width
                    label: qsTr("Ringtone")
                    visible: ringSwitch.checked
                    menu: ContextMenu {
                        Repeater {
                            model: ringToneModel
                            MenuItem { text: model.name }
                        }
                    }
                }
                Column {
                    width: parent.width
                    spacing: Theme.paddingSmall
                    visible: ringSwitch.checked && ringToneModel.count > 0

                    Row {
                        width: parent.width
                        spacing: Theme.paddingMedium
                        Button {
                            text: qsTr("Preview")
                            onClicked: {
                                var idx = ringToneCombo.currentIndex;
                                if (idx >= 0 && idx < ringToneModel.count) {
                                    previewPlayer.stop();
                                    previewPlayer.source = ringToneModel.get(idx).path;
                                    previewPlayer.play();
                                }
                            }
                        }
                        Button {
                            text: qsTr("Stop")
                            onClicked: previewPlayer.stop()
                        }
                    }

                    Label {
                        x: Theme.horizontalPageMargin
                        width: parent.width - 2 * Theme.horizontalPageMargin
                        wrapMode: Text.Wrap
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                        text: qsTr("Note: Preview sound will be played with the current system volume, remote command will be played with 100% volume, ignoring muted device.")
                    }
                }
                TextSwitch {
                    id: lockSwitch
                    text: qsTr("Allow command LOCK")
                    description: qsTr("If device is unlocked, it will be locked into lock screen.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: dialog.toggleOrInstall(lockSwitch)
                }
                TextSwitch {
                    id: cameraSwitch
                    text: qsTr("Allow command CAMERA")
                    description: qsTr("A photo can be captured and uploaded to the configured WebDAV server.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: dialog.toggleOrInstall(cameraSwitch)
                }
                TextSwitch {
                    id: deleteSwitch
                    text: qsTr("Allow command DELETE (wipe)")
                    description: qsTr("Will delete all userdata stored under 'home/<user>/' and reboot device afterwards.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: {
                        if (checked || !dialog.daemonStatus.installed) {
                            dialog.toggleOrInstall(deleteSwitch);
                            return;
                        }
                        pageStack.push(Qt.resolvedUrl("DeleteWarningDialog.qml"))
                            .accepted.connect(function () { deleteSwitch.checked = true; });
                    }
                }
            }

            SettingsSection {
                id: smsSection
                title: qsTr("Remote control via SMS")
                sectionId: "sms"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                TextSwitch {
                    id: smsRemoteSwitch
                    text: qsTr("Remote control via SMS")
                    description: qsTr("Accept commands by SMS, e.g. \"RING 1234\", from any phone.")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: {
                        if (!checked && !dialog.hasCode)
                            dialog.codeMissing = true;
                        else
                            dialog.toggleOrInstall(smsRemoteSwitch);
                    }
                }
                InfoLabel {
                    warning: true
                    visible: !dialog.hasCode && (dialog.codeMissing || smsRemoteSwitch.checked)
                    text: smsRemoteSwitch.checked
                          ? qsTr("No accepted code is set up anymore: SMS commands will not work.")
                          : qsTr("Set an SMS PIN or enable authenticator codes first.")
                }

                SectionHeader { text: qsTr("Accepted codes") }
                InfoLabel {
                    text: qsTr("Every method that you set up here is accepted.")
                }
                SmsPinField {
                    id: smsPinField
                    authState: dialog.cfg.sms_auth || ({})
                    remotePin: pinField.text
                    onUpdated: dialog.applyAuthState(result)
                }
                Button {
                    visible: smsPinField.pinSet
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Remove SMS PIN")
                    onClicked: Remorse.popupAction(dialog, qsTr("Removing SMS PIN"), function () {
                        Bridge.call("clear_sms_pin", [], function (r) {
                            dialog.applyAuthState(r);
                        });
                    })
                }
                TextSwitch {
                    id: totpSwitch
                    text: qsTr("Accept authenticator codes (TOTP)")
                    onClicked: if (checked && totpSetup.secret === "") totpSetup.generate()
                }
                Column {
                    width: parent.width
                    spacing: Theme.paddingSmall
                    visible: totpSwitch.checked

                    InfoLabel {
                        text: qsTr("Enrol this secret in a TOTP authenticator app on OTHER "
                                 + "devices. Its current code can then be used in SMS commands.")
                    }
                    TotpSetup { id: totpSetup }
                }
                SectionHeader { id: backupHeader; text: qsTr("Backup codes") }
                Label {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                    text: qsTr("If TOTP is not available, backup codes can be used for authentication. Each code can be used only once.")
                }
                Column {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    spacing: Theme.paddingSmall

                    Item {
                        width: parent.width
                        height: backupCodesNameLabel.implicitHeight
                        Label {
                            id: backupCodesNameLabel
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Unused backup codes")
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.primaryColor
                        }
                        Label {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            text: "" + dialog.backupCount
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.highlightColor
                        }
                    }
                }

                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("Regenerate backup codes")
                    highlighted: true
                    color: Theme.primaryColor
                    onClicked: Bridge.call("regenerate_backup_codes", [], function (codes) {
                        if (codes) {
                            dialog.backupCount = codes.length;
                            pageStack.push(Qt.resolvedUrl("BackupCodesPage.qml"), { codes: codes });
                        }
                    })
                }
                SectionHeader { id: whitelistHeader; text: qsTr("Allowed senders") }
                TextSwitch {
                    id: whitelistSwitch
                    text: qsTr("Accept SMS commands from certain numbers only")
                    description: qsTr("Off: commands with a valid code work from any phone, also from a borrowed one.")
                }
                TextArea {
                    id: whitelistField
                    width: parent.width
                    visible: whitelistSwitch.checked
                    placeholderText: qsTr("+4915123456789")
                    description: qsTr("Whitelist (Allowed senders) - one per line")
                }
                InfoLabel {
                    warning: true
                    visible: whitelistSwitch.checked && whitelistField.text.trim() === ""
                    text: qsTr("The list is empty: all SMS commands are ignored.")
                }
            }

            SettingsSection {
                id: internetSection
                title: qsTr("Internet connection")
                sectionId: "internet"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                InfoLabel {
                    text: qsTr("Locate and control your devices over the internet: live "
                             + "positions on the map, commands without SMS, paired devices, "
                             + "and integration with home automation or your own client. "
                             + "MQTT needs a broker (your own or hosted).")
                }
                Button {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: qsTr("User Manual")
                    onClicked: Qt.openUrlExternally("https://github.com/Dominik-h-hub/harbour-find-my-device/blob/main/docs/USER-GUIDE.md#internet-connection")
                }
                BackgroundItem {
                    id: ownIdLabel
                    property string value: ""
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    height: Math.max(ownIdNameLabel.implicitHeight, ownIdValueLabel.implicitHeight) + Theme.paddingMedium * 2
                    onClicked: {
                        Clipboard.text = ownIdLabel.value
                    }
                    Label {
                        id: ownIdNameLabel
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Device-Id")
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.primaryColor
                    }
                    Row {
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: Theme.paddingSmall
                        Label {
                            id: ownIdValueLabel
                            anchors.verticalCenter: parent.verticalCenter
                            text: ownIdLabel.value
                            font.pixelSize: Theme.fontSizeSmall
                            color: Theme.highlightColor
                        }
                        Image {
                            anchors.verticalCenter: parent.verticalCenter
                            source: "image://theme/icon-s-clipboard"
                            sourceSize.width: Theme.iconSizeSmall
                            sourceSize.height: Theme.iconSizeSmall
                            opacity: 0.6
                        }
                    }
                }
                PasswordField {
                    id: pinField
                    width: parent.width
                    label: dialog.remotePinError !== "" ? dialog.remotePinError
                                                        : qsTr("PIN for remote access (HMAC secret)")
                    errorHighlight: dialog.remotePinError !== ""
                    inputMethodHints: Qt.ImhNoPredictiveText
                    onTextChanged: dialog.checkRemotePin()
                }
                InfoLabel {
                    text: qsTr("At least 4 characters. After a change, enter the new PIN on "
                             + "all devices that are paired with this one, too.")
                }
                TextSwitch {
                    id: backgroundSwitch
                    text: qsTr("Background activity")
                    description: qsTr("Keep reporting the location while the app is closed "
                                    + "(the daemon 'GPS service' runs).")
                    automaticCheck: false
                    opacity: dialog.daemonStatus.installed ? 1.0 : Theme.opacityLow
                    onClicked: dialog.toggleOrInstall(backgroundSwitch)
                }
                SectionHeader { id: mqttHeader; text: qsTr("MQTT") }
                TextSwitch {
                    id: mqttSwitch
                    text: qsTr("Publish coordinates over MQTT")
                    description: qsTr("Off = the daemon stores locally but does not publish.")
                }
                TextField {
                    id: serverField
                    width: parent.width
                    label: qsTr("MQTT server")
                    placeholderText: qsTr("broker.example.com")
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                }
                TextSwitch {
                    id: tlsSwitch
                    text: qsTr("Use TLS")
                    onCheckedChanged: {
                        if (portField.text === "8883" || portField.text === "1883")
                            portField.text = checked ? "8883" : "1883";
                    }
                }
                TextField {
                    id: mqttUserField
                    width: parent.width
                    label: qsTr("MQTT username")
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                }
                PasswordField {
                    id: mqttPassField
                    width: parent.width
                    label: qsTr("MQTT password")
                    inputMethodHints: Qt.ImhNoPredictiveText
                }
                TextField {
                    id: portField
                    width: parent.width
                    label: qsTr("Port")
                    inputMethodHints: Qt.ImhDigitsOnly
                    validator: IntValidator { bottom: 1; top: 65535 }
                }
            }

            SettingsSection {
                id: advancedSection
                title: qsTr("Advanced")
                sectionId: "advanced"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                TextField {
                    id: intervalField
                    width: parent.width
                    label: qsTr("GPS query interval (minutes)")
                    inputMethodHints: Qt.ImhDigitsOnly
                    validator: IntValidator { bottom: 1; top: 1440 }
                }
                TextSwitch {
                    id: autoLocSwitch
                    text: qsTr("Auto-enable location when needed")
                    description: qsTr("Lets the daemon turn on the system location "
                                    + "services and accept the agreement.")
                }
                TextSwitch {
                    id: autoDataSwitch
                    text: qsTr("Auto-enable mobile data when needed")
                    description: qsTr("Lets the daemon turn on mobile data for a "
                                    + "position push or photo upload and turn it "
                                    + "off again afterwards. Not while connected "
                                    + "to WLAN or roaming.")
                }
                SectionHeader { text: qsTr("GPS at Home") }
                Label {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                    text: qsTr("If both fields are filled and the phone is connected to "
                             + "this WiFi network, these coordinates are sent instead "
                             + "of querying GPS (periodic updates and MQTT/SMS commands).")
                }
                TextField {
                    id: fixedWifiField
                    width: parent.width
                    label: qsTr("WiFi SSID(s), comma-separated, e.g. MyHome, MyHome-5G")
                    inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                }
                TextField {
                    id: fixedCoordsField
                    width: parent.width
                    label: qsTr("GPS coordinates to push (latitude, longitude)")
                    inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                }
                SectionHeader { text: qsTr("Map") }
                Label {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                    text: qsTr("OpenStreetMap needs no key: tap the map to zoom and pan. Optional: with a free " +
                                "Geoapify API key the map tiles come from Geoapify instead of the volunteer-run " +
                                "OpenStreetMap servers. Advantages: your own free quota (relieves the public " +
                                "OpenStreetMap servers), up to one zoom level closer and a different map style.")
                }
                ComboBox {
                    id: providerCombo
                    width: parent.width
                    label: qsTr("Tile provider")
                    menu: ContextMenu {
                        MenuItem { text: qsTr("OpenStreetMap (no key needed)") }
                        MenuItem { text: qsTr("OpenStreetMap Geoapify") }
                    }
                }
                TextField {
                    id: geoapifyKeyField
                    width: parent.width
                    label: qsTr("Geoapify API key (optional)")
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                }
                SectionHeader { text: qsTr("Photo upload (CAMERA)") }
                TextField {
                    id: webdavUrlField
                    width: parent.width
                    label: qsTr("WebDAV URL (full upload path) for photo upload")
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                }
                TextField {
                    id: webdavUserField
                    width: parent.width
                    label: qsTr("WebDAV username")
                    inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                }
                PasswordField {
                    id: webdavPassField
                    width: parent.width
                    label: qsTr("WebDAV password")
                    inputMethodHints: Qt.ImhNoPredictiveText
                }
            }

            // ── About ────────────────────────────────────
            SettingsSection {
                title: qsTr("About")
                sectionId: "about"
                currentSection: dialog.openSection
                onToggled: dialog.openSection = expanded ? "" : sectionId

                ListItem {
                    contentHeight: Theme.itemSizeMedium
                    _backgroundColor: "transparent"
                    highlighted: false

                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("App Version")
                        color: Theme.primaryColor
                    }
                    Label {
                        anchors.right: parent.right
                        anchors.rightMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: Bridge.appVersion !== "" ? Bridge.appVersion : "?.?.?"
                        color: Theme.secondaryColor
                    }
                }

                Separator {
                    width: parent.width
                    color: Theme.primaryColor
                    horizontalAlignment: Qt.AlignHCenter
                }

                ListItem {
                    contentHeight: Theme.itemSizeMedium

                    onClicked: Qt.openUrlExternally("https://forum.sailfishos.org/t/radar-app-find-my-device/30944")

                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Report a bug or request a feature")
                        color: Theme.primaryColor
                    }
                    Image {
                        anchors.right: parent.right
                        anchors.rightMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        source: "image://theme/icon-m-right"
                        width: Theme.iconSizeSmall
                        height: Theme.iconSizeSmall
                    }
                }

                Separator {
                    width: parent.width
                    color: Theme.primaryColor
                    horizontalAlignment: Qt.AlignHCenter
                }

                ListItem {
                    contentHeight: Theme.itemSizeMedium

                    onClicked: Qt.openUrlExternally("https://hosted.weblate.org/projects/harbour-find-my-device/")

                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Add a translation")
                        color: Theme.primaryColor
                    }
                    Image {
                        anchors.right: parent.right
                        anchors.rightMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        source: "image://theme/icon-m-right"
                        width: Theme.iconSizeSmall
                        height: Theme.iconSizeSmall
                    }
                }

                Separator {
                    width: parent.width
                    color: Theme.primaryColor
                    horizontalAlignment: Qt.AlignHCenter
                }

                ListItem {
                    contentHeight: Theme.itemSizeMedium

                    onClicked: Qt.openUrlExternally("https://github.com/Dominik-h-hub/harbour-find-my-device")

                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("Code Repository")
                        color: Theme.primaryColor
                    }
                    Image {
                        anchors.right: parent.right
                        anchors.rightMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        source: "image://theme/icon-m-right"
                        width: Theme.iconSizeSmall
                        height: Theme.iconSizeSmall
                    }
                }

                Separator {
                    width: parent.width
                    color: Theme.primaryColor
                    horizontalAlignment: Qt.AlignHCenter
                }

                ListItem {
                    contentHeight: Theme.itemSizeMedium

                    onClicked: Qt.openUrlExternally("https://github.com/Dominik-h-hub/harbour-find-my-device/blob/main/docs/USER-GUIDE.md")

                    Label {
                        anchors.left: parent.left
                        anchors.leftMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("User Manual")
                        color: Theme.primaryColor
                    }
                    Image {
                        anchors.right: parent.right
                        anchors.rightMargin: Theme.horizontalPageMargin
                        anchors.verticalCenter: parent.verticalCenter
                        source: "image://theme/icon-m-right"
                        width: Theme.iconSizeSmall
                        height: Theme.iconSizeSmall
                    }
                }
            }

            Item { width: 1; height: Theme.paddingLarge }
        }
    }
}

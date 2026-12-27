import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"
// Full-screen interactive map (OpenStreetMap or Geoapify). Reached by tapping
// the Map tab or a device on the Devices tab. There is deliberately NO
// PullDownMenu here, so every gesture belongs to the map (pan/pinch/fling).
// The map also swallows the page-stack edge-swipe, hence the explicit back
// button.
//
// Bottom: a chip bar with every device (tap = fly there) and above it the
// info card of the selected device (or the device list of a cluster whose
// devices are too close to separate by zooming).
Page {
    id: page
    allowedOrientations: Orientation.All
    backNavigation: false

    // Start view (from the Map tab) ...
    property real startLat: 0
    property real startLon: 0
    property real startZoom: 13
    // ... or start on one device (Devices tab, a tapped pin) ...
    property string focusDeviceId: ""
    // ... or on a tapped cluster.
    property var clusterIds: null

    // get_map_data().devices, own device first, then by label.
    property var devices: []
    property bool initialViewDone: false
    readonly property var canvas: mapLoader.status === Loader.Ready ? mapLoader.item : null
    readonly property string selectedId: canvas ? canvas.selectedId : ""
    readonly property var selected: selectedId !== "" ? deviceById(selectedId) : null
    // Device ids offered when a cluster cannot be split by zooming.
    property var chooserIds: []

    // "Update position": device we asked, its fix time at that moment, and
    // the status line shown in the card.
    property string updatingId: ""
    property string updatingFrom: ""
    property string updateStatus: ""

    // Zoom used when jumping to one device: close enough to see the street,
    // wide enough to see the surroundings.
    readonly property real focusZoom: 17

    function deviceById(id) {
        for (var i = 0; i < devices.length; i++)
            if (devices[i].device_id === id)
                return devices[i];
        return null;
    }

    function reload() {
        Bridge.call("get_map_data", [], function (data) {
            if (!data) return;
            var devs = (data.devices || []).slice();
            devs.sort(function (a, b) {
                if (a.is_own !== b.is_own) return a.is_own ? -1 : 1;
                return (a.label || "").localeCompare(b.label || "");
            });
            page.devices = devs;
            if (page.canvas)
                page.canvas.devices = devs;
            page.applyInitialView();
            page.followUpdate();
        });
    }

    // Once both the map and the data are there: open where we were asked to.
    function applyInitialView() {
        if (initialViewDone || !canvas || devices.length === 0)
            return;
        initialViewDone = true;
        if (focusDeviceId !== "" && deviceById(focusDeviceId)) {
            canvas.focusDevice(focusDeviceId, focusZoom);
            return;
        }
        canvas.recenter(startLat, startLon, startZoom);
        if (clusterIds && clusterIds.length > 0)
            openCluster(clusterIds);
    }

    function selectDevice(id, fly) {
        chooserIds = [];
        if (id !== updatingId)
            updateStatus = "";
        if (fly)
            canvas.focusDevice(id, Math.max(canvas.zoomLevel, focusZoom));
        else
            canvas.selectedId = id;
    }

    function openCluster(idList) {
        // Signal arguments may arrive as a QVariantList: make it a JS array.
        var ids = [];
        for (var i = 0; i < idList.length; i++)
            ids.push(String(idList[i]));
        if (!canvas.zoomToCluster(ids)) {
            // Already as close as it gets: let the user pick.
            canvas.selectedId = "";
            chooserIds = ids;
        }
    }

    function closeCard() {
        chooserIds = [];
        canvas.selectedId = "";
    }

    // --- update position ----------------------------------------------------
    function requestUpdate(dev) {
        updatingId = dev.device_id;
        updatingFrom = dev.timestamp_local || "";
        updateStatus = qsTr("Requesting position…");
        updateTimeout.restart();
        if (dev.is_own) {
            Bridge.call("refresh_location", [], function () {});
        } else {
            Bridge.call("send_command", [dev.device_id, "GPS", ""], function (res) {
                if (res && !res.ok) {
                    page.updateStatus = qsTr("Could not send: %1").arg(res.error);
                    page.updatingId = "";
                }
            });
        }
    }

    // A new fix of the device we asked: follow it on the map.
    function followUpdate() {
        if (updatingId === "")
            return;
        var d = deviceById(updatingId);
        if (d && (d.timestamp_local || "") !== updatingFrom) {
            updateStatus = qsTr("Position updated");
            if (canvas)
                canvas.focusDevice(updatingId, canvas.zoomLevel);
            updatingId = "";
        }
    }

    // The device may answer with its last stored fix (no current GPS fix), so
    // a new timestamp never comes: give up waiting after the daemon's own
    // fix timeout (180 s) plus some slack.
    Timer {
        id: updateTimeout
        interval: 200000
        onTriggered: {
            if (page.updatingId === "")
                return;
            page.updateStatus = qsTr("No new position received");
            page.updatingId = "";
        }
    }

    Connections {
        target: Bridge
        onMapUpdated: page.reload()
        onCommandResult: {
            if (deviceId !== page.updatingId || cmd !== "GPS")
                return;
            page.updateStatus =
                  result === "ok" ? qsTr("Device is determining its position…")
                : result === "sent" ? qsTr("Request sent, waiting for the device…")
                : result === "pending" ? qsTr("No connection, request queued")
                : result === "mqtt_offline" ? qsTr("No connection")
                : result === "auth_failed" ? qsTr("Wrong PIN")
                : result === "disabled" ? qsTr("GPS is disabled on the device")
                : result === "timeout" ? qsTr("No response from the device")
                : result;
            if (result !== "ok" && result !== "sent" && result !== "pending")
                page.updatingId = "";
        }
        onLocationFix: {
            var own = page.deviceById(Bridge.ownDeviceId);
            if (!own || page.updatingId !== own.device_id)
                return;
            if (!success) {
                page.updateStatus = qsTr("No GPS fix");
                page.updatingId = "";
            }
            // success: the new fix arrives via mapUpdated -> followUpdate()
        }
    }

    Component.onCompleted: reload()

    // --- formatting -----------------------------------------------------------
    function formatTimestamp(iso) {
        if (!iso || iso.length < 16)
            return iso || "";
        return iso.substr(0, 10) + " " + iso.substr(11, 5);
    }

    function ageText(s) {
        if (s === undefined || s < 0) return "";
        if (s < 60) return qsTr("just now");
        if (s < 3600) return qsTr("%1 min ago").arg(Math.floor(s / 60));
        if (s < 86400) return qsTr("%1 h ago").arg(Math.floor(s / 3600));
        return qsTr("%1 d ago").arg(Math.floor(s / 86400));
    }

    function detailText(d) {
        var parts = [];
        var age = ageText(d.age_s);
        parts.push(formatTimestamp(d.timestamp_local) + (age !== "" ? " (" + age + ")" : ""));
        if (d.battery !== null && d.battery !== undefined && d.battery >= 0)
            parts.push(qsTr("Battery %1%").arg(d.battery));
        if (d.accuracy > 0)
            parts.push(qsTr("± %1 m").arg(Math.round(d.accuracy)));
        return parts.join("  ·  ");
    }

    // --- map --------------------------------------------------------------------
    Loader {
        id: mapLoader
        anchors.fill: parent
        source: Qt.resolvedUrl("MapCanvas.qml")
        onStatusChanged: {
            if (status === Loader.Ready && item) {
                item.allowGestures = true;
                item.devices = page.devices;
                item.recenter(page.startLat, page.startLon, page.startZoom);
                page.applyInitialView();
            }
        }
    }

    Connections {
        target: page.canvas
        onDeviceTapped: page.selectDevice(deviceId, false)
        onClusterTapped: page.openCluster(ids)
    }

    // --- top buttons --------------------------------------------------------------
    IconButton {
        id: backButton
        anchors { top: parent.top; left: parent.left; margins: Theme.paddingMedium }
        icon.source: "image://theme/icon-m-back"
        onClicked: pageStack.pop()

        Rectangle {
            anchors.centerIn: parent
            width: parent.width + Theme.paddingSmall
            height: width
            z: -1
            radius: width / 2
            color: Theme.rgba(Theme.overlayBackgroundColor, 0.6)
        }
    }

    // Show all devices again.
    BackgroundItem {
        anchors { top: parent.top; right: parent.right; margins: Theme.paddingMedium }
        visible: page.devices.length > 1
        width: fitLabel.width + 2 * Theme.paddingLarge
        height: backButton.height * 0.75
        onClicked: { page.closeCard(); page.canvas.fitDevices(); }

        Rectangle {
            anchors.fill: parent
            z: -1
            radius: height / 2
            color: Theme.rgba(Theme.overlayBackgroundColor, 0.6)
        }
        Label {
            id: fitLabel
            anchors.centerIn: parent
            text: qsTr("Show all")
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.primaryColor
        }
    }

    // --- bottom: info card + chip bar ------------------------------------------
    Column {
        id: bottomPanel
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }

        // Attribution, inset from the screen edge and from the chip bar.
        Item {
            width: parent.width
            height: attribution.height + Theme.paddingSmall
            visible: mapLoader.status === Loader.Ready
            Label {
                id: attribution
                anchors.right: parent.right
                anchors.rightMargin: Theme.horizontalPageMargin
                text: "© OpenStreetMap contributors"
                font.pixelSize: Theme.fontSizeTiny
                color: Theme.highlightColor
                style: Text.Outline
                styleColor: Theme.overlayBackgroundColor
            }
        }

        // Info card of the selected device.
        Rectangle {
            width: parent.width
            height: visible ? cardColumn.height + 2 * Theme.paddingMedium : 0
            visible: page.selected !== null
            color: Theme.rgba(Theme.overlayBackgroundColor, 0.92)

            Column {
                id: cardColumn
                x: Theme.horizontalPageMargin
                y: Theme.paddingMedium
                width: parent.width - 2 * Theme.horizontalPageMargin
                spacing: Theme.paddingSmall

                Item {
                    width: parent.width
                    height: Math.max(titleLabel.height, closeButton.height)
                    Label {
                        id: titleLabel
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - closeButton.width
                        truncationMode: TruncationMode.Fade
                        text: page.selected ? page.selected.label
                              + (page.selected.is_own ? "  " + qsTr("(this device)") : "") : ""
                        color: Theme.highlightColor
                        font.pixelSize: Theme.fontSizeMedium
                    }
                    IconButton {
                        id: closeButton
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        icon.source: "image://theme/icon-m-clear"
                        onClicked: page.closeCard()
                    }
                }
                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    text: page.selected ? page.detailText(page.selected) : ""
                    // Old fix: say so in the error colour, the pin is faded too.
                    color: page.selected && page.selected.age_s > 3600
                           ? Theme.errorColor : Theme.secondaryColor
                    font.pixelSize: Theme.fontSizeExtraSmall
                }
                Label {
                    width: parent.width
                    visible: page.updateStatus !== "" && page.selected !== null
                             && (page.updatingId === "" || page.updatingId === page.selectedId)
                    wrapMode: Text.Wrap
                    text: page.updateStatus
                    color: Theme.highlightColor
                    font.pixelSize: Theme.fontSizeExtraSmall
                }
                CommandButton {
                    width: parent.width
                    visible: page.selected !== null && !page.selected.update_hidden
                    text: qsTr("Update position")
                    btnEnabled: page.selected !== null && page.selected.can_update
                                && page.updatingId === ""
                    onActivated: page.requestUpdate(page.selected)
                }
            }
        }

        // Devices of a cluster that zooming cannot separate.
        Rectangle {
            width: parent.width
            height: visible ? chooserColumn.height + 2 * Theme.paddingMedium : 0
            visible: page.chooserIds.length > 0
            color: Theme.rgba(Theme.overlayBackgroundColor, 0.92)

            Column {
                id: chooserColumn
                y: Theme.paddingMedium
                width: parent.width

                Item {
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    height: Math.max(chooserTitle.height, chooserClose.height)
                    Label {
                        id: chooserTitle
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("%1 devices at this spot").arg(page.chooserIds.length)
                        color: Theme.highlightColor
                        font.pixelSize: Theme.fontSizeMedium
                    }
                    IconButton {
                        id: chooserClose
                        anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                        icon.source: "image://theme/icon-m-clear"
                        onClicked: page.closeCard()
                    }
                }
                Repeater {
                    model: page.chooserIds
                    BackgroundItem {
                        property var dev: page.deviceById(modelData)
                        width: chooserColumn.width
                        height: Theme.itemSizeSmall
                        onClicked: page.selectDevice(modelData, true)
                        Column {
                            x: Theme.horizontalPageMargin
                            width: parent.width - 2 * Theme.horizontalPageMargin
                            anchors.verticalCenter: parent.verticalCenter
                            Label {
                                width: parent.width
                                truncationMode: TruncationMode.Fade
                                text: dev ? dev.label : modelData
                                color: Theme.primaryColor
                                font.pixelSize: Theme.fontSizeSmall
                            }
                            Label {
                                width: parent.width
                                truncationMode: TruncationMode.Fade
                                text: dev ? page.detailText(dev) : ""
                                color: Theme.secondaryColor
                                font.pixelSize: Theme.fontSizeTiny
                            }
                        }
                    }
                }
            }
        }

        // Chip bar: every device, tap = fly there.
        Rectangle {
            width: parent.width
            height: Theme.itemSizeSmall
            visible: page.devices.length > 0
            color: Theme.rgba(Theme.overlayBackgroundColor, 0.85)

            ListView {
                id: chipBar
                anchors.fill: parent
                anchors.leftMargin: Theme.paddingSmall
                anchors.rightMargin: Theme.paddingSmall
                orientation: ListView.Horizontal
                spacing: Theme.paddingSmall
                clip: true
                model: page.devices

                delegate: BackgroundItem {
                    id: chip
                    readonly property bool isSel: modelData.device_id === page.selectedId
                    y: (chipBar.height - height) / 2
                    width: chipLabel.width + 2 * Theme.paddingMedium
                    height: Theme.itemSizeExtraSmall * 0.8
                    onClicked: page.selectDevice(modelData.device_id, true)

                    Rectangle {
                        anchors.fill: parent
                        z: -1
                        radius: height / 2
                        color: chip.isSel ? Theme.rgba(Theme.highlightColor, 0.35)
                                          : Theme.rgba(Theme.primaryColor, 0.1)
                        border.width: 1
                        border.color: modelData.is_own ? Theme.highlightColor
                                                       : Theme.rgba(Theme.primaryColor, 0.4)
                    }
                    Label {
                        id: chipLabel
                        anchors.centerIn: parent
                        text: modelData.label
                              + (modelData.battery !== null && modelData.battery >= 0
                                 ? "  " + modelData.battery + "%" : "")
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: chip.isSel ? Theme.highlightColor : Theme.primaryColor
                        opacity: modelData.age_s > 3600 ? 0.6 : 1.0
                    }
                }
            }
        }
    }

    // Fallback if the QtLocation module is missing on the device.
    Label {
        anchors.centerIn: parent
        width: parent.width - 2 * Theme.horizontalPageMargin
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        visible: mapLoader.status === Loader.Error
        text: qsTr("Map module not available")
        color: Theme.highlightColor
        font.pixelSize: Theme.fontSizeLarge
    }
}

import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"
// NOTE: QtLocation/QtPositioning are intentionally NOT imported here. The map is
// in MapCanvas.qml and loaded via a Loader, so a missing QtLocation module on the
// device degrades gracefully (fallback below) instead of breaking the whole app.

SilicaFlickable {
    id: root
    anchors.fill: parent
    contentHeight: height

    property var mapData: ({ devices: [], network_online: true, gps_available: true })
    property bool mapReady: false

    // True while this is the visible tab. Re-query the DB when the user swipes
    // here so background GPS-daemon fixes show without a manual refresh.
    property bool activeTab: true
    onActiveTabChanged: if (activeTab) reload()

    // The tab itself stays static (tab swipes and the pull-down menu would
    // fight with panning); tapping it opens the interactive FullMapPage, for
    // OpenStreetMap as well as Geoapify.
    readonly property int deviceCount: (mapData.devices || []).length

    PullDownMenu {
        MenuItem {
            text: qsTr("Setup assistant")
            onClicked: pageStack.push(Qt.resolvedUrl("wizard/WelcomeStep.qml"))
        }
        MenuItem {
            text: qsTr("Settings")
            onClicked: pageStack.push(Qt.resolvedUrl("SettingsPage.qml"))
        }
        MenuItem {
            text: qsTr("Update map")
            onClicked: root.refreshLocation()
        }
    }

    function reload() {
        Bridge.call("get_map_data", [], function (data) {
            if (!data) return;
            root.mapData = data;
            root.rebuildMarkers();
            root.mapReady = true;
        });
    }

    function refreshLocation() {
        busyIndicator.running = true;
        Bridge.call("refresh_location", [], function () { /* result via signals */ });
    }

    // Hand the devices to the map and fit them all into view.
    function rebuildMarkers() {
        if (mapLoader.item && mapLoader.status === Loader.Ready) {
            mapLoader.item.devices = root.mapData.devices || [];
            mapLoader.item.fitDevices();
        }
    }

    // Open the interactive map: on a tapped device, a tapped cluster, or
    // where the tab currently looks.
    function openFullMap(x, y) {
        var canvas = mapLoader.item;
        var hit = canvas ? canvas.itemAt(x, y) : null;
        var props = {
            startLat: canvas ? canvas.center.latitude : 0,
            startLon: canvas ? canvas.center.longitude : 0,
            startZoom: canvas ? canvas.zoomLevel : 13
        };
        if (hit && hit.kind === "pin")
            props.focusDeviceId = hit.deviceId;
        else if (hit)
            props.clusterIds = hit.ids;
        pageStack.push(Qt.resolvedUrl("FullMapPage.qml"), props);
    }

    function reloadMap() {
        mapLoader.active = false;
        mapLoader.active = Qt.binding(function () {
            return Bridge.ready && Bridge.osmUserAgent !== "";
        });
    }

    // Localize a backend GPS error code (see api.py _fix_error_code) for the status banner.
    function fixErrorText(code) {
        switch (code) {
        case "no_fix": return qsTr("No GPS fix yet — Retry at next refresh time");
        case "gps_unavailable": return qsTr("No GPS module available");
        case "gps_disabled": return qsTr("GPS is disabled");
        case "gps_reader_unavailable": return qsTr("GPS reader library unavailable");
        case "error": return qsTr("GPS error");
        default: return qsTr("No GPS fix");
        }
    }

    Connections {
        target: Bridge
        onMapUpdated: root.reload()
        onTileProviderChanged: root.reloadMap()
        onGeoapifyKeyChanged: root.reloadMap()
        onLocationFix: {
            busyIndicator.running = false;
            if (!success)
                statusBanner.show(root.fixErrorText(message));
            else
                statusBanner.clear();
        }
    }

    Component.onCompleted: reload()
    // The fit depends on the map size, which may only be final after load.
    onHeightChanged: rebuildMarkers()

    // --- the map (static; isolated in MapCanvas.qml) ----------------------
    // The map starts below a Theme.itemSizeSmall gap so neither the map nor
    // the status banner sits under the device notch.
    Loader {
        id: mapLoader
        anchors.fill: parent
        anchors.topMargin: Theme.itemSizeSmall
        active: Bridge.ready && Bridge.osmUserAgent !== ""
        source: Qt.resolvedUrl("MapCanvas.qml")
        onStatusChanged: {
            if (status === Loader.Ready && item)
                root.rebuildMarkers();
        }
    }

    MouseArea {
        anchors.fill: mapLoader
        enabled: mapLoader.status === Loader.Ready
        onClicked: root.openFullMap(mouse.x, mouse.y)
    }

    // Hint on a dark pill: plain text on busy map tiles is hardly readable.
    // Kept above the attribution line in the bottom-right corner.
    Rectangle {
        anchors {
            bottom: parent.bottom
            horizontalCenter: parent.horizontalCenter
            bottomMargin: Theme.paddingLarge + Theme.fontSizeTiny + Theme.paddingSmall
        }
        visible: mapLoader.status === Loader.Ready && root.deviceCount > 0
        width: hintLabel.width + 2 * Theme.paddingLarge
        height: hintLabel.height + Theme.paddingMedium
        radius: height / 2
        color: Theme.rgba(Theme.overlayBackgroundColor, 0.8)

        Label {
            id: hintLabel
            anchors.centerIn: parent
            text: qsTr("Tap the map to explore")
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.highlightColor
        }
    }

    // Fallback shown when the QtLocation module is not installed on the device.
    Column {
        anchors.centerIn: parent
        width: parent.width - 2 * Theme.horizontalPageMargin
        spacing: Theme.paddingMedium
        visible: mapLoader.status === Loader.Error
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: qsTr("Map module not available")
            color: Theme.highlightColor
            font.pixelSize: Theme.fontSizeLarge
        }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: qsTr("Install QtLocation on the device to show the map. "
                     + "Device positions are still listed on the Devices tab.")
            color: Theme.secondaryColor
            font.pixelSize: Theme.fontSizeSmall
        }
    }

    // --- attribution (visible when the map is up) --------------------------
    Label {
        anchors {
            bottom: parent.bottom; right: parent.right
            bottomMargin: Theme.paddingSmall; rightMargin: Theme.horizontalPageMargin
        }
        visible: mapLoader.status === Loader.Ready
        text: "© OpenStreetMap contributors"
        font.pixelSize: Theme.fontSizeTiny
        color: Theme.highlightColor
        style: Text.Outline
        styleColor: Theme.overlayBackgroundColor
    }

    // --- status banner (offline / no GPS) ---------------------------------
    Rectangle {
        id: statusBanner
        anchors { top: mapLoader.top; left: parent.left; right: parent.right }
        height: bannerLabel.height + Theme.paddingMedium
        color: Theme.rgba(Theme.highlightDimmerColor, 0.9)
        visible: !root.mapData.network_online || !root.mapData.gps_available || statusBanner._sticky
        property bool _sticky: false
        // A GPS-failure banner stays until a fix succeeds (clear()); it must not
        // vanish after a few seconds while there is still no location.
        function show(msg) { bannerLabel.overrideText = msg; _sticky = true; }
        function clear() { _sticky = false; bannerLabel.overrideText = ""; }
        Label {
            id: bannerLabel
            property string overrideText: ""
            anchors.centerIn: parent
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.primaryColor
            text: overrideText !== "" ? overrideText
                  : (!root.mapData.network_online ? qsTr("Internet connection not available")
                  : (!root.mapData.gps_available ? qsTr("GPS not available") : ""))
        }
    }

    BusyIndicator {
        id: busyIndicator
        anchors.centerIn: parent
        size: BusyIndicatorSize.Large
        running: false
    }

    ViewPlaceholder {
        enabled: root.mapReady && root.deviceCount === 0
                 && mapLoader.status !== Loader.Error
        text: qsTr("No location yet")
        hintText: qsTr("Pull down and tap 'Update map'")
    }
}

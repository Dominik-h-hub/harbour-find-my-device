import QtQuick 2.0
import Sailfish.Silica 1.0
import QtLocation 5.0
import QtPositioning 5.2
import "../components"

// The actual QtLocation map: device pins, clustering of pins that would
// overlap, the selected device's accuracy circle and the tile plugin setup.
// Used by the static Map tab (MapView) and the interactive FullMapPage.
Map {
    id: map
    anchors.fill: parent

    property bool useGeoapify: Bridge.tileProvider === "geoapify"
                               && Bridge.geoapifyKey !== ""
    // tile.openstreetmap.org ends at 19; Geoapify goes one level deeper. Also
    // enforced on gestures, so pinching never requests tiles that do not exist.
    // The map plugin may stop earlier (QtLocation 5.4 on Sailfish): the
    // closest zoom actually reachable is the smaller of both.
    readonly property real maxZoom: Math.min(useGeoapify ? 20 : 19,
                                             map.maximumZoomLevel > 0 ? map.maximumZoomLevel : 19)

    property bool allowGestures: false
    gesture.enabled: allowGestures
    zoomLevel: maxZoom
    center: QtPositioning.coordinate(0, 0)

    // Device list as returned by api.get_map_data().devices.
    property var devices: []
    // Device shown as selected: never clustered, drawn on top, with its
    // accuracy circle and its name under the pin.
    property string selectedId: ""

    signal deviceTapped(string deviceId)
    // ids: the cluster's device ids (array)
    signal clusterTapped(var ids)

    // Pin geometry; also the clustering distance (pins closer than one pin
    // width would overlap).
    readonly property real pinSize: Theme.itemSizeExtraSmall * 0.8
    // Fixes older than this are drawn faded.
    readonly property int staleAfterS: 3600

    onZoomLevelChanged: {
        if (zoomLevel > maxZoom)
            zoomLevel = maxZoom;
        // Pinching changes the zoom continuously; recluster once it settles.
        clusterTimer.restart();
    }
    onDevicesChanged: rebuildPins()
    onSelectedIdChanged: rebuildPins()

    Timer {
        id: clusterTimer
        interval: 120
        onTriggered: map.rebuildPins()
    }

    // --- public helpers ---------------------------------------------------
    function deviceById(id) {
        var devs = map.devices || [];
        for (var i = 0; i < devs.length; i++)
            if (devs[i].device_id === id)
                return devs[i];
        return null;
    }

    function clampZoom(z) {
        return Math.max(map.minimumZoomLevel, Math.min(map.maxZoom, z));
    }

    // Jump (no animation: every intermediate zoom level would fetch its own
    // tiles) to a position; zoom optional.
    function recenter(lat, lon, zoom) {
        map.center = QtPositioning.coordinate(lat, lon);
        if (zoom !== undefined)
            map.zoomLevel = clampZoom(zoom);
    }

    // Select a device and centre on it.
    function focusDevice(id, zoom) {
        var d = deviceById(id);
        if (!d)
            return false;
        map.selectedId = id;
        recenter(d.lat, d.lon, zoom !== undefined ? zoom : map.zoomLevel);
        return true;
    }

    // Centre/zoom so the given devices (default: all) fit; returns the zoom.
    function fitDevices(ids) {
        var devs = map.devices || [];
        var minLat = 90, maxLat = -90, minLon = 180, maxLon = -180, n = 0;
        for (var i = 0; i < devs.length; i++) {
            var d = devs[i];
            if (ids && ids.indexOf(d.device_id) < 0)
                continue;
            minLat = Math.min(minLat, d.lat); maxLat = Math.max(maxLat, d.lat);
            minLon = Math.min(minLon, d.lon); maxLon = Math.max(maxLon, d.lon);
            n++;
        }
        if (n === 0)
            return map.zoomLevel;
        var z = (n === 1) ? map.maxZoom
                          : fitZoom(minLat, minLon, maxLat, maxLon, map.width, map.height);
        recenter((minLat + maxLat) / 2, (minLon + maxLon) / 2, z);
        return map.zoomLevel;
    }

    // Zoom into a cluster so its pins separate. false when the map is already
    // as close as it gets (devices a few metres apart): the caller then lets
    // the user pick the device from a list instead.
    function zoomToCluster(ids) {
        // Devices that still overlap at the closest zoom: zooming would only
        // look like nothing happened.
        if (!_separableAt(ids, map.maxZoom))
            return false;
        var before = map.zoomLevel;
        fitDevices(ids);
        if (map.zoomLevel <= before + 0.25)
            map.zoomLevel = map.maxZoom;     // the fit is not closer: all the way in
        // The map refused to zoom any closer (plugin limit): offer the list.
        return map.zoomLevel > before + 0.25;
    }

    // True when at zoom z at least two of the devices are a pin width apart,
    // i.e. zooming in to z splits the cluster at least partly.
    function _separableAt(ids, z) {
        var pts = [];
        var devs = map.devices || [];
        for (var i = 0; i < devs.length; i++)
            if (ids.indexOf(devs[i].device_id) >= 0)
                pts.push(_worldPx(devs[i].lat, devs[i].lon, z));
        for (var a = 0; a < pts.length; a++)
            for (var b = a + 1; b < pts.length; b++) {
                var dx = pts[a].x - pts[b].x, dy = pts[a].y - pts[b].y;
                if (Math.sqrt(dx * dx + dy * dy) >= map.pinSize)
                    return true;
            }
        return false;
    }

    // Pin or cluster under a point in map item coordinates (for the static
    // tab, where an overlay MouseArea takes the taps), else null.
    // Returns { kind: "pin"|"cluster", deviceId, ids }.
    function itemAt(x, y) {
        var best = null, bestDist = map.pinSize;
        for (var i = 0; i < pinModel.count; i++) {
            var e = pinModel.get(i);
            var p = map._toScreen(QtPositioning.coordinate(e.lat, e.lon));
            if (!p || isNaN(p.x))
                continue;
            // The pin sits above its coordinate (tip at the bottom).
            var dx = x - p.x, dy = y - (p.y - map.pinSize * 0.7);
            var dist = Math.sqrt(dx * dx + dy * dy);
            if (dist < bestDist) {
                bestDist = dist;
                best = { kind: e.kind, deviceId: e.deviceId, ids: e.ids.split(",") };
            }
        }
        return best;
    }

    // Coordinate -> map item position. QtLocation 5.4 (Sailfish SDK headers)
    // calls it toScreenPosition, 5.5+ fromCoordinate.
    function _toScreen(coord) {
        if (typeof map.fromCoordinate === "function")
            return map.fromCoordinate(coord);
        return map.toScreenPosition(coord);
    }

    function fitZoom(minLat, minLon, maxLat, maxLon, w, h) {
        var TILE = 256;
        var PAD = 64;                       // px buffer per side
        var ZOOM_MARGIN = 0.5;
        var usableW = Math.max(32, w - 2 * PAD);
        var usableH = Math.max(32, h - 2 * PAD);
        var latFrac = Math.abs(_latMerc(maxLat) - _latMerc(minLat)) / (2 * Math.PI);
        var lonFrac = Math.abs(maxLon - minLon) / 360;
        var EPS = 1e-9;
        var latZoom = latFrac > EPS ? Math.log(usableH / TILE / latFrac) / Math.LN2 : 20;
        var lonZoom = lonFrac > EPS ? Math.log(usableW / TILE / lonFrac) / Math.LN2 : 20;
        var z = Math.min(latZoom, lonZoom) - ZOOM_MARGIN;
        return isFinite(z) ? Math.min(z, map.maxZoom) : 13;
    }

    function _latMerc(lat) {
        var s = Math.sin(lat * Math.PI / 180);
        s = Math.max(-0.9999, Math.min(0.9999, s));
        return Math.log((1 + s) / (1 - s)) / 2;
    }

    // Web-Mercator world pixel at a zoom: clustering only depends on the
    // zoom, not on where the map is centred.
    function _worldPx(lat, lon, z) {
        var scale = 256 * Math.pow(2, z);
        return { x: (lon + 180) / 360 * scale,
                 y: (0.5 - _latMerc(lat) / (2 * Math.PI)) * scale };
    }

    function _initials(label) {
        var words = (label || "?").trim().split(/\s+/);
        if (words.length >= 2)
            return (words[0].charAt(0) + words[1].charAt(0)).toUpperCase();
        return words[0].substr(0, 2);
    }

    // Greedy clustering: a device joins the first cluster whose centre is
    // closer than one pin width, otherwise it starts its own.
    function rebuildPins() {
        var devs = map.devices || [];
        var z = map.zoomLevel;
        var clusters = [];
        var selected = null;
        for (var i = 0; i < devs.length; i++) {
            var d = devs[i];
            if (d.device_id === map.selectedId) {
                selected = d;
                continue;
            }
            var p = _worldPx(d.lat, d.lon, z);
            var joined = false;
            for (var c = 0; c < clusters.length; c++) {
                var cl = clusters[c];
                var dx = cl.x - p.x, dy = cl.y - p.y;
                if (Math.sqrt(dx * dx + dy * dy) < map.pinSize) {
                    cl.members.push(d);
                    var k = cl.members.length;
                    cl.x += (p.x - cl.x) / k;
                    cl.y += (p.y - cl.y) / k;
                    joined = true;
                    break;
                }
            }
            if (!joined)
                clusters.push({ x: p.x, y: p.y, members: [d] });
        }
        pinModel.clear();
        for (var j = 0; j < clusters.length; j++)
            _appendEntry(clusters[j].members, false);
        if (selected)
            _appendEntry([selected], true);     // last = drawn on top
    }

    function _appendEntry(members, isSelected) {
        var lat = 0, lon = 0, ids = [];
        var anyOwn = false, allStale = true;
        for (var i = 0; i < members.length; i++) {
            lat += members[i].lat;
            lon += members[i].lon;
            ids.push(members[i].device_id);
            if (members[i].is_own)
                anyOwn = true;
            if (!(members[i].age_s > map.staleAfterS))
                allStale = false;
        }
        var d = members[0];
        pinModel.append({
            kind: members.length > 1 ? "cluster" : "pin",
            deviceId: d.device_id,
            ids: ids.join(","),
            memberCount: members.length,
            lat: lat / members.length,
            lon: lon / members.length,
            label: d.label,
            initials: _initials(d.label),
            isOwn: anyOwn,
            stale: allStale,
            isSelected: isSelected
        });
    }

    ListModel { id: pinModel }

    // --- tiles ------------------------------------------------------------
    // The osm plugin exposes the custom tile source as a CustomMap map type; it
    // is only fetched once it is the active type. Select it when using Geoapify.
    function applyMapType() {
        if (!useGeoapify)
            return;
        for (var i = 0; i < map.supportedMapTypes.length; i++) {
            if (map.supportedMapTypes[i].style === MapType.CustomMap) {
                map.activeMapType = map.supportedMapTypes[i];
                return;
            }
        }
    }

    Component.onCompleted: { applyMapType(); rebuildPins(); }
    onSupportedMapTypesChanged: applyMapType()

    plugin: Plugin {
        name: "osm"
        PluginParameter { name: "osm.useragent"; value: Bridge.osmUserAgent }
        PluginParameter { name: "osm.mapping.providersrepository.disabled"; value: true }
        PluginParameter {
            name: "osm.mapping.custom.host"
            value: "https://maps.geoapify.com/v1/tile/osm-bright/%z/%x/%y.png?apiKey="
                + Bridge.geoapifyKey
        }
        // Tiles land in Qt's own disk cache (~/.cache/QtLocation, writable
        // under Sailjail); nothing is downloaded ahead (OSM tile usage
        // policy). QtLocation 5.4 on Sailfish has no cache plugin parameters.
    }

    // --- selected device: accuracy circle ----------------------------------
    MapCircle {
        id: accuracyCircle
        property var dev: map.selectedId !== "" ? map.deviceById(map.selectedId) : null
        visible: dev !== null && dev.accuracy > 0
        center: dev ? QtPositioning.coordinate(dev.lat, dev.lon)
                    : QtPositioning.coordinate(0, 0)
        radius: dev && dev.accuracy > 0 ? dev.accuracy : 1
        color: Theme.rgba(Theme.highlightColor, 0.15)
        border.width: 2
        border.color: Theme.rgba(Theme.highlightColor, 0.7)
    }

    // --- pins and clusters --------------------------------------------------
    MapItemView {
        model: pinModel
        delegate: MapQuickItem {
            coordinate: QtPositioning.coordinate(lat, lon)
            anchorPoint.x: pinItem.width / 2
            anchorPoint.y: pinItem.tipY
            z: isSelected ? 2 : 1

            sourceItem: Item {
                id: pinItem
                readonly property real size: isSelected ? map.pinSize * 1.25 : map.pinSize
                readonly property color fill: kind === "cluster" ? Theme.highlightBackgroundColor
                                            : stale ? Theme.secondaryColor
                                            : isOwn ? Theme.highlightColor
                                            : Theme.secondaryHighlightColor
                readonly property real tipY: kind === "cluster" ? size / 2 : size * 1.25
                width: Math.max(size, nameLabel.visible ? nameBg.width : 0)
                // A cluster is anchored at its centre, but its tap area must
                // still cover the whole circle.
                height: Math.max(tipY, size)
                        + (nameLabel.visible ? nameBg.height + Theme.paddingSmall : 0)

                // Teardrop: a rotated square under the circle forms the tip.
                Rectangle {
                    visible: kind !== "cluster"
                    width: pinItem.size * 0.5
                    height: width
                    rotation: 45
                    x: (pinItem.width - width) / 2
                    y: pinItem.size * 0.75 - height / 2
                    color: pinItem.fill
                    border.width: 2
                    border.color: "white"
                }
                Rectangle {
                    id: circle
                    width: pinItem.size
                    height: width
                    radius: width / 2
                    x: (pinItem.width - width) / 2
                    color: pinItem.fill
                    border.width: 2
                    border.color: "white"
                    opacity: stale && kind !== "cluster" ? 0.75 : 1.0

                    Label {
                        anchors.centerIn: parent
                        text: kind === "cluster" ? memberCount : initials
                        font.pixelSize: kind === "cluster" ? Theme.fontSizeSmall
                                                           : Theme.fontSizeExtraSmall
                        font.bold: true
                        color: "white"
                    }
                }

                // Name only under the selected pin; the others are identified
                // by their initials, the chip bar and the info card.
                Rectangle {
                    id: nameBg
                    visible: nameLabel.visible
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: pinItem.tipY + Theme.paddingSmall
                    width: nameLabel.width + Theme.paddingMedium
                    height: nameLabel.height + Theme.paddingSmall / 2
                    radius: Theme.paddingSmall
                    color: Theme.rgba(Theme.overlayBackgroundColor, 0.8)
                    Label {
                        id: nameLabel
                        visible: isSelected
                        anchors.centerIn: parent
                        text: label
                        font.pixelSize: Theme.fontSizeTiny
                        color: Theme.primaryColor
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    // A finger is bigger than the pin.
                    anchors.margins: -Theme.paddingMedium
                    onClicked: {
                        if (kind === "cluster")
                            map.clusterTapped(ids.split(",").map(function (x) { return String(x); }));
                        else
                            map.deviceTapped(deviceId);
                    }
                }
            }
        }
    }
}

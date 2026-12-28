import QtQuick 2.0
import Sailfish.Silica 1.0
import "pages"
import "components"

ApplicationWindow {
    id: appWindow

    // Touch the singleton early so the Python backend initializes at startup.
    Component.onCompleted: Bridge.ready

    // Foreground GPS provider (QtPositioning). In a Loader so a missing
    // QtPositioning module degrades gracefully: fix requests then time out
    // instead of the whole app failing to start.
    Loader { source: Qt.resolvedUrl("components/GpsSource.qml") }

    // Lets a tapped notification open the app at the right place. In a Loader for
    // the same reason: without Nemo.DBus only that jump is missing.
    Loader { source: Qt.resolvedUrl("components/AppService.qml") }

    Connections {
        target: Bridge
        onOpenTargetRequested: appWindow.openTarget(place)
        onReadyChanged: {
            if (Bridge.ready && Bridge.pendingTarget !== "") {
                appWindow.openTarget(Bridge.pendingTarget);
                Bridge.pendingTarget = "";
            }
        }
    }

    // `target`: "emergency-card" or one of the ids in SettingsPage.openTarget().
    function openTarget(target) {
        appWindow.activate();
        if (target === "emergency-card") {
            pageStack.push(Qt.resolvedUrl("pages/EmergencyCardPage.qml"), {},
                           PageStackAction.Immediate);
            return;
        }
        // Reuse open settings: pushing a second copy would hide unsaved changes.
        var open = pageStack.find(function (p) { return p.objectName === "settingsPage"; });
        if (open) {
            if (pageStack.currentPage !== open)
                pageStack.pop(open, PageStackAction.Immediate);
            open.openTarget(target);
        } else {
            pageStack.push(Qt.resolvedUrl("pages/SettingsPage.qml"), { target: target },
                           PageStackAction.Immediate);
        }
    }

    initialPage: Component { MainPage { } }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")
    allowedOrientations: defaultAllowedOrientations
}

import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

// Main page with two swipeable tabs (Map, Devices). The tab bar is pinned to
// the bottom of the page so the labels stay clear of the device notch; the
// tab contents keep a Theme.itemSizeSmall gap at the top for the same reason
// (same layout as harbour-ferry).
Page {
    id: mainPage
    objectName: "mainPage"
    allowedOrientations: Orientation.Portrait

    property int currentIndex: tabView.currentIndex
    readonly property var tabTitles: [ qsTr("Map"), qsTr("Devices") ]

    // Checklist entries that still need attention (api.get_readiness). Closing
    // the banner hides it until the next start.
    property var openItems: []
    property bool bannerDismissed: false
    readonly property bool bannerVisible: openItems.length > 0 && !bannerDismissed

    function refreshReadiness() {
        Bridge.call("get_readiness", [], function (r) {
            if (!r) return;
            openItems = r.items.filter(function (i) { return i.state === "warn"; });
        });
    }

    property bool wizardOffered: false
    function start() {
        if (!Bridge.ready || status !== PageStatus.Active) return;
        refreshReadiness();
        // Once per start, and not on top of a target opened by a notification.
        if (Bridge.onboardingNeeded && !wizardOffered && Bridge.pendingTarget === "") {
            wizardOffered = true;
            pageStack.push(Qt.resolvedUrl("wizard/WelcomeStep.qml"));
        }
    }

    onStatusChanged: start()
    Connections {
        target: Bridge
        onReadyChanged: mainPage.start()
    }
    // The state can change without the app, e.g. when the service gets installed.
    Timer {
        interval: 10000
        repeat: true
        running: mainPage.bannerVisible && mainPage.status === PageStatus.Active
                 && Qt.application.active
        onTriggered: mainPage.refreshReadiness()
    }

    // --- swipeable content ------------------------------------------------
    ListView {
        id: tabView
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: readinessBanner.top
        clip: true
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        highlightRangeMode: ListView.StrictlyEnforceRange
        boundsBehavior: Flickable.StopAtBounds
        cacheBuffer: width * 2
        model: 2

        delegate: Loader {
            width: tabView.width
            height: tabView.height
            sourceComponent: index === 0 ? mapComponent : devicesComponent
        }
    }

    // --- readiness checklist, compact (above the tab bar) -----------------
    Rectangle {
        id: readinessBanner
        anchors.bottom: tabDivider.top
        width: parent.width
        height: mainPage.bannerVisible
                ? bannerColumn.height + 2 * Theme.paddingSmall : 0
        visible: mainPage.bannerVisible
        color: Theme.rgba(Theme.highlightDimmerColor, 0.9)
        z: 2

        Column {
            id: bannerColumn
            y: Theme.paddingSmall
            anchors.left: parent.left
            anchors.right: bannerClose.left

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - x
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.highlightColor
                text: qsTr("Your phone cannot be found yet")
            }
            ReadinessList {
                compact: true
                items: mainPage.openItems
                onActivated: Bridge.openTarget(target)
            }
        }
        IconButton {
            id: bannerClose
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            icon.source: "image://theme/icon-m-clear"
            onClicked: mainPage.bannerDismissed = true
        }
    }

    // Thin divider so content scrolling up to the bar stays readable.
    Rectangle {
        id: tabDivider
        anchors.bottom: tabBar.top
        width: parent.width
        height: 1
        z: 1
        color: Theme.secondaryColor
        opacity: 0.4
    }

    // --- tab bar ----------------------------------------------------------
    Row {
        id: tabBar
        anchors.bottom: parent.bottom
        width: parent.width
        height: Theme.itemSizeMedium
        z: 1

        Repeater {
            model: mainPage.tabTitles

            delegate: BackgroundItem {
                width: tabBar.width / 2
                height: tabBar.height
                onClicked: tabView.positionViewAtIndex(index, ListView.SnapPosition)

                Label {
                    anchors.centerIn: parent
                    text: modelData
                    font.pixelSize: Theme.fontSizeLarge
                    color: mainPage.currentIndex === index ? Theme.highlightColor
                                                           : Theme.secondaryColor
                }

                Rectangle {
                    anchors.top: parent.top
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: parent.width - 2 * Theme.paddingLarge
                    height: Math.round(Theme.paddingSmall / 2) + 1
                    radius: height / 2
                    color: Theme.highlightColor
                    visible: mainPage.currentIndex === index
                }
            }
        }
    }

    Component { id: mapComponent; MapView { activeTab: mainPage.currentIndex === 0 } }
    Component { id: devicesComponent; DevicesView { activeTab: mainPage.currentIndex === 1 } }
}

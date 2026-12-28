import QtQuick 2.0
import Sailfish.Silica 1.0
import "."

// Install / update offer for the background service package.
Column {
    id: root

    // Result of api.get_daemon_status().
    property var daemonStatus: ({})

    width: parent.width
    spacing: Theme.paddingSmall

    // Stage the bundled daemon RPM into ~/Downloads and hand it to the system
    // installer dialog (the Harbour-FAQ-approved sideload flow).
    function install() {
        Bridge.call("stage_daemon_rpm", [], function (res) {
            if (res && res.ok && res.url)
                Qt.openUrlExternally(res.url);
        });
    }

    // --- daemon missing, bundled RPM available ---
    InfoLabel {
        visible: !root.daemonStatus.installed && !!root.daemonStatus.bundled_available
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.highlightColor
        text: qsTr("Remote commands, SMS control and background "
                 + "tracking need the background service package. "
                 + "It runs outside the app sandbox and contains a "
                 + "privileged helper for reboot and SMS replies; "
                 + "the system installer will ask you to confirm "
                 + "the installation.")
    }
    Button {
        visible: !root.daemonStatus.installed && !!root.daemonStatus.bundled_available
        text: qsTr("Install background service")
        highlighted: true
        anchors.horizontalCenter: parent.horizontalCenter
        onClicked: root.install()
    }

    // --- no bundle, e.g. Chum build ---
    InfoLabel {
        visible: !root.daemonStatus.installed && !root.daemonStatus.bundled_available
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.highlightColor
        text: qsTr("Remote commands, SMS control and background "
                 + "tracking need the background service. Install "
                 + "the package 'harbour-find-my-device-daemon' "
                 + "from the same repository this app came from "
                 + "(e.g. SailfishOS:Chum).")
    }

    // --- bundled RPM differs from the installed daemon ---
    InfoLabel {
        visible: !!root.daemonStatus.installed && !!root.daemonStatus.update_available
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.highlightColor
        text: qsTr("Background service update available "
                 + "(installed: %1, new: %2).")
              .arg(root.daemonStatus.daemon_version || "?")
              .arg(root.daemonStatus.bundled_version || "?")
    }
    Button {
        visible: !!root.daemonStatus.installed && !!root.daemonStatus.update_available
        text: qsTr("Update background service")
        highlighted: true
        anchors.horizontalCenter: parent.horizontalCenter
        onClicked: root.install()
    }
}

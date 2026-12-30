import QtQuick 2.0
import Sailfish.Silica 1.0
import "../../components"

WizardDialog {
    id: step
    stepId: "service"
    title: qsTr("Background service")

    property var daemonStatus: ({ installed: false, bundled_available: false })
    property bool skipped: false

    canAccept: !!daemonStatus.installed || skipped
    onFirstShown: check()

    function check() {
        Bridge.call("get_daemon_status", [], function (s) { if (s) step.daemonStatus = s; });
    }

    // Notices the freshly installed service by its first heartbeat.
    Timer {
        interval: 2000
        repeat: true
        running: step.status === PageStatus.Active && Qt.application.active
                 && !step.daemonStatus.installed
        onTriggered: step.check()
    }

    InfoLabel {
        font.pixelSize: Theme.fontSizeMedium
        color: Theme.primaryColor
        text: qsTr("The background service receives the SMS, even while the app is closed.")
    }
    InfoLabel {
        visible: !!step.daemonStatus.installed
        font.pixelSize: Theme.fontSizeMedium
        color: Theme.highlightColor
        text: qsTr("The background service is installed and running.")
    }
    ServiceInstaller { daemonStatus: step.daemonStatus }
    Button {
        visible: !step.daemonStatus.installed
        anchors.horizontalCenter: parent.horizontalCenter
        text: qsTr("Skip")
        onClicked: {
            step.skipped = true;
            step.accept();
        }
    }
    InfoLabel {
        visible: !step.daemonStatus.installed
        text: qsTr("Without the background service your phone cannot be found via SMS. "
                 + "You can install it later in the settings.")
    }
}

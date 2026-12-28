import QtQuick 2.0
import Sailfish.Silica 1.0
import "."
import "wizardsteps.js" as Steps

// Base of all setup assistant pages. Which page follows is decided by the step
// list in wizardsteps.js alone.
Dialog {
    id: root

    property string stepId
    property string title
    property string cancelText: ""
    readonly property var _next: Steps.next(stepId)
    default property alias content: contentColumn.data

    // Emitted once, when the page is shown for the first time. Pages must load
    // their data here and not when created: Silica creates the next page while
    // the previous one is still being edited.
    signal firstShown()
    property bool _wasShown: false

    allowedOrientations: Orientation.Portrait
    acceptDestination: _next ? Qt.resolvedUrl("../pages/wizard/" + _next.page)
                             : pageStack.find(function (p) { return p.objectName === "mainPage"; })
    acceptDestinationAction: _next ? PageStackAction.Push : PageStackAction.Pop

    onStatusChanged: {
        if (status === PageStatus.Active && !_wasShown) {
            _wasShown = true;
            firstShown();
        }
    }

    function save(values) { Bridge.call("save_settings", [values]); }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        VerticalScrollDecorator {}

        Column {
            id: column
            width: parent.width

            DialogHeader {
                acceptText: root._next ? qsTr("Next") : qsTr("Done")
                cancelText: root.cancelText !== "" ? root.cancelText : qsTr("Back")
            }
            InfoLabel {
                font.pixelSize: Theme.fontSizeExtraLarge
                color: Theme.highlightColor
                text: root.title
            }
            InfoLabel {
                text: qsTr("Step %1 of %2").arg(Steps.position(root.stepId)).arg(Steps.count())
            }
            Item { width: 1; height: Theme.paddingLarge }
            Column {
                id: contentColumn
                width: parent.width
                spacing: Theme.paddingMedium
            }
        }
    }
}

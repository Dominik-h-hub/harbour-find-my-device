import QtQuick 2.0
import Sailfish.Silica 1.0
import "."
import "BackendStrings.js" as BackendStrings

// Shows the entries of api.get_readiness(); tapping one opens its setting.
Column {
    id: root

    property var items: []
    property bool compact: false
    signal activated(string target)

    width: parent.width

    Repeater {
        model: root.items
        delegate: BackgroundItem {
            width: root.width
            height: Math.max(itemLabel.implicitHeight + Theme.paddingMedium,
                             root.compact ? 0 : Theme.itemSizeExtraSmall)
            onClicked: root.activated(modelData.target)

            Rectangle {
                id: dot
                x: Theme.horizontalPageMargin
                anchors.verticalCenter: parent.verticalCenter
                width: Theme.paddingMedium
                height: width
                radius: width / 2
                color: modelData.state === "ok" ? "#4caf50"
                     : modelData.state === "warn" ? Theme.errorColor
                     : Theme.secondaryColor
            }
            Label {
                id: itemLabel
                anchors {
                    left: dot.right
                    leftMargin: Theme.paddingMedium
                    right: parent.right
                    rightMargin: Theme.horizontalPageMargin
                    verticalCenter: parent.verticalCenter
                }
                wrapMode: Text.Wrap
                font.pixelSize: root.compact ? Theme.fontSizeExtraSmall
                                             : Theme.fontSizeSmall
                color: modelData.state === "info" ? Theme.secondaryColor
                                                  : Theme.primaryColor
                text: BackendStrings.translate(modelData.label)
            }
        }
    }
}

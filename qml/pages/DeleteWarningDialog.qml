import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

// Has to be accepted before "Allow command DELETE" can be switched on.
Dialog {
    allowedOrientations: Orientation.Portrait

    Column {
        width: parent.width
        spacing: Theme.paddingLarge

        DialogHeader { acceptText: qsTr("Allow") }
        InfoLabel {
            font.pixelSize: Theme.fontSizeExtraLarge
            color: Theme.highlightColor
            text: qsTr("Allow deleting this phone?")
        }
        InfoLabel {
            warning: true
            font.pixelSize: Theme.fontSizeMedium
            text: qsTr("Anyone who knows your SMS PIN or your remote PIN can then delete "
                     + "all user data on this phone. This cannot be undone.")
        }
    }
}

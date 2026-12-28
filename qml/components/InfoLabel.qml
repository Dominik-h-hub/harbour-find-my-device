import QtQuick 2.0
import Sailfish.Silica 1.0

// Explanatory text below or above a setting, with the page margins applied.
Label {
    property bool warning: false

    x: Theme.horizontalPageMargin
    width: parent.width - 2 * Theme.horizontalPageMargin
    wrapMode: Text.Wrap
    font.pixelSize: Theme.fontSizeExtraSmall
    color: warning ? Theme.errorColor : Theme.secondaryColor
}

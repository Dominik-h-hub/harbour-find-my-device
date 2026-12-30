import QtQuick 2.0
import Sailfish.Silica 1.0
import "../components"

Page {
    allowedOrientations: Orientation.Portrait

    onStatusChanged: if (status === PageStatus.Deactivating) card.save()
    Component.onCompleted: card.load()

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        VerticalScrollDecorator {}

        Column {
            id: column
            width: parent.width

            PageHeader { title: qsTr("Emergency card") }
            EmergencyCard { id: card }
        }
    }
}

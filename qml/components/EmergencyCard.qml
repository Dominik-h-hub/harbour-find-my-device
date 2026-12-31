import QtQuick 2.0
import Sailfish.Silica 1.0
import "."
import "BackendStrings.js" as BackendStrings

// The ways to find this phone (api.get_emergency_card()), to be written down.
Column {
    id: root

    property var card: ({ phone: "", ways: [] })

    width: parent.width
    spacing: Theme.paddingMedium

    function load() {
        Bridge.call("get_emergency_card", [], function (c) {
            if (!c) return;
            root.card = c;
            phoneField.text = c.phone;
        });
    }

    function save() {
        if (phoneField.text.trim() !== root.card.phone)
            Bridge.call("set_emergency_phone", [phoneField.text]);
    }

    function asText() {
        var parts = [qsTr("Radar emergency card")];
        root.card.ways.forEach(function (way) {
            parts.push("", BackendStrings.translate(way.title) + ":");
            if (phoneField.text.trim() !== "") parts.push(phoneField.text.trim());
            way.lines.forEach(function (line) {
                parts.push(line.text + " – " + BackendStrings.translate(line.label));
            });
        });
        return parts.join("\n");
    }

    function saveImage() {
        Bridge.call("new_card_image", [], function (file) {
            if (!file) {
                hint.text = qsTr("The image could not be saved.");
                return;
            }
            picture.grabToImage(function (image) {
                hint.text = image.saveToFile(file.path)
                    ? qsTr("Saved in Downloads: %1").arg(file.name)
                    : qsTr("The image could not be saved.");
            });
        });
    }

    InfoLabel {
        font.pixelSize: Theme.fontSizeSmall
        color: Theme.highlightColor
        text: qsTr("Write this down and keep it outside your phone.")
    }

    TextField {
        id: phoneField
        width: parent.width
        label: qsTr("Phone number of this phone (optional)")
        placeholderText: label
        inputMethodHints: Qt.ImhDialableCharactersOnly
        EnterKey.iconSource: "image://theme/icon-m-enter-close"
        EnterKey.onClicked: focus = false
    }
    InfoLabel {
        text: qsTr("Your phone number is only used for this card, so that it says where to send the SMS. Copies and images contain it too.")
    }

    InfoLabel {
        visible: root.card.ways.length === 0
        warning: true
        text: qsTr("This card lists the SMS commands. It is empty because the remote control via SMS is off or no command is allowed.")
    }

    Repeater {
        model: root.card.ways
        delegate: Column {
            width: root.width
            spacing: Theme.paddingSmall

            SectionHeader { text: BackendStrings.translate(modelData.title) }
            InfoLabel {
                visible: phoneField.text.trim() !== ""
                font.pixelSize: Theme.fontSizeLarge
                color: Theme.primaryColor
                text: phoneField.text
            }
            Repeater {
                model: modelData.lines
                delegate: Column {
                    x: Theme.horizontalPageMargin
                    width: root.width - 2 * x
                    Label {
                        width: parent.width
                        textFormat: Text.PlainText   // "<PIN>" is no markup
                        font.pixelSize: Theme.fontSizeLarge
                        font.family: "monospace"
                        color: Theme.highlightColor
                        text: modelData.text
                    }
                    Label {
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: Theme.fontSizeExtraSmall
                        color: Theme.secondaryColor
                        text: BackendStrings.translate(modelData.label)
                    }
                }
            }
        }
    }

    ButtonLayout {
        visible: root.card.ways.length > 0
        Button {
            text: qsTr("Copy text")
            onClicked: {
                Clipboard.text = root.asText();
                hint.text = qsTr("Copied to the clipboard.");
            }
        }
        Button {
            text: qsTr("Save as image")
            onClicked: root.saveImage()
        }
    }
    InfoLabel {
        id: hint
        visible: text !== ""
        color: Theme.highlightColor
        text: ""
    }
    InfoLabel {
        visible: root.card.ways.length > 0
        text: qsTr("Your PIN is not included. Tell it to people you trust separately.")
    }

    // What saveImage() writes: black on white, so that it can be printed. Kept in
    // an empty clipped item, because only items in the window can be grabbed.
    Item {
        width: 1
        height: 1
        clip: true

        Rectangle {
            id: picture
            x: 1
            width: root.width
            height: pictureText.height + 2 * Theme.paddingLarge
            color: "white"

            Label {
                id: pictureText
                x: Theme.paddingLarge
                y: Theme.paddingLarge
                width: parent.width - 2 * x
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                font.pixelSize: Theme.fontSizeMedium
                color: "black"
                text: root.asText()
            }
        }
    }
}

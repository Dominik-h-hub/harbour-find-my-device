import QtQuick 2.0
import Sailfish.Silica 1.0
import "."

// TOTP secret of this device: text, QR code and "generate new".
Column {
    id: root

    property string secret: ""
    property string uri: ""
    readonly property string secretText: secret !== "" ? secret : qsTr("(not set)")
    property var _matrix: null
    // A new secret was generated and stored.
    signal changed()

    width: parent.width
    spacing: Theme.paddingSmall

    onUriChanged: {
        if (uri === "") {
            _matrix = null;
            return;
        }
        Bridge.call("qr_matrix", [uri], function (m) {
            root._matrix = (m && m.rows && m.rows.length > 0) ? m : null;
        });
    }

    function generate() {
        Bridge.call("rotate_totp_secret", [], function (r) {
            if (!r) return;
            root.secret = r.secret;
            root.uri = r.uri;
            root.changed();
        });
    }

    BackgroundItem {
        id: totpSecretItem
        x: Theme.horizontalPageMargin
        width: parent.width - 2 * Theme.horizontalPageMargin
        height: Math.max(totpNameLabel.implicitHeight, totpValueLabel.implicitHeight) + Theme.paddingMedium * 2
        enabled: root.uri !== ""
        onClicked: Clipboard.text = root.secretText
        Label {
            id: totpNameLabel
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            text: qsTr("TOTP secret")
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.primaryColor
        }
        Row {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: totpNameLabel.right
            anchors.leftMargin: Theme.paddingMedium
            spacing: Theme.paddingSmall
            layoutDirection: Qt.RightToLeft
            Image {
                anchors.verticalCenter: parent.verticalCenter
                source: "image://theme/icon-s-clipboard"
                sourceSize.width: Theme.iconSizeSmall
                sourceSize.height: Theme.iconSizeSmall
                opacity: 0.6
                visible: root.uri !== ""
            }
            Label {
                id: totpValueLabel
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, parent.width - Theme.iconSizeSmall - Theme.paddingSmall)
                truncationMode: TruncationMode.Fade
                text: root.secretText
                font.pixelSize: Theme.fontSizeSmall
                font.family: Theme.fontFamilyHeading
                color: Theme.highlightColor
            }
        }
    }

    // Scannable QR code of the otpauth:// URI for a second device.
    QrCode {
        anchors.horizontalCenter: parent.horizontalCenter
        visible: root._matrix !== null
        matrix: root._matrix
        dimension: Math.min(parent.width - 2 * Theme.horizontalPageMargin,
                            Theme.itemSizeHuge * 3)
    }
    Label {
        x: Theme.horizontalPageMargin
        width: parent.width - 2 * Theme.horizontalPageMargin
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        visible: root._matrix !== null
        font.pixelSize: Theme.fontSizeExtraSmall
        color: Theme.secondaryColor
        text: qsTr("Scan with an authenticator app on another device")
    }
    Button {
        anchors.horizontalCenter: parent.horizontalCenter
        text: qsTr("Generate new TOTP secret")
        highlighted: true
        onClicked: root.generate()
    }
}

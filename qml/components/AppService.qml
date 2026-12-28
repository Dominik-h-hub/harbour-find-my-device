import QtQuick 2.0
import Nemo.DBus 2.0
import "."

// D-Bus entry point for tapped notifications (see notify.py in the daemon).
// The bus name is given by Sailjail: <OrganizationName>.<ApplicationName>.
DBusAdaptor {
    service: "harbour-find-my-device.harbour-find-my-device"
    path: "/harbour/findmydevice"
    iface: "harbour.findmydevice"

    function openTarget(target) { Bridge.openTarget(target); }
}

.pragma library

// Notification texts of the background service. Nothing in the app uses them:
// they are listed here so that lupdate puts them into the app's .ts files and
// they are translated in the same Weblate component (context "Daemon").
// tools/build_notification_translations.py turns the translations into JSON files
// for the daemon package and fails the build if this list and the daemon sources
// differ.
//
// {names} in braces are placeholders: keep them, in any order.
var texts = [
    QT_TRANSLATE_NOOP("Daemon", "Capture failed: {error}"),
    QT_TRANSLATE_NOOP("Daemon", "Connected to configured WiFi, sent fixed coordinates"),
    QT_TRANSLATE_NOOP("Daemon", "Current fix {time} ({accuracy})"),
    QT_TRANSLATE_NOOP("Daemon", "Device could not be locked remotely"),
    QT_TRANSLATE_NOOP("Daemon", "Device locked remotely ({method})"),
    QT_TRANSLATE_NOOP("Daemon", "GPS location requested remotely"),
    QT_TRANSLATE_NOOP("Daemon", "GPS positioning was off, enabled automatically"),
    QT_TRANSLATE_NOOP("Daemon", "Location services are off (auto-enable not allowed in Settings)"),
    QT_TRANSLATE_NOOP("Daemon", "Location services were off, enabled automatically"),
    QT_TRANSLATE_NOOP("Daemon", "MQTT publish failed"),
    QT_TRANSLATE_NOOP("Daemon", "Mobile data could not be enabled"),
    QT_TRANSLATE_NOOP("Daemon", "Mobile data is off (roaming, not enabled)"),
    QT_TRANSLATE_NOOP("Daemon", "Mobile data not available"),
    QT_TRANSLATE_NOOP("Daemon", "Mobile data was off, enabled but no connection"),
    QT_TRANSLATE_NOOP("Daemon", "Mobile data was off, enabled temporarily"),
    QT_TRANSLATE_NOOP("Daemon", "No current fix and no stored position, nothing sent"),
    QT_TRANSLATE_NOOP("Daemon", "No current fix, last fix from DB ({time})"),
    QT_TRANSLATE_NOOP("Daemon", "Not taken: WebDAV upload is not configured"),
    QT_TRANSLATE_NOOP("Daemon", "Photo ({camera} camera) captured remotely"),
    QT_TRANSLATE_NOOP("Daemon", "Photo ({camera} camera) requested remotely"),
    QT_TRANSLATE_NOOP("Daemon", "Photo {file} uploaded (delayed)"),
    QT_TRANSLATE_NOOP("Daemon", "REMOTE WIPE started"),
    QT_TRANSLATE_NOOP("Daemon", "RING activated remotely"),
    QT_TRANSLATE_NOOP("Daemon", "RING stopped remotely"),
    QT_TRANSLATE_NOOP("Daemon", "Rejected {cmd} (wrong PIN)"),
    QT_TRANSLATE_NOOP("Daemon", "Rejected {cmd} from {sender} (PIN locked)"),
    QT_TRANSLATE_NOOP("Daemon", "Rejected {cmd} from {sender} (wrong code)"),
    QT_TRANSLATE_NOOP("Daemon", "Reply sent by SMS to {sender}"),
    QT_TRANSLATE_NOOP("Daemon", "SMS PIN locked after {count} wrong attempts. Unlock it in Radar."),
    QT_TRANSLATE_NOOP("Daemon", "SMS remote control is not working ({error})"),
    QT_TRANSLATE_NOOP("Daemon", "SMS reply to {sender} failed"),
    QT_TRANSLATE_NOOP("Daemon", "SMS reply to {sender} is being sent"),
    QT_TRANSLATE_NOOP("Daemon", "SMS reply to {sender}: sending not confirmed"),
    QT_TRANSLATE_NOOP("Daemon", "Sent via MQTT"),
    QT_TRANSLATE_NOOP("Daemon", "The upload will be retried automatically"),
    QT_TRANSLATE_NOOP("Daemon", "Upload failed (no network); stored on the device"),
    QT_TRANSLATE_NOOP("Daemon", "Upload failed (server error); stored on the device"),
    QT_TRANSLATE_NOOP("Daemon", "Uploaded"),
    QT_TRANSLATE_NOOP("Daemon", "accuracy unknown"),
    QT_TRANSLATE_NOOP("Daemon", "{cmd} requested by {sender} via {channel} PIN – change your PIN now?"),
    QT_TRANSLATE_NOOP("Daemon", "{count} rejected Radar commands via {channel}"),
    QT_TRANSLATE_NOOP("Daemon", "{count} rejected Radar commands via {channel}, last from {sender}")
];

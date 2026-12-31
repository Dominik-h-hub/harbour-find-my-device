.pragma library

// Texts that the Python backend returns as English source strings (checklist
// and emergency card, see fmd/readiness.py). Listed here for lupdate.
var texts = [
    QT_TRANSLATE_NOOP("Backend", "At least one command is allowed"),
    QT_TRANSLATE_NOOP("Backend", "Background service installed and running"),
    QT_TRANSLATE_NOOP("Backend", "Background service is not running"),
    QT_TRANSLATE_NOOP("Backend", "Background service needs an update"),
    QT_TRANSLATE_NOOP("Backend", "Code for SMS commands set up"),
    QT_TRANSLATE_NOOP("Backend", "Internet connection (MQTT) is off"),
    QT_TRANSLATE_NOOP("Backend", "Internet connection (MQTT) is set up"),
    QT_TRANSLATE_NOOP("Backend", "Internet connection (MQTT): no server entered"),
    QT_TRANSLATE_NOOP("Backend", "No code for SMS commands set up"),
    QT_TRANSLATE_NOOP("Backend", "No command is allowed"),
    QT_TRANSLATE_NOOP("Backend", "No remote PIN: commands over the internet are rejected"),
    QT_TRANSLATE_NOOP("Backend", "Position is not sent regularly over the internet"),
    QT_TRANSLATE_NOOP("Backend", "Position is sent regularly over the internet"),
    QT_TRANSLATE_NOOP("Backend", "Radar is ready – your phone can be found over the internet."),
    QT_TRANSLATE_NOOP("Backend", "Radar is ready – your phone can be found via SMS and over the internet."),
    QT_TRANSLATE_NOOP("Backend", "Radar is ready – your phone can be found via SMS."),
    QT_TRANSLATE_NOOP("Backend", "Remote PIN for commands over the internet is set"),
    QT_TRANSLATE_NOOP("Backend", "Remote PIN is shorter than 4 characters, change it"),
    QT_TRANSLATE_NOOP("Backend", "Remote control via SMS is off"),
    QT_TRANSLATE_NOOP("Backend", "Remote control via SMS is on"),
    QT_TRANSLATE_NOOP("Backend", "SMS PIN is locked, unlock it"),
    QT_TRANSLATE_NOOP("Backend", "Send an SMS from any phone"),
    QT_TRANSLATE_NOOP("Backend", "Turn on SMS or the internet connection, one is enough"),
    QT_TRANSLATE_NOOP("Backend", "locks the screen"),
    QT_TRANSLATE_NOOP("Backend", "replies with the position"),
    QT_TRANSLATE_NOOP("Backend", "rings for 60 seconds"),
    QT_TRANSLATE_NOOP("Backend", "takes a photo and uploads it"),
    QT_TRANSLATE_NOOP("Backend", "wipes all user data")
];

function translate(text) {
    return qsTranslate("Backend", text);
}

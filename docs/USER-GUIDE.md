# Radar App - User Guide

## Introduction

Radar (Find My Device) is a native Sailfish OS application that allows you to locate your device on a map and send commands to it remotely — via MQTT and/or SMS, fully self-hosted.

This guide describes the app usage page by page. For a feature overview see the [README](../README.md), for technical internals (daemons, logs, MQTT topics, token generation) see the [Technical Infos](TECHNICAL-INFOS.md).

## Getting Started (Pairing two devices)

To track and control another Sailfish OS device, both devices need the Radar app and the same MQTT broker:

1. Install the Radar app on both devices.
2. On both devices, configure the same MQTT broker in the settings and enable "Publish coordinates over MQTT".
3. On the device you want to control: set a "PIN for remote access" in the settings and enable the commands you want to allow (RING, LOCK, CAMERA, DELETE).
4. Note the Device-Id of the other device (Settings → General → Device-Id, tap to copy).
5. On your device: open the Devices tab, pull down, select "Add device" and enter the Device-Id of the other device plus its remote PIN.

After the next GPS fix of the other device, it will appear on your map.

## Map View (Main Page)

The main page has two tabs, "Map" and "Devices". Switch between them with the tab bar at the bottom of the screen or by swiping. If the background service is not installed, a hint banner above the tab bar leads you to the settings, where you can install it. Tap the cross to hide the banner.

The Map tab displays a map view where you can see the location of your device and other devices which you added in the tab "Devices".
Devices are shown as pins with their initials; an own device is drawn in the highlight colour, a position older than one hour is faded. Pins that would overlap are combined into one pin with the number of devices.

Tap the map to open the full-screen interactive map (zoom and pan, no API key needed). Tapping a pin on the Map tab opens it directly on that device. On the full-screen map:

- Tap a pin to see the device's info card: last fix time and age, battery and accuracy (also drawn as a circle around the pin).
- "Update position" in the info card requests a fresh fix: a GPS command for another device, a local fix for this device. Not shown if GPS is hidden for that device, greyed if its commands are not usable (PIN missing or wrong, no response).
- Tap a combined pin to zoom in until the devices separate. If they are too close for that, a list lets you pick the device.
- The bar at the bottom lists all devices; tap one to jump to it. "Show all" fits every device into view.

On the Devices tab, tap a device (outside its command buttons) or choose "Show on map" in its long-press menu to open the map on that device.

### Map-Page - Pull-Down Menu

If you pull down the map view, you will see a menu with the following options:

- Settings: Opens the settings page where you can configure various options for the app.
- Update map: Requests a new GPS fix for your device and refreshes the map view from the database to show the latest location of your device and any other devices you have added.

<div class="row">
  <img src="images/map-view.png" alt="Map View" width="200">
</div>

## Devices Page

The devices page allows you to manage the devices you want to track. You can add, edit and unpair remote devices; your own device can only be edited (label), not unpaired.

Below each device the list shows its status: the "Last GPS FIX" time and hints like "no PIN set", "wrong PIN" (authentication failed), "no response (check device id)" or "Device deleted and not reachable anymore" (after a DELETE).

You can send the following commands to a remote device (if a PIN was set for it — the button switches to STOP while the device is ringing):

- RING / STOP: Makes the device ring for 60 seconds (or stops the ringing).
- LOCK: Locks the device into the lock screen.
- CAMERA: Takes a picture with the back camera of the device and uploads it to the preconfigured WebDAV upload folder. Works only if the command is enabled on the other device.
- DELETE: Wipes the user data from the device (`/home/<defaultuser | nemo>`) — this is NOT a factory reset. Afterwards, the device will reboot and cannot be tracked anymore. If you click on the DELETE button, a confirmation dialog appears to prevent accidental deletion. After you confirmed the deletion request will be sent to the remote device. If command is not activated on remote device, it will decline the request and you get an in-app notification.

Every command is answered by the target device — the result (acknowledged / wrong PIN / disabled on target / no response) is shown as a banner and in the device status line.

<div class="row">
  <img src="images/devices-view.png" alt="Devices View" width="200">
  <img src="images/delete-device-confirmation.png" alt="Delete Device Confirmation" width="200">
</div>

### Device-Page - Long-press context menu

If you long-press on a remote device in the list, you will see a context menu with the following options:

- Photo (front camera): Takes a picture with the front camera of the device and uploads it to the preconfigured WebDAV upload folder. Works only if the command is enabled on the other device.
- Edit: Opens a dialog to edit the device's details.
- Unpair device: Removes the device from your list.

Your own device only offers "Edit" (change the label).

<div class="row">
  <img src="images/devices-view-kontext-menu.png" alt="Devices View Context Menu" width="200">
  <img src="images/edit-device.png" alt="Edit Device" width="200">
  <img src="images/edit-device-own.png" alt="Edit Own Device" width="200">
</div>

### Device-Page - Pull-Down Menu

If you pull down the devices page, you will see a menu with the following options:

- Settings: Opens the settings page where you can configure various options for the app.
- Add device: Opens a dialog page to add a new device. Enter the Device-Id (Radar app needs to be installed on the other device) and the remote PIN if you are allowed to send remote actions to the other device. Note: The other device needs to configure the same MQTT server as you did in the settings.
- Refresh: Refreshes the devices list from the database and updates the "Last GPS FIX" time and date.

<div class="row">
  <img src="images/add-device.png" alt="Add Device" width="200">
</div>

## Settings Page

The settings page allows you to configure various options for the Radar App, including MQTT settings, SMS settings, and command permissions. You can enable or disable specific commands, set up your MQTT broker, and configure your WebDAV upload folder.

The settings are grouped into sections that you can expand. Tap a section header to open it; only one section is open at a time.

### Background services

At the top of the settings the live status of the two background daemons is shown, with a Refresh button:

- GPS service: Activated when you turn the switch "Background activity" on.
- Command service: Activated when at least one remote action or SMS action is turned on.

Possible states:

- running: the service is active.
- deactivated: the service is deactivated.
- applying…: you just saved the settings and the service has not picked them up yet.
- not installed: the background service package is missing or not running.

If the background service package is not installed, this section shows an "Install background service" button. It opens the system installer with the package bundled in the app, and you have to confirm the installation there. If the app came from a repository without the bundled package (e.g. SailfishOS:Chum), install `harbour-find-my-device-daemon` from that repository instead. When the app contains a newer version of the service than the installed one, an "Update background service" button appears.

<div class="row">
  <img src="images/settings-view-1.png" alt="Settings - Background services" width="200">
</div>

### General

- Device-Id: The unique id of your device — this is what you enter on another device to pair it with yours. Tap the row to copy the id to the clipboard.
- GPS query interval (minutes): Sets the interval for GPS position updates.
- Auto-enable location when needed: If enabled, the app will automatically turn on the system location services (and accept the agreement) when needed. If location is on but GPS positioning is off (network-only mode), GPS is switched on as well.
- Auto-enable mobile data when needed: If enabled and mobile data is off, the background service turns mobile data on to send a position or upload a photo and turns it off again right afterwards. This also covers positions taken by the app itself while background activity is off (the background service must be installed). Nothing happens while connected to WLAN or while roaming.

<div class="row">
  <img src="images/settings-view-2.png" alt="Settings - General" width="200">
</div>

### GPS at Home

If both fields are filled and the phone is connected to this WiFi network, the given coordinates are sent instead of querying GPS. This applies to the periodic updates, the app's own position updates and the MQTT/SMS GPS command. In every other case the normal GPS flow runs.

- WiFi SSID(s): The name of your WiFi network, e.g. `MyHomeNetwork` (case-sensitive). Several names can be entered comma-separated, e.g. `MyHome, MyHome-5G` when your router uses a separate SSID for 5 GHz.
- GPS coordinates to push: Latitude and longitude separated by a comma, e.g. `52.520008, 13.404954`. Invalid or out-of-range values are ignored, and GPS is used instead.

Note: The app can only see the connected WiFi network through the background service, so the background service must be installed.

<div class="row">
  <img src="images/settings-view-3.png" alt="Settings - GPS at Home" width="200">
</div>

### MQTT

- Publish coordinates over MQTT: If enabled, the app will publish your device's GPS coordinates to the configured MQTT broker. If disabled, positions are only stored locally.
- MQTT server: The address of your MQTT broker (e.g., `broker.example.com`)
- Use TLS: If enabled, the app will use TLS/SSL for secure communication with the MQTT broker.
- MQTT username: The username for your MQTT broker
- MQTT password: The password for your MQTT broker
- Port: The port number for your MQTT broker (default is 1883, or 8883 when TLS is enabled)
- Background activity: If enabled, the location keeps being reported while the app is closed (the "GPS service" daemon runs). While it is off, the running app polls instead.

<div class="row">
  <img src="images/settings-view-4.png" alt="Settings - MQTT" width="200">
</div>

### Remote actions

- PIN for remote access (HMAC secret): The PIN of YOUR device — anyone who wants to send remote commands to your device must enter this PIN when adding your device on their phone. It is the basis for the HMAC token generation (see [Technical Infos](TECHNICAL-INFOS.md#command-authentication-hmac-token)).
- Allow command RING: If enabled, the RING command can be sent to your device remotely. You can choose the ringtone as well (with preview). Note: Preview RING will use current device volume, real RING command will ring at 100% volume (ignoring muted devices). When the ring ends (RING_STOP or after 60 s), the previous profile and ringtone volume are restored, unless you changed them during the ring.
- Allow command LOCK: If enabled, the LOCK command can be sent to your device remotely.
- Allow command DELETE (wipe): If enabled, the DELETE command can be sent to your device remotely. User data will be wiped and the device will reboot.

<div class="row">
  <img src="images/settings-view-5.png" alt="Settings - Remote actions" width="200">
</div>

### Camera

- Allow command CAMERA: If enabled, the CAMERA command can be sent to your device remotely. Photos will be uploaded to the configured WebDAV folder.
- WebDAV URL: The URL of your WebDAV folder where photos taken by the CAMERA command will be uploaded. Use the full upload path, e.g., `https://webdav.example.com/uploads/`
- WebDAV username: The username for your WebDAV folder
- WebDAV password: The password for your WebDAV folder

<div class="row">
  <img src="images/settings-view-6.png" alt="Settings - Camera" width="200">
</div>

### SMS

- Whitelist (Allowed senders): A list of phone numbers that are allowed to send remote commands via SMS. Only commands from these numbers will be accepted. Enter one number per line (national and international formats of the same number both match).
- Remote control via SMS: If enabled, the app will accept remote commands via SMS from whitelisted numbers. Each command requires a TOTP code or a one-time backup code (see the next two sections).
- Allow command GPS: If enabled, the GPS command can be sent to your device via SMS — the current coordinates are sent back by SMS to the sender (SMS costs may apply; the reply does not show up under sent messages, but a notification is shown). If no current fix can be obtained, the last stored position is sent with its original time. While connected to the "GPS at Home" WiFi, the configured coordinates are sent.

A command SMS is `KEYWORD [front|back] CODE`, for example `RING 123456` or `CAMERA front 123456` — see the [Technical Infos](TECHNICAL-INFOS.md#sms-command-format) for details.

<div class="row">
  <img src="images/settings-view-7.png" alt="Settings - SMS" width="200">
</div>

### SMS authentication (TOTP)

SMS commands are authenticated with a TOTP code (like a login second factor):

- TOTP secret: Enrol this secret in a TOTP authenticator app on a SECOND device — either scan the shown QR code or tap the secret to copy it. The current 6-digit code of the authenticator app is the `CODE` required in every command SMS.
- Generate new TOTP secret: Creates a new secret (the old one becomes invalid — re-enrol your authenticator app afterwards).

<div class="row">
  <img src="images/settings-view-8.png" alt="Settings - SMS authentication (TOTP)" width="200">
</div>

### SMS - Backup Codes

If TOTP is not available, backup codes can be used for authentication instead. Each code can be used only once.

- Unused backup codes: Shows how many backup codes are left.
- Regenerate backup codes: Generates a fresh set of backup codes and displays them — store them in a safe place.

<div class="row">
  <img src="images/settings-view-9.png" alt="Settings - SMS - Backup Codes" width="200">
</div>

### Map

- Tile provider: Choose between "OpenStreetMap (no key needed)" and "OpenStreetMap Geoapify". Both offer the full-screen interactive map.
- Geoapify API key: Optional personal Geoapify key. The tiles then come from Geoapify instead of the volunteer-run OpenStreetMap servers: your own free quota (relieves the public OSM servers), up to one zoom level closer and a different map style. Map tiles are cached on the device (`~/.cache/QtLocation`); nothing is downloaded in advance.

<div class="row">
  <img src="images/settings-view-10.png" alt="Settings - Map" width="200">
</div>

### About

Shows the app version and links to report a bug or feature request, to add a translation (Weblate), the code repository and this user manual.

<div class="row">
  <img src="images/settings-view-11.png" alt="Settings - About" width="200">
</div>

## Cover Actions

The app cover shows your device label, the time and date of the last GPS fix and the current battery level. With the refresh cover action you can request a new GPS fix — it will be stored in the database and (if enabled) published via MQTT.

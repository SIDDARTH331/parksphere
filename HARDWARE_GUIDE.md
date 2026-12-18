# ParkSphere — Mac testing and Raspberry Pi hardware integration

This version is for our **supervised miniature model**. It is not a controller for a real vehicle barrier. All wallet amounts are demonstration credits, not real money.

## 1. Update the Mac first

Stop ParkSphere with Ctrl+C. Make a backup before extracting the new source archive into the existing `parksphere-testing` folder. The archive deliberately excludes your .env, database records, private QR codes, backups, .venv and .git. Keep those existing files; do not delete or replace them.

From the Mac project folder:

    bash run.sh --lan

Default `bash run.sh` binds only to localhost. `--lan` opens the application on the trusted local network. On macOS both modes use simulation and never initialize GPIO. To get the Wi-Fi address:

    ipconfig getifaddr en0

Open http://YOUR_MAC_IP:5001 on a device on the same Wi-Fi. The Mac server must stay running for this test. A guest Wi-Fi or client isolation may prevent access. This demo uses HTTP, so do not expose the port to the internet or use real payment/personal credentials.

To run the isolated Python regression tests:

    .venv/bin/python test_system.py

## 2. GPIO connections for the Raspberry Pi 3B

Compare this table with the actual prototype wiring **before powering the board**. The new centralized mapping is in config.py; do not use the legacy sensor/servo script mappings.

| Part | BCM TRIG / signal | Physical pin | BCM ECHO | Physical pin |
| --- | --- | --- | --- | --- |
| Sensor A1 | GPIO 17 | 11 | GPIO 27 | 13 |
| Sensor A2 | GPIO 22 | 15 | GPIO 23 | 16 |
| Sensor A3 | GPIO 24 | 18 | GPIO 25 | 22 |
| Sensor A4 | GPIO 5 | 29 | GPIO 6 | 31 |
| Entry servo | GPIO 18 | 12 | — | — |
| Exit servo | GPIO 19 | 35 | — | — |

Entry is on the Raspberry Pi side of our model.

- Connect each HC-SR04 VCC to 5 V and ground to common ground. Each 5 V ECHO output needs appropriate 5 V to 3.3 V level conversion (for example a voltage divider); **never connect a 5 V ECHO directly to a Pi GPIO**.
- Use a suitable regulated separate 5 V supply for the two miniature servos, with its ground connected to Raspberry Pi ground. Do not join independent 5 V positive rails. Power the Pi using its proper separate adapter.
- Verify motor/sensor datasheets and wiring. First test the servos without barrier arms attached. Check the closed/open travel limits; the two servos share initial duty settings in config.py, which may require adjustment for your mechanism.
- Position the model so every empty bay reflects ultrasound from a stable target farther than 5 cm, within the valid sensor range. No echo is Unknown, not Available. Readings below the valid 2 cm minimum are also Unknown.

Reference: Raspberry Pi hardware documentation, https://www.raspberrypi.com/documentation/computers/raspberry-pi.html (GPIO voltage warning).

## 3. Raspberry Pi: one-time installation

Extract the complete release into a fresh project folder. From that folder on Raspberry Pi OS, run the recommended one-time installer:

    bash install_pi.sh

The installer performs the dependency setup, camera configuration and boot-service installation described below. You do not need to repeat the manual commands if the installer succeeds. The following individual steps are for manual installation or diagnostics:

    bash setup.sh --hardware

This installs dependencies, creates a **separate physical prototype database** at hardware_data/prototype.db, and asks you to create a private administrator if needed. Simulation accounts are not automatically copied. Existing simulation and original databases remain separate. No GPIO motion occurs during setup.

Configure your dedicated Android phone:
1. Connect it to the same Wi-Fi as the Pi and start IP Webcam.
2. Edit the Pi's existing private .env; retain the existing SECRET_KEY and HARDWARE_API_KEY. Set the two lines below using the real phone address:

       CAMERA_TYPE=IP_WEBCAM
       CAMERA_SOURCE=http://PHONE_IP:8080/video

3. Keep the phone camera pointed at the scanning position. Keep the IP Webcam server running. A stable/reserved phone IP helps after a reboot.

Now run:

    bash run.sh --hardware --lan

Find the Pi's LAN address with `hostname -I`. Use http://PI_IP:5001 from the Mac and user phones. All connected devices use the Pi's single database. Do not run the Mac server as a second live system. No user-phone camera needs permission; users show their downloaded QR image to the dedicated camera.

## 4. Check the model in this order

- Keep all four bays empty. After three consecutive readings (about 4–6 seconds), they should be Available.
- Put a model car 2–5 cm from A1: the status becomes Occupied after stabilization. Remove it: Available, unless the slot is reserved by a booking.
- Disconnect a sensor safely with power off, then restart: it must not be offered for booking. Stale readings become Unknown after about ten seconds; no synthetic/random fallback in hardware mode.
- Register a user. Confirm demo ₹500 wallet, book an available bay, check deduction, admin demo revenue and downloadable entry QR.
- Show valid entry QR to the dedicated phone. The ENTRY servo receives an open/close command. Move the model car into the reserved bay and then out, waiting for Occupied and then Reserved.
- Request/settle exit fare, download the EXIT QR, and show it to the same scanner. EXIT servo receives its own command. The reserved slot becomes Available after the completed command result and a fresh empty reading. Repeat use of a QR is rejected.
- Create a new prebooking and cancel from user history. Refund goes to the demo wallet. Physical occupancy always wins over a reservation or cancellation.
- Clear Test Data in admin Settings only when the whole model is empty and gates idle. It backs up the current demo database, clears bookings/payments/passes and resets wallets; user accounts remain. The reset refuses stale or occupied bays and a pending gate cycle.

The servo commands hold the miniature barrier open for 5 seconds. The original 5-second entry and 60-second exit authorization values are not vehicle safety timers. There is no independent gate-position or vehicle-passage sensor. A successful controller acknowledgment confirms only that the PWM command sequence ran, not that a real vehicle passed or the motor moved. The demo uses that acknowledgement as its checkout event. If a gate result fails, the consumed QR is not automatically re-used; inspect the model, stop the service if necessary, and review the booking. A restart marks unresolved prototype cycles failed. Do not rely on this design for a full-size vehicle gate.

Diagnostics:

    bash doctor.sh --hardware --lan
    tail -n 50 logs/server.log
    tail -n 50 logs/controller_console.log

The admin scanner page reports the current controller/camera heartbeat and recent verification results since server start.

## 5. Headless startup (manual alternative)

Skip this section if install_pi.sh already enabled the service. Stop the manually running ParkSphere instance with Ctrl+C. Install the service **as the normal Pi user** (it requests sudo only to install the service):

    bash install_autostart.sh

It enables startup at boot. Start now only after checking the wiring and clearing the miniature gate area:

    sudo systemctl start parksphere
    sudo systemctl status parksphere --no-pager

Then the Pi can boot and run the application/controller without a keyboard, monitor or Mac terminal. It must have power, the servo supply, and a Wi-Fi connection. The dedicated phone must still be running IP Webcam for QR scanning. Pi startup does not automatically start the Android app.

Stop, restart, or disable auto-start:

    sudo systemctl stop parksphere
    sudo systemctl restart parksphere
    sudo systemctl disable --now parksphere

The Mac is a browser for the physical Pi system, or a separate development/testing machine when needed. Do not start a second live backend there.

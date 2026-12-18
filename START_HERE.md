# ParkSphere — final Raspberry Pi release

## One-time installation (Raspberry Pi 3B)

1. Transfer the complete ZIP to the Pi. Extract it to a new folder, not over mixed versions of the source.
2. Read HARDWARE_GUIDE.md and verify the wiring before applying power to the hardware. Use only the supervised miniature prototype.
3. Open a Raspberry Pi terminal as your normal user (directly or through SSH). In the extracted folder run:

       bash install_pi.sh

4. Answer the setup prompts. The installer installs dependencies, initializes a separate hardware database, asks for private administrator credentials if required, and configures the dedicated phone's IP Webcam URL. It enables and starts the boot service only after you confirm the hardware is ready.
5. Use the actual LAN address printed by the installer: http://PI_IP:5001 (or http://PI_HOSTNAME.local:5001 if name resolution is available).
6. Open that address on your Mac and user phones on the same trusted LAN. Sign in. Check the Dashboard's live hardware status before testing. Do not start a separate backend on the Mac.

Initial installation needs internet access and a Raspberry Pi OS account with sudo rights. The Pi, network and separate servo supply must be powered. Start the IP Webcam app on the dedicated phone and keep its network address stable. No browser camera is required to book, download or display a QR code.

## Subsequent power cycles

The parksphere systemd service starts the web server and physical controller automatically after Linux boots and the network is ready. It restarts after process failure. No Pi terminal or Mac server is required. Open the same Pi LAN address on your Mac. If the Pi's IP changes, use the actual new IP or hostname.local.

    sudo systemctl status parksphere --no-pager
    sudo journalctl -u parksphere -n 50 --no-pager
    sudo systemctl stop parksphere
    sudo systemctl restart parksphere

To change the dedicated phone URL, stop the service, run `.venv/bin/python configure_camera.py` in the project directory, then start the service again.

## Real-time status

Four physical sensors (A1–A4) report occupancy; three consistent readings are required. Bookings remain reserved until the lifecycle completes. Stale or invalid readings show Unknown and prevent new bookings. Mac simulation is clearly labeled and uses a separate database. The prototype wallet, payments and earnings are demo credits; email password reset requires SMTP configuration. All devices monitoring the Pi use one shared database.

Check the sensor mapping, QR authorization, each servo movement and exit workflow in HARDWARE_GUIDE.md. Physical testing is required; this release has no independent passage, gate-position or obstacle protection and is not suitable for a full-size parking barrier.

## Mac development (optional)

For a separate software-only project folder: `bash setup.sh`, then `bash run.sh --lan`. Do not run this when you want to monitor the physical Pi. This mode never uses GPIO.

### macOS file access

For a clean Mac test, download the complete ZIP, move the ZIP itself to your Home folder in Finder (Command+Shift+H opens Home), and extract it there. The archive contains a top-level ParkSphere_Pi_Verified folder. Do not mix files from earlier projects.

    cd ~/ParkSphere_Pi_Verified
    head -n 5 setup.sh
    python3 verify_release.py
    bash setup.sh
    bash run.sh --lan

If the first read shows Operation not permitted, the script has not started: macOS may be restricting Terminal's file access. Check System Settings > Privacy & Security > Files and Folders > Terminal for access to the relevant folder. Do not grant broad Full Disk Access or change system security settings unnecessarily. A fresh copy in Home can help isolate the issue. This is distinct from application errors. If the file cannot be read, stop and resolve access first.

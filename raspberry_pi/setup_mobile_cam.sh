#!/bin/bash
set -eu
cat <<'HELP'
Use the dedicated Android phone as the QR camera:
1. Connect the phone and Raspberry Pi to the same trusted Wi-Fi.
2. Start the IP Webcam server on the phone.
3. Edit .env in your ParkSphere project:
   CAMERA_TYPE=IP_WEBCAM
   CAMERA_SOURCE=http://PHONE_IP:8080/video
4. Start ParkSphere with bash run.sh --hardware --lan.
The scanner uses this network stream, not the user's phone or laptop camera.
HELP

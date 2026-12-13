#!/bin/bash
# ==============================================================================
# Setup Mobile Phone as USB Webcam on Raspberry Pi
# ==============================================================================

echo "======================================================================"
echo "  📱 Setting up Mobile Phone as USB Camera for Raspberry Pi"
echo "======================================================================"

# 1. Update system packages and install v4l2 tools and adb
echo "[1/3] Installing ADB, V4L2 Loopback, and Video Tools on Raspberry Pi..."
sudo apt-get update
sudo apt-get install -y adb v4l-utils v4l2loopback-dkms ffmpeg python3-opencv

echo ""
echo "======================================================================"
echo "  TWO EASY OPTIONS TO USE YOUR PHONE AS A USB WEBCAM:"
echo "======================================================================"
echo "METHOD A (USB Tethering - Recommended & Zero-Lag):"
echo "  1. Connect your phone to Raspberry Pi using a USB cable."
echo "  2. On your phone, go to Settings -> Portable Hotspot / Connections -> Turn ON 'USB Tethering'."
echo "  3. Install the free 'IP Webcam' app on your Android phone (from Play Store)."
echo "  4. In IP Webcam, tap 'Start Server' at the bottom."
echo "  5. The app will display an IP like http://192.168.42.129:8080"
echo "  6. Put this URL in rpi_camera_qr.py or rpi_full_system.py!"
echo ""
echo "METHOD B (DroidCam USB ADB):"
echo "  1. Enable USB Debugging on your phone (Settings -> Developer Options)."
echo "  2. Plug phone into Pi via USB."
echo "  3. Forward port using: adb forward tcp:4747 tcp:4747"
echo "  4. Use video stream at: http://127.0.0.1:4747/video"
echo ""
echo "METHOD C (Browser-based Camera Stream - No Setup Needed!):"
echo "  1. Simply open http://<pi-ip>:5001/scan on your phone's browser!"
echo "  2. It immediately activates the camera and connects to the server."
echo "======================================================================"

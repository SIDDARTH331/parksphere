# 🚗 Smart Parking Management System

A full-stack, enterprise-grade Smart Parking Management Web Application built with **Python (Flask)**, **SQLite / MySQL**, **HTML5/CSS3/JavaScript**, and **Dynamic QR Code Generation**.

Designed for commercial parking facilities, airports, shopping complexes, and IoT-enabled smart cities with hardware support for Raspberry Pi 3B / ESP32 barrier gates.

---

## 🌟 Key Features

1. **🏠 Unified Management Portal**: Real-time statistics, telemetry counters, quick service shortcuts, system announcements, and parking tips.
2. **📊 Live Interactive Dashboard**: Real-time parking slot occupancy layout (Section A Standard 4-Wheelers, Section B EV/Compact), live activity feed, and instant hardware gate simulator.
3. **📅 Smart Slot Booking**: Select vehicle type, duration, and reserve available spaces with live dynamic pricing calculations.
4. **💳 Simulated UPI & Digital Payments**: Supports PhonePe, Google Pay, Paytm, BHIM UPI, and credit/debit cards with instant verification.
5. **📱 Secure QR Code Pass Generator**: Generates 256-bit encrypted QR passes automatically upon payment; includes printable pass and image download capabilities.
6. **🚧 Gate Hardware Simulator**: Test Raspberry Pi 3B / ESP32 entrance and exit barrier scans with real-time slot state changes (Available ⇄ Reserved ⇄ Occupied).
7. **📈 Business Intelligence & Reports**: Visualized revenue charts (Chart.js), key occupancy metrics, peak-demand tracking, and one-click PDF/CSV export.
8. **🤖 24×7 AI Customer Care Assistant**: Instant conversational AI chatbot that answers questions regarding tariffs, available slots, QR passes, operating hours, and payment support.
9. **⚙ System Preferences & Admin Center**: Edit administrative profile, change parking hourly rates, opening/closing hours, notification toggles, and appearance.

---

## 🚀 Quick Start

### 1. Launch the Server
From the project folder, run:
```bash
./run.sh
```
or manually with the Python virtual environment:
```bash
venv/bin/python app.py
```

The application will start on: **`http://127.0.0.1:5001`**

### 2. Login Credentials
- **URL**: `http://127.0.0.1:5001/login`
- **Email**: `admin@gmail.com`
- **Password**: `admin123`

*(Pre-filled on the login screen for one-click testing)*

---

## 📁 Project Architecture

```
smart_parking_system/
├── app.py                     # Master Flask web app & REST API endpoints
├── database.py                # Database connector (SQLite zero-config + MySQL option)
├── models.py                  # Complete data access layer & business logic
├── schema.sql                 # SQL schema definitions
├── seed_data.py               # Auto-initialization and sample data seeder
├── requirements.txt           # Project dependencies (Flask, qrcode, pillow)
├── run.sh                     # Convenient executable launcher script
├── test_system.py             # Automated unit and integration test suite
├── static/
│   ├── css/
│   │   └── style.css          # Glassmorphic responsive stylesheet
│   ├── js/
│   │   └── script.js          # Core client scripts (AI chat, clock, counters, gate sim)
│   └── qr_codes/              # Generated QR code passes
└── templates/
    ├── index.html             # Landing page
    ├── login.html             # Login portal
    ├── logout.html            # Logout confirmation
    ├── home.html              # Main dashboard hub & quick AI assistant
    ├── dashboard.html         # Live sensor grid (A1-B10) & recent activity
    ├── slotbooking.html       # Slot reservation form with visual slot picker
    ├── parking.html           # Parking slot management & status filters
    ├── payment.html           # UPI payment gateway checkout
    ├── qr.html                # Digital QR pass with print & download
    ├── history.html           # Tamper-proof audit logs & activity history
    ├── reports.html           # Analytics with Chart.js & CSV/PDF exports
    ├── customer-care.html     # Dedicated 24x7 AI Customer Care page
    └── settings.html          # Tariff configuration & admin profile
```

---

## 🗄 Database Configuration

By default, the system runs on SQLite (`smart_parking.db`), requiring **zero installation or setup**.

To switch to **MySQL**:
1. Set the following environment variables:
   ```bash
   export DB_TYPE=mysql
   export MYSQL_HOST=localhost
   export MYSQL_USER=root
   export MYSQL_PASSWORD=your_password
   export MYSQL_DATABASE=smart_parking
   ```
2. Import `schema.sql` into your MySQL server.

---

## 🧪 Testing

Run the automated test suite anytime:
```bash
venv/bin/python test_system.py
```

---

## 🍓 Raspberry Pi GPIO Hardware Integration

To operate a physical barrier gate using Raspberry Pi GPIO pins:
1. **Wiring**:
   - SG90 Servo Signal (Orange/Yellow) ➡️ Pin 12 (GPIO 18 - Hardware PWM)
   - SG90 Servo Power (Red) ➡️ Pin 2 or 4 (5V)
   - SG90 Servo Ground (Brown/Black) ➡️ Pin 6 (GND)
   - Optional Status LED ➡️ Pin 11 (GPIO 17) via 220Ω resistor
2. **Run Controller**:
   ```bash
   python3 hardware/rpi_gate_controller.py
   ```
   Whenever a QR pass is scanned from the phone camera or dashboard, the Raspberry Pi will automatically swing the servo arm 90° for 5 seconds and lower it back to 0°!

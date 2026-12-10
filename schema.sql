-- =====================================================
-- Smart Parking Management System Database Schema
-- Compatible with SQLite and MySQL
-- Stores: Bookings, Slots, Payments, QR Codes,
--         Ultrasonic Sensor Telemetry, and Gate Events
-- =====================================================

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE,
    phone VARCHAR(20),
    password VARCHAR(255) NOT NULL,
    role VARCHAR(30) DEFAULT 'User',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS parking_slots (
    slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_number VARCHAR(20) UNIQUE NOT NULL,
    slot_type VARCHAR(30) DEFAULT 'Standard',
    status VARCHAR(20) DEFAULT 'Available',
    distance_cm REAL DEFAULT 99.0,
    last_sensor_update DATETIME
);

CREATE TABLE IF NOT EXISTS bookings (
    booking_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    slot_id INTEGER,
    vehicle_number VARCHAR(30) NOT NULL,
    booking_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    entry_time DATETIME,
    exit_time DATETIME,
    amount DECIMAL(10,2),
    booking_status VARCHAR(30) DEFAULT 'Confirmed',
    FOREIGN KEY(user_id) REFERENCES users(id),
    FOREIGN KEY(slot_id) REFERENCES parking_slots(slot_id)
);

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER,
    amount DECIMAL(10,2),
    payment_method VARCHAR(50),
    payment_status VARCHAR(30) DEFAULT 'Success',
    payment_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS qr_codes (
    qr_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER,
    qr_path VARCHAR(255),
    qr_token VARCHAR(100),
    generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS parking_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER,
    action VARCHAR(100),
    action_time DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(booking_id) REFERENCES bookings(booking_id)
);

-- Real-time 4 Ultrasonic Sensor Readings History
CREATE TABLE IF NOT EXISTS sensor_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_number VARCHAR(20) NOT NULL,
    distance_cm REAL NOT NULL,
    status VARCHAR(20) NOT NULL,
    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Gate Barrier Hardware Logs (Entry & Exit Servos on Raspberry Pi)
CREATE TABLE IF NOT EXISTS gate_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    gate_type VARCHAR(20) NOT NULL, -- 'ENTRY' or 'EXIT'
    booking_id INTEGER,
    vehicle_number VARCHAR(30),
    action VARCHAR(50) NOT NULL,    -- 'OPEN' or 'CLOSE'
    method VARCHAR(50) DEFAULT 'USB_CAMERA_QR', -- 'USB_CAMERA_QR', 'MANUAL_WEB', 'EXIT_KIOSK'
    triggered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(booking_id) REFERENCES bookings(booking_id)
);

CREATE TABLE IF NOT EXISTS system_settings (
    setting_key VARCHAR(100) PRIMARY KEY,
    setting_value TEXT
);
-- =====================================================
-- ParkSphere Dual QR Pass System
-- =====================================================

CREATE TABLE IF NOT EXISTS booking_passes (
    pass_id INTEGER PRIMARY KEY AUTOINCREMENT,
    booking_id INTEGER NOT NULL,
    pass_type TEXT NOT NULL
        CHECK (pass_type IN ('ENTRY', 'EXIT')),
    qr_token TEXT NOT NULL UNIQUE,
    qr_path TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    used_at DATETIME,
    revoked_at DATETIME,
    UNIQUE (booking_id, pass_type),
    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- Booking lifecycle tracking

CREATE TABLE IF NOT EXISTS booking_lifecycle (
    booking_id INTEGER PRIMARY KEY,
    booking_type TEXT NOT NULL DEFAULT 'NORMAL'
        CHECK (booking_type IN ('NORMAL', 'PREBOOKING')),
    actual_entry_at DATETIME,
    parked_at DATETIME,
    vacated_at DATETIME,
    exit_authorized_at DATETIME,
    actual_exit_at DATETIME,
    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);


-- =====================================================
-- PARKSPHERE - COMPLETE DATABASE SCHEMA
-- Database Engine: SQLite
-- Hardware: Raspberry Pi 3B
-- =====================================================

PRAGMA foreign_keys = ON;

-- =====================================================
-- 1. USER AND ADMINISTRATOR ACCOUNTS
-- =====================================================

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE,
    phone VARCHAR(20),
    password VARCHAR(255) NOT NULL,
    role VARCHAR(30) DEFAULT 'User'
        CHECK (role IN ('User', 'Admin')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Account security information

CREATE TABLE IF NOT EXISTS account_security (
    user_id INTEGER PRIMARY KEY,
    session_version INTEGER NOT NULL DEFAULT 1,
    password_changed_at DATETIME,
    last_login_at DATETIME,
    is_active INTEGER NOT NULL DEFAULT 1
        CHECK (is_active IN (0, 1)),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- =====================================================
-- 2. PARKING SLOTS
-- =====================================================

CREATE TABLE IF NOT EXISTS parking_slots (
    slot_id INTEGER PRIMARY KEY AUTOINCREMENT,
    slot_number VARCHAR(20) UNIQUE NOT NULL,
    slot_type VARCHAR(30) DEFAULT 'Standard',
    status VARCHAR(20) DEFAULT 'Available',
    distance_cm REAL DEFAULT NULL,
    last_sensor_update DATETIME
);

-- Separate physical sensor state from booking status

CREATE TABLE IF NOT EXISTS slot_sensor_state (
    slot_id INTEGER PRIMARY KEY,
    physical_status TEXT NOT NULL DEFAULT 'Unknown'
        CHECK (
            physical_status IN (
                'Available',
                'Occupied',
                'Unknown'
            )
        ),
    distance_cm REAL,
    last_update DATETIME,
    source TEXT NOT NULL DEFAULT 'SIMULATION'
        CHECK (
            source IN (
                'SIMULATION',
                'RASPBERRY_PI'
            )
        ),
    FOREIGN KEY (slot_id)
        REFERENCES parking_slots(slot_id)
);

-- =====================================================
-- 3. PARKING BOOKINGS
-- =====================================================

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
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (slot_id) REFERENCES parking_slots(slot_id)
);

-- Additional reservation information

CREATE TABLE IF NOT EXISTS booking_details (
    booking_id INTEGER PRIMARY KEY,

    vehicle_type TEXT NOT NULL DEFAULT 'Standard',

    scheduled_entry_at DATETIME,

    scheduled_exit_at DATETIME,

    duration_hours INTEGER
        CHECK (
            duration_hours IS NULL
            OR duration_hours BETWEEN 1 AND 24
        ),

    hourly_rate DECIMAL(10,2)
        CHECK (
            hourly_rate IS NULL
            OR hourly_rate >= 0
        ),

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 4. BOOKING LIFECYCLE
-- =====================================================

CREATE TABLE IF NOT EXISTS booking_lifecycle (
    booking_id INTEGER PRIMARY KEY,

    booking_type TEXT NOT NULL DEFAULT 'NORMAL'
        CHECK (
            booking_type IN (
                'NORMAL',
                'PREBOOKING'
            )
        ),

    actual_entry_at DATETIME,

    parked_at DATETIME,

    vacated_at DATETIME,

    exit_authorized_at DATETIME,

    actual_exit_at DATETIME,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 5. PAYMENTS
-- Academic prototype - demonstration payments
-- =====================================================

CREATE TABLE IF NOT EXISTS payments (
    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,

    booking_id INTEGER,

    amount DECIMAL(10,2)
        CHECK (amount >= 0),

    payment_method VARCHAR(50),

    payment_status VARCHAR(30) DEFAULT 'Success',

    payment_time DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- Prevent duplicate payment submissions

CREATE TABLE IF NOT EXISTS payment_requests (
    request_id TEXT PRIMARY KEY,

    booking_id INTEGER NOT NULL,

    user_id INTEGER NOT NULL,

    payment_id INTEGER UNIQUE,

    payment_type TEXT NOT NULL
        CHECK (
            payment_type IN (
                'INITIAL',
                'EXIT'
            )
        ),

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id),

    FOREIGN KEY (user_id)
        REFERENCES users(id),

    FOREIGN KEY (payment_id)
        REFERENCES payments(payment_id)
);

-- =====================================================
-- 6. LEGACY QR CODES
-- Retained for existing database compatibility.
-- New verification uses booking_passes only.
-- =====================================================

CREATE TABLE IF NOT EXISTS qr_codes (
    qr_id INTEGER PRIMARY KEY AUTOINCREMENT,

    booking_id INTEGER,

    qr_path VARCHAR(255),

    qr_token VARCHAR(100),

    generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 7. INDEPENDENT ENTRY AND EXIT QR PASSES
-- =====================================================

CREATE TABLE IF NOT EXISTS booking_passes (
    pass_id INTEGER PRIMARY KEY AUTOINCREMENT,

    booking_id INTEGER NOT NULL,

    pass_type TEXT NOT NULL
        CHECK (
            pass_type IN (
                'ENTRY',
                'EXIT'
            )
        ),

    qr_token TEXT NOT NULL UNIQUE,

    qr_path TEXT NOT NULL,

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    used_at DATETIME,

    revoked_at DATETIME,

    UNIQUE (booking_id, pass_type),

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 8. PARKING HISTORY
-- =====================================================

CREATE TABLE IF NOT EXISTS parking_history (
    history_id INTEGER PRIMARY KEY AUTOINCREMENT,

    booking_id INTEGER,

    action VARCHAR(100),

    action_time DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 9. RASPBERRY PI SENSOR TELEMETRY
-- =====================================================

CREATE TABLE IF NOT EXISTS sensor_telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,

    slot_number VARCHAR(20) NOT NULL,

    distance_cm REAL NOT NULL,

    status VARCHAR(20) NOT NULL,

    recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- =====================================================
-- 10. GATE EVENT HISTORY
-- =====================================================

CREATE TABLE IF NOT EXISTS gate_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,

    gate_type VARCHAR(20) NOT NULL,

    booking_id INTEGER,

    vehicle_number VARCHAR(30),

    action VARCHAR(50) NOT NULL,

    method VARCHAR(50) DEFAULT 'USB_CAMERA_QR',

    triggered_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (booking_id)
        REFERENCES bookings(booking_id)
);

-- =====================================================
-- 11. SYSTEM SETTINGS
-- =====================================================

CREATE TABLE IF NOT EXISTS system_settings (
    setting_key VARCHAR(100) PRIMARY KEY,

    setting_value TEXT
);

-- =====================================================
-- 12. PARKSPHERE SITE SHARING
-- Vacant land proposals and existing parking stations
-- =====================================================

CREATE TABLE IF NOT EXISTS site_requests (

    request_id INTEGER PRIMARY KEY AUTOINCREMENT,

    user_id INTEGER NOT NULL,

    request_type TEXT NOT NULL
        CHECK (
            request_type IN (
                'LAND_LEASE',
                'EXISTING_STATION'
            )
        ),

    property_name VARCHAR(150) NOT NULL,

    owner_name VARCHAR(100),

    contact_phone VARCHAR(20),

    contact_email VARCHAR(100),

    address TEXT NOT NULL,

    city VARCHAR(100) NOT NULL,

    state VARCHAR(100),

    pincode VARCHAR(10),

    latitude REAL
        CHECK (
            latitude IS NULL
            OR latitude BETWEEN -90 AND 90
        ),

    longitude REAL
        CHECK (
            longitude IS NULL
            OR longitude BETWEEN -180 AND 180
        ),

    land_area REAL
        CHECK (
            land_area IS NULL
            OR land_area > 0
        ),

    land_area_unit TEXT DEFAULT 'SQ_FT',

    lease_duration_years INTEGER DEFAULT 1
        CHECK (
            lease_duration_years IS NULL
            OR lease_duration_years >= 1
        ),

    expected_annual_rent DECIMAL(12,2)
        CHECK (
            expected_annual_rent IS NULL
            OR expected_annual_rent >= 0
        ),

    parking_capacity INTEGER
        CHECK (
            parking_capacity IS NULL
            OR parking_capacity > 0
        ),

    hourly_rate DECIMAL(10,2)
        CHECK (
            hourly_rate IS NULL
            OR hourly_rate >= 0
        ),

    operating_hours VARCHAR(100),

    description TEXT,

    status TEXT NOT NULL DEFAULT 'PENDING'
        CHECK (
            status IN (
                'PENDING',
                'APPROVED',
                'REJECTED',
                'WITHDRAWN'
            )
        ),

    is_operational INTEGER NOT NULL DEFAULT 0
        CHECK (
            is_operational IN (0, 1)
        ),

    admin_remarks TEXT,

    reviewed_by INTEGER,

    reviewed_at DATETIME,

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        (latitude IS NULL AND longitude IS NULL)
        OR
        (latitude IS NOT NULL AND longitude IS NOT NULL)
    ),

    CHECK (
        is_operational = 0
        OR (
            request_type = 'EXISTING_STATION'
            AND status = 'APPROVED'
        )
    ),

    FOREIGN KEY (user_id)
        REFERENCES users(id),

    FOREIGN KEY (reviewed_by)
        REFERENCES users(id)
);

-- =====================================================
-- 13. SITE REQUEST REVIEW HISTORY
-- =====================================================

CREATE TABLE IF NOT EXISTS site_request_history (

    history_id INTEGER PRIMARY KEY AUTOINCREMENT,

    request_id INTEGER NOT NULL,

    actor_id INTEGER NOT NULL,

    action TEXT NOT NULL,

    previous_status TEXT,

    new_status TEXT,

    remarks TEXT,

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (request_id)
        REFERENCES site_requests(request_id),

    FOREIGN KEY (actor_id)
        REFERENCES users(id)
);

-- =====================================================
-- 14. PROTOTYPE STATION INFORMATION
-- =====================================================

CREATE TABLE IF NOT EXISTS prototype_station (

    station_id INTEGER PRIMARY KEY
        CHECK (station_id = 1),

    name VARCHAR(150) NOT NULL,

    address TEXT,

    city VARCHAR(100),

    state VARCHAR(100),

    pincode VARCHAR(10),

    latitude REAL
        CHECK (
            latitude IS NULL
            OR latitude BETWEEN -90 AND 90
        ),

    longitude REAL
        CHECK (
            longitude IS NULL
            OR longitude BETWEEN -180 AND 180
        ),

    operating_hours VARCHAR(100),

    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    CHECK (
        (latitude IS NULL AND longitude IS NULL)
        OR
        (latitude IS NOT NULL AND longitude IS NOT NULL)
    )
);

-- =====================================================
-- 15. ADMINISTRATOR AUDIT LOG
-- Never store passwords, QR tokens or secret keys here.
-- =====================================================

CREATE TABLE IF NOT EXISTS admin_audit_logs (

    log_id INTEGER PRIMARY KEY AUTOINCREMENT,

    admin_id INTEGER NOT NULL,

    action VARCHAR(100) NOT NULL,

    target_type VARCHAR(50),

    target_id INTEGER,

    details TEXT,

    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (admin_id)
        REFERENCES users(id)
);

-- =====================================================
-- 16. DATABASE INDEXES
-- Improve performance on Raspberry Pi 3B
-- =====================================================

CREATE INDEX IF NOT EXISTS idx_bookings_user
ON bookings(user_id);

CREATE INDEX IF NOT EXISTS idx_bookings_slot
ON bookings(slot_id);

CREATE INDEX IF NOT EXISTS idx_bookings_status
ON bookings(booking_status);

CREATE INDEX IF NOT EXISTS idx_bookings_user_status
ON bookings(user_id, booking_status);

CREATE INDEX IF NOT EXISTS idx_payments_booking
ON payments(booking_id);

CREATE INDEX IF NOT EXISTS idx_payments_status_time
ON payments(payment_status, payment_time);

CREATE INDEX IF NOT EXISTS idx_parking_history_booking
ON parking_history(booking_id);

CREATE INDEX IF NOT EXISTS idx_sensor_slot_time
ON sensor_telemetry(slot_number, recorded_at);

CREATE INDEX IF NOT EXISTS idx_gate_events_booking
ON gate_events(booking_id);

CREATE INDEX IF NOT EXISTS idx_site_requests_user
ON site_requests(user_id);

CREATE INDEX IF NOT EXISTS idx_site_requests_status
ON site_requests(status);

CREATE INDEX IF NOT EXISTS idx_site_requests_type
ON site_requests(request_type);

CREATE INDEX IF NOT EXISTS idx_site_requests_city
ON site_requests(city);

CREATE INDEX IF NOT EXISTS idx_site_history_request
ON site_request_history(request_id);

CREATE INDEX IF NOT EXISTS idx_admin_audit_admin
ON admin_audit_logs(admin_id);

-- =====================================================
-- 17. APPROVED PARKING STATION DIRECTORY
-- Excludes private owner and applicant information
-- =====================================================

CREATE VIEW IF NOT EXISTS approved_parking_stations AS

SELECT
    request_id,
    request_type,
    property_name,
    address,
    city,
    state,
    pincode,
    latitude,
    longitude,
    parking_capacity,
    hourly_rate,
    operating_hours,
    status,
    is_operational

FROM site_requests

WHERE request_type = 'EXISTING_STATION'
    AND status = 'APPROVED'
    AND is_operational = 1;

-- =====================================================
-- 18. DEFAULT SYSTEM SETTINGS
-- Existing administrator settings are preserved.
-- =====================================================

INSERT OR IGNORE INTO system_settings
(setting_key, setting_value)
VALUES
    ('hourly_rate', '30'),
    ('opening_time', '00:00'),
    ('closing_time', '23:59'),
    ('sensor_threshold_cm', '5'),
    ('sensor_interval_seconds', '2'),
    ('hardware_offline_timeout', '10'),
    ('entry_authorization_seconds', '5'),
    ('exit_authorization_seconds', '60'),
    ('platform_fee_percent', '0'),
    ('site_sharing_enabled', 'true'),
    ('payment_mode', 'DEMO'),
    ('timezone', 'Asia/Kolkata');

-- =====================================================
-- 19. DEFAULT PROTOTYPE STATION
-- Actual location will be configured by administrator.
-- =====================================================

INSERT OR IGNORE INTO prototype_station (
    station_id,
    name
)
VALUES (
    1,
    'ParkSphere Smart Parking Station'
);

-- =====================================================
-- END OF PARKSPHERE DATABASE SCHEMA
-- =====================================================

-- Virtual wallet: integer paise, one welcome grant per account.
CREATE TABLE IF NOT EXISTS user_wallets (
 user_id INTEGER PRIMARY KEY REFERENCES users(id),
 balance_paise INTEGER NOT NULL CHECK(balance_paise >= 0),
 created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS wallet_debits (
 payment_id INTEGER PRIMARY KEY REFERENCES payments(payment_id),
 user_id INTEGER NOT NULL REFERENCES user_wallets(user_id),
 amount_paise INTEGER NOT NULL CHECK(amount_paise > 0)
);

CREATE TABLE IF NOT EXISTS password_resets (email TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),digest TEXT NOT NULL,created_at INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0);

-- One-time physical prototype gate commands and controller acknowledgements.
CREATE TABLE IF NOT EXISTS prototype_gate_cycles (
    cycle_id TEXT PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(booking_id),
    pass_type TEXT NOT NULL CHECK(pass_type IN ('ENTRY','EXIT')),
    state TEXT NOT NULL DEFAULT 'PENDING' CHECK(state IN ('PENDING','COMPLETE','FAILED')),
    created_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(booking_id,pass_type)
);

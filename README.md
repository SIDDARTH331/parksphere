# Start here: Raspberry Pi deployment

For the complete power-on/LAN release, follow [START_HERE.md](START_HERE.md). On the Pi, run `bash install_pi.sh` once; after installation the web server and physical controller run as a boot service. On a Mac, use the Pi's LAN URL for real hardware monitoring. The Mac-only simulation is a separate optional development mode.


# ParkSphere – Smart Parking Management System

## About Our Project

ParkSphere is a smart parking management system which we are developing to solve the parking problems faced by people, mainly in busy and high-traffic areas.

Nowadays, finding a parking space itself has become a difficult task. People spend a lot of time searching for parking, which also leads to unnecessary fuel consumption and traffic congestion.

Our main idea is to provide a common platform where people can find parking spaces, check their availability, book a slot in advance and complete the parking process without unnecessary waiting.

We are also thinking beyond a single parking station by connecting existing parking stations and making use of vacant lands in busy areas.

---

## Objectives

- Reduce the time required to find parking spaces.
- Provide live parking slot availability.
- Allow users to book parking slots in advance.
- Reduce unnecessary traffic congestion.
- Provide QR-based entry and exit verification.
- Make parking management easier for station owners.
- Make better use of vacant lands in busy areas.
- Develop a system which can work without continuous internet connectivity.

---

## Main Features

### 1. Separate Admin and User Portals

We have designed two different portals because the information required by the administrator and the user is completely different.

The administrator can access:

- Overall parking station information.
- Parking slot availability and occupancy.
- Total earnings and payment records.
- Booking and parking history.
- QR verification.
- Parking station registration requests.
- Land lease proposals.
- System settings.
- Administrator assistant.

The user can access:

- Available parking stations.
- Normal booking and advance booking.
- Personal booking history.
- Payment information.
- Entry and exit QR passes.
- Parking charges.
- Site sharing requests.
- User assistant.

Users can only access their own personal booking and payment information.

Administrator credentials are privately configured during installation and are not stored directly in the source code.

---

### 2. Live Parking Slot Monitoring

For our prototype, we are considering four parking slots:

- A1
- A2
- A3
- A4

The planned hardware system uses ultrasonic sensors to identify whether a vehicle is present in a particular parking slot.

The detection threshold is set to 5 cm for our prototype.

The parking information is updated through the Raspberry Pi backend so that changes can be reflected in the web application.

The software testing version uses simulated readings. Hardware mode uses the four GPIO sensors; actual readings and wiring still need to be verified on the Raspberry Pi.

---

### 3. Normal Parking Booking

If a person wants to park their vehicle without making an advance reservation, they can select an available slot and complete the initial demonstration payment.

After payment, an entry QR code will be generated.

The QR code is verified before providing entry authorization.

Once the vehicle has entered and occupied the parking slot, the system maintains its parking information.

When the vehicle leaves the parking slot, the system checks the parking duration and calculates any remaining charges.

After completing the required payment, the user can download the exit QR code.

---

### 4. Advance Parking Booking

Suppose a person is planning to visit a shopping complex or any busy area after a few hours.

Instead of searching for parking after reaching that particular location, the person can book a parking slot in advance.

After completing the advance payment, the user can download two separate QR codes:

- Entry QR code
- Exit QR code

The exit QR code can only be authorized after the vehicle has entered, occupied the parking slot and subsequently vacated it.

If the parking duration exceeds the prepaid duration, the additional amount must be paid before exit authorization.

---

### 5. Single Camera for Entry and Exit Verification

Instead of using two different cameras for entry and exit, we are planning to use a single mobile phone camera through the IP Webcam application.

The same camera can scan both entry and exit QR codes.

The backend identifies the type of QR code and checks whether the particular booking is eligible for entry or exit.

Each QR pass contains a unique randomly generated token which is verified using the database.

The QR passes are designed for single-use verification.

For our software demonstration:

- Entry authorization duration: 5 seconds.
- Exit authorization duration: 60 seconds.

These are software authorization windows. Physical barrier operation and safe vehicle passage detection require separate hardware testing.

---

### 6. Payment System

For now, we are using a demonstration payment system because the main purpose of our project is to demonstrate the complete parking management process.

The system maintains:

- Initial parking payment.
- Advance booking payment.
- Additional parking charges.
- Exit payment.
- Individual payment history.
- Overall demonstration revenue.

No actual money is transferred through the current application.

Real payment gateway integration can be considered in the future.

---

### 7. ParkSphere Assistant

We have added an assistant to make the application easier to use.

Instead of searching through different pages, users can directly ask questions regarding parking availability, booking information, parking charges and QR passes.

The administrator assistant provides information related to the overall parking station, revenue and site sharing requests.

The user assistant is restricted to the information that the particular user is authorized to access.

Currently, the assistant uses locally available application and database information. It does not depend on an external AI service.

---

## One More Important Feature – Site Sharing

While developing this project, we came across one more possibility which can help both the public and landowners.

Suppose a person owns an empty site in a busy area where there is a high demand for parking.

The site owner may not be using that particular land for any purpose, or they may be waiting for its value to increase.

Instead of keeping the land empty, they can submit a request to provide their site for parking purposes on the basis of a yearly lease agreement.

From this:

- The site owner can earn some money through leasing the land.
- The public can get more parking spaces.
- ParkSphere can earn a platform fee in the future.
- Vacant lands can be utilized more efficiently.
- Parking availability can be improved in high-traffic areas.

For now, we have included a site sharing request feature in our web application.

The interested person can provide:

- Property name.
- Property address.
- City and location.
- GPS coordinates.
- Land area.
- Proposed yearly rent.
- Expected lease duration.
- Other required property information.

The submitted request will be reviewed by the administrator.

Approval of a request does not mean that the vacant land has already been converted into an operational parking station.

Actual agreements, land verification, development and financial arrangements are part of our future implementation.

---

## Existing Parking Station Registration

There are already many parking stations available in different areas, but people may not know their exact location or availability.

We are thinking of bringing such parking stations onto our platform instead of constructing new parking stations everywhere.

Existing parking station owners can submit their station details, including:

- Parking station name.
- Address and GPS location.
- Parking capacity.
- Hourly parking charges.
- Operating hours.

After administrator review and operational confirmation, the station can be listed on our platform.

This will help users find parking stations more easily.

Currently, online slot booking is intended for our prototype station. Partner station booking and live availability integration are future developments.

---

## Future Upgradations

We are considering the following features for the further development of ParkSphere.

### Collaboration with Bike Sharing Companies

Suppose a person is travelling by car to a highly congested area.

They can park their car at a ParkSphere station and take a bicycle or shared bike to reach their destination.

This can reduce the number of cars entering busy areas and provide another transportation option for users.

### Solar Powered Parking Stations

We are planning to make our parking stations more environmentally friendly by utilizing solar energy wherever possible.

The required additional electricity can be obtained from the existing electricity supply.

The main objective is to reduce dependency on conventional electricity and make the parking stations more sustainable.

### Expansion to Multiple Locations

Instead of limiting our project to a single parking station, we want to expand it by collaborating with:

- Existing parking station owners.
- Private landowners.
- Shopping complexes.
- Commercial buildings.
- Educational institutions.
- Bike sharing companies.

### Other Future Improvements

- Actual online payment gateway integration.
- Multiple parking station management.
- Live availability of partner parking stations.
- Navigation to nearby parking stations.
- Dedicated mobile application.
- Automated lease management.
- Platform fee and revenue sharing.
- Solar energy monitoring.
- Improved hardware reliability and safety.

---

## Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web application and API development |
| Waitress | Web server |
| SQLite | Database management |
| HTML | Web page structure |
| CSS | Web application design |
| JavaScript | Interactive features and live updates |
| Werkzeug | Password hashing |
| OpenCV | Camera image processing |
| Pyzbar | QR code scanning |
| QRCode | QR code generation |
| Raspberry Pi 3B | Planned hardware controller |
| IP Webcam | Mobile phone camera integration |

We are not using ESP32 or Arduino in our current project architecture.

---

## Prototype Hardware

Our planned hardware consists of:

- Raspberry Pi 3B.
- Four HC-SR04 ultrasonic sensors.
- Two servo motors for the miniature barrier model.
- One mobile phone with IP Webcam.
- Suitable power supply and supporting components.

The Raspberry Pi is intended to manage sensor information, QR verification and communication with the web application.

Physical hardware integration must be tested separately under laboratory supervision.

Default simulation does not activate any GPIO outputs. Hardware mode activates the assigned pins only on Raspberry Pi. Refer to HARDWARE_GUIDE.md for wiring and testing.

---

## System Architecture

The main system consists of the following components:

    User / Administrator
             |
       Web Application
             |
       Flask Backend
             |
       SQLite Database
             |
    Raspberry Pi Controller
             |
    Sensors and QR Camera

The Raspberry Pi is intended to act as the main controller and local server for our prototype.

Our plan is to connect the Raspberry Pi and other devices through the same local network.

For initial testing, the application runs only on localhost.

For trusted local network testing, start with bash run.sh --lan. For Raspberry Pi hardware mode use bash run.sh --hardware --lan after setup.

---

## Project Structure

    parksphere/
    |
    |-- app.py
    |-- config.py
    |-- database.py
    |-- models.py
    |-- schema.sql
    |-- seed_data.py
    |
    |-- requirements.txt
    |-- requirements-pi.txt
    |
    |-- setup.sh
    |-- run.sh
    |-- doctor.sh
    |
    |-- .env.example
    |-- .gitignore
    |-- simulation_sensors.json
    |-- README.md
    |
    |-- raspberry_pi/
    |   |-- rpi_full_system.py
    |
    |-- static/
    |   |-- css/
    |   |   |-- style.css
    |   |-- js/
    |       |-- script.js
    |
    |-- templates/
        |-- index.html
        |-- login.html
        |-- register.html
        |-- logout.html
        |-- home.html
        |-- dashboard.html
        |-- parking.html
        |-- slotbooking.html
        |-- payment.html
        |-- qr.html
        |-- exit.html
        |-- history.html
        |-- reports.html
        |-- scan.html
        |-- customer-care.html
        |-- settings.html
        |-- find_parking.html
        |-- list_space.html
        |-- my_requests.html
        |-- admin_requests.html

---

## Installation and Setup

We have created an automatic setup script to reduce the number of commands required for installing and running the project.

The setup script is intended to support macOS and Raspberry Pi OS.

### First-Time Installation

Open the terminal inside the project directory and run:

    bash setup.sh

This script handles:

- Required dependency installation.
- Python virtual environment creation.
- Private security configuration.
- Database backup and initialization.
- Private administrator account creation.
- Basic software checks.

Internet connectivity is required during the initial installation.

### Starting ParkSphere

After completing the setup, run:

    bash run.sh

The application can be accessed at:

    http://127.0.0.1:5001

The startup script launches the web application and the selected controller together. On the Mac use bash run.sh --lan for LAN simulation. On the Raspberry Pi run bash setup.sh --hardware, then bash run.sh --hardware --lan. See HARDWARE_GUIDE.md for the one-time headless startup setup.

### Stopping ParkSphere

Press Ctrl+C in the terminal.

### Checking for Problems

If there is any problem with the application, run:

    bash doctor.sh

The diagnostic script checks the required files, dependencies, database structure and application configuration.

It also checks whether the local web server is responding.

---

## Database

We are using SQLite because it is lightweight and does not require a separate database server.

The database maintains information regarding:

- User and administrator accounts.
- Parking slots.
- Bookings.
- Payments.
- Entry and exit QR passes.
- Sensor readings.
- Parking history.
- Site sharing requests.
- Parking station registration.
- Administrator activities.
- System settings.

The software testing version uses a separate database so that existing project records are not unnecessarily affected during testing.

---

## Security and Privacy

We have taken the following measures while developing the updated application:

- Password hashing instead of storing plaintext passwords.
- Separate administrator and user permissions.
- Private administrator account creation.
- Unique QR verification tokens.
- Hardware API authentication.
- Private QR image storage.
- Environment-based security keys.
- Database backups.
- Restricted access to personal booking information.

Actual passwords, secret keys, private databases and generated QR passes should not be uploaded to GitHub.

Security testing is still required before deploying the application for public use.

---

## Current Project Status

ParkSphere is currently being developed as an academic working prototype.

The web application, booking system, QR verification, database, site sharing features and automatic setup scripts have been prepared.

We are currently focusing on:

- Complete software integration testing.
- Testing the application on macOS.
- Raspberry Pi compatibility.
- IP Webcam connectivity.
- Local network communication.
- Physical sensor integration.
- Miniature barrier integration.
- Improving the overall user experience.

The current version supports software simulation and an opt-in Raspberry Pi physical prototype mode. Payments remain demonstration-only. Physical device testing is still required.

---

## Conclusion

Our main objective is not just to develop a parking slot booking application.

We want to develop a common platform which can connect parking users, parking station owners and people who have vacant lands in busy areas.

By combining smart parking, site sharing, existing parking station registration, renewable energy and alternative transportation facilities, we believe that ParkSphere can contribute towards reducing parking problems and improving the utilization of available spaces.

For now, we are implementing and testing these ideas through our academic prototype, and we are planning to improve the system further based on the results obtained.

---

Developed as part of our engineering project.

ParkSphere – Making better use of available parking spaces.

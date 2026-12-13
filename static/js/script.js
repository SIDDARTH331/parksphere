
// ===========================================================
// PARKSPHERE - CORE JAVASCRIPT
// Raspberry Pi | Offline Compatible | Role-Based Application
// ===========================================================

"use strict";

(function () {

    // Prevent duplicate initialization

    if (window.ParkSphere) return;

    const CONFIG = Object.freeze({

        REFRESH_INTERVAL: 2000,

        REQUEST_TIMEOUT: 10000,

        CHAT_TIMEOUT: 15000,

        TIMEZONE: "Asia/Kolkata",

        SENSOR_THRESHOLD_CM: 5,

        HARDWARE_OFFLINE_TIMEOUT: 10000

    });

    let clockTimer = null;
    let slotTimer = null;
    let slotRequestRunning = false;
    let chatRequestRunning = false;

    // =======================================================
    // COMMON UTILITIES
    // =======================================================

    function getElement(id) {

        return document.getElementById(id);

    }

    function getCsrfToken() {

        const meta = document.querySelector(
            'meta[name="csrf-token"]'
        );

        return meta ? meta.content : "";

    }

    function formatCurrency(amount) {

        const value = Number(amount);

        if (!Number.isFinite(value)) return "—";

        return new Intl.NumberFormat("en-IN", {

            style: "currency",

            currency: "INR",

            maximumFractionDigits: 2

        }).format(value);

    }

    function escapeHtml(value) {

        const element = document.createElement("div");

        element.textContent = String(value ?? "");

        return element.innerHTML;

    }

    // =======================================================
    // CENTRAL API REQUEST HANDLER
    // =======================================================

    async function apiRequest(url, options = {}) {

        const target = new URL(
            url,
            window.location.origin
        );

        if (target.origin !== window.location.origin) {

            throw new Error(
                "External API requests are not permitted."
            );

        }

        const controller = new AbortController();

        const timeout = setTimeout(

            () => controller.abort(),

            options.timeout || CONFIG.REQUEST_TIMEOUT

        );

        const headers = new Headers(
            options.headers || {}
        );

        headers.set("Accept", "application/json");

        const method = (
            options.method || "GET"
        ).toUpperCase();

        const csrfToken = getCsrfToken();

        if (
            csrfToken &&
            !["GET", "HEAD", "OPTIONS"].includes(method)
        ) {

            headers.set("X-CSRF-Token", csrfToken);

        }

        let body = options.body;

        if (
            body !== undefined &&
            body !== null &&
            typeof body === "object" &&
            !(body instanceof FormData)
        ) {

            headers.set(
                "Content-Type",
                "application/json"
            );

            body = JSON.stringify(body);

        }

        try {

            const response = await fetch(target.href, {

                method: method,

                headers: headers,

                body: body,

                credentials: "same-origin",

                cache: "no-store",

                signal: controller.signal

            });

            if (response.status === 401) {

                window.location.replace("/login");

                throw new Error(
                    "Your session has expired."
                );

            }

            if (response.status === 403) {

                throw new Error(
                    "You do not have permission for this action."
                );

            }

            const contentType =
                response.headers.get("content-type") || "";

            if (!contentType.includes("application/json")) {

                throw new Error(
                    "Unexpected response from the server."
                );

            }

            const data = await response.json();

            if (!response.ok || data?.success === false) {

                throw new Error(

                    data?.error ||

                    data?.message ||

                    "The request could not be completed."

                );

            }

            return data;

        } catch (error) {

            if (error.name === "AbortError") {

                throw new Error(
                    "Server response timed out."
                );

            }

            throw error;

        } finally {

            clearTimeout(timeout);

        }

    }

    // =======================================================
    // CLOCK - INDIAN STANDARD TIME
    // =======================================================

    function showCurrentDateTime() {

        if (clockTimer !== null) return;

        const clockElements = document.querySelectorAll(
            ".currentTime, #currentTime"
        );

        if (!clockElements.length) return;

        function updateTime() {

            const formatted =
                new Date().toLocaleString("en-IN", {

                    timeZone: CONFIG.TIMEZONE,

                    weekday: "short",

                    year: "numeric",

                    month: "short",

                    day: "numeric",

                    hour: "2-digit",

                    minute: "2-digit",

                    second: "2-digit",

                    hour12: true

                });

            clockElements.forEach(element => {

                element.textContent = formatted;

            });

        }

        updateTime();

        clockTimer = setInterval(updateTime, 1000);

    }

    // =======================================================
    // PROFILE DROPDOWN
    // =======================================================

    function toggleProfile() {

        const profile = getElement("profileDropdown");
        const button = getElement("profileButton");

        if (!profile) return;

        const open =
            window.getComputedStyle(profile).display === "block";

        profile.style.display = open ? "none" : "block";

        if (button) {

            button.setAttribute(
                "aria-expanded",
                String(!open)
            );

        }

    }

    function closeProfile() {

        const profile = getElement("profileDropdown");
        const button = getElement("profileButton");

        if (profile) {

            profile.style.display = "none";

        }

        if (button) {

            button.setAttribute("aria-expanded", "false");

        }

    }

    // =======================================================
    // MOBILE SIDEBAR
    // =======================================================

    function toggleSidebar() {

        const sidebar = getElement("sidebar");
        const button = getElement("menuButton");

        if (!sidebar) return;

        const open = sidebar.classList.toggle(
            "mobile-open"
        );

        if (button) {

            button.setAttribute(
                "aria-expanded",
                String(open)
            );

        }

    }

    function closeSidebar() {

        const sidebar = getElement("sidebar");
        const button = getElement("menuButton");

        if (sidebar) {

            sidebar.classList.remove("mobile-open");

        }

        if (button) {

            button.setAttribute("aria-expanded", "false");

        }

    }

    function setupNavigation() {

        const profileButton = getElement("profileButton");
        const menuButton = getElement("menuButton");
        const sidebar = getElement("sidebar");

        if (
            profileButton &&
            !profileButton.hasAttribute("onclick")
        ) {

            profileButton.addEventListener(
                "click",
                toggleProfile
            );

        }

        if (
            menuButton &&
            !menuButton.hasAttribute("onclick")
        ) {

            menuButton.addEventListener(
                "click",
                toggleSidebar
            );

        }

        document.addEventListener("click", event => {

            if (!(event.target instanceof Element)) return;

            if (!event.target.closest(".profile-container")) {

                closeProfile();

            }

            if (
                sidebar &&
                !sidebar.contains(event.target) &&
                (!menuButton || !menuButton.contains(event.target))
            ) {

                closeSidebar();

            }

        });

        document.addEventListener("keydown", event => {

            if (event.key === "Escape") {

                closeProfile();

                closeSidebar();

            }

        });

    }

    // =======================================================
    // COUNTER ANIMATIONS
    // =======================================================

    function animateCounters() {

        const reducedMotion = window.matchMedia(
            "(prefers-reduced-motion: reduce)"
        ).matches;

        if (reducedMotion) return;

        const counters = document.querySelectorAll(
            ".counter:not([data-live-value])"
        );

        counters.forEach(counter => {

            if (counter.dataset.animated === "true") return;

            const original = counter.textContent.trim();

            const numeric = original.replace(
                /[^0-9.-]/g,
                ""
            );

            if (!numeric) return;

            const target = Number(numeric);

            if (!Number.isFinite(target)) return;

            const prefix = original.includes("₹") ? "₹" : "";
            const suffix = original.includes("%") ? "%" : "";

            const decimals = numeric.includes(".")
                ? Math.min(numeric.split(".")[1].length, 2)
                : 0;

            counter.dataset.animated = "true";

            const duration = 600;
            const startTime = performance.now();

            function update(timestamp) {

                const progress = Math.min(
                    (timestamp - startTime) / duration,
                    1
                );

                const current = target * progress;

                counter.textContent =

                    prefix +

                    current.toLocaleString("en-IN", {

                        minimumFractionDigits: decimals,

                        maximumFractionDigits: decimals

                    }) +

                    suffix;

                if (progress < 1) {

                    requestAnimationFrame(update);

                } else {

                    counter.textContent = original;

                }

            }

            requestAnimationFrame(update);

        });

    }

    // =======================================================
    // LIVE PARKING SLOT STATUS
    // =======================================================

    function normalizeStatus(status) {

        const value = String(
            status || ""
        ).trim().toLowerCase();

        const statuses = {

            available: "Available",

            occupied: "Occupied",

            reserved: "Reserved",

            offline: "Offline",

            unknown: "Unknown"

        };

        return statuses[value] || "Unknown";

    }

    function getSensorStatus(slot) {

        if (
            !slot ||
            !slot.last_sensor_update
        ) {

            return "Unknown";

        }

        // Backend should provide ISO timestamps
        // with an explicit timezone.

        const timestamp = String(
            slot.last_sensor_update
        );

        if (
            !/(Z|[+-]\d{2}:\d{2})$/i.test(timestamp)
        ) {

            return "Unknown";

        }

        const lastUpdate = Date.parse(timestamp);

        if (!Number.isFinite(lastUpdate)) {

            return "Unknown";

        }

        const age = Date.now() - lastUpdate;

        if (
            age < 0 ||
            age > CONFIG.HARDWARE_OFFLINE_TIMEOUT
        ) {

            return "Offline";

        }

        return "Online";

    }

    function updateSlotElements(slots) {

        const slotMap = new Map();

        slots.forEach(slot => {

            slotMap.set(
                String(slot.slot_number),
                slot
            );

        });

        document.querySelectorAll(
            "[data-live-slot]"
        ).forEach(element => {

            const number = element.dataset.liveSlot;

            const slot = slotMap.get(number);

            let status = slot
                ? normalizeStatus(slot.status)
                : "Unknown";

            // A1-A4 are the monitored prototype slots.
            // Missing or stale sensor data must not be
            // displayed as confirmed availability.

            if (
                slot &&
                ["A1", "A2", "A3", "A4"].includes(number)
            ) {

                const sensorStatus = getSensorStatus(slot);

                if (
                    status === "Available" &&
                    sensorStatus !== "Online"
                ) {

                    status = sensorStatus;

                }

            }

            element.classList.remove(

                "g",
                "r",
                "y",
                "available",
                "occupied",
                "reserved",
                "unknown",
                "offline"

            );

            element.classList.add(
                status.toLowerCase()
            );

            element.dataset.status = status;

            const label = element.querySelector(
                "[data-slot-status]"
            );

            if (label) {

                label.textContent = status;

            }

            if (element instanceof HTMLButtonElement) {

                element.disabled =
                    status !== "Available";

            }

            if (element instanceof HTMLAnchorElement) {

                element.setAttribute(
                    "aria-disabled",
                    String(status !== "Available")
                );

            }

        });

        document.querySelectorAll(
            "[data-sensor-slot]"
        ).forEach(element => {

            const slot = slotMap.get(
                element.dataset.sensorSlot
            );

            const status = getSensorStatus(slot);

            element.classList.remove(
                "online",
                "offline",
                "unknown"
            );

            element.classList.add(
                status.toLowerCase()
            );

            const statusLabel = element.querySelector(
                "[data-sensor-status]"
            );

            const distanceLabel = element.querySelector(
                "[data-sensor-distance]"
            );

            if (statusLabel) {

                statusLabel.textContent = status;

            }

            if (distanceLabel) {

                const distance = Number(
                    slot?.distance_cm
                );

                distanceLabel.textContent =

                    status === "Online" &&
                    slot?.distance_cm != null &&
                    Number.isFinite(distance) &&
                    distance >= 2 &&
                    distance <= 400

                        ? distance.toFixed(1) + " cm"

                        : "—";

            }

        });

    }

    function updateConnectionStatus(connected) {

        document.querySelectorAll(
            "[data-connection-status]"
        ).forEach(element => {

            element.textContent = connected

                ? "Server connected"

                : "Connection unavailable";

            element.dataset.connected =
                String(connected);

        });

    }

    function markLiveSlotsUnknown() {

        document.querySelectorAll(
            "[data-live-slot]"
        ).forEach(element => {

            element.classList.remove(

                "g",
                "r",
                "y",
                "available",
                "occupied",
                "reserved",
                "offline"

            );

            element.classList.add("unknown");

            element.dataset.status = "Unknown";

            const label = element.querySelector(
                "[data-slot-status]"
            );

            if (label) {

                label.textContent = "Unknown";

            }

            if (element instanceof HTMLButtonElement) {

                element.disabled = true;

            }

            if (element instanceof HTMLAnchorElement) {

                element.setAttribute(
                    "aria-disabled",
                    "true"
                );

            }

        });

        document.querySelectorAll(
            "[data-sensor-slot]"
        ).forEach(element => {

            element.classList.remove("online", "offline");
            element.classList.add("unknown");

            const status = element.querySelector(
                "[data-sensor-status]"
            );

            const distance = element.querySelector(
                "[data-sensor-distance]"
            );

            if (status) status.textContent = "Unknown";
            if (distance) distance.textContent = "—";

        });

    }

    async function refreshParkingSlots() {

        if (
            slotRequestRunning ||
            document.hidden
        ) return;

        slotRequestRunning = true;

        try {

            const data = await apiRequest("/api/slots");

            const slots = Array.isArray(data)

                ? data

                : data.slots;

            if (!Array.isArray(slots)) {

                throw new Error(
                    "Invalid parking slot response."
                );

            }

            updateSlotElements(slots);

            updateConnectionStatus(true);

            document.dispatchEvent(

                new CustomEvent(
                    "parksphere:slots-updated",
                    {
                        detail: { slots }
                    }
                )

            );

        } catch (error) {

            updateConnectionStatus(false);

            markLiveSlotsUnknown();

            console.warn(
                "[ParkSphere] Parking update unavailable."
            );

        } finally {

            slotRequestRunning = false;

        }

    }

    function startLiveUpdates() {

        if (slotTimer !== null) return;

        refreshParkingSlots();

        slotTimer = setInterval(

            refreshParkingSlots,

            CONFIG.REFRESH_INTERVAL

        );

    }

    function stopLiveUpdates() {

        if (slotTimer !== null) {

            clearInterval(slotTimer);

            slotTimer = null;

        }

    }

    // =======================================================
    // PARKSPHERE ASSISTANT
    // =======================================================

    function appendChatBubble(container, type, message) {

        const bubble = document.createElement("div");

        bubble.className = "chat-bubble " + type;

        bubble.textContent = String(message);

        container.appendChild(bubble);

        container.scrollTop = container.scrollHeight;

        return bubble;

    }

    async function sendChatMessage() {

        const input = getElement("chatMessageInput");
        const container = getElement("chatMessages");
        const button = getElement("chatSendButton");

        if (
            !input ||
            !container ||
            chatRequestRunning
        ) return;

        const message = input.value.trim();

        if (!message) return;

        if (message.length > 1000) {

            appendChatBubble(

                container,

                "bot",

                "Please keep your message below 1000 characters."

            );

            return;

        }

        chatRequestRunning = true;

        appendChatBubble(

            container,

            "user",

            "You: " + message

        );

        input.value = "";
        input.disabled = true;

        if (button) button.disabled = true;

        const loading = appendChatBubble(

            container,

            "bot",

            "ParkSphere Assistant is processing your request..."

        );

        try {

            const data = await apiRequest("/api/chat", {

                method: "POST",

                body: {
                    message: message
                },

                timeout: CONFIG.CHAT_TIMEOUT

            });

            if (
                typeof data.reply !== "string" ||
                !data.reply.trim()
            ) {

                throw new Error(
                    "No assistant response received."
                );

            }

            loading.textContent =

                "ParkSphere Assistant: " +

                data.reply;

        } catch (error) {

            loading.textContent =

                "ParkSphere Assistant: Unable to complete " +

                "your request. Please check your connection " +

                "and try again.";

        } finally {

            chatRequestRunning = false;

            input.disabled = false;

            if (button) button.disabled = false;

            container.scrollTop =
                container.scrollHeight;

            input.focus();

        }

    }

    function setupChatListeners() {

        const input = getElement("chatMessageInput");
        const button = getElement("chatSendButton");

        if (!input) return;

        if (!input.hasAttribute("onkeydown")) {

            input.addEventListener("keydown", event => {

                if (
                    event.key === "Enter" &&
                    !event.shiftKey &&
                    !event.isComposing
                ) {

                    event.preventDefault();

                    sendChatMessage();

                }

            });

        }

        if (
            button &&
            !button.hasAttribute("onclick")
        ) {

            button.addEventListener("click", event => {

                event.preventDefault();

                sendChatMessage();

            });

        }

    }

    // =======================================================
    // LEGACY GATE FUNCTIONS - DISABLED
    // =======================================================

    function triggerVehicleEntry() {

        alert(
            "Direct entry is disabled. " +
            "A valid ENTRY QR pass is required."
        );

        return false;

    }

    function triggerVehicleExit() {

        alert(
            "Direct exit is disabled. " +
            "Complete checkout and use a valid EXIT QR pass."
        );

        return false;

    }

    // =======================================================
    // NETWORK AND PAGE LIFECYCLE
    // =======================================================

    function setupNetworkListeners() {

        window.addEventListener("offline", () => {

            updateConnectionStatus(false);

            markLiveSlotsUnknown();

        });

        window.addEventListener("online", () => {

            if (slotTimer !== null) {

                refreshParkingSlots();

            }

        });

        document.addEventListener(
            "visibilitychange",
            () => {

                if (
                    !document.hidden &&
                    slotTimer !== null
                ) {

                    refreshParkingSlots();

                }

            }
        );

        window.addEventListener("pagehide", () => {

            stopLiveUpdates();

            if (clockTimer !== null) {

                clearInterval(clockTimer);

                clockTimer = null;

            }

        });

        window.addEventListener("pageshow", event => {

            if (event.persisted) {

                if (
                    document.body.dataset.sharedUi === "true"
                ) {

                    showCurrentDateTime();

                }

                if (
                    document.body.dataset.liveSlots === "true"
                ) {

                    startLiveUpdates();

                }

            }

        });

    }

    // =======================================================
    // INITIALIZATION
    // =======================================================

    function initialize() {

        console.info(
            "[ParkSphere] Core JavaScript initialized."
        );

        // Updated templates already contain their own
        // page-specific navigation and clock functions.
        // Shared UI is therefore explicitly opt-in.

        if (
            document.body.dataset.sharedUi === "true"
        ) {

            showCurrentDateTime();

            setupNavigation();

            animateCounters();

        }

        if (
            document.body.dataset.sharedChat === "true"
        ) {

            setupChatListeners();

        }

        if (
            document.body.dataset.liveSlots === "true"
        ) {

            startLiveUpdates();

        }

        setupNetworkListeners();

    }

    // =======================================================
    // PUBLIC APPLICATION INTERFACE
    // =======================================================

    window.ParkSphere = Object.freeze({

        config: CONFIG,

        apiRequest,

        formatCurrency,

        escapeHtml,

        normalizeStatus,

        getSensorStatus,

        showCurrentDateTime,

        toggleProfile,

        toggleSidebar,

        animateCounters,

        refreshParkingSlots,

        startLiveUpdates,

        stopLiveUpdates,

        sendChatMessage

    });

    // Compatibility with older inline function calls.
    // Do not overwrite functions defined by templates.

    const legacyFunctions = {

        showCurrentDateTime,

        toggleProfile,

        toggleSidebar,

        animateCounters,

        setupChatListeners,

        sendChatMessage,

        escapeHtml

    };

    Object.entries(legacyFunctions).forEach(
        ([name, handler]) => {

            if (typeof window[name] !== "function") {

                window[name] = handler;

            }

        }
    );

    // Old direct gate actions must remain disabled.

    window.triggerVehicleEntry = triggerVehicleEntry;

    window.triggerVehicleExit = triggerVehicleExit;

    if (document.readyState === "loading") {

        document.addEventListener(

            "DOMContentLoaded",

            initialize,

            { once: true }

        );

    } else {

        initialize();

    }

})();

// ===========================================================
// END OF PARKSPHERE CORE JAVASCRIPT
// ===========================================================

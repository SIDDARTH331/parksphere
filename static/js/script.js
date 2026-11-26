// ===========================================================
// Smart Parking Management System - Core JavaScript
// ===========================================================

document.addEventListener("DOMContentLoaded", function () {
    console.log("[Smart Parking] System initialized.");
    showCurrentDateTime();
    animateCounters();
    setupChatListeners();
});

// ===========================================================
// CLOCK & TIMERS
// ===========================================================
function showCurrentDateTime() {
    const clockElements = document.querySelectorAll(".currentTime, #currentTime");
    if (!clockElements.length) return;

    const updateTime = () => {
        const now = new Date();
        const formatted = now.toLocaleDateString("en-IN", {
            weekday: "short",
            year: "numeric",
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
            hour12: true
        });
        clockElements.forEach(el => el.innerHTML = formatted);
    };

    updateTime();
    setInterval(updateTime, 1000);
}

// ===========================================================
// PROFILE DROPDOWN
// ===========================================================
function toggleProfile() {
    const profile = document.getElementById("profileDropdown");
    if (!profile) return;
    profile.style.display = profile.style.display === "block" ? "none" : "block";
}

window.addEventListener("click", function (event) {
    if (!event.target.closest(".profile-container")) {
        const profile = document.getElementById("profileDropdown");
        if (profile) profile.style.display = "none";
    }
});

// ===========================================================
// COUNTER ANIMATIONS
// ===========================================================
function animateCounters() {
    const counters = document.querySelectorAll(".counter");
    counters.forEach(counter => {
        const rawText = counter.innerText.replace(/[^0-9.]/g, "");
        const target = parseFloat(rawText) || 0;
        const prefix = counter.innerText.includes("₹") ? "₹" : "";
        const suffix = counter.innerText.includes("%") ? "%" : "";
        
        let count = 0;
        const speed = target > 0 ? target / 40 : 1;

        const update = () => {
            if (count < target) {
                count += speed;
                if (count > target) count = target;
                counter.innerText = `${prefix}${Math.floor(count).toLocaleString()}${suffix}`;
                requestAnimationFrame(update);
            } else {
                counter.innerText = `${prefix}${target.toLocaleString()}${suffix}`;
            }
        };
        update();
    });
}

// ===========================================================
// AI CUSTOMER CARE CHAT
// ===========================================================
function setupChatListeners() {
    const chatInput = document.getElementById("chatMessageInput");
    if (!chatInput) return;

    chatInput.addEventListener("keypress", function (e) {
        if (e.key === "Enter") {
            e.preventDefault();
            sendChatMessage();
        }
    });
}

async function sendChatMessage() {
    const input = document.getElementById("chatMessageInput");
    const container = document.getElementById("chatMessages");
    if (!input || !container) return;

    const message = input.value.trim();
    if (!message) return;

    // Append user bubble
    const userBubble = document.createElement("div");
    userBubble.className = "chat-bubble user";
    userBubble.innerHTML = `<strong>You:</strong> ${escapeHtml(message)}`;
    container.appendChild(userBubble);
    input.value = "";
    container.scrollTop = container.scrollHeight;

    // Loading indicator bubble
    const loadingBubble = document.createElement("div");
    loadingBubble.className = "chat-bubble bot";
    loadingBubble.innerHTML = `<em>AI is thinking...</em>`;
    container.appendChild(loadingBubble);
    container.scrollTop = container.scrollHeight;

    try {
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message: message })
        });
        const data = await res.json();
        loadingBubble.innerHTML = `<strong>🤖 AI Support:</strong> ${data.reply || "I am here to help!"}`;
    } catch (err) {
        loadingBubble.innerHTML = `<strong>🤖 AI Support:</strong> Sorry, I encountered a temporary connection issue. Please try again.`;
    }
    container.scrollTop = container.scrollHeight;
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.innerText = text;
    return div.innerHTML;
}

// ===========================================================
// QUICK ACTIONS
// ===========================================================
async function triggerVehicleEntry(bookingId) {
    if (!confirm("Simulate vehicle entry at the gate?")) return;
    try {
        const res = await fetch(`/api/gate/entry/${bookingId}`, { method: "POST" });
        const data = await res.json();
        alert(data.message || "Vehicle entered.");
        location.reload();
    } catch (e) {
        alert("Failed to process entry.");
    }
}

async function triggerVehicleExit(bookingId) {
    if (!confirm("Simulate vehicle checkout at the gate?")) return;
    try {
        const res = await fetch(`/api/gate/exit/${bookingId}`, { method: "POST" });
        const data = await res.json();
        alert(data.message || "Vehicle exited.");
        location.reload();
    } catch (e) {
        alert("Failed to process exit.");
    }
}

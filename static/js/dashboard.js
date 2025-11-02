const token = localStorage.getItem("token");
const user = JSON.parse(localStorage.getItem("user"));
if (!token) window.location.href = "/login";

document.getElementById("userName").innerText = `Welcome, ${user.name}`;

async function loadBookings() {
  const endpoint = user.is_provider ? "/bookings/provider" : "/bookings/customer";
  const res = await fetch(endpoint, {
    headers: { Authorization: `Bearer ${token}` },
  });
  const data = await res.json();
  const container = document.getElementById("bookingsContainer");
  container.innerHTML = "";

  data.forEach((b) => {
    const card = document.createElement("div");
    card.className = "booking-card";
    card.innerHTML = `
      <h4>${b.service?.title || "Custom Job"}</h4>
      <p>Status: <strong>${b.status}</strong></p>
      <p>Scheduled: ${new Date(b.scheduled_time).toLocaleString()}</p>
      <p>With: ${user.is_provider ? b.customer.name : b.provider_profile.user.name}</p>
    `;
    container.appendChild(card);
  });
}

function logout() {
  localStorage.clear();
  window.location.href = "/";
}

// Socket for real-time updates
const socket = io("/", { transports: ["websocket"] });
socket.on("connect", () => {
  socket.emit("join", { user_id: user.id, is_provider: user.is_provider });
});
socket.on("booking_event", (msg) => {
  console.log("Update:", msg);
  loadBookings();
});

loadBookings();

const state = { roomTypes: [], rooms: [], availability: [] };


async function request(method, url, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.error || `Request failed (${response.status})`);
  }
  return data;
}

const api = {
  get: (url) => request("GET", url),
  post: (url, body) => request("POST", url, body),
  put: (url, body) => request("PUT", url, body),
  del: (url) => request("DELETE", url),
};

/* ---- tiny helpers ---- */
const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;",
    '"': "&quot;", "'": "&#39;",
  })[ch]);
}

function flash(message, isError = false) {
  const el = $("#message");
  el.textContent = message;
  el.className = isError ? "message error" : "message ok";
  el.hidden = false;
  clearTimeout(flash.timer);
  flash.timer = setTimeout(() => { el.hidden = true; }, 5000);
}

function toast(message, kind = "success") {
  const container = $("#toast-container");
  if (!container) return flash(message, kind !== "success");
  const icon = kind === "success" ? "✓" : "✕";
  const el = document.createElement("div");
  el.className = `toast ${kind}`;
  el.innerHTML = `<span class="toast-icon">${icon}</span><span>${escapeHtml(message)}</span>`;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

function resetForm(form) {
  form.reset();
  delete form.dataset.id;
  const submit = form.querySelector("button[type=submit]");
  if (submit && submit.dataset.label) submit.textContent = submit.dataset.label;
}

function renderRoomTypes() {
  const tbody = $("#room-types-table tbody");
  tbody.innerHTML = state.roomTypes.map((t) => `
    <tr>
      <td>${escapeHtml(t.name)}</td>
      <td>${escapeHtml(t.description)}</td>
      <td>${Number(t.base_price).toFixed(2)}</td>
      <td>${t.capacity}</td>
      <td>${t.room_count}</td>
      <td>
        <button data-edit="${t.id}">Edit</button>
        <button class="danger" data-delete="${t.id}">Delete</button>
      </td>
    </tr>`).join("");

  tbody.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.onclick = () => startEditRoomType(Number(btn.dataset.edit));
  });
  tbody.querySelectorAll("[data-delete]").forEach((btn) => {
    btn.onclick = () => removeRoomType(Number(btn.dataset.delete));
  });
}

function renderRooms() {
  const tbody = $("#rooms-table tbody");
  tbody.innerHTML = state.rooms.map((r) => `
    <tr>
      <td>${escapeHtml(r.room_number)}</td>
      <td>${r.floor}</td>
      <td>${escapeHtml(r.room_type || "—")}</td>
      <td>${r.base_price === null ? "—" : Number(r.base_price).toFixed(2)}</td>
      <td><span class="badge ${escapeHtml(r.status)}">${escapeHtml(r.status)}</span></td>
      <td>${escapeHtml(r.notes)}</td>
      <td>
        <button data-edit="${r.id}">Edit</button>
        <button class="danger" data-delete="${r.id}">Delete</button>
      </td>
    </tr>`).join("");

  tbody.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.onclick = () => startEditRoom(Number(btn.dataset.edit));
  });
  tbody.querySelectorAll("[data-delete]").forEach((btn) => {
    btn.onclick = () => removeRoom(Number(btn.dataset.delete));
  });
}
function renderAvailability() {
  const tbody = $("#availability-table tbody");
  const roomMap = Object.fromEntries(state.rooms.map((r) => [r.id, r.room_number]));
  tbody.innerHTML = state.availability.map((a) => `
    <tr>
      <td>${escapeHtml(a.room_number || roomMap[a.room_id] || a.room_id)}</td>
      <td>${escapeHtml(a.start_date)}</td>
      <td>${escapeHtml(a.end_date)}</td>
      <td><span class="badge ${escapeHtml(a.status)}">${escapeHtml(a.status)}</span></td>
      <td>${escapeHtml(a.note)}</td>
      <td>
        <button data-edit="${a.id}">Edit</button>
        <button class="danger" data-delete="${a.id}">Delete</button>
        <a class="btn btn-sm" href="/invoice/${a.id}" target="_blank" rel="noopener">Invoice</a>
      </td>
    </tr>`).join("");

  tbody.querySelectorAll("[data-edit]").forEach((btn) => {
    btn.onclick = () => startEditAvailability(Number(btn.dataset.edit));
  });
  tbody.querySelectorAll("[data-delete]").forEach((btn) => {
    btn.onclick = () => removeAvailability(Number(btn.dataset.delete));
  });
}

function fillSelects() {
  const typeSelect = $("#room-form").elements["room_type_id"];
  const currentType = typeSelect.value;
  typeSelect.innerHTML = state.roomTypes
    .map((t) => `<option value="${t.id}">${escapeHtml(t.name)}</option>`)
    .join("");
  if (currentType) typeSelect.value = currentType;

  const roomSelect = $("#availability-form").elements["room_id"];
  const currentRoom = roomSelect.value;
  roomSelect.innerHTML = state.rooms
    .map((r) => `<option value="${r.id}">${escapeHtml(r.room_number)} (${escapeHtml(r.room_type || "")})</option>`)
    .join("");
  if (currentRoom) roomSelect.value = currentRoom;
}

async function refreshAll() {
  state.roomTypes = await api.get("/api/room-types");
  state.rooms = await api.get("/api/rooms");
  state.availability = await api.get("/api/availability");
  renderRoomTypes();
  renderRooms();
  renderAvailability();
  fillSelects();
}

function startEditRoomType(id) {
  const roomType = state.roomTypes.find((t) => t.id === id);
  if (!roomType) return;
  const form = $("#room-type-form");
  form.dataset.id = id;
  form.elements["name"].value = roomType.name;
  form.elements["description"].value = roomType.description;
  form.elements["base_price"].value = roomType.base_price;
  form.elements["capacity"].value = roomType.capacity;
  form.querySelector("button[type=submit]").textContent = "Update room type";
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function removeRoomType(id) {
  if (!confirm("Delete this room type?")) return;
  try {
    await api.del(`/api/room-types/${id}`);
    await refreshAll();
    flash("Room type deleted.");
  } catch (error) {
    flash(error.message, true);
  }
}

function startEditRoom(id) {
  const room = state.rooms.find((r) => r.id === id);
  if (!room) return;
  const form = $("#room-form");
  form.dataset.id = id;
  form.elements["room_number"].value = room.room_number;
  form.elements["floor"].value = room.floor;
  form.elements["room_type_id"].value = room.room_type_id;
  form.elements["status"].value = room.status;
  form.elements["notes"].value = room.notes;
  form.querySelector("button[type=submit]").textContent = "Update room";
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function removeRoom(id) {
  if (!confirm("Delete this room and all of its availability records?")) return;
  try {
    await api.del(`/api/rooms/${id}`);
    await refreshAll();
    flash("Room deleted.");
  } catch (error) {
    flash(error.message, true);
  }
}

function startEditAvailability(id) {
  const record = state.availability.find((a) => a.id === id);
  if (!record) return;
  const form = $("#availability-form");
  form.dataset.id = id;
  form.elements["room_id"].value = record.room_id;
  form.elements["start_date"].value = record.start_date;
  form.elements["end_date"].value = record.end_date;
  form.elements["status"].value = record.status;
  form.elements["note"].value = record.note;
  form.querySelector("button[type=submit]").textContent = "Update record";
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

async function removeAvailability(id) {
  if (!confirm("Delete this availability record?")) return;
  try {
    await api.del(`/api/availability/${id}`);
    await refreshAll();
    flash("Availability record deleted.");
  } catch (error) {
    flash(error.message, true);
  }
}

$("#room-type-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const id = form.dataset.id;
  const body = {
    name: form.elements["name"].value.trim(),
    description: form.elements["description"].value.trim(),
    base_price: Number(form.elements["base_price"].value || 0),
    capacity: Number(form.elements["capacity"].value || 1),
  };
  try {
    if (id) await api.put(`/api/room-types/${id}`, body);
    else await api.post("/api/room-types", body);
    resetForm(form);
    await refreshAll();
    flash(id ? "Room type updated." : "Room type created.");
  } catch (error) {
    flash(error.message, true);
  }
});

$("#room-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const id = form.dataset.id;
  const body = {
    room_number: form.elements["room_number"].value.trim(),
    floor: Number(form.elements["floor"].value || 0),
    room_type_id: Number(form.elements["room_type_id"].value),
    status: form.elements["status"].value,
    notes: form.elements["notes"].value.trim(),
  };
  try {
    if (id) await api.put(`/api/rooms/${id}`, body);
    else await api.post("/api/rooms", body);
    resetForm(form);
    await refreshAll();
    flash(id ? "Room updated." : "Room created.");
  } catch (error) {
    flash(error.message, true);
  }
});

$("#availability-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const id = form.dataset.id;
  const body = {
    room_id: Number(form.elements["room_id"].value),
    start_date: form.elements["start_date"].value,
    end_date: form.elements["end_date"].value,
    status: form.elements["status"].value,
    note: form.elements["note"].value.trim(),
  };
  try {
    if (id) await api.put(`/api/availability/${id}`, body);
    else await api.post("/api/availability", body);
    resetForm(form);
    await refreshAll();
    flash(id ? "Availability updated." : "Availability recorded.");
  } catch (error) {
    flash(error.message, true);
  }
});

$("#check-button").addEventListener("click", async () => {
  const form = $("#availability-form");
  const roomId = form.elements["room_id"].value;
  const start = form.elements["start_date"].value;
  const end = form.elements["end_date"].value;
  if (!roomId || !start || !end) {
    flash("Pick a room, a start date and an end date first.", true);
    return;
  }
  try {
    const result = await api.get(
      `/api/availability/check?room_id=${roomId}&start_date=${start}&end_date=${end}`
    );
    if (result.available) {
      flash("Room is free for that period.");
    } else {
      const c = result.conflict;
      flash(`Room is already ${c.status} from ${c.start_date} to ${c.end_date}.`, true);
    }
  } catch (error) {
    flash(error.message, true);
  }
});

document.querySelectorAll("[data-reset]").forEach((btn) => {
  btn.onclick = () => resetForm(btn.closest("form"));
});

document.querySelectorAll("nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("nav button").forEach((b) => {
      b.classList.toggle("active", b === btn);
    });
    document.querySelectorAll(".tab").forEach((section) => {
      section.classList.toggle("active", section.id === `tab-${btn.dataset.tab}`);
    });
  });
});

/* ---------------- Calendar ---------------- */
let calStartDate = new Date();
calStartDate.setHours(0, 0, 0, 0);
renderCalendar();

const hour = new Date().getHours();
const greeting = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
const firstName = state.currentUser?.full_name?.split(" ")[0] || "there";
const greetingEl = document.getElementById("hero-greeting");
const subtitleEl = document.getElementById("hero-subtitle");
if (greetingEl) greetingEl.textContent = `${greeting}, ${firstName}`;
if (subtitleEl) subtitleEl.textContent = "Here's what's happening at the hotel today.";

function toIsoDate(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function addDays(d, days) {
  const copy = new Date(d);
  copy.setDate(copy.getDate() + days);
  return copy;
}

function renderCalendar() {
  const container = document.getElementById("calendar-container");
  if (!container) return;

  const days = [];
  for (let i = 0; i < 14; i++) days.push(addDays(calStartDate, i));

  const rangeStart = days[0];
  const rangeEnd = days[13];
  const todayIso = toIsoDate(new Date());

  const label = document.getElementById("cal-range-label");
  if (label) {
    label.textContent = `${rangeStart.toDateString()} — ${rangeEnd.toDateString()}`;
  }

  const rooms = state.rooms || [];
  const records = state.availability || [];
  const typeMap = Object.fromEntries((state.roomTypes || []).map((t) => [t.id, t.name]));

  if (!rooms.length) {
    container.innerHTML = `<p class="hint">No rooms available to display.</p>`;
    return;
  }

  const dayHeaders = days
    .map((d) => {
      const iso = toIsoDate(d);
      const cls = iso === todayIso ? "cal-day is-today" : "cal-day";
      const weekday = d.toLocaleDateString(undefined, { weekday: "short" });
      const dateStr = d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
      return `<div class="${cls}">${weekday}<br>${dateStr}</div>`;
    })
    .join("");

  const dayCols = Array(14).fill(`<div class="cal-day-col"></div>`).join("");

  const rowsHtml = rooms
    .map((room) => {
      const roomItems = records.filter((rec) => rec.room_id === room.id);
      const blocksHtml = roomItems
        .map((rec) => {
          const s = new Date(rec.start_date + "T00:00:00");
          const e = new Date(rec.end_date + "T00:00:00");
          if (e < rangeStart || s > rangeEnd) return "";

          const clampedStart = s < rangeStart ? rangeStart : s;
          const clampedEnd = e > rangeEnd ? rangeEnd : e;
          const startIdx = Math.round((clampedStart - rangeStart) / 86400000);
          const spanDays = Math.round((clampedEnd - clampedStart) / 86400000) + 1;

          const leftPct = (startIdx / 14) * 100;
          const widthPct = (spanDays / 14) * 100;
          const statusClass = (rec.status || "booked").toLowerCase();

          return `<div class="cal-booking ${statusClass}"
                       style="left:${leftPct}%;width:${widthPct}%;"
                       title="Room ${room.room_number}: ${rec.start_date} to ${rec.end_date} (${rec.status})">
                    ${rec.status.toUpperCase()} (${rec.start_date.slice(5)} → ${rec.end_date.slice(5)})
                  </div>`;
        })
        .join("");

      return `
        <div class="cal-row">
          <div class="cal-room">
            Room ${room.room_number}
            <small>${typeMap[room.room_type_id] || ""}</small>
          </div>
          <div class="cal-track">
            ${dayCols}
            ${blocksHtml}
          </div>
        </div>`;
    })
    .join("");

  container.innerHTML = `
    <div class="cal-table">
      <div class="cal-header">
        <div class="cal-corner">Room</div>
        <div class="cal-days-header">${dayHeaders}</div>
      </div>
      ${rowsHtml}
    </div>`;
}

document.getElementById("cal-prev")?.addEventListener("click", () => {
  calStartDate = addDays(calStartDate, -7);
  renderCalendar();
});
document.getElementById("cal-next")?.addEventListener("click", () => {
  calStartDate = addDays(calStartDate, 7);
  renderCalendar();
});
document.getElementById("cal-today")?.addEventListener("click", () => {
  calStartDate = new Date();
  calStartDate.setHours(0, 0, 0, 0);
  renderCalendar();
});


/* ---------------- Auth ---------------- */
function showLogin() {
  $("#login-overlay").hidden = false;
  $("#login-form").elements["username"].focus();
}

function hideLogin() {
  $("#login-overlay").hidden = true;
}

function applyUserToUi() {
  const u = state.currentUser;
  if (!u) return;
  $("#user-chip").textContent = `${u.full_name} · ${u.role.replace("_", " ")}`;
  // Manager-only buttons — hide for front desk
  const managerOnly = ["#new-room-type-btn"];
  managerOnly.forEach((sel) => {
    const el = $(sel);
    if (el) el.style.display = u.role === "manager" ? "" : "none";
  });
}

async function tryLoadSession() {
  try {
    state.currentUser = await api.get("/api/auth/me");
    hideLogin();
    applyUserToUi();
    await refreshAll();
  } catch {
    state.currentUser = null;
    showLogin();
  }
}

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  try {
    state.currentUser = await api.post("/api/auth/login", {
      username: form.username.value.trim(),
      password: form.password.value,
    });
    form.reset();
    hideLogin();
    applyUserToUi();
    await refreshAll();
    toast(`Welcome, ${state.currentUser.full_name}.`);
  } catch (error) {
    toast(error.message, "error");
  }
});

$("#logout-btn").addEventListener("click", async () => {
  try { await api.post("/api/auth/logout"); } catch { /* ignore */ }
  state.currentUser = null;
  showLogin();
});

/* ---------------- Boot ---------------- */
tryLoadSession();

const themeBtn = document.createElement("button");
themeBtn.className = "btn btn-sm";
themeBtn.textContent = "🌙";
themeBtn.onclick = () => {
  const isDark = document.documentElement.dataset.theme === "dark";
  document.documentElement.dataset.theme = isDark ? "light" : "dark";
  localStorage.setItem("theme", isDark ? "light" : "dark");
};
document.getElementById("header-actions").prepend(themeBtn);
if (localStorage.getItem("theme") === "dark") {
  document.documentElement.dataset.theme = "dark";
}
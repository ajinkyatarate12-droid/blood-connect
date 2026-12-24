// BloodConnect 2.0 — Notification Bell Dropdown

document.addEventListener("DOMContentLoaded", () => {
  const bellBtn = document.getElementById("notifBellBtn");
  const dropdown = document.getElementById("notifDropdown");
  const listEl = document.getElementById("notifDropdownList");
  const badgeEl = document.getElementById("notifBadge");
  const markAllBtn = document.getElementById("notifMarkAllBtn");

  if (!bellBtn || !dropdown) return;

  async function loadSummary() {
    try {
      const res = await fetch("/notifications/api/summary", { credentials: "same-origin" });
      if (!res.ok) return;
      const data = await res.json();
      if (badgeEl) {
        badgeEl.textContent = data.unread_count;
        badgeEl.style.display = data.unread_count > 0 ? "flex" : "none";
      }
      if (!listEl) return;
      if (!data.items || data.items.length === 0) {
        listEl.innerHTML =
          '<div class="empty-state" style="padding:1.5rem"><p class="text-sm">No notifications yet.</p></div>';
        return;
      }
      listEl.innerHTML = "";
      data.items.forEach((n) => {
        const a = document.createElement("a");
        a.href = n.link || "/notifications/";
        a.className = "notif-item" + (n.is_read ? "" : " unread");
        const title = document.createElement("div");
        title.className = "notif-item-title";
        title.textContent = n.title;
        const msg = document.createElement("div");
        msg.className = "notif-item-msg";
        msg.textContent = n.message;
        const time = document.createElement("div");
        time.className = "notif-item-time";
        time.textContent = n.created_at;
        a.append(title, msg, time);
        listEl.appendChild(a);
      });
    } catch (e) {
      console.error("Notification fetch failed:", e);
    }
  }

  bellBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    const open = dropdown.classList.toggle("open");
    if (open) loadSummary();
  });

  document.addEventListener("click", (e) => {
    if (!dropdown.contains(e.target) && !bellBtn.contains(e.target)) {
      dropdown.classList.remove("open");
    }
  });

  if (markAllBtn) {
    markAllBtn.addEventListener("click", async () => {
      const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
      await fetch("/notifications/read-all", {
        method: "POST",
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrfToken,
        },
        credentials: "same-origin",
      });
      loadSummary();
    });
  }
});

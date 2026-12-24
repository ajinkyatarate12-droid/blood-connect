// BloodConnect 2.0 — Core UI JavaScript

document.addEventListener("DOMContentLoaded", () => {
  // Initialize Lucide icons if loaded
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  // Mobile navigation toggle
  const navToggle = document.getElementById("navToggle");
  const navMenu = document.getElementById("navMenu");
  if (navToggle && navMenu) {
    navToggle.addEventListener("click", () => {
      const open = navMenu.classList.toggle("open");
      navToggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Password show/hide toggles
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
      btn.textContent = isHidden ? "Hide" : "Show";
    });
  });

  // FAQ accordions
  document.querySelectorAll(".faq-question").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = btn.closest(".faq-item");
      if (!item) return;
      const isOpen = item.classList.toggle("open");
      btn.setAttribute("aria-expanded", String(isOpen));
    });
  });

  // Toast auto-dismiss and close buttons
  document.querySelectorAll(".toast").forEach((toast) => {
    const closeBtn = toast.querySelector(".toast-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => toast.remove());
    }
    setTimeout(() => {
      if (toast.isConnected) {
        toast.style.opacity = "0";
        toast.style.transition = "opacity 0.25s ease";
        setTimeout(() => toast.remove(), 260);
      }
    }, 5500);
  });

  // Reusable confirmation dialog for destructive forms
  const modal = document.getElementById("confirmModal");
  const modalTitle = document.getElementById("confirmModalTitle");
  const modalMsg = document.getElementById("confirmModalMsg");
  const modalOk = document.getElementById("confirmModalOk");
  const modalCancel = document.getElementById("confirmModalCancel");
  let pendingForm = null;

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (form.dataset.confirmed === "true") return;
      if (!modal) return;
      e.preventDefault();
      pendingForm = form;
      modalTitle.textContent = form.dataset.confirmTitle || "Please Confirm";
      modalMsg.textContent = form.dataset.confirm || "Are you sure you want to proceed?";
      modal.classList.add("open");
    });
  });

  if (modalOk) {
    modalOk.addEventListener("click", () => {
      modal.classList.remove("open");
      if (pendingForm) {
        pendingForm.dataset.confirmed = "true";
        pendingForm.submit();
        pendingForm = null;
      }
    });
  }
  if (modalCancel && modal) {
    modalCancel.addEventListener("click", () => {
      modal.classList.remove("open");
      pendingForm = null;
    });
  }
});

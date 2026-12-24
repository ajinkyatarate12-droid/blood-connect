// BloodConnect 2.0 — Admin Analytics Charts (Database-backed via Chart.js)

document.addEventListener("DOMContentLoaded", async () => {
  const invCanvas = document.getElementById("inventoryGroupChart");
  if (!invCanvas || !window.Chart) return;

  try {
    const res = await fetch("/admin/api/analytics", { credentials: "same-origin" });
    if (!res.ok) return;
    const data = await res.json();

    const commonFont = { family: "Inter, sans-serif", size: 12 };

    // 1. Blood group-wise inventory
    new Chart(invCanvas, {
      type: "bar",
      data: {
        labels: data.blood_groups,
        datasets: [
          {
            label: "Reported Available Units",
            data: data.inventory_by_group,
            backgroundColor: "#DC2626",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0, font: commonFont } },
          x: { ticks: { font: commonFont } },
        },
      },
    });

    // 2. Monthly verified donations
    const donCanvas = document.getElementById("monthlyDonationsChart");
    if (donCanvas) {
      new Chart(donCanvas, {
        type: "line",
        data: {
          labels: data.month_labels,
          datasets: [
            {
              label: "Verified Donations",
              data: data.monthly_donations,
              borderColor: "#16A34A",
              backgroundColor: "rgba(22, 163, 74, 0.12)",
              fill: true,
              tension: 0.35,
              pointRadius: 4,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }

    // 3. Request status distribution
    const statusCanvas = document.getElementById("requestStatusChart");
    if (statusCanvas) {
      new Chart(statusCanvas, {
        type: "doughnut",
        data: {
          labels: data.status_labels,
          datasets: [
            {
              data: data.status_values,
              backgroundColor: [
                "#F59E0B",
                "#3B82F6",
                "#6366F1",
                "#0EA5E9",
                "#16A34A",
                "#DC2626",
                "#94A3B8",
              ],
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom", labels: { boxWidth: 12 } } },
        },
      });
    }

    // 4. Blood group-wise demand
    const demandCanvas = document.getElementById("demandGroupChart");
    if (demandCanvas) {
      new Chart(demandCanvas, {
        type: "bar",
        data: {
          labels: data.blood_groups,
          datasets: [
            {
              label: "Units Requested",
              data: data.demand_by_group,
              backgroundColor: "#991B1B",
              borderRadius: 6,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }

    // 5. User registration trends
    const regCanvas = document.getElementById("registrationTrendsChart");
    if (regCanvas) {
      new Chart(regCanvas, {
        type: "line",
        data: {
          labels: data.month_labels,
          datasets: [
            {
              label: "New Users",
              data: data.registration_trends,
              borderColor: "#DC2626",
              backgroundColor: "rgba(220, 38, 38, 0.08)",
              fill: true,
              tension: 0.35,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
        },
      });
    }
  } catch (err) {
    console.error("Failed to load analytics:", err);
  }
});

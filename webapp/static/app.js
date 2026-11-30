function chartColors(count) {
  const palette = ["#2563eb", "#16a34a", "#f97316", "#dc2626", "#7c3aed", "#0891b2", "#ca8a04", "#4b5563"];
  return Array.from({ length: count }, (_, index) => palette[index % palette.length]);
}

function renderDoughnut(id, labels, values, title) {
  const canvas = document.getElementById(id);
  if (!canvas || !window.Chart) return;
  return new Chart(canvas, {
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: chartColors(labels.length), borderWidth: 0 }] },
    options: {
      responsive: true,
      plugins: { legend: { position: "bottom" }, title: { display: Boolean(title), text: title } },
      cutout: "62%"
    }
  });
}

function renderBar(id, labels, values, label) {
  const canvas = document.getElementById(id);
  if (!canvas || !window.Chart) return;
  new Chart(canvas, {
    type: "bar",
    data: { labels, datasets: [{ label, data: values, backgroundColor: "#2563eb", borderRadius: 4 }] },
    options: {
      responsive: true,
      plugins: { legend: { display: false } },
      scales: { y: { beginAtZero: true, grid: { color: "#e5e7eb" } }, x: { grid: { display: false } } }
    }
  });
}

function renderLines(id, labels, income, expense, cashflow) {
  const canvas = document.getElementById(id);
  if (!canvas || !window.Chart) return;
  new Chart(canvas, {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Revenus", data: income, borderColor: "#16a34a", backgroundColor: "rgba(22,163,74,.12)", tension: .28, fill: true },
        { label: "Depenses", data: expense, borderColor: "#dc2626", backgroundColor: "rgba(220,38,38,.10)", tension: .28, fill: true },
        { label: "Cashflow", data: cashflow, borderColor: "#2563eb", backgroundColor: "rgba(37,99,235,.10)", tension: .28, fill: true }
      ]
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      scales: { y: { grid: { color: "#e5e7eb" } }, x: { grid: { display: false } } }
    }
  });
}

function renderGroupedBars(id, labels, datasets) {
  const canvas = document.getElementById(id);
  if (!canvas || !window.Chart) return;
  return new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: datasets.map((item, index) => ({
        ...item,
        backgroundColor: chartColors(datasets.length)[index],
        borderRadius: 4
      }))
    },
    options: {
      responsive: true,
      interaction: { mode: "index", intersect: false },
      scales: { y: { beginAtZero: true, grid: { color: "#e5e7eb" } }, x: { grid: { display: false } } }
    }
  });
}

function renderCategoryDrilldown(doughnutId, barId, tableBodyId, titleId, labels, values, monthlyData) {
  const doughnutCanvas = document.getElementById(doughnutId);
  const barCanvas = document.getElementById(barId);
  const tableBody = document.getElementById(tableBodyId);
  const title = document.getElementById(titleId);
  if (!doughnutCanvas || !barCanvas || !tableBody || !window.Chart || !labels.length) return;

  let barChart;
  const formatEuro = (value) => `${Number(value || 0).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} EUR`;
  const updateDetail = (category) => {
    const detail = monthlyData[category];
    if (!detail) return;
    if (title) title.textContent = category;
    const rows = detail.months.map((month, index) => ({ month, amount: detail.values[index] || 0 }));
    tableBody.innerHTML = rows.map((row) => (
      `<tr><td>${row.month}</td><td class="num">${formatEuro(row.amount)}</td></tr>`
    )).join("");

    if (barChart) barChart.destroy();
    barChart = new Chart(barCanvas, {
      type: "bar",
      data: {
        labels: detail.months,
        datasets: [{
          label: category,
          data: detail.values,
          backgroundColor: "#dc2626",
          borderRadius: 4
        }]
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, grid: { color: "#e5e7eb" } }, x: { grid: { display: false } } }
      }
    });
  };

  new Chart(doughnutCanvas, {
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: chartColors(labels.length), borderWidth: 0 }] },
    options: {
      responsive: true,
      plugins: { legend: { position: "bottom" } },
      cutout: "62%",
      onClick: (_event, elements) => {
        if (!elements.length) return;
        updateDetail(labels[elements[0].index]);
      },
      onHover: (event, elements) => {
        event.native.target.style.cursor = elements.length ? "pointer" : "default";
      }
    }
  });
  updateDetail(labels[0]);
}

function initFinancialCalendar(eventsByDay) {
  const title = document.getElementById("calendarDetailTitle");
  const rows = document.getElementById("calendarDetailRows");
  if (!title || !rows) return;

  const formatEuro = (value) => `${Number(value || 0).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} EUR`;
  const renderDay = (day) => {
    const events = eventsByDay[day] || [];
    title.textContent = `Detail du ${day}`;
    if (!events.length) {
      rows.innerHTML = '<p class="subtitle">Aucune recurrence pour ce jour.</p>';
      return;
    }
    rows.innerHTML = events.map((event) => {
      const tone = event.tone || (Number(event.amount || 0) >= 0 ? "positive" : "negative");
      const account = event.account ? `<span>${event.account}</span>` : "";
      return `
        <article class="calendar-event ${tone}">
          <div>
            <strong>${event.label}</strong>
            <span>${event.source} - ${event.category}</span>
            ${account}
          </div>
          <b>${formatEuro(event.amount)}</b>
        </article>
      `;
    }).join("");
  };

  document.querySelectorAll(".calendar-day").forEach((button) => {
    button.addEventListener("click", () => renderDay(button.dataset.day));
  });

  const firstDayWithEvents = Object.keys(eventsByDay).find((day) => eventsByDay[day] && eventsByDay[day].length);
  if (firstDayWithEvents) renderDay(firstDayWithEvents);
}

document.addEventListener("DOMContentLoaded", () => {
  const storedTheme = localStorage.getItem("budget-theme");
  if (storedTheme === "dark") document.documentElement.dataset.theme = "dark";

  const themeToggle = document.getElementById("themeToggle");
  if (themeToggle) {
    const syncLabel = () => {
      themeToggle.textContent = document.documentElement.dataset.theme === "dark" ? "Mode clair" : "Mode sombre";
    };
    syncLabel();
    themeToggle.addEventListener("click", () => {
      const nextTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      if (nextTheme === "dark") {
        document.documentElement.dataset.theme = "dark";
        localStorage.setItem("budget-theme", "dark");
      } else {
        delete document.documentElement.dataset.theme;
        localStorage.setItem("budget-theme", "light");
      }
      syncLabel();
    });
  }

  const open = document.getElementById("quickAddOpen");
  const close = document.getElementById("quickAddClose");
  const modal = document.getElementById("quickAddModal");
  if (open && close && modal) {
    open.addEventListener("click", () => modal.classList.add("open"));
    close.addEventListener("click", () => modal.classList.remove("open"));
    modal.addEventListener("click", (event) => {
      if (event.target === modal) modal.classList.remove("open");
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") modal.classList.remove("open");
    });
  }

  document.querySelectorAll(".js-edit-row").forEach((button) => {
    button.addEventListener("click", () => {
      const target = document.getElementById(button.dataset.target);
      if (target) target.classList.toggle("open");
    });
  });
});

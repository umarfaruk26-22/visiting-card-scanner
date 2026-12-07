import {
  apiFetch,
  downloadProtectedFile,
  escapeHtml,
  formatDate,
  initAppShell,
  showToast,
  verificationBadge,
} from "/js/api.js";

async function loadDashboard() {
  const user = await initAppShell("dashboard", "Dashboard Overview");
  if (!user) return;

  try {
    const [stats, recent] = await Promise.all([
      apiFetch("/api/dashboard/stats"),
      apiFetch("/api/contacts?page=1&page_size=8&sort_by=scan_date&sort_dir=desc"),
    ]);

    document.getElementById("kpi-total").textContent = stats.total_cards;
    document.getElementById("kpi-verified").textContent = stats.verified_contacts;
    document.getElementById("kpi-pending").textContent = stats.pending_verification;
    document.getElementById("kpi-today").textContent = stats.todays_scans;
    document.getElementById("kpi-failed").textContent = stats.failed_ocr_scans;

    const tbody = document.getElementById("recent-tbody");
    const mobileList = document.getElementById("recent-mobile-list");

    if (!recent.items.length) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:var(--text-muted);padding:24px;">No visiting cards scanned yet. Click "+ Scan Card" to begin.</td></tr>`;
      mobileList.innerHTML = `<div style="text-align:center;color:var(--text-muted);padding:16px;">No visiting cards scanned yet.</div>`;
    } else {
      tbody.innerHTML = recent.items
        .map(
          (c) => `
        <tr>
          <td>#${c.id}</td>
          <td><strong>${escapeHtml(c.full_name || "-")}</strong></td>
          <td>${escapeHtml(c.company_name || "-")}</td>
          <td>${escapeHtml(c.mobile_number || "-")}</td>
          <td>${escapeHtml(c.email || "-")}</td>
          <td>${formatDate(c.scan_date)}</td>
          <td>${verificationBadge(c.verification_status)}</td>
          <td><a href="/admin/contact-details.html?id=${c.id}" class="btn btn-secondary btn-sm">View</a></td>
        </tr>`
        )
        .join("");

      mobileList.innerHTML = recent.items
        .map(
          (c) => `
        <div class="card" style="padding:14px;">
          <div style="display:flex;justify-content:space-between;align-items:start;gap:8px;">
            <div>
              <div style="font-weight:700;">${escapeHtml(c.full_name || "Unnamed Contact")}</div>
              <div style="font-size:13px;color:var(--text-secondary);">${escapeHtml(c.company_name || "-")}</div>
            </div>
            ${verificationBadge(c.verification_status)}
          </div>
          <div style="margin-top:8px;font-size:13px;color:var(--text-secondary);">
            <div>Mobile: ${escapeHtml(c.mobile_number || "-")}</div>
            <div>Email: ${escapeHtml(c.email || "-")}</div>
          </div>
          <div style="margin-top:10px;display:flex;justify-content:space-between;align-items:center;">
            <span style="font-size:12px;color:var(--text-muted);">${formatDate(c.scan_date)}</span>
            <a href="/admin/contact-details.html?id=${c.id}" class="btn btn-secondary btn-sm">Open</a>
          </div>
        </div>`
        )
        .join("");
    }
  } catch (err) {
    showToast(err.message || "Failed to load dashboard", "error");
  }

  document.querySelectorAll("[data-export-scope]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const scope = btn.getAttribute("data-export-scope");
      const fmt = document.getElementById("dash-export-format")?.value || "xlsx";
      try {
        await downloadProtectedFile(
          `/api/export/excel?scope=${encodeURIComponent(scope)}&format=${encodeURIComponent(fmt)}`,
          {},
          `visiting_cards_${scope}.${fmt}`
        );
        showToast(`${fmt.toUpperCase()} file downloaded`, "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.getElementById("exp-date-btn")?.addEventListener("click", async () => {
    const df = document.getElementById("exp-from").value;
    const dt = document.getElementById("exp-to").value;
    const fmt = document.getElementById("dash-export-format")?.value || "xlsx";
    if (!df && !dt) {
      showToast("Select at least Date From or Date To", "warning");
      return;
    }
    const params = new URLSearchParams({ scope: "date", format: fmt });
    if (df) params.set("date_from", df);
    if (dt) params.set("date_to", dt);
    try {
      await downloadProtectedFile(`/api/export/excel?${params.toString()}`, {}, `visiting_cards_date.${fmt}`);
      showToast(`Date-wise ${fmt.toUpperCase()} exported`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

loadDashboard();

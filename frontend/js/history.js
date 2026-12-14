import {
  apiFetch,
  escapeHtml,
  formatDate,
  initAppShell,
  showToast,
} from "/js/api.js";

function ocrBadge(status) {
  if (status === "success") return `<span class="badge badge-success">Success</span>`;
  if (status === "partial") return `<span class="badge badge-warning">Partial</span>`;
  if (status === "failed") return `<span class="badge badge-danger">Failed</span>`;
  return `<span class="badge badge-muted">${escapeHtml(status)}</span>`;
}

async function showDetail(historyId) {
  try {
    const data = await apiFetch(`/api/history/${historyId}`);
    const h = data.history;
    const body = document.getElementById("history-modal-body");
    body.innerHTML = `
      <div style="font-size:13px;margin-bottom:12px;">
        <div><strong>Session:</strong> ${escapeHtml(h.session_id)}</div>
        <div><strong>Action:</strong> ${escapeHtml(h.action)} | <strong>OCR:</strong> ${escapeHtml(h.ocr_status)}</div>
        <div><strong>Confidence:</strong> ${h.avg_confidence ? Math.round(h.avg_confidence * 100) + "%" : "-"} | <strong>Duration:</strong> ${h.processing_ms ?? "-"} ms</div>
        ${h.error_message ? `<div class="alert alert-danger" style="margin-top:8px;">${escapeHtml(h.error_message)}</div>` : ""}
      </div>
      <div style="font-weight:700;font-size:13px;margin-bottom:6px;">Combined OCR Text</div>
      <pre class="ocr-raw-box">${escapeHtml(data.raw_ocr_text || "(No text)")}</pre>
      <div style="margin-top:12px;display:flex;gap:8px;">
        <a href="/admin/verification.html?session_id=${encodeURIComponent(h.session_id)}" class="btn btn-primary btn-sm">Open in Verification</a>
        ${h.card_id ? `<a href="/admin/contact-details.html?id=${h.card_id}" class="btn btn-secondary btn-sm">Open Contact #${h.card_id}</a>` : ""}
      </div>
    `;
    document.getElementById("history-modal").classList.add("open");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadHistory() {
  const status = document.getElementById("history-status-filter").value;
  const params = new URLSearchParams({ page: "1", page_size: "50" });
  if (status !== "all") params.set("ocr_status", status);

  try {
    const res = await apiFetch(`/api/history?${params.toString()}`);
    document.getElementById("history-count-title").textContent = `Scan Activity Log (${res.total})`;

    const tbody = document.getElementById("history-tbody");
    const mobile = document.getElementById("history-mobile-list");

    if (!res.items.length) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;color:var(--text-muted);padding:20px;">No scan history records yet.</td></tr>`;
      mobile.innerHTML = `<div style="text-align:center;color:var(--text-muted);padding:16px;">No scan history yet.</div>`;
      return;
    }

    tbody.innerHTML = res.items
      .map(
        (h) => `
      <tr>
        <td>#${h.id}</td>
        <td style="font-family:monospace;font-size:12px;">${escapeHtml(h.session_id.slice(0, 8))}...</td>
        <td>${escapeHtml(h.action)}</td>
        <td>${ocrBadge(h.ocr_status)}</td>
        <td>${h.avg_confidence ? Math.round(h.avg_confidence * 100) + "%" : "-"}</td>
        <td>${h.processing_ms ?? "-"}</td>
        <td>${h.card_id ? `<a href="/admin/contact-details.html?id=${h.card_id}">#${h.card_id}</a>` : "-"}</td>
        <td>${formatDate(h.created_at)}</td>
        <td><button type="button" class="btn btn-secondary btn-sm hist-detail-btn" data-id="${h.id}">Inspect</button></td>
      </tr>`
      )
      .join("");

    mobile.innerHTML = res.items
      .map(
        (h) => `
      <div class="card" style="padding:12px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <strong>#${h.id} • ${escapeHtml(h.action)}</strong>
          ${ocrBadge(h.ocr_status)}
        </div>
        <div style="font-size:12px;color:var(--text-muted);margin-top:4px;">${formatDate(h.created_at)} • ${h.avg_confidence ? Math.round(h.avg_confidence * 100) + "%" : "-"}</div>
        <div style="margin-top:8px;">
          <button type="button" class="btn btn-secondary btn-sm hist-detail-btn" data-id="${h.id}">Inspect</button>
        </div>
      </div>`
      )
      .join("");

    document.querySelectorAll(".hist-detail-btn").forEach((b) => {
      b.addEventListener("click", () => showDetail(Number(b.dataset.id)));
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function initHistory() {
  const user = await initAppShell("history", "Scan History");
  if (!user) return;
  loadHistory();
  document.getElementById("history-status-filter").addEventListener("change", loadHistory);
  document.getElementById("close-history-modal-btn").addEventListener("click", () => {
    document.getElementById("history-modal").classList.remove("open");
  });
}

initHistory();

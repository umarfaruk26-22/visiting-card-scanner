import {
  apiFetch,
  escapeHtml,
  fetchProtectedImageUrl,
  initAppShell,
  setLoading,
  showToast,
} from "/js/api.js";

const FIELD_NAMES = [
  "full_name",
  "designation",
  "company_name",
  "mobile_number",
  "alternate_number",
  "whatsapp_number",
  "email",
  "alternate_email",
  "website",
  "address",
  "city",
  "state",
  "country",
  "pincode",
  "gst_number",
  "linkedin",
  "instagram",
  "facebook",
  "other_details",
];

let sessionData = null;
let lowConfThreshold = 0.78;
let pendingSaveStatus = "verified";

function getSessionId() {
  return new URLSearchParams(window.location.search).get("session_id");
}

function populateForm(data) {
  sessionData = data;
  const fields = data.extracted_fields || {};
  const conf = data.field_confidence || {};

  for (const name of FIELD_NAMES) {
    const input = document.getElementById(`f-${name}`);
    if (!input) continue;
    input.value = fields[name] || "";
    input.classList.remove("low-confidence");

    const badgeEl = document.getElementById(`conf-${name}`);
    if (badgeEl) {
      const score = conf[name];
      if (typeof score === "number") {
        const pct = Math.round(score * 100);
        if (score < lowConfThreshold) {
          input.classList.add("low-confidence");
          badgeEl.innerHTML = `<span class="badge badge-warning">Low (${pct}%)</span>`;
        } else {
          badgeEl.innerHTML = `<span class="badge badge-success">${pct}%</span>`;
        }
      } else {
        badgeEl.innerHTML = "";
      }
    }
  }

  // Apply optional Firm Name override from Scanner step if user entered one
  const manualFirm = sessionStorage.getItem(`firm_override_${data.session_id}`) || "";
  if (manualFirm) {
    const compInput = document.getElementById("f-company_name");
    const compBadge = document.getElementById("conf-company_name");
    if (compInput) {
      compInput.value = manualFirm;
      compInput.classList.remove("low-confidence");
    }
    if (compBadge) compBadge.innerHTML = `<span class="badge badge-info">Manual</span>`;
  }

  document.getElementById("raw-ocr-text").textContent =
    data.raw_ocr_text || "(No text extracted from image)";

  const ocrBadge = document.getElementById("ocr-status-badge");
  ocrBadge.textContent = data.ocr_status;
  ocrBadge.className = `badge ${
    data.ocr_status === "success"
      ? "badge-success"
      : data.ocr_status === "partial"
      ? "badge-warning"
      : "badge-danger"
  }`;

  const debugEl = document.getElementById("per-image-debug");
  const imgErrors = [];
  debugEl.innerHTML = (data.image_ocr_details || [])
    .map((d) => {
      if (d.error) imgErrors.push(`[${d.side}] ${d.error}`);
      return `• [${escapeHtml(d.side)}] ${d.line_count} lines | Avg confidence: ${Math.round(
        (d.avg_confidence || 0) * 100
      )}% | ${d.processing_ms}ms${d.error ? ` — <span style="color:var(--danger);">${escapeHtml(d.error)}</span>` : ""}`;
    })
    .join("<br/>");

  // Warnings
  const warnBox = document.getElementById("verify-warnings");
  const warnBlocks = [];
  if (data.ocr_status === "failed" || imgErrors.length) {
    warnBlocks.push(
      `<div class="alert alert-danger"><strong>OCR Issue:</strong><br/>${
        imgErrors.length
          ? imgErrors.map(escapeHtml).join("<br/>")
          : "No readable text detected. Try cropping tightly or retaking in brighter light."
      }</div>`
    );
  }
  if (data.quality_warnings?.length) {
    warnBlocks.push(
      `<div class="alert alert-warning"><strong>Image Quality Warning:</strong><br/>${data.quality_warnings
        .map((w) => `• [${escapeHtml(w.side)}] ${escapeHtml(w.message)}`)
        .join("<br/>")}</div>`
    );
  }
  warnBox.innerHTML = warnBlocks.join("");

  // Conflicts
  const conflictBox = document.getElementById("verify-conflicts");
  const conflictEntries = Object.entries(data.conflicts || {});
  if (conflictEntries.length) {
    conflictBox.innerHTML = `
      <div class="alert alert-warning">
        <strong>Conflicting Values Found Across Images (tap to apply):</strong>
        <div style="display:flex;flex-direction:column;gap:8px;margin-top:8px;">
          ${conflictEntries
            .map(
              ([field, opts]) => `
            <div>
              <strong>${escapeHtml(field)}:</strong>
              ${opts
                .map(
                  (opt) =>
                    `<button type="button" class="btn btn-secondary btn-sm conflict-pick" data-field="${escapeHtml(
                      field
                    )}" data-val="${escapeHtml(opt)}" style="margin-left:6px;">${escapeHtml(opt)}</button>`
                )
                .join("")}
            </div>`
            )
            .join("")}
        </div>
      </div>`;
    conflictBox.querySelectorAll(".conflict-pick").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = document.getElementById(`f-${btn.dataset.field}`);
        if (input) input.value = btn.dataset.val;
      });
    });
  } else {
    conflictBox.innerHTML = "";
  }

  renderImages();
}

async function renderImages() {
  const variant = document.getElementById("image-variant-select").value;
  const container = document.getElementById("verify-images-list");
  container.innerHTML = "";

  for (const img of sessionData?.images || []) {
    const url =
      variant === "processed" && img.processed_image_url
        ? img.processed_image_url
        : img.image_url;

    const card = document.createElement("div");
    card.style.cssText = "border:1px solid var(--border);border-radius:8px;padding:8px;";
    card.innerHTML = `
      <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:6px;">
        <strong>${escapeHtml(img.side.toUpperCase())}</strong>
        <span style="color:var(--text-muted);">${img.width}×${img.height} | Blur ${img.blur_score ?? "-"}</span>
      </div>
      <div class="slot-preview" style="aspect-ratio:16/10;">Loading image...</div>
    `;
    container.appendChild(card);

    try {
      const blobUrl = await fetchProtectedImageUrl(url);
      card.querySelector(".slot-preview").innerHTML = `<img src="${blobUrl}" alt="${escapeHtml(img.side)}" />`;
    } catch {
      card.querySelector(".slot-preview").textContent = "Preview unavailable";
    }
  }
}

function collectPayload(verificationStatus, extra = {}) {
  const payload = {
    session_id: sessionData.session_id,
    raw_ocr_text: sessionData.raw_ocr_text || null,
    field_confidence: sessionData.field_confidence || {},
    ocr_status: sessionData.ocr_status || "success",
    verification_status: verificationStatus,
    ...extra,
  };
  for (const name of FIELD_NAMES) {
    const val = document.getElementById(`f-${name}`)?.value.trim() || null;
    payload[name] = val;
  }
  return payload;
}

function showDuplicateModal(matches) {
  const listEl = document.getElementById("duplicate-list");
  listEl.innerHTML = matches
    .map(
      (m) => `
    <div class="card" style="padding:12px;">
      <div style="font-weight:700;">#${m.id} — ${escapeHtml(m.full_name || "Unnamed")} (${escapeHtml(m.company_name || "No company")})</div>
      <div style="font-size:13px;color:var(--text-secondary);margin:4px 0;">
        Mobile: ${escapeHtml(m.mobile_number || "-")} | Email: ${escapeHtml(m.email || "-")}
      </div>
      <div style="font-size:12px;color:var(--warning);margin-bottom:8px;">
        Reasons: ${m.match_reasons.map(escapeHtml).join(", ")}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <a href="/admin/contact-details.html?id=${m.id}" class="btn btn-secondary btn-sm">Open Existing</a>
        <button type="button" class="btn btn-primary btn-sm dup-update-btn" data-id="${m.id}">Update This Contact</button>
      </div>
    </div>`
    )
    .join("");

  listEl.querySelectorAll(".dup-update-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("duplicate-modal").classList.remove("open");
      saveContact(pendingSaveStatus, { update_existing_id: Number(btn.dataset.id) });
    });
  });

  document.getElementById("duplicate-modal").classList.add("open");
}

async function saveContact(verificationStatus, extra = {}) {
  pendingSaveStatus = verificationStatus;
  try {
    setLoading(true, "Saving contact to MySQL...");
    const payload = collectPayload(verificationStatus, extra);
    const saved = await apiFetch("/api/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast("Contact saved successfully!", "success");
    window.location.href = `/admin/contact-details.html?id=${saved.id}`;
  } catch (err) {
    if (err.status === 409 && err.data?.detail?.matches) {
      showDuplicateModal(err.data.detail.matches);
    } else {
      showToast(err.message || "Failed to save contact", "error");
    }
  } finally {
    setLoading(false);
  }
}

function bindMobileVerificationTabs() {
  const tabs = document.querySelectorAll("#verify-mobile-tabs .mobile-seg-tab");
  const formCard = document.getElementById("verify-form-card");
  const imgCard = document.getElementById("verify-images-card");
  const ocrCard = document.getElementById("verify-ocr-card");
  const leftPanel = document.getElementById("verify-left-panel");

  const applyTab = (tabName) => {
    tabs.forEach((t) => t.classList.toggle("active", t.dataset.vtab === tabName));
    if (window.innerWidth > 960) {
      formCard.classList.remove("mobile-tab-hidden");
      leftPanel.classList.remove("mobile-tab-hidden");
      imgCard.classList.remove("mobile-tab-hidden");
      ocrCard.classList.remove("mobile-tab-hidden");
      return;
    }
    if (tabName === "form") {
      formCard.classList.remove("mobile-tab-hidden");
      leftPanel.classList.add("mobile-tab-hidden");
    } else if (tabName === "images") {
      formCard.classList.add("mobile-tab-hidden");
      leftPanel.classList.remove("mobile-tab-hidden");
      imgCard.classList.remove("mobile-tab-hidden");
      ocrCard.classList.add("mobile-tab-hidden");
    } else {
      formCard.classList.add("mobile-tab-hidden");
      leftPanel.classList.remove("mobile-tab-hidden");
      imgCard.classList.add("mobile-tab-hidden");
      ocrCard.classList.remove("mobile-tab-hidden");
    }
  };

  tabs.forEach((t) => t.addEventListener("click", () => applyTab(t.dataset.vtab)));
  window.addEventListener("resize", () => {
    const active = document.querySelector("#verify-mobile-tabs .mobile-seg-tab.active")?.dataset.vtab || "form";
    applyTab(active);
  });
  applyTab("form");
}

async function initVerification() {
  const user = await initAppShell("scanner", "Verify & Edit");
  if (!user) return;
  bindMobileVerificationTabs();

  const sessionId = getSessionId();
  if (!sessionId) {
    showToast("No scan session ID provided", "error");
    window.location.replace("/admin/scanner.html");
    return;
  }

  try {
    const cfg = await apiFetch("/api/settings");
    lowConfThreshold = Number(cfg.low_confidence_threshold || 0.78);
  } catch {}

  try {
    setLoading(true, "Loading extracted fields...");
    const data = await apiFetch(`/api/scan/${encodeURIComponent(sessionId)}`);
    populateForm(data);
  } catch (err) {
    showToast(err.message || "Could not load scan session", "error");
  } finally {
    setLoading(false);
  }

  document.getElementById("image-variant-select").addEventListener("change", renderImages);

  document.getElementById("reprocess-btn").addEventListener("click", async () => {
    try {
      setLoading(true, "Reprocessing images with PaddleOCR...");
      const updated = await apiFetch(`/api/scan/${encodeURIComponent(sessionId)}/reprocess`, {
        method: "POST",
      });
      populateForm(updated);
      showToast("OCR reprocessed successfully", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(false);
    }
  });

  document.getElementById("verify-form").addEventListener("submit", (e) => {
    e.preventDefault();
    saveContact("verified");
  });

  document.getElementById("save-draft-btn").addEventListener("click", () => {
    saveContact("draft");
  });

  document.getElementById("dup-close-btn").addEventListener("click", () => {
    document.getElementById("duplicate-modal").classList.remove("open");
  });
  document.getElementById("dup-cancel-btn").addEventListener("click", () => {
    document.getElementById("duplicate-modal").classList.remove("open");
  });
  document.getElementById("dup-save-new-btn").addEventListener("click", () => {
    document.getElementById("duplicate-modal").classList.remove("open");
    saveContact(pendingSaveStatus, { force_create: true });
  });
}

initVerification();

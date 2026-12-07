import {
  apiFetch,
  downloadProtectedFile,
  escapeHtml,
  fetchProtectedImageUrl,
  formatDate,
  initAppShell,
  showToast,
  verificationBadge,
} from "/js/api.js";

let currentCard = null;

function getContactId() {
  return Number(new URLSearchParams(window.location.search).get("id"));
}

async function renderImages() {
  const container = document.getElementById("detail-images");
  const variant = document.getElementById("detail-img-variant").value;
  const imgs = currentCard?.images || [];
  if (!imgs.length) {
    container.innerHTML = `<div style="color:var(--text-muted);font-size:13px;">No card images attached.</div>`;
    return;
  }

  container.innerHTML = "";
  for (const img of imgs) {
    const url =
      variant === "processed" && img.processed_image_url
        ? img.processed_image_url
        : img.image_url;
    const div = document.createElement("div");
    div.innerHTML = `<div style="font-size:12px;font-weight:700;margin-bottom:4px;">${escapeHtml(img.side.toUpperCase())}</div><div class="slot-preview">Loading...</div>`;
    container.appendChild(div);
    try {
      const blobUrl = await fetchProtectedImageUrl(url);
      div.querySelector(".slot-preview").innerHTML = `<img src="${blobUrl}" alt="${escapeHtml(img.side)}" />`;
    } catch {
      div.querySelector(".slot-preview").textContent = "Preview unavailable";
    }
  }
}

function populateContact(card) {
  currentCard = card;
  document.getElementById("detail-header-name").textContent = card.full_name || card.company_name || `Contact #${card.id}`;
  document.getElementById("detail-meta").textContent = `ID #${card.id} • Scanned: ${formatDate(card.scan_date)} • OCR: ${card.ocr_status}`;
  document.getElementById("detail-status-badge").innerHTML = verificationBadge(card.verification_status);
  document.getElementById("detail-raw-ocr").textContent = card.raw_ocr_text || "(No raw OCR text)";

  const pills = [];
  const primaryPhone = card.mobile_number || card.whatsapp_number || card.alternate_number;
  if (primaryPhone) {
    const digits = primaryPhone.replace(/[^\d+]/g, "");
    pills.push(`<a class="contact-pill" href="tel:${escapeHtml(digits)}">Call ${escapeHtml(primaryPhone)}</a>`);
  }
  const waNum = card.whatsapp_number || card.mobile_number;
  if (waNum) {
    const waDigits = waNum.replace(/\D/g, "");
    const waFull = waDigits.length === 10 ? `91${waDigits}` : waDigits;
    pills.push(`<a class="contact-pill wa" href="https://wa.me/${escapeHtml(waFull)}" target="_blank" rel="noopener">WhatsApp</a>`);
  }
  if (card.email) {
    pills.push(`<a class="contact-pill" href="mailto:${escapeHtml(card.email)}">Email</a>`);
  }
  if (card.website) {
    const url = /^https?:\/\//i.test(card.website) ? card.website : `https://${card.website}`;
    pills.push(`<a class="contact-pill" href="${escapeHtml(url)}" target="_blank" rel="noopener">Website</a>`);
  }
  const pillsEl = document.getElementById("detail-quick-pills");
  if (pillsEl) pillsEl.innerHTML = pills.join("");

  const form = document.getElementById("detail-form");
  for (const el of form.elements) {
    if (el.name && el.name in card) {
      el.value = card[el.name] || "";
    }
  }
  renderImages();
}

function bindMobileDetailTabs() {
  const tabs = document.querySelectorAll("#detail-mobile-tabs .mobile-seg-tab");
  const formPanel = document.getElementById("detail-form-panel");
  const mediaPanel = document.getElementById("detail-media-panel");

  const applyTab = (tabName) => {
    tabs.forEach((t) => t.classList.toggle("active", t.dataset.dtab === tabName));
    if (window.innerWidth > 960) {
      formPanel?.classList.remove("mobile-tab-hidden");
      mediaPanel?.classList.remove("mobile-tab-hidden");
      return;
    }
    if (tabName === "fields") {
      formPanel?.classList.remove("mobile-tab-hidden");
      mediaPanel?.classList.add("mobile-tab-hidden");
    } else {
      formPanel?.classList.add("mobile-tab-hidden");
      mediaPanel?.classList.remove("mobile-tab-hidden");
    }
  };
  tabs.forEach((t) => t.addEventListener("click", () => applyTab(t.dataset.dtab)));
  window.addEventListener("resize", () => {
    const active = document.querySelector("#detail-mobile-tabs .mobile-seg-tab.active")?.dataset.dtab || "fields";
    applyTab(active);
  });
  applyTab("fields");
}

async function initDetails() {
  const user = await initAppShell("contacts", "Contact Details");
  if (!user) return;
  bindMobileDetailTabs();

  const id = getContactId();
  if (!id) {
    window.location.replace("/admin/contacts.html");
    return;
  }

  try {
    const card = await apiFetch(`/api/contacts/${id}`);
    populateContact(card);
  } catch (err) {
    showToast(err.message, "error");
    return;
  }

  document.getElementById("detail-img-variant").addEventListener("change", renderImages);

  document.getElementById("detail-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = {};
    for (const [k, v] of formData.entries()) {
      payload[k] = String(v).trim() || null;
    }
    try {
      const updated = await apiFetch(`/api/contacts/${id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      populateContact(updated);
      showToast("Contact updated successfully", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("export-single-btn").addEventListener("click", async () => {
    try {
      await downloadProtectedFile("/api/export/selected?format=xlsx", {
        method: "POST",
        body: JSON.stringify({ card_ids: [id] }),
      }, `contact_${id}.xlsx`);
      showToast("Contact exported to Excel", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("export-single-csv-btn")?.addEventListener("click", async () => {
    try {
      await downloadProtectedFile("/api/export/selected?format=csv", {
        method: "POST",
        body: JSON.stringify({ card_ids: [id] }),
      }, `contact_${id}.csv`);
      showToast("Contact exported to CSV", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("delete-contact-btn").addEventListener("click", async () => {
    if (!confirm("Delete this contact permanently?")) return;
    try {
      await apiFetch(`/api/contacts/${id}`, { method: "DELETE" });
      showToast("Contact deleted", "success");
      window.location.replace("/admin/contacts.html");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

initDetails();

/* Standalone Mobile-App Scanner Flow: Capture -> Verify & Edit -> Saved */

const ALLOWED_TYPES = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp"]);
const FIELD_NAMES = [
  "full_name", "designation", "company_name",
  "mobile_number", "alternate_number", "whatsapp_number",
  "email", "alternate_email", "website", "address",
  "city", "state", "country", "pincode", "gst_number",
  "linkedin", "instagram", "facebook", "other_details",
];

const state = {
  sessionId: null,
  sessionToken: null,
  front: null,
  back: null,
  additional: [],
  cameraTarget: "front",
  facingMode: "environment",
  stream: null,
  cropTarget: null,
  cropRect: null,
  cropImg: null,
  dragging: false,
  dragStart: null,
  autoCompress: true,
  lowConfThreshold: 0.78,
  manualFirmName: "",
  sessionResult: null,
  pendingStatus: "verified",
};

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    document.body.appendChild(container);
  }
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function setLoading(open, text = "Processing...") {
  let overlay = document.getElementById("loading-overlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "loading-overlay";
    overlay.className = "loading-overlay";
    overlay.innerHTML = `<div class="card" style="text-align:center;min-width:220px;"><div class="spinner"></div><div id="loading-text" style="font-weight:600;"></div></div>`;
    document.body.appendChild(overlay);
  }
  document.getElementById("loading-text").textContent = text;
  overlay.classList.toggle("open", open);
}

async function scanFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (state.sessionToken) headers.set("X-Scan-Token", state.sessionToken);
  if (state.sessionId) headers.set("X-Scan-Session-Id", state.sessionId);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(url, { ...options, headers, credentials: "include" });
  const contentType = resp.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const data = await resp.json();
    if (!resp.ok) {
      const err = new Error(
        typeof data.detail === "string"
          ? data.detail
          : data.detail?.message || data.error || data.message || `Error (${resp.status})`
      );
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  const text = await resp.text();
  if (!resp.ok) {
    const cleanText = text.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
    const err = new Error(
      resp.status === 502 || resp.status === 504
        ? "Server is starting or timed out. Please try again in a few seconds."
        : cleanText.slice(0, 180) || `Request failed (${resp.status})`
    );
    err.status = resp.status;
    throw err;
  }
  return text;
}

function setStep(step) {
  document.getElementById("view-capture").classList.toggle("view-hidden", step !== 1);
  document.getElementById("view-verify").classList.toggle("view-hidden", step !== 2);
  document.getElementById("view-done").classList.toggle("view-hidden", step !== 3);

  const p1 = document.getElementById("pill-1");
  const p2 = document.getElementById("pill-2");
  const p3 = document.getElementById("pill-3");
  p1.className = `step-pill ${step === 1 ? "active" : "done"}`;
  p2.className = `step-pill ${step === 2 ? "active" : step > 2 ? "done" : ""}`;
  p3.className = `step-pill ${step === 3 ? "active" : ""}`;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

async function createSession() {
  const res = await scanFetch("/api/scan/session", { method: "POST" });
  state.sessionId = res.session_id;
  state.sessionToken = res.session_token;
}

function fileToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = reject;
    r.readAsDataURL(blob);
  });
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });
}

async function compressIfNeeded(blob, filename) {
  const dataUrl = await fileToDataUrl(blob);
  const img = await loadImage(dataUrl);
  const maxDim = 1800;
  const shouldCompress = document.getElementById("compress-toggle")?.checked ?? state.autoCompress;
  if (!shouldCompress || (img.width <= maxDim && img.height <= maxDim && blob.size <= 2.2 * 1024 * 1024)) {
    return { blob, dataUrl, name: filename };
  }
  const ratio = Math.min(maxDim / img.width, maxDim / img.height, 1);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(img.width * ratio);
  canvas.height = Math.round(img.height * ratio);
  canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
  const outBlob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.88));
  return {
    blob: outBlob,
    dataUrl: await fileToDataUrl(outBlob),
    name: `${filename.replace(/\.[^.]+$/, "")}.jpg`,
  };
}

async function setSlotImage(slot, blob, filename) {
  const processed = await compressIfNeeded(blob, filename || `${slot}.jpg`);
  const item = { side: slot, ...processed };
  if (slot === "front") state.front = item;
  else if (slot === "back") {
    state.back = item;
    document.getElementById("back-slot-card").classList.remove("view-hidden");
    document.getElementById("toggle-back-btn").classList.add("view-hidden");
  } else {
    state.additional.push(item);
  }
  renderSlots();
}

function renderSlots() {
  const fCard = document.getElementById("front-slot-card");
  const fPrev = document.getElementById("front-preview");
  const fEdit = document.getElementById("front-edit-actions");
  if (state.front) {
    fCard.classList.add("has-image");
    fPrev.innerHTML = `<img src="${state.front.dataUrl}" alt="Front" />`;
    fEdit.style.display = "flex";
  } else {
    fCard.classList.remove("has-image");
    fPrev.textContent = "No front image selected";
    fEdit.style.display = "none";
  }

  const bCard = document.getElementById("back-slot-card");
  const bPrev = document.getElementById("back-preview");
  const bEdit = document.getElementById("back-edit-actions");
  if (state.back) {
    bCard.classList.add("has-image");
    bPrev.innerHTML = `<img src="${state.back.dataUrl}" alt="Back" />`;
    bEdit.style.display = "flex";
  } else {
    bCard.classList.remove("has-image");
    bPrev.textContent = "No back image";
    bEdit.style.display = "none";
  }

  const addList = document.getElementById("additional-list");
  if (!state.additional.length) {
    addList.innerHTML = `<div style="color:var(--text-muted);font-size:12.5px;">No extra images added.</div>`;
  } else {
    addList.innerHTML = state.additional
      .map(
        (item, idx) => `
      <div class="slot-card has-image" style="padding:8px;">
        <div class="slot-preview" style="aspect-ratio:4/3;"><img src="${item.dataUrl}" alt="Extra ${idx + 1}" /></div>
        <div class="slot-edit-row">
          <button class="btn btn-secondary btn-sm" data-arot="${idx}" type="button">Rot</button>
          <button class="btn btn-secondary btn-sm" data-acrop="${idx}" type="button">Crop</button>
          <button class="btn btn-outline-danger btn-sm" data-adel="${idx}" type="button">Del</button>
        </div>
      </div>`
      )
      .join("");
    addList.querySelectorAll("[data-arot]").forEach((b) => b.addEventListener("click", () => rotateSlot("additional", Number(b.dataset.arot))));
    addList.querySelectorAll("[data-acrop]").forEach((b) => b.addEventListener("click", () => openCrop("additional", Number(b.dataset.acrop))));
    addList.querySelectorAll("[data-adel]").forEach((b) => b.addEventListener("click", () => { state.additional.splice(Number(b.dataset.adel), 1); renderSlots(); }));
  }

  const count = (state.front ? 1 : 0) + (state.back ? 1 : 0) + state.additional.length;
  document.getElementById("process-scan-btn").disabled = count === 0;
}

async function rotateSlot(slot, idx = null) {
  const item = slot === "front" ? state.front : slot === "back" ? state.back : state.additional[idx];
  if (!item) return;
  const img = await loadImage(item.dataUrl);
  const canvas = document.createElement("canvas");
  canvas.width = img.height;
  canvas.height = img.width;
  const ctx = canvas.getContext("2d");
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.rotate(Math.PI / 2);
  ctx.drawImage(img, -img.width / 2, -img.height / 2);
  item.blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  item.dataUrl = await fileToDataUrl(item.blob);
  renderSlots();
}

// -------- Camera & Native Fallback --------
function stopCamera() {
  if (state.stream) {
    state.stream.getTracks().forEach((t) => t.stop());
    state.stream = null;
  }
}

async function openCamera(target) {
  state.cameraTarget = target;
  if (!navigator.mediaDevices?.getUserMedia) {
    const fb = document.getElementById("native-cam-fallback");
    fb.value = "";
    fb.click();
    return;
  }
  document.getElementById("camera-modal-title").textContent =
    target === "front" ? "Capture Front Side" : target === "back" ? "Capture Back Side" : "Capture Extra Photo";
  document.getElementById("camera-modal").classList.add("open");
  stopCamera();
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: state.facingMode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      audio: false,
    });
    document.getElementById("camera-video").srcObject = state.stream;
  } catch {
    document.getElementById("camera-modal").classList.remove("open");
    const fb = document.getElementById("native-cam-fallback");
    fb.value = "";
    fb.click();
  }
}

// -------- Crop Modal --------
async function openCrop(slot, index = null) {
  const item = slot === "front" ? state.front : slot === "back" ? state.back : state.additional[index];
  if (!item) return;
  state.cropTarget = { slot, index };
  state.cropImg = await loadImage(item.dataUrl);
  const canvas = document.getElementById("crop-canvas");
  const scale = state.cropImg.width > 600 ? 600 / state.cropImg.width : 1;
  canvas.width = Math.round(state.cropImg.width * scale);
  canvas.height = Math.round(state.cropImg.height * scale);
  state.cropRect = {
    x: Math.round(canvas.width * 0.05),
    y: Math.round(canvas.height * 0.05),
    w: Math.round(canvas.width * 0.9),
    h: Math.round(canvas.height * 0.9),
  };
  drawCrop();
  document.getElementById("crop-modal").classList.add("open");
}

function drawCrop() {
  const canvas = document.getElementById("crop-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(state.cropImg, 0, 0, canvas.width, canvas.height);
  if (state.cropRect) {
    ctx.fillStyle = "rgba(15, 23, 42, 0.45)";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const { x, y, w, h } = state.cropRect;
    ctx.drawImage(
      state.cropImg,
      (x / canvas.width) * state.cropImg.width,
      (y / canvas.height) * state.cropImg.height,
      (w / canvas.width) * state.cropImg.width,
      (h / canvas.height) * state.cropImg.height,
      x, y, w, h
    );
    ctx.strokeStyle = "#3B82F6";
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x, y, w, h);
  }
}

function bindCrop() {
  const canvas = document.getElementById("crop-canvas");
  const coords = (e) => {
    const r = canvas.getBoundingClientRect();
    const cx = e.touches ? e.touches[0].clientX : e.clientX;
    const cy = e.touches ? e.touches[0].clientY : e.clientY;
    return {
      x: Math.max(0, Math.min(canvas.width, ((cx - r.left) / r.width) * canvas.width)),
      y: Math.max(0, Math.min(canvas.height, ((cy - r.top) / r.height) * canvas.height)),
    };
  };
  const start = (e) => { e.preventDefault(); state.dragging = true; state.dragStart = coords(e); };
  const move = (e) => {
    if (!state.dragging || !state.dragStart) return;
    e.preventDefault();
    const c = coords(e);
    state.cropRect = {
      x: Math.min(state.dragStart.x, c.x),
      y: Math.min(state.dragStart.y, c.y),
      w: Math.max(20, Math.abs(c.x - state.dragStart.x)),
      h: Math.max(20, Math.abs(c.y - state.dragStart.y)),
    };
    drawCrop();
  };
  const end = () => { state.dragging = false; };
  canvas.addEventListener("mousedown", start);
  window.addEventListener("mousemove", move);
  window.addEventListener("mouseup", end);
  canvas.addEventListener("touchstart", start, { passive: false });
  canvas.addEventListener("touchmove", move, { passive: false });
  canvas.addEventListener("touchend", end);
}

// -------- Upload & OCR --------
async function processCards() {
  const items = [];
  if (state.front) items.push(state.front);
  if (state.back) items.push(state.back);
  for (const a of state.additional) items.push(a);
  if (!items.length) return;

  state.manualFirmName = (document.getElementById("manual-firm-name")?.value || "").trim();

  try {
    setLoading(true, "Uploading card photos...");
    await createSession();

    const fd = new FormData();
    fd.append("session_id", state.sessionId);
    fd.append("sides", JSON.stringify(items.map((i) => i.side)));
    for (const i of items) fd.append("files[]", i.blob, i.name);

    await scanFetch("/api/scan/upload", { method: "POST", body: fd });
    setLoading(true, "Reading card with PaddleOCR...");
    const result = await scanFetch("/api/scan/process", {
      method: "POST",
      body: JSON.stringify({ session_id: state.sessionId }),
    });
    populateVerify(result);
    setStep(2);
  } catch (err) {
    showToast(err.message || "Scan failed", "error");
  } finally {
    setLoading(false);
  }
}

function populateVerify(data) {
  state.sessionResult = data;
  const fields = data.extracted_fields || {};
  const conf = data.field_confidence || {};

  for (const name of FIELD_NAMES) {
    const input = document.getElementById(`f-${name}`);
    if (!input) continue;
    input.value = fields[name] || "";
    input.classList.remove("low-confidence");
    const badge = document.getElementById(`conf-${name}`);
    if (badge) {
      const s = conf[name];
      if (typeof s === "number") {
        const pct = Math.round(s * 100);
        if (s < state.lowConfThreshold) {
          input.classList.add("low-confidence");
          badge.innerHTML = `<span class="badge badge-warning">Low (${pct}%)</span>`;
        } else {
          badge.innerHTML = `<span class="badge badge-success">${pct}%</span>`;
        }
      } else {
        badge.innerHTML = "";
      }
    }
  }

  // Apply user's pre-typed Firm / Company Name if provided, and show OCR suggestion if different
  const companyInput = document.getElementById("f-company_name");
  const companyBadge = document.getElementById("conf-company_name");
  const companyHint = document.getElementById("ocr-company-hint");
  const ocrCompany = (fields.company_name || "").trim();

  if (state.manualFirmName) {
    companyInput.value = state.manualFirmName;
    companyInput.classList.remove("low-confidence");
    if (companyBadge) companyBadge.innerHTML = `<span class="badge badge-info">Manual</span>`;
    if (companyHint && ocrCompany && ocrCompany.toLowerCase() !== state.manualFirmName.toLowerCase()) {
      companyHint.style.display = "block";
      companyHint.innerHTML = `OCR detected: <button type="button" class="btn btn-secondary btn-sm" id="use-ocr-firm-btn" style="min-height:26px;padding:2px 8px;font-size:12px;">Use "${escapeHtml(ocrCompany)}"</button>`;
      document.getElementById("use-ocr-firm-btn")?.addEventListener("click", () => {
        companyInput.value = ocrCompany;
      });
    } else if (companyHint) {
      companyHint.style.display = "none";
    }
  } else if (companyHint) {
    companyHint.style.display = "none";
  }

  document.getElementById("raw-ocr-text").textContent = data.raw_ocr_text || "(No text detected)";
  const imgErrors = [];
  document.getElementById("per-image-debug").innerHTML = (data.image_ocr_details || [])
    .map((d) => {
      if (d.error) imgErrors.push(`[${d.side}] ${d.error}`);
      return `• [${escapeHtml(d.side)}] ${d.line_count} lines (${Math.round((d.avg_confidence || 0) * 100)}%)${d.error ? ` — <span style="color:var(--danger);">${escapeHtml(d.error)}</span>` : ""}`;
    })
    .join("<br/>");

  const warnBox = document.getElementById("verify-warnings");
  const warnBlocks = [];
  if (data.ocr_status === "failed" || imgErrors.length) {
    warnBlocks.push(
      `<div class="alert alert-danger"><strong>OCR Issue:</strong><br/>${
        imgErrors.length
          ? imgErrors.map(escapeHtml).join("<br/>")
          : "No readable text detected. Try cropping tightly around the card or retaking in bright light."
      }</div>`
    );
  }
  if (data.quality_warnings?.length) {
    warnBlocks.push(
      `<div class="alert alert-warning"><strong>Image Quality Warning:</strong><br/>${data.quality_warnings.map((w) => `• ${escapeHtml(w.message)}`).join("<br/>")}</div>`
    );
  }
  warnBox.innerHTML = warnBlocks.join("");

  const cBox = document.getElementById("verify-conflicts");
  const cEntries = Object.entries(data.conflicts || {});
  if (cEntries.length) {
    const fieldLabel = (k) => k.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
    cBox.innerHTML = `<div class="alert alert-warning"><strong>Multiple Options Detected (tap to use):</strong><div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;">${cEntries
      .map(
        ([f, opts]) => `
        <div>
          <div style="font-size:12px;font-weight:700;margin-bottom:4px;">${escapeHtml(fieldLabel(f))}:</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            ${opts.map((o) => `<button type="button" class="btn btn-secondary btn-sm c-pick" data-f="${escapeHtml(f)}" data-v="${escapeHtml(o)}">${escapeHtml(o)}</button>`).join("")}
          </div>
        </div>`
      )
      .join("")}</div></div>`;
    cBox.querySelectorAll(".c-pick").forEach((b) =>
      b.addEventListener("click", () => {
        const el = document.getElementById(`f-${b.dataset.f}`);
        if (el) el.value = b.dataset.v;
      })
    );
  } else {
    cBox.innerHTML = "";
  }

  renderVerifyImages();
}

async function renderVerifyImages() {
  const variant = document.getElementById("image-variant-select").value;
  const list = document.getElementById("verify-images-list");
  list.innerHTML = "";
  for (const img of state.sessionResult?.images || []) {
    const url = (variant === "processed" && img.processed_image_url ? img.processed_image_url : img.image_url) + `&scan_token=${encodeURIComponent(state.sessionToken)}`;
    const div = document.createElement("div");
    div.innerHTML = `<div style="font-size:12px;font-weight:700;margin-bottom:4px;">${escapeHtml(img.side.toUpperCase())}</div><div class="slot-preview"><img src="${url}" alt="${escapeHtml(img.side)}" /></div>`;
    list.appendChild(div);
  }
}

async function saveCard(status, extra = {}) {
  state.pendingStatus = status;
  const payload = {
    session_id: state.sessionId,
    raw_ocr_text: state.sessionResult?.raw_ocr_text || null,
    field_confidence: state.sessionResult?.field_confidence || {},
    ocr_status: state.sessionResult?.ocr_status || "success",
    verification_status: status,
    ...extra,
  };
  for (const name of FIELD_NAMES) {
    payload[name] = document.getElementById(`f-${name}`)?.value.trim() || null;
  }

  try {
    setLoading(true, "Saving contact...");
    const saved = await scanFetch("/api/contacts", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    document.getElementById("saved-summary").innerHTML = `
      <div><strong>Name:</strong> ${escapeHtml(saved.full_name || "-")}</div>
      <div><strong>Company:</strong> ${escapeHtml(saved.company_name || "-")}</div>
      <div><strong>Mobile:</strong> ${escapeHtml(saved.mobile_number || "-")}</div>
      <div><strong>Email:</strong> ${escapeHtml(saved.email || "-")}</div>
      <div><strong>Status:</strong> ${escapeHtml(saved.verification_status)}</div>
    `;
    setStep(3);
  } catch (err) {
    if (err.status === 409 && err.data?.detail?.matches) {
      showDuplicateModal(err.data.detail.matches);
    } else {
      showToast(err.message || "Failed to save", "error");
    }
  } finally {
    setLoading(false);
  }
}

function showDuplicateModal(matches) {
  const list = document.getElementById("duplicate-list");
  list.innerHTML = matches
    .map(
      (m) => `
    <div class="card" style="padding:12px;">
      <div style="font-weight:700;">${escapeHtml(m.full_name || "Unnamed")} (${escapeHtml(m.company_name || "-")})</div>
      <div style="font-size:12.5px;color:var(--text-secondary);">Mob: ${escapeHtml(m.mobile_number || "-")} • ${escapeHtml(m.email || "-")}</div>
      <div style="font-size:12px;color:var(--warning);margin:4px 0 8px;">${m.match_reasons.map(escapeHtml).join(", ")}</div>
      <button type="button" class="btn btn-primary btn-sm dup-upd" data-id="${m.id}">Update Existing Contact</button>
    </div>`
    )
    .join("");
  list.querySelectorAll(".dup-upd").forEach((b) =>
    b.addEventListener("click", () => {
      document.getElementById("duplicate-modal").classList.remove("open");
      saveCard(state.pendingStatus, { update_existing_id: Number(b.dataset.id) });
    })
  );
  document.getElementById("duplicate-modal").classList.add("open");
}

function resetAll() {
  state.sessionId = null;
  state.sessionToken = null;
  state.front = null;
  state.back = null;
  state.additional = [];
  state.manualFirmName = "";
  state.sessionResult = null;
  const firmInput = document.getElementById("manual-firm-name");
  if (firmInput) firmInput.value = "";
  document.getElementById("back-slot-card").classList.add("view-hidden");
  document.getElementById("toggle-back-btn").classList.remove("view-hidden");
  renderSlots();
  setStep(1);
}

function handleFiles(files, slot) {
  for (const f of Array.from(files || [])) {
    const ext = f.name.split(".").pop()?.toLowerCase();
    if (!ALLOWED_TYPES.has(f.type) && !["jpg", "jpeg", "png", "webp"].includes(ext)) {
      showToast(`Unsupported file: ${f.name}`, "error");
      continue;
    }
    setSlotImage(slot, f, f.name);
  }
}

async function init() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  try {
    const cfg = await fetch("/api/scan/public-settings").then((r) => r.json());
    state.autoCompress = Boolean(cfg.auto_compress_client);
    state.lowConfThreshold = Number(cfg.low_confidence_threshold || 0.78);
    document.getElementById("compress-toggle").checked = state.autoCompress;
  } catch {}

  renderSlots();
  bindCrop();

  document.getElementById("toggle-back-btn").addEventListener("click", () => {
    document.getElementById("back-slot-card").classList.remove("view-hidden");
    document.getElementById("toggle-back-btn").classList.add("view-hidden");
  });

  document.getElementById("front-camera-btn").addEventListener("click", () => openCamera("front"));
  document.getElementById("front-retake-btn").addEventListener("click", () => openCamera("front"));
  document.getElementById("front-rotate-btn").addEventListener("click", () => rotateSlot("front"));
  document.getElementById("front-crop-btn").addEventListener("click", () => openCrop("front"));
  document.getElementById("front-remove-btn").addEventListener("click", () => { state.front = null; renderSlots(); });
  document.getElementById("front-file-input").addEventListener("change", (e) => { handleFiles(e.target.files, "front"); e.target.value = ""; });

  document.getElementById("back-camera-btn").addEventListener("click", () => openCamera("back"));
  document.getElementById("back-retake-btn").addEventListener("click", () => openCamera("back"));
  document.getElementById("back-rotate-btn").addEventListener("click", () => rotateSlot("back"));
  document.getElementById("back-crop-btn").addEventListener("click", () => openCrop("back"));
  document.getElementById("back-remove-btn").addEventListener("click", () => { state.back = null; renderSlots(); });
  document.getElementById("back-file-input").addEventListener("change", (e) => { handleFiles(e.target.files, "back"); e.target.value = ""; });

  document.getElementById("add-camera-btn").addEventListener("click", () => openCamera("additional"));
  document.getElementById("additional-file-input").addEventListener("change", (e) => { handleFiles(e.target.files, "additional"); e.target.value = ""; });
  document.getElementById("native-cam-fallback").addEventListener("change", (e) => { handleFiles(e.target.files, state.cameraTarget); e.target.value = ""; });

  document.getElementById("camera-close-btn").addEventListener("click", () => { stopCamera(); document.getElementById("camera-modal").classList.remove("open"); });
  document.getElementById("camera-switch-btn").addEventListener("click", () => {
    state.facingMode = state.facingMode === "environment" ? "user" : "environment";
    openCamera(state.cameraTarget);
  });
  document.getElementById("camera-capture-btn").addEventListener("click", async () => {
    const v = document.getElementById("camera-video");
    if (!v.videoWidth) return;
    const stage = document.getElementById("camera-stage");
    const guide = document.getElementById("camera-guide");
    const autoFrame = document.getElementById("camera-auto-frame")?.checked ?? true;

    let sx = 0, sy = 0, sw = v.videoWidth, sh = v.videoHeight;
    if (autoFrame && stage && guide) {
      const sr = stage.getBoundingClientRect();
      const gr = guide.getBoundingClientRect();
      if (sr.width > 0 && sr.height > 0 && gr.width > 0 && gr.height > 0) {
        const scale = Math.max(sr.width / v.videoWidth, sr.height / v.videoHeight);
        const offX = (v.videoWidth * scale - sr.width) / 2;
        const offY = (v.videoHeight * scale - sr.height) / 2;
        const gx = (gr.left - sr.left + offX) / scale;
        const gy = (gr.top - sr.top + offY) / scale;
        const gw = gr.width / scale;
        const gh = gr.height / scale;
        // Crop tightly to the visible card guide frame (tiny 1.5-2% margin so edges don't clip)
        const padX = gw * 0.015;
        const padY = gh * 0.02;
        sx = Math.max(0, Math.round(gx - padX));
        sy = Math.max(0, Math.round(gy - padY));
        sw = Math.min(v.videoWidth - sx, Math.round(gw + padX * 2));
        sh = Math.min(v.videoHeight - sy, Math.round(gh + padY * 2));
      }
    }

    const c = document.createElement("canvas");
    c.width = Math.max(1, sw);
    c.height = Math.max(1, sh);
    c.getContext("2d").drawImage(v, sx, sy, sw, sh, 0, 0, c.width, c.height);
    const blob = await new Promise((resolve) => c.toBlob(resolve, "image/jpeg", 0.93));
    stopCamera();
    document.getElementById("camera-modal").classList.remove("open");
    await setSlotImage(state.cameraTarget, blob, `${state.cameraTarget}_${Date.now()}.jpg`);
  });

  document.getElementById("crop-close-btn").addEventListener("click", () => document.getElementById("crop-modal").classList.remove("open"));
  document.getElementById("crop-reset-btn").addEventListener("click", () => {
    const c = document.getElementById("crop-canvas");
    state.cropRect = { x: 0, y: 0, w: c.width, h: c.height };
    drawCrop();
  });
  document.getElementById("crop-apply-btn").addEventListener("click", async () => {
    const c = document.getElementById("crop-canvas");
    const r = state.cropRect;
    if (!r || !state.cropTarget) return;
    const sx = Math.round((r.x / c.width) * state.cropImg.width);
    const sy = Math.round((r.y / c.height) * state.cropImg.height);
    const sw = Math.round((r.w / c.width) * state.cropImg.width);
    const sh = Math.round((r.h / c.height) * state.cropImg.height);
    const out = document.createElement("canvas");
    out.width = sw;
    out.height = sh;
    out.getContext("2d").drawImage(state.cropImg, sx, sy, sw, sh, 0, 0, sw, sh);
    const blob = await new Promise((resolve) => out.toBlob(resolve, "image/jpeg", 0.92));
    const { slot, index } = state.cropTarget;
    const item = slot === "front" ? state.front : slot === "back" ? state.back : state.additional[index];
    if (item) {
      item.blob = blob;
      item.dataUrl = await fileToDataUrl(blob);
    }
    document.getElementById("crop-modal").classList.remove("open");
    renderSlots();
  });

  document.getElementById("process-scan-btn").addEventListener("click", processCards);
  document.getElementById("app-reset-btn").addEventListener("click", resetAll);
  document.getElementById("scan-another-btn").addEventListener("click", resetAll);
  document.getElementById("verify-back-btn").addEventListener("click", () => setStep(1));

  document.querySelectorAll("#verify-seg-tabs .mobile-seg-tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#verify-seg-tabs .mobile-seg-tab").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const t = btn.dataset.tab;
      document.getElementById("tab-form").classList.toggle("view-hidden", t !== "form");
      document.getElementById("tab-images").classList.toggle("view-hidden", t !== "images");
      document.getElementById("tab-ocr").classList.toggle("view-hidden", t !== "ocr");
    });
  });

  document.getElementById("image-variant-select").addEventListener("change", renderVerifyImages);
  document.getElementById("reprocess-btn").addEventListener("click", async () => {
    try {
      setLoading(true, "Reprocessing OCR...");
      const updated = await scanFetch(`/api/scan/${encodeURIComponent(state.sessionId)}/reprocess`, { method: "POST" });
      populateVerify(updated);
      showToast("OCR reprocessed", "success");
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      setLoading(false);
    }
  });

  document.getElementById("confirm-save-btn").addEventListener("click", () => saveCard("verified"));
  document.getElementById("save-draft-btn").addEventListener("click", () => saveCard("draft"));

  document.getElementById("dup-close-btn").addEventListener("click", () => document.getElementById("duplicate-modal").classList.remove("open"));
  document.getElementById("dup-cancel-btn").addEventListener("click", () => document.getElementById("duplicate-modal").classList.remove("open"));
  document.getElementById("dup-save-new-btn").addEventListener("click", () => {
    document.getElementById("duplicate-modal").classList.remove("open");
    saveCard(state.pendingStatus, { force_create: true });
  });
}

init();

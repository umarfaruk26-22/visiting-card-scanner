import {
  apiFetch,
  escapeHtml,
  initAppShell,
  setLoading,
  showToast,
} from "/js/api.js";

const ALLOWED_TYPES = new Set(["image/jpeg", "image/jpg", "image/png", "image/webp"]);

const state = {
  sessionId: null,
  front: null,       // { id, side, file, blob, dataUrl, name }
  back: null,
  additional: [],    // array of items
  cameraTarget: "front",
  facingMode: "environment",
  stream: null,
  cropTarget: null,  // { slot, index }
  cropRect: null,
  cropImg: null,
  dragging: false,
  dragStart: null,
};

async function createNewSession() {
  const res = await apiFetch("/api/scan/session", { method: "POST" });
  state.sessionId = res.session_id;
  document.getElementById("session-badge").textContent = `Session: ${state.sessionId.slice(0, 8)}...`;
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

async function compressImageIfNeeded(blob, filename) {
  const shouldCompress = document.getElementById("compress-toggle")?.checked ?? true;
  const dataUrl = await fileToDataUrl(blob);
  const img = await loadImage(dataUrl);

  const maxDim = 1800;
  const needsResize = shouldCompress && (img.width > maxDim || img.height > maxDim || blob.size > 2.2 * 1024 * 1024);
  if (!needsResize) {
    return { blob, dataUrl, name: filename };
  }

  let w = img.width;
  let h = img.height;
  if (w > maxDim || h > maxDim) {
    const ratio = Math.min(maxDim / w, maxDim / h);
    w = Math.round(w * ratio);
    h = Math.round(h * ratio);
  }
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, w, h);

  const compressedBlob = await new Promise((resolve) =>
    canvas.toBlob(resolve, "image/jpeg", 0.88)
  );
  const newUrl = await fileToDataUrl(compressedBlob);
  const base = filename.replace(/\.[^.]+$/, "");
  return { blob: compressedBlob, dataUrl: newUrl, name: `${base}.jpg` };
}

async function setSlotImage(slot, blob, filename, index = null) {
  const processed = await compressImageIfNeeded(blob, filename || `${slot}.jpg`);
  const item = {
    side: slot,
    blob: processed.blob,
    dataUrl: processed.dataUrl,
    name: processed.name,
  };
  if (slot === "front") state.front = item;
  else if (slot === "back") state.back = item;
  else if (index !== null && state.additional[index]) state.additional[index] = item;
  else state.additional.push(item);

  renderSlots();
}

function renderSlots() {
  // Front
  const frontCard = document.getElementById("front-slot-card");
  const frontPreview = document.getElementById("front-preview");
  const frontEdit = document.getElementById("front-edit-actions");
  if (state.front) {
    frontCard.classList.add("has-image");
    frontPreview.innerHTML = `<img src="${state.front.dataUrl}" alt="Front preview" />`;
    frontEdit.style.display = "flex";
  } else {
    frontCard.classList.remove("has-image");
    frontPreview.textContent = "No front image selected";
    frontEdit.style.display = "none";
  }

  // Back
  const backCard = document.getElementById("back-slot-card");
  const backPreview = document.getElementById("back-preview");
  const backEdit = document.getElementById("back-edit-actions");
  if (state.back) {
    backCard.classList.add("has-image");
    backPreview.innerHTML = `<img src="${state.back.dataUrl}" alt="Back preview" />`;
    backEdit.style.display = "flex";
  } else {
    backCard.classList.remove("has-image");
    backPreview.textContent = "No back image (optional)";
    backEdit.style.display = "none";
  }

  // Additional
  const addList = document.getElementById("additional-list");
  if (!state.additional.length) {
    addList.innerHTML = `<div style="color:var(--text-muted);font-size:13px;">No additional images added.</div>`;
  } else {
    addList.innerHTML = state.additional
      .map(
        (item, idx) => `
      <div class="slot-card has-image" style="padding:10px;">
        <div style="font-size:12px;font-weight:600;display:flex;justify-content:space-between;">
          <span>Additional #${idx + 1}</span>
          <span style="color:var(--text-muted);">${Math.round(item.blob.size / 1024)} KB</span>
        </div>
        <div class="slot-preview" style="aspect-ratio:4/3;">
          <img src="${item.dataUrl}" alt="Additional ${idx + 1}" />
        </div>
        <div class="slot-actions">
          <button class="btn btn-secondary btn-sm" data-add-rot="${idx}" type="button">Rotate</button>
          <button class="btn btn-secondary btn-sm" data-add-crop="${idx}" type="button">Crop</button>
          <button class="btn btn-outline-danger btn-sm" data-add-del="${idx}" type="button">Remove</button>
        </div>
      </div>`
      )
      .join("");

    addList.querySelectorAll("[data-add-rot]").forEach((b) => {
      b.addEventListener("click", () => rotateSlot("additional", Number(b.dataset.addRot)));
    });
    addList.querySelectorAll("[data-add-crop]").forEach((b) => {
      b.addEventListener("click", () => openCropModal("additional", Number(b.dataset.addCrop)));
    });
    addList.querySelectorAll("[data-add-del]").forEach((b) => {
      b.addEventListener("click", () => {
        state.additional.splice(Number(b.dataset.addDel), 1);
        renderSlots();
      });
    });
  }

  const totalSelected = (state.front ? 1 : 0) + (state.back ? 1 : 0) + state.additional.length;
  document.getElementById("process-scan-btn").disabled = totalSelected === 0;
}

async function rotateSlot(slot, index = null) {
  const item = slot === "front" ? state.front : slot === "back" ? state.back : state.additional[index];
  if (!item) return;

  const img = await loadImage(item.dataUrl);
  const canvas = document.createElement("canvas");
  canvas.width = img.height;
  canvas.height = img.width;
  const ctx = canvas.getContext("2d");
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.rotate(Math.PI / 2);
  ctx.drawImage(img, -img.width / 2, -img.height / 2);

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  const dataUrl = await fileToDataUrl(blob);
  item.blob = blob;
  item.dataUrl = dataUrl;
  renderSlots();
}

// -------- Camera Modal (with Native Mobile Camera Fallback over HTTP LAN) --------
function triggerNativeCameraFallback(target) {
  state.cameraTarget = target;
  const input = document.getElementById("native-cam-fallback");
  if (input) {
    input.value = "";
    input.click();
  }
}

async function startCameraStream() {
  stopCameraStream();
  if (!navigator.mediaDevices?.getUserMedia) {
    closeCameraModal();
    triggerNativeCameraFallback(state.cameraTarget);
    return;
  }
  try {
    state.stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: state.facingMode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      audio: false,
    });
    document.getElementById("camera-video").srcObject = state.stream;
  } catch {
    closeCameraModal();
    triggerNativeCameraFallback(state.cameraTarget);
  }
}

function stopCameraStream() {
  if (state.stream) {
    state.stream.getTracks().forEach((t) => t.stop());
    state.stream = null;
  }
}

function openCameraModal(target) {
  state.cameraTarget = target;
  document.getElementById("camera-modal-title").textContent =
    target === "front" ? "Capture Front Side" : target === "back" ? "Capture Back Side" : "Capture Additional Image";
  document.getElementById("camera-modal").classList.add("open");
  startCameraStream();
}

function closeCameraModal() {
  stopCameraStream();
  document.getElementById("camera-modal").classList.remove("open");
}

// -------- Crop Modal --------
async function openCropModal(slot, index = null) {
  const item = slot === "front" ? state.front : slot === "back" ? state.back : state.additional[index];
  if (!item) return;

  state.cropTarget = { slot, index };
  const img = await loadImage(item.dataUrl);
  state.cropImg = img;

  const canvas = document.getElementById("crop-canvas");
  const maxW = 600;
  const scale = img.width > maxW ? maxW / img.width : 1;
  canvas.width = Math.round(img.width * scale);
  canvas.height = Math.round(img.height * scale);

  state.cropRect = {
    x: Math.round(canvas.width * 0.05),
    y: Math.round(canvas.height * 0.05),
    w: Math.round(canvas.width * 0.9),
    h: Math.round(canvas.height * 0.9),
  };
  drawCropCanvas();
  document.getElementById("crop-modal").classList.add("open");
}

function drawCropCanvas() {
  const canvas = document.getElementById("crop-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(state.cropImg, 0, 0, canvas.width, canvas.height);

  if (state.cropRect) {
    ctx.fillStyle = "rgba(15, 23, 42, 0.45)";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const { x, y, w, h } = state.cropRect;
    ctx.clearRect(x, y, w, h);
    ctx.drawImage(
      state.cropImg,
      (x / canvas.width) * state.cropImg.width,
      (y / canvas.height) * state.cropImg.height,
      (w / canvas.width) * state.cropImg.width,
      (h / canvas.height) * state.cropImg.height,
      x,
      y,
      w,
      h
    );
    ctx.strokeStyle = "#3B82F6";
    ctx.lineWidth = 2.5;
    ctx.strokeRect(x, y, w, h);
  }
}

function getCanvasCoords(canvas, evt) {
  const rect = canvas.getBoundingClientRect();
  const clientX = evt.touches ? evt.touches[0].clientX : evt.clientX;
  const clientY = evt.touches ? evt.touches[0].clientY : evt.clientY;
  return {
    x: Math.max(0, Math.min(canvas.width, ((clientX - rect.left) / rect.width) * canvas.width)),
    y: Math.max(0, Math.min(canvas.height, ((clientY - rect.top) / rect.height) * canvas.height)),
  };
}

function bindCropInteractions() {
  const canvas = document.getElementById("crop-canvas");
  const onStart = (e) => {
    e.preventDefault();
    state.dragging = true;
    state.dragStart = getCanvasCoords(canvas, e);
  };
  const onMove = (e) => {
    if (!state.dragging || !state.dragStart) return;
    e.preventDefault();
    const cur = getCanvasCoords(canvas, e);
    state.cropRect = {
      x: Math.min(state.dragStart.x, cur.x),
      y: Math.min(state.dragStart.y, cur.y),
      w: Math.max(20, Math.abs(cur.x - state.dragStart.x)),
      h: Math.max(20, Math.abs(cur.y - state.dragStart.y)),
    };
    drawCropCanvas();
  };
  const onEnd = () => {
    state.dragging = false;
  };

  canvas.addEventListener("mousedown", onStart);
  window.addEventListener("mousemove", onMove);
  window.addEventListener("mouseup", onEnd);
  canvas.addEventListener("touchstart", onStart, { passive: false });
  canvas.addEventListener("touchmove", onMove, { passive: false });
  canvas.addEventListener("touchend", onEnd);
}

async function applyCrop() {
  const canvas = document.getElementById("crop-canvas");
  const r = state.cropRect;
  if (!r || !state.cropTarget || r.w < 20 || r.h < 20) return;

  const scaleX = state.cropImg.width / canvas.width;
  const scaleY = state.cropImg.height / canvas.height;
  const sx = Math.round(r.x * scaleX);
  const sy = Math.round(r.y * scaleY);
  const sw = Math.round(r.w * scaleX);
  const sh = Math.round(r.h * scaleY);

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
}

function handleFileInput(fileList, slot) {
  const files = Array.from(fileList || []);
  for (const file of files) {
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!ALLOWED_TYPES.has(file.type) && !["jpg", "jpeg", "png", "webp"].includes(ext)) {
      showToast(`Unsupported file format: ${file.name}. Use JPG, PNG, or WEBP.`, "error");
      continue;
    }
    setSlotImage(slot, file, file.name);
  }
}

async function uploadAndProcess() {
  const items = [];
  if (state.front) items.push(state.front);
  if (state.back) items.push(state.back);
  for (const a of state.additional) items.push(a);

  if (!items.length) {
    showToast("Please capture or upload at least one image.", "warning");
    return;
  }

  try {
    setLoading(true, "Uploading & preprocessing card images...");
    if (!state.sessionId) {
      await createNewSession();
    }

    const formData = new FormData();
    formData.append("session_id", state.sessionId);
    formData.append("sides", JSON.stringify(items.map((i) => i.side)));
    for (const i of items) {
      formData.append("files[]", i.blob, i.name);
    }

    const uploadRes = await apiFetch("/api/scan/upload", {
      method: "POST",
      body: formData,
    });

    const warnBox = document.getElementById("quality-warning-box");
    if (uploadRes.quality_warnings?.length) {
      warnBox.innerHTML =
        `<strong>Image Quality Warning:</strong><br/>` +
        uploadRes.quality_warnings
          .map((w) => `• [${escapeHtml(w.side)}] ${escapeHtml(w.message)}`)
          .join("<br/>");
      warnBox.style.display = "block";
    } else {
      warnBox.style.display = "none";
    }

    setLoading(true, "Running PaddleOCR & extracting fields...");
    await apiFetch("/api/scan/process", {
      method: "POST",
      body: JSON.stringify({ session_id: state.sessionId }),
    });

    const manualFirm = (document.getElementById("admin-manual-firm")?.value || "").trim();
    if (manualFirm) {
      sessionStorage.setItem(`firm_override_${state.sessionId}`, manualFirm);
    } else {
      sessionStorage.removeItem(`firm_override_${state.sessionId}`);
    }

    window.location.href = `/admin/verification.html?session_id=${encodeURIComponent(state.sessionId)}`;
  } catch (err) {
    showToast(err.message || "Scan failed", "error");
  } finally {
    setLoading(false);
  }
}

async function initScanner() {
  const user = await initAppShell("scanner", "Scan Visiting Card");
  if (!user) return;

  try {
    const appCfg = await apiFetch("/api/settings");
    document.getElementById("compress-toggle").checked = Boolean(appCfg.auto_compress_client);
  } catch {}

  await createNewSession();
  renderSlots();
  bindCropInteractions();

  document.getElementById("reset-session-btn").addEventListener("click", async () => {
    state.front = null;
    state.back = null;
    state.additional = [];
    const firmEl = document.getElementById("admin-manual-firm");
    if (firmEl) firmEl.value = "";
    document.getElementById("quality-warning-box").style.display = "none";
    await createNewSession();
    renderSlots();
    showToast("Started new scan session", "info");
  });

  // Front controls
  document.getElementById("front-camera-btn").addEventListener("click", () => openCameraModal("front"));
  document.getElementById("front-retake-btn").addEventListener("click", () => openCameraModal("front"));
  document.getElementById("front-rotate-btn").addEventListener("click", () => rotateSlot("front"));
  document.getElementById("front-crop-btn").addEventListener("click", () => openCropModal("front"));
  document.getElementById("front-remove-btn").addEventListener("click", () => { state.front = null; renderSlots(); });
  document.getElementById("front-file-input").addEventListener("change", (e) => {
    handleFileInput(e.target.files, "front");
    e.target.value = "";
  });

  // Back controls
  document.getElementById("back-camera-btn").addEventListener("click", () => openCameraModal("back"));
  document.getElementById("back-retake-btn").addEventListener("click", () => openCameraModal("back"));
  document.getElementById("back-rotate-btn").addEventListener("click", () => rotateSlot("back"));
  document.getElementById("back-crop-btn").addEventListener("click", () => openCropModal("back"));
  document.getElementById("back-remove-btn").addEventListener("click", () => { state.back = null; renderSlots(); });
  document.getElementById("back-file-input").addEventListener("change", (e) => {
    handleFileInput(e.target.files, "back");
    e.target.value = "";
  });

  // Additional controls
  document.getElementById("add-camera-btn").addEventListener("click", () => openCameraModal("additional"));
  document.getElementById("additional-file-input").addEventListener("change", (e) => {
    handleFileInput(e.target.files, "additional");
    e.target.value = "";
  });
  document.getElementById("native-cam-fallback")?.addEventListener("change", (e) => {
    handleFileInput(e.target.files, state.cameraTarget);
    e.target.value = "";
  });

  // Camera modal actions
  document.getElementById("camera-close-btn").addEventListener("click", closeCameraModal);
  document.getElementById("camera-switch-btn").addEventListener("click", () => {
    state.facingMode = state.facingMode === "environment" ? "user" : "environment";
    startCameraStream();
  });
  document.getElementById("camera-capture-btn").addEventListener("click", async () => {
    const video = document.getElementById("camera-video");
    if (!video.videoWidth) return;
    const stage = document.getElementById("camera-stage");
    const guide = document.getElementById("camera-guide");
    const autoFrame = document.getElementById("camera-auto-frame")?.checked ?? true;

    let sx = 0, sy = 0, sw = video.videoWidth, sh = video.videoHeight;
    if (autoFrame && stage && guide) {
      const sr = stage.getBoundingClientRect();
      const gr = guide.getBoundingClientRect();
      if (sr.width > 0 && sr.height > 0 && gr.width > 0 && gr.height > 0) {
        const scale = Math.max(sr.width / video.videoWidth, sr.height / video.videoHeight);
        const offX = (video.videoWidth * scale - sr.width) / 2;
        const offY = (video.videoHeight * scale - sr.height) / 2;
        const gx = (gr.left - sr.left + offX) / scale;
        const gy = (gr.top - sr.top + offY) / scale;
        const gw = gr.width / scale;
        const gh = gr.height / scale;
        // Crop tightly to the visible card guide frame (tiny 1.5-2% margin so edges don't clip)
        const padX = gw * 0.015;
        const padY = gh * 0.02;
        sx = Math.max(0, Math.round(gx - padX));
        sy = Math.max(0, Math.round(gy - padY));
        sw = Math.min(video.videoWidth - sx, Math.round(gw + padX * 2));
        sh = Math.min(video.videoHeight - sy, Math.round(gh + padY * 2));
      }
    }

    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, sw);
    canvas.height = Math.max(1, sh);
    canvas.getContext("2d").drawImage(video, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.93));
    await setSlotImage(state.cameraTarget, blob, `${state.cameraTarget}_${Date.now()}.jpg`);
    closeCameraModal();
  });

  // Crop modal actions
  document.getElementById("crop-close-btn").addEventListener("click", () => {
    document.getElementById("crop-modal").classList.remove("open");
  });
  document.getElementById("crop-reset-btn").addEventListener("click", () => {
    const canvas = document.getElementById("crop-canvas");
    state.cropRect = { x: 0, y: 0, w: canvas.width, h: canvas.height };
    drawCropCanvas();
  });
  document.getElementById("crop-apply-btn").addEventListener("click", applyCrop);

  // Submit
  document.getElementById("process-scan-btn").addEventListener("click", uploadAndProcess);
}

initScanner();

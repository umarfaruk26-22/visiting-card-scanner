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

const state = {
  page: 1,
  pageSize: 15,
  totalPages: 1,
  selectedIds: new Set(),
  currentItems: [],
};

function updateSelectedBtn() {
  const btn = document.getElementById("export-selected-btn");
  btn.textContent = `Export Selected (${state.selectedIds.size})`;
  btn.disabled = state.selectedIds.size === 0;
}

async function openOriginalImagesModal(cardId) {
  const card = state.currentItems.find((c) => c.id === cardId);
  const body = document.getElementById("orig-img-body");
  if (!card || !card.images?.length) {
    body.innerHTML = `<div style="color:var(--text-muted);padding:16px;">No card images attached to this manual contact.</div>`;
    document.getElementById("orig-img-modal").classList.add("open");
    return;
  }

  body.innerHTML = `<div style="color:var(--text-muted);">Loading images...</div>`;
  document.getElementById("orig-img-modal").classList.add("open");

  const nodes = [];
  for (const img of card.images) {
    try {
      const url = await fetchProtectedImageUrl(img.image_url);
      nodes.push(`
        <div>
          <div style="font-size:12px;font-weight:700;margin-bottom:4px;">${escapeHtml(img.side.toUpperCase())}</div>
          <img src="${url}" alt="${escapeHtml(img.side)}" style="width:100%;border-radius:8px;border:1px solid var(--border);" />
        </div>`);
    } catch {
      nodes.push(`<div class="alert alert-warning">Could not load ${escapeHtml(img.side)} image.</div>`);
    }
  }
  body.innerHTML = nodes.join("");
}

async function deleteContact(cardId) {
  if (!confirm(`Delete contact #${cardId}? This action cannot be undone.`)) return;
  try {
    await apiFetch(`/api/contacts/${cardId}`, { method: "DELETE" });
    state.selectedIds.delete(cardId);
    updateSelectedBtn();
    showToast("Contact deleted", "success");
    loadContacts();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function loadContacts() {
  const q = document.getElementById("search-input").value.trim();
  const status = document.getElementById("status-filter").value;
  const dateFrom = document.getElementById("date-from").value;
  const dateTo = document.getElementById("date-to").value;
  const [sortBy, sortDir] = document.getElementById("sort-select").value.split(":");

  const params = new URLSearchParams({
    page: String(state.page),
    page_size: String(state.pageSize),
    sort_by: sortBy,
    sort_dir: sortDir,
  });
  if (q) params.set("q", q);
  if (status && status !== "all") params.set("verification_status", status);
  if (dateFrom) params.set("date_from", dateFrom);
  if (dateTo) params.set("date_to", dateTo);

  try {
    const res = await apiFetch(`/api/contacts?${params.toString()}`);
    state.currentItems = res.items;
    state.totalPages = res.total_pages;

    document.getElementById("contacts-count-label").textContent = `Contacts (${res.total})`;
    document.getElementById("pagination-info").textContent = `Page ${res.page} of ${res.total_pages} • Total ${res.total}`;
    document.getElementById("prev-page-btn").disabled = res.page <= 1;
    document.getElementById("next-page-btn").disabled = res.page >= res.total_pages;

    const tbody = document.getElementById("contacts-tbody");
    const mobileList = document.getElementById("contacts-mobile-list");

    if (!res.items.length) {
      tbody.innerHTML = `<tr><td colspan="11" style="text-align:center;color:var(--text-muted);padding:24px;">No contacts match your search/filters.</td></tr>`;
      mobileList.innerHTML = `<div style="text-align:center;color:var(--text-muted);padding:16px;">No contacts found.</div>`;
      return;
    }

    tbody.innerHTML = res.items
      .map(
        (c) => `
      <tr>
        <td><input type="checkbox" class="row-select-chk" data-id="${c.id}" ${state.selectedIds.has(c.id) ? "checked" : ""} /></td>
        <td>#${c.id}</td>
        <td><strong>${escapeHtml(c.full_name || "-")}</strong></td>
        <td>${escapeHtml(c.company_name || "-")}</td>
        <td>${escapeHtml(c.designation || "-")}</td>
        <td>${escapeHtml(c.mobile_number || "-")}</td>
        <td>${escapeHtml(c.email || "-")}</td>
        <td>${escapeHtml(c.city || "-")}</td>
        <td>${formatDate(c.scan_date)}</td>
        <td>${verificationBadge(c.verification_status)}</td>
        <td>
          <div style="display:flex;gap:6px;flex-wrap:nowrap;">
            <a href="/admin/contact-details.html?id=${c.id}" class="btn btn-secondary btn-sm">View</a>
            <a href="/admin/contact-details.html?id=${c.id}&edit=1" class="btn btn-secondary btn-sm">Edit</a>
            <button type="button" class="btn btn-secondary btn-sm view-card-btn" data-id="${c.id}">Card</button>
            <button type="button" class="btn btn-outline-danger btn-sm del-card-btn" data-id="${c.id}">Delete</button>
          </div>
        </td>
      </tr>`
      )
      .join("");

    mobileList.innerHTML = res.items
      .map((c) => {
        const displayName = c.full_name || c.company_name || "Unnamed Contact";
        const initials = displayName
          .split(/\s+/)
          .map((p) => p[0])
          .join("")
          .slice(0, 2)
          .toUpperCase();
        const phoneHref = c.mobile_number ? `tel:${c.mobile_number.replace(/[^\d+]/g, "")}` : null;
        return `
      <div class="card" style="padding:14px;">
        <div style="display:flex;justify-content:space-between;align-items:start;gap:10px;">
          <label style="display:flex;align-items:center;gap:10px;min-width:0;">
            <input type="checkbox" class="row-select-chk" data-id="${c.id}" ${state.selectedIds.has(c.id) ? "checked" : ""} />
            <div class="user-avatar" style="width:38px;height:38px;">${escapeHtml(initials)}</div>
            <div style="min-width:0;">
              <div style="font-weight:700;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(displayName)}</div>
              <div style="font-size:12.5px;color:var(--text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(c.designation || "")}${c.designation && c.company_name ? " • " : ""}${escapeHtml(c.company_name || "")}</div>
            </div>
          </label>
          ${verificationBadge(c.verification_status)}
        </div>
        <div style="margin-top:10px;font-size:13px;color:var(--text-secondary);display:flex;flex-direction:column;gap:2px;">
          ${c.mobile_number ? `<div><strong>Mob:</strong> <a href="${escapeHtml(phoneHref)}">${escapeHtml(c.mobile_number)}</a></div>` : ""}
          ${c.email ? `<div><strong>Email:</strong> ${escapeHtml(c.email)}</div>` : ""}
          ${c.city ? `<div><strong>City:</strong> ${escapeHtml(c.city)}</div>` : ""}
        </div>
        <div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;">
          <a href="/admin/contact-details.html?id=${c.id}" class="btn btn-primary btn-sm" style="flex:1;">Open</a>
          ${phoneHref ? `<a href="${escapeHtml(phoneHref)}" class="btn btn-secondary btn-sm">Call</a>` : ""}
          <button type="button" class="btn btn-secondary btn-sm view-card-btn" data-id="${c.id}">Card</button>
          <button type="button" class="btn btn-outline-danger btn-sm del-card-btn" data-id="${c.id}">Del</button>
        </div>
      </div>`;
      })
      .join("");

    document.querySelectorAll(".row-select-chk").forEach((chk) => {
      chk.addEventListener("change", () => {
        const id = Number(chk.dataset.id);
        if (chk.checked) state.selectedIds.add(id);
        else state.selectedIds.delete(id);
        updateSelectedBtn();
      });
    });

    document.querySelectorAll(".view-card-btn").forEach((btn) => {
      btn.addEventListener("click", () => openOriginalImagesModal(Number(btn.dataset.id)));
    });
    document.querySelectorAll(".del-card-btn").forEach((btn) => {
      btn.addEventListener("click", () => deleteContact(Number(btn.dataset.id)));
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function initContacts() {
  const user = await initAppShell("contacts", "All Contacts");
  if (!user) return;

  await loadContacts();

  document.getElementById("mobile-filter-btn")?.addEventListener("click", () => {
    document.getElementById("filters-drawer")?.classList.toggle("collapsed-mobile");
  });
  let searchDebounce = null;
  document.getElementById("search-input").addEventListener("input", () => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.page = 1;
      loadContacts();
    }, 320);
  });

  if (new URLSearchParams(window.location.search).get("add") === "1") {
    document.getElementById("add-contact-modal").classList.add("open");
  }

  document.getElementById("apply-filters-btn").addEventListener("click", () => {
    state.page = 1;
    loadContacts();
  });
  document.getElementById("search-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      state.page = 1;
      loadContacts();
    }
  });
  document.getElementById("clear-filters-btn").addEventListener("click", () => {
    document.getElementById("search-input").value = "";
    document.getElementById("status-filter").value = "all";
    document.getElementById("date-from").value = "";
    document.getElementById("date-to").value = "";
    document.getElementById("sort-select").value = "scan_date:desc";
    state.page = 1;
    loadContacts();
  });

  document.getElementById("select-all-chk").addEventListener("change", (e) => {
    for (const item of state.currentItems) {
      if (e.target.checked) state.selectedIds.add(item.id);
      else state.selectedIds.delete(item.id);
    }
    updateSelectedBtn();
    loadContacts();
  });

  document.getElementById("prev-page-btn").addEventListener("click", () => {
    if (state.page > 1) {
      state.page -= 1;
      loadContacts();
    }
  });
  document.getElementById("next-page-btn").addEventListener("click", () => {
    if (state.page < state.totalPages) {
      state.page += 1;
      loadContacts();
    }
  });

  // Excel & CSV Exports (Fixed Columns)
  document.getElementById("export-all-btn").addEventListener("click", async () => {
    const fmt = document.getElementById("contacts-export-format")?.value || "xlsx";
    try {
      await downloadProtectedFile(`/api/export/excel?scope=all&format=${encodeURIComponent(fmt)}`, {}, `visiting_cards_all.${fmt}`);
      showToast(`All contacts exported (${fmt.toUpperCase()})`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("export-filtered-btn").addEventListener("click", async () => {
    const status = document.getElementById("status-filter").value;
    const df = document.getElementById("date-from").value;
    const dt = document.getElementById("date-to").value;
    const fmt = document.getElementById("contacts-export-format")?.value || "xlsx";
    const scope =
      status === "verified" ? "verified" : status === "pending_verification" ? "pending" : status === "draft" ? "draft" : df || dt ? "date" : "all";
    const params = new URLSearchParams({ scope, format: fmt });
    if (df) params.set("date_from", df);
    if (dt) params.set("date_to", dt);
    try {
      await downloadProtectedFile(`/api/export/excel?${params.toString()}`, {}, `visiting_cards_${scope}.${fmt}`);
      showToast(`Filtered contacts exported (${fmt.toUpperCase()})`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("export-selected-btn").addEventListener("click", async () => {
    if (!state.selectedIds.size) return;
    const fmt = document.getElementById("contacts-export-format")?.value || "xlsx";
    try {
      await downloadProtectedFile(`/api/export/selected?format=${encodeURIComponent(fmt)}`, {
        method: "POST",
        body: JSON.stringify({ card_ids: Array.from(state.selectedIds) }),
      }, `visiting_cards_selected.${fmt}`);
      showToast(`Selected contacts exported (${fmt.toUpperCase()})`, "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Add Contact Modal
  const addModal = document.getElementById("add-contact-modal");
  document.getElementById("open-add-modal-btn").addEventListener("click", () => addModal.classList.add("open"));
  document.getElementById("close-add-modal-btn").addEventListener("click", () => addModal.classList.remove("open"));
  document.getElementById("cancel-add-btn").addEventListener("click", () => addModal.classList.remove("open"));

  document.getElementById("add-contact-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const formData = new FormData(e.target);
    const payload = { verification_status: "verified", ocr_status: "manual" };
    for (const [k, v] of formData.entries()) {
      payload[k] = String(v).trim() || null;
    }
    try {
      await apiFetch("/api/contacts", { method: "POST", body: JSON.stringify(payload) });
      addModal.classList.remove("open");
      e.target.reset();
      showToast("Contact added", "success");
      loadContacts();
    } catch (err) {
      if (err.status === 409) {
        if (confirm("Duplicate phone/email/name detected. Save as a new contact anyway?")) {
          payload.force_create = true;
          await apiFetch("/api/contacts", { method: "POST", body: JSON.stringify(payload) });
          addModal.classList.remove("open");
          e.target.reset();
          showToast("Contact saved as new", "success");
          loadContacts();
        }
      } else {
        showToast(err.message, "error");
      }
    }
  });

  document.getElementById("close-orig-modal-btn").addEventListener("click", () => {
    document.getElementById("orig-img-modal").classList.remove("open");
  });
}

initContacts();

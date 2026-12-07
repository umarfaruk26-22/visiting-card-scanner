/* Shared API helper, auth guard, shell navigation, toast & PWA registration */

const TOKEN_STORAGE_KEY = "vcs_access_token";

export function getStoredToken() {
  return localStorage.getItem(TOKEN_STORAGE_KEY) || "";
}

export function setStoredToken(token) {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function formatDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function showToast(message, type = "info", durationMs = 3500) {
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
  setTimeout(() => el.remove(), durationMs);
}

export function setLoading(open, text = "Processing...") {
  let overlay = document.getElementById("loading-overlay");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "loading-overlay";
    overlay.className = "loading-overlay";
    overlay.innerHTML = `
      <div class="card" style="text-align:center;min-width:220px;">
        <div class="spinner"></div>
        <div id="loading-text" style="font-weight:600;"></div>
      </div>`;
    document.body.appendChild(overlay);
  }
  const textEl = document.getElementById("loading-text");
  if (textEl) textEl.textContent = text;
  overlay.classList.toggle("open", open);
}

export async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getStoredToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(url, {
    ...options,
    headers,
    credentials: "include",
  });

  if (resp.status === 401 && !window.location.pathname.endsWith("/login.html")) {
    setStoredToken("");
    window.location.href = "/admin/login.html";
    throw new Error("Session expired");
  }

  const contentType = resp.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    const data = await resp.json();
    if (!resp.ok) {
      const err = new Error(
        typeof data.detail === "string"
          ? data.detail
          : data.detail?.message || data.message || `Request failed (${resp.status})`
      );
      err.status = resp.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  if (!resp.ok) {
    const txt = await resp.text();
    const err = new Error(txt || `Request failed (${resp.status})`);
    err.status = resp.status;
    throw err;
  }
  return resp;
}

export async function downloadProtectedFile(url, options = {}, fallbackName = "export.xlsx") {
  const headers = new Headers(options.headers || {});
  const token = getStoredToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (options.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(url, { ...options, headers, credentials: "include" });
  if (!resp.ok) {
    throw new Error(`Export failed (${resp.status})`);
  }
  const disp = resp.headers.get("content-disposition") || "";
  const match = disp.match(/filename="?([^"]+)"?/i);
  const filename = match ? match[1] : fallbackName;
  const blob = await resp.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objUrl);
}

export async function fetchProtectedImageUrl(imageUrl) {
  const headers = new Headers();
  const token = getStoredToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const resp = await fetch(imageUrl, { headers, credentials: "include" });
  if (!resp.ok) throw new Error("Failed to load protected image");
  const blob = await resp.blob();
  return URL.createObjectURL(blob);
}

export function verificationBadge(status) {
  if (status === "verified") return `<span class="badge badge-success">Verified</span>`;
  if (status === "draft") return `<span class="badge badge-muted">Draft</span>`;
  return `<span class="badge badge-warning">Pending</span>`;
}

export async function initAppShell(activeKey, pageTitle) {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }

  let user;
  try {
    user = await apiFetch("/api/auth/me");
  } catch {
    return null;
  }

  const navItems = [
    {
      key: "dashboard",
      label: "Home",
      desktopLabel: "Dashboard",
      href: "/admin/dashboard.html",
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>`,
    },
    {
      key: "contacts",
      label: "Contacts",
      desktopLabel: "Contacts",
      href: "/admin/contacts.html",
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
    },
    {
      key: "scanner",
      label: "Scan",
      desktopLabel: "Scan Card",
      href: "/admin/scanner.html",
      isFab: true,
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>`,
    },
    {
      key: "history",
      label: "History",
      desktopLabel: "History",
      href: "/admin/history.html",
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`,
    },
    {
      key: "settings",
      label: "Settings",
      desktopLabel: "Settings",
      href: "/admin/settings.html",
      icon: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l-.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1.02 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>`,
    },
  ];

  const sidebar = document.getElementById("app-sidebar");
  if (sidebar) {
    const initials = (user.full_name || user.username || "A")
      .split(" ")
      .map((p) => p[0])
      .join("")
      .slice(0, 2)
      .toUpperCase();

    sidebar.innerHTML = `
      <div class="brand">
        <div class="brand-icon">VC</div>
        <div>
          <div class="brand-title">CardScanner CRM</div>
          <div class="brand-sub">PaddleOCR Local Engine</div>
        </div>
      </div>
      <nav class="nav-links">
        ${navItems
          .map(
            (n) => `
          <a class="nav-link ${n.key === activeKey ? "active" : ""}" href="${n.href}">
            ${n.icon}<span>${n.desktopLabel}</span>
          </a>`
          )
          .join("")}
      </nav>
      <div class="sidebar-footer">
        <div class="user-chip">
          <div class="user-avatar">${escapeHtml(initials)}</div>
          <div style="min-width:0;">
            <div style="font-weight:600;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${escapeHtml(user.full_name)}</div>
            <div style="font-size:11px;color:var(--text-muted);">${escapeHtml(user.role)}</div>
          </div>
        </div>
        <button id="sidebar-logout-btn" class="btn btn-secondary btn-sm btn-block" type="button">Logout</button>
      </div>
    `;
  }

  const bottomNav = document.getElementById("app-bottom-nav");
  if (bottomNav) {
    bottomNav.innerHTML = navItems
      .map(
        (n) => `
      <a class="bottom-nav-item ${n.isFab ? "scan-fab" : ""} ${n.key === activeKey ? "active" : ""}" href="${n.href}">
        ${n.icon}<span>${n.label}</span>
      </a>`
      )
      .join("");
  }

  // Upgrade topbar with compact mobile app dot & clean icon-only logout on mobile
  const topbar = document.querySelector(".topbar");
  const titleEl = document.getElementById("topbar-title");
  if (topbar && titleEl && !titleEl.parentElement.classList.contains("topbar-left")) {
    const leftWrap = document.createElement("div");
    leftWrap.className = "topbar-left";
    const dot = document.createElement("a");
    dot.href = "/admin/dashboard.html";
    dot.className = "mobile-brand-dot";
    dot.textContent = "VC";
    topbar.insertBefore(leftWrap, titleEl);
    leftWrap.appendChild(dot);
    leftWrap.appendChild(titleEl);
  }
  if (titleEl && pageTitle) titleEl.textContent = pageTitle;

  const mobileLogoutBtn = document.getElementById("mobile-logout-btn");
  if (mobileLogoutBtn) {
    mobileLogoutBtn.classList.add("hide-on-desktop");
    mobileLogoutBtn.title = "Logout";
    mobileLogoutBtn.innerHTML = `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>`;
  }

  const logoutAction = async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {}
    setStoredToken("");
    window.location.href = "/admin/login.html";
  };

  document.getElementById("sidebar-logout-btn")?.addEventListener("click", logoutAction);
  mobileLogoutBtn?.addEventListener("click", logoutAction);

  return user;
}

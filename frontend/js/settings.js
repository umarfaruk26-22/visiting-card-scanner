import { apiFetch, initAppShell, showToast } from "/js/api.js";

async function initSettings() {
  const user = await initAppShell("settings", "Application Settings");
  if (!user) return;

  try {
    const cfg = await apiFetch("/api/settings");
    document.getElementById("s-blur_threshold").value = cfg.blur_threshold;
    document.getElementById("s-low_confidence_threshold").value = cfg.low_confidence_threshold;
    document.getElementById("s-min_image_width").value = cfg.min_image_width;
    document.getElementById("s-min_image_height").value = cfg.min_image_height;
    document.getElementById("s-default_country").value = cfg.default_country;
    document.getElementById("s-auto_compress_client").checked = Boolean(cfg.auto_compress_client);
  } catch (err) {
    showToast(err.message, "error");
  }

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          blur_threshold: Number(document.getElementById("s-blur_threshold").value),
          low_confidence_threshold: Number(document.getElementById("s-low_confidence_threshold").value),
          min_image_width: Number(document.getElementById("s-min_image_width").value),
          min_image_height: Number(document.getElementById("s-min_image_height").value),
          default_country: document.getElementById("s-default_country").value.trim() || "India",
          auto_compress_client: document.getElementById("s-auto_compress_client").checked,
        }),
      });
      showToast("Settings saved", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: document.getElementById("pw-current").value,
          new_password: document.getElementById("pw-new").value,
        }),
      });
      e.target.reset();
      showToast("Password updated", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

initSettings();

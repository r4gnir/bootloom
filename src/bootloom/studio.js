const TOKEN = "__BOOTLOOM_TOKEN__";

const LAYOUT_THUMBS = {
  editorial: { l: "6%", t: "16%", w: "53%", h: "68%", hint: "Large title, inset left list" },
  rail: { l: "56%", t: "0%", w: "44%", h: "100%", hint: "Tall OS icon lane" },
  dashboard: { l: "9%", t: "17%", w: "82%", h: "66%", hint: "Distro emblem and entry cards" },
  cinematic: { l: "4%", t: "64%", w: "92%", h: "31%", hint: "Low menu with a separate title" },
  blueprint: { l: "19%", t: "14%", w: "62%", h: "72%", hint: "Grid and alignment marks" },
  showcase: { l: "20%", t: "10%", w: "60%", h: "80%", hint: "Large tiles for distant screens" },
  box:           { l: "26%", t: "20%", w: "48%", h: "60%" },
  left:          { l: "4%",  t: "10%", w: "34%", h: "80%" },
  right:         { l: "62%", t: "10%", w: "34%", h: "80%" },
  bottom:        { l: "10%", t: "54%", w: "80%", h: "36%" },
  minimal:       { l: "6%",  t: "16%", w: "38%", h: "68%" },
  cards:         { l: "24%", t: "18%", w: "52%", h: "64%" },
  split:         { l: "14%", t: "16%", w: "72%", h: "68%" },
  terminal:      { l: "20%", t: "18%", w: "60%", h: "64%" },
  dock:          { l: "14%", t: "58%", w: "72%", h: "32%" },
  "clean-minimal": { l: "8%", t: "20%", w: "36%", h: "56%" },
};

let META = null;
let CFG = null;
let lastPreview = null;
let selectedRow = 0;
let previewView = "menu";
let savedSnapshot = "";
let initialSnapshot = "";
let saving = false;
let wallTransfer = null;
let historyStack = [];
let historyIdx = -1;
let histDebounce = null;
let timer = null;
let previewInFlight = false;
let previewQueued = false;
let previewRevision = 0;
let pendingBundleInspectId = "";
let bundleInspectSeq = 0;
let iconTransfer = null;
const limineModeStash = {};

function effectiveBootloaderState() {
  const det = (META && META.detection) || {};
  const active = det.active || null;
  const req = (CFG && CFG.bootloader) || "auto";
  if (req && req !== "auto") {
    return { id: req, supported: true, activeUnsupported: null };
  }
  if (!active) {
    return { id: "grub", supported: true, activeUnsupported: null };
  }
  if (!active.supported) {
    return { id: active.id, supported: false, activeUnsupported: active };
  }
  return { id: active.id, supported: true, activeUnsupported: null };
}

const LIMINE_OS_ROWS = [
  { key: "arch", label: "Arch Linux" },
  { key: "ubuntu", label: "Ubuntu" },
  { key: "fedora", label: "Fedora" },
  { key: "debian", label: "Debian" },
  { key: "windows", label: "Windows" },
  { key: "macos", label: "macOS" },
  { key: "efi", label: "UEFI Firmware" },
  { key: "restart", label: "Restart" },
  { key: "shutdown", label: "Shutdown" },
  { key: "linux", label: "Other Linux" },
];

function renderLimineMarkerUI() {
  if (!CFG || !META) return;
  const mode = CFG.limine_icons || "default";
  const scope = CFG.limine_scope || "same";
  CFG.limine_badges = CFG.limine_badges || {};

  document.querySelectorAll("[data-limine-icon]").forEach(b => {
    b.setAttribute("aria-pressed", b.dataset.limineIcon === mode ? "true" : "false");
  });
  const scopeWrap = document.getElementById("limineScopeWrap");
  scopeWrap.style.display = mode === "default" ? "none" : "block";
  document.querySelectorAll("[data-limine-scope]").forEach(b => {
    b.setAttribute("aria-pressed", b.dataset.limineScope === scope ? "true" : "false");
  });

  const detail = document.getElementById("limineMarkerDetail");
  detail.replaceChildren();
  if (mode === "default") return;

  function markerField(row) {
    const label = document.createElement("label");
    label.className = "marker-field";
    label.textContent = row.label;
    return label;
  }

  // Keep the focused button mounted while the preview refreshes.
  function syncMarkers(value) {
    for (const button of detail.querySelectorAll("[data-marker]")) {
      button.setAttribute("aria-pressed", String(button.dataset.marker === value));
    }
  }

  function bindMarker(button, value) {
    button.dataset.marker = value;
    const active = CFG.limine_symbol || (mode === "pixel-glyph" ? "linux" : "");
    button.setAttribute("aria-pressed", String(value === active));
    button.addEventListener("click", () => {
      CFG.limine_symbol = value;
      syncMarkers(value);
      const custom = detail.querySelector("#limineSameAsciiInput");
      if (custom) custom.value = value;
      detail.querySelector(".banner-warn")?.remove();
      pushHistory(true);
      schedulePreview();
    });
  }

  if (mode === "cp437") {
    const syms = META.limine_cp437_symbols || [];
    if (scope === "same") {
      const grid = document.createElement("div");
      grid.className = "grid-2";
      syms.forEach(s => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "choice-tile";
        b.innerHTML = `<span class="mono" style="font-size:18px;font-weight:700">${esc(s.char)}</span> <span style="font-weight:600;font-size:12.5px">${esc(s.hex)}</span><span style="display:block;font-size:11.5px;color:var(--muted)">${esc(s.name)}</span>`;
        bindMarker(b, s.hex);
        grid.appendChild(b);
      });
      detail.appendChild(grid);
      if (!CFG.limine_symbol) {
        const note = document.createElement("div");
        note.className = "banner-warn";
        note.textContent = "Pick one of the 8 CP437 symbols above (none is pre-selected by default).";
        detail.appendChild(note);
      }
      return;
    }

    LIMINE_OS_ROWS.forEach(row => {
      const wrap = markerField(row);
      const cur = CFG.limine_badges[row.key] || "";
      const sel = document.createElement("select");
      sel.innerHTML = `<option value="">(none)</option>` + syms.map(s =>
        `<option value="${esc(s.hex)}"${cur === s.hex ? " selected" : ""}>${esc(s.char)} (${esc(s.hex)})</option>`
      ).join("");
      sel.addEventListener("change", () => {
        if (sel.value) CFG.limine_badges[row.key] = sel.value;
        else delete CFG.limine_badges[row.key];
        pushHistory(true);
        schedulePreview();
      });
      wrap.appendChild(sel);
      detail.appendChild(wrap);
    });
    return;
  }

  if (mode === "ascii-badge") {
    const asciiDefs = META.limine_ascii_defaults || {};
    if (scope === "same") {
      const quick = [">>", ">_", "[#]", "/\\", "(o)", "(f)", "@>", "(*)", "<*>", "[~]", "[!]"];
      const chips = document.createElement("div");
      chips.style.cssText = "display:flex;flex-wrap:wrap;gap:6px";
      quick.forEach(tok => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn sm";
        b.innerHTML = `<span class="mono">${esc(tok)}</span>`;
        bindMarker(b, tok);
        chips.appendChild(b);
      });
      detail.appendChild(chips);
      const inpWrap = document.createElement("div");
      inpWrap.className = "field";
      inpWrap.innerHTML = `<label for="limineSameAsciiInput">Custom ASCII badge</label><input type="text" id="limineSameAsciiInput" maxlength="16" placeholder="e.g. >> or [#]" value="${esc(CFG.limine_symbol || "")}">`;
      detail.appendChild(inpWrap);
      detail.querySelector("#limineSameAsciiInput").addEventListener("input", e => {
        CFG.limine_symbol = e.target.value;
        syncMarkers(CFG.limine_symbol);
        pushHistory(false);
        schedulePreview();
      });
      return;
    }

    const hint = document.createElement("div");
    hint.style.cssText = "font-size:12px;color:var(--muted)";
    hint.textContent = "Leave a field blank to use the default badge.";
    detail.appendChild(hint);
    LIMINE_OS_ROWS.forEach(row => {
      const defBadge = CFG.limine_badges.default || asciiDefs[row.key] || ">_";
      const wrap = markerField(row);
      const inp = document.createElement("input");
      inp.type = "text";
      inp.id = "limineBadge_" + row.key;
      inp.maxLength = 16;
      inp.placeholder = defBadge;
      inp.value = CFG.limine_badges[row.key] || "";
      inp.addEventListener("input", () => {
        if (inp.value.trim()) CFG.limine_badges[row.key] = inp.value.trim();
        else delete CFG.limine_badges[row.key];
        pushHistory(false);
        schedulePreview();
      });
      wrap.appendChild(inp);
      detail.appendChild(wrap);
    });
    return;
  }

  if (mode === "pixel-glyph") {
    const glyphs = META.limine_pixel_glyphs || [];
    if (scope === "same") {
      const grid = document.createElement("div");
      grid.className = "grid-2";
      glyphs.forEach(g => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "choice-tile";
        b.innerHTML = `<span style="font-weight:600;font-size:13px">${esc(g.label)}</span><span style="display:block;font-size:11.5px;color:var(--muted)">8&times;16 slot 0x${g.code.toString(16).toUpperCase().padStart(2, "0")}</span>`;
        bindMarker(b, g.key);
        grid.appendChild(b);
      });
      detail.appendChild(grid);
      return;
    }

    LIMINE_OS_ROWS.forEach(row => {
      const wrap = markerField(row);
      const cur = CFG.limine_badges[row.key] || row.key;
      const sel = document.createElement("select");
      sel.innerHTML = glyphs.map(g =>
        `<option value="${esc(g.key)}"${cur === g.key ? " selected" : ""}>${esc(g.label)}</option>`
      ).join("");
      sel.addEventListener("change", () => {
        if (sel.value === row.key) delete CFG.limine_badges[row.key];
        else CFG.limine_badges[row.key] = sel.value;
        pushHistory(true);
        schedulePreview();
      });
      wrap.appendChild(sel);
      detail.appendChild(wrap);
    });
  }
}

function syncBootloaderUI() {
  if (!META || !CFG) return;
  const st = effectiveBootloaderState();
  const blName = ({ grub: "GRUB2", refind: "rEFInd", limine: "Limine" })[st.id] || st.id;
  const caps = (META.backends && META.backends[st.id]) || {};

  const setShow = (id, vis, disp = "block") => {
    const el = document.getElementById(id);
    if (el instanceof HTMLDetailsElement) el.hidden = !vis;
    else if (el) el.style.display = vis ? disp : "none";
  };

  const blEl = document.getElementById("f_bootloader");
  if (blEl) blEl.value = CFG.bootloader || "auto";

  const pillEl = document.getElementById("detectedBlPill");
  const det = (META && META.detection) || {};
  const isManual = CFG.bootloader && CFG.bootloader !== "auto";
  const previewOnly = !det.active || (isManual && det.active.id !== st.id);
  if (pillEl) {
    if (st.activeUnsupported) {
      pillEl.textContent = `${st.activeUnsupported.name} (not supported)`;
      pillEl.style.color = "var(--warn)";
    } else if (previewOnly) {
      pillEl.textContent = `${blName} (preview only)`;
      pillEl.style.color = "var(--warn)";
    } else {
      const detSrc = isManual ? "manual" : (det.active ? "detected" : "auto");
      pillEl.textContent = `${blName} (${detSrc})`;
      pillEl.style.color = "var(--accent-link)";
    }
  }
  const setupSt = document.getElementById("setupDetectedStatus");
  if (setupSt) {
    if (st.activeUnsupported) {
      setupSt.className = "status-tag fail";
      setupSt.textContent = `${st.activeUnsupported.name} — Not supported`;
    } else if (previewOnly) {
      setupSt.className = "status-tag warn";
      setupSt.textContent = det.active ? `${det.active.name} detected` : "No loader detected";
    } else if (isManual) {
      setupSt.className = "status-tag info";
      setupSt.textContent = `${blName} (confirmed)`;
    } else {
      setupSt.className = "status-tag pass";
      setupSt.textContent = `${blName} (auto-selected)`;
    }
  }

  const unsup = st.activeUnsupported;
  const unsupBanner = document.getElementById("studioUnsupportedBanner");
  const setupUnsup = document.getElementById("setupUnsupportedBanner");
  if (unsup) {
    const msgHtml = `<div class="banner-warn" style="margin-bottom:14px"><b>${esc(unsup.name)}: This bootloader is not supported.</b> Bootloom only customizes modern graphical bootloaders (GRUB2, rEFInd, and Limine v8+). Unsupported bootloaders are detected and never modified.</div>`;
    unsupBanner.innerHTML = msgHtml;
    setupUnsup.innerHTML = msgHtml;
  } else if (previewOnly) {
    const reason = det.active ? `Detected ${det.active.name}.` : "No bootloader detected.";
    for (const container of [unsupBanner, setupUnsup]) {
      const warning = document.createElement("div");
      warning.className = "banner-warn";
      warning.textContent = `${reason} You can preview ${blName}. Installation requires a matching bootloader.`;
      container.replaceChildren(warning);
    }
  } else {
    unsupBanner.innerHTML = "";
    setupUnsup.innerHTML = "";
  }

  updateDirtyUI();

  const ok = st.supported;
  setShow("secStarterPacks", ok && st.id === "grub");
  setShow("secLayoutGrid", ok && Boolean(caps.supports_layouts));
  setShow("secColorsBlock", ok);
  setShow("secBrightnessBlock", ok);
  setShow("secSelectionGrid", ok && Boolean(caps.supports_selection_art));
  setShow("secSurfaceShape", ok && st.id === "grub");
  setShow("transparencyControl", ok);
  setShow("grpSurfaceSelects", st.id === "grub", "grid");
  setShow("grpShapeSliders", st.id === "grub", "flex");
  setShow("grpDividers", st.id === "grub", "flex");
  setShow("secGrubIconStyle", ok && Boolean(caps.supports_icons));
  setShow("sampleLogo", ok && Boolean(caps.supports_icons), "flex");
  setShow("secOnlineIconPacks", ok && Boolean(caps.supports_icons), "flex");
  setShow("secCustomIconsNote", ok && Boolean(caps.supports_icons), "flex");
  const cIconsList = document.getElementById("customIconsList");
  const cIconClasses = document.getElementById("customIconClasses");
  if (cIconClasses && META.logo_samples) {
    cIconClasses.replaceChildren(...Object.keys(META.logo_samples).sort().map(k => new Option(META.logo_samples[k], k)));
  }
  if (cIconsList) {
    cIconsList.replaceChildren();
    const entries = Object.entries((CFG && CFG.icon_map) || {});
    if (!entries.length) {
      cIconsList.textContent = "None mapped yet. Choose an OS class above and upload a PNG icon.";
    } else {
      for (const [cls, pathStr] of entries) {
        const row = document.createElement("div");
        row.className = "custom-icon-row";
        const b64 = META.custom_icon_thumbs && META.custom_icon_thumbs[cls];
        if (b64) {
          const img = document.createElement("img");
          img.className = "custom-icon-thumb";
          img.alt = "";
          img.src = "data:image/png;base64," + b64;
          row.append(img);
        }
        const meta = document.createElement("div");
        meta.className = "custom-icon-meta";
        const code = document.createElement("strong");
        code.className = "mono";
        code.textContent = cls;
        meta.append(code, document.createTextNode(" → " + pathStr));
        const rm = document.createElement("button");
        rm.type = "button";
        rm.className = "btn sm";
        rm.textContent = "Remove";
        rm.setAttribute("aria-label", "Remove custom icon for " + cls);
        rm.addEventListener("click", async () => {
          try {
            await api("/api/remove-icon", { method: "POST", body: JSON.stringify({ cls }) });
            const next = Object.assign({}, CFG.icon_map || {});
            delete next[cls];
            CFG.icon_map = next;
            if (META.custom_icon_thumbs) delete META.custom_icon_thumbs[cls];
            syncBootloaderUI();
            pushHistory(true);
            schedulePreview();
            toast("Removed custom icon for " + cls);
          } catch (e) { toast(e.message, true); }
        });
        row.append(meta, rm);
        cIconsList.append(row);
      }
    }
  }
  setShow("secLimineMarkers", ok && st.id === "limine", "flex");

  setShow("secFontPicker", st.id !== "limine");
  document.getElementById("textSubtitle").textContent = st.id === "limine"
    ? "Limine uses bitmap text at 1× or 2× scale." : "Choose a menu font and text size.";
  const titleInput = document.getElementById("f_title");
  const maxTitleLen = (META && META.title_max_len) || 14;
  titleInput.maxLength = maxTitleLen;
  titleInput.closest(".field").hidden = st.id === "refind";
  const allowedDesc = (META && META.title_allowed_desc) || "letters, digits, spaces, and - _ . :";
  document.getElementById("titleHint").textContent = st.id === "limine"
    ? `Leave blank to use Bootloom. Max ${maxTitleLen} chars (${allowedDesc}).`
    : `Up to ${maxTitleLen} characters: ${allowedDesc}.`;
  const migBanner = document.getElementById("titleMigratedBanner");
  if (migBanner) {
    migBanner.innerHTML = META.title_migrated
      ? `<div class="banner-warn" style="margin-bottom:10px">Your previous header title exceeded the ${maxTitleLen}-character allowlist and was shortened to <strong>${esc(CFG.title)}</strong>. Save in Studio to update <code>theme.conf</code>.</div>`
      : "";
  }
  document.getElementById("f_footer").closest(".field").hidden = st.id !== "grub";
  document.getElementById("btnResetDefaults").hidden = st.id !== "grub";
  syncLogoStyle();
  document.getElementById("secLimineFontNote").hidden = st.id !== "limine";
  document.getElementById("fontAdjustments").hidden = st.id === "limine";
  updatePreviewEntries(st.id);
  setShow("grubEntryControls", st.id === "grub", "flex");
  setShow("menuFootnote", st.id === "grub");
  document.getElementById("menuSubtitle").textContent = st.id === "grub"
    ? "Open an entry to rename it, hide it or set the default."
    : st.id === "limine" ? "Manage entries in limine.conf. Choose entry markers in Icons."
    : st.id === "refind" ? "rEFInd discovers systems automatically. Manage manual entries in refind.conf."
    : "This loader is unsupported.";
  setShow("grubLockCard", Boolean(caps.supports_password), "flex");
  setShow("btrfsBanner", st.id === "grub");
  document.getElementById("btnQemu").style.display = st.id === "grub" ? "" : "none";
  document.getElementById("qemuHint").style.display = st.id === "grub" ? "" : "none";

  document.getElementById("rememberLastHint").textContent = st.id === "grub"
    ? "GRUB saves your most recent selection between boots."
    : st.id === "refind" ? "Uses the previous rEFInd selection as the default."
    : "Limine remembers the last selected entry.";

  document.getElementById("lookSubtitle").textContent = !ok
    ? "Unsupported bootloader detected — customization disabled."
    : (st.id === "limine" ? "Menu placement preview is in beta. Limine positions the entries at boot."
      : (st.id === "refind" ? "Label color preview is in beta. rEFInd chooses the final text color."
        : "Choose a starter or customize the menu."));
  document.getElementById("mockupBadge").textContent = !ok
    ? "Not supported"
    : `Simulated ${blName} menu`;

  if (st.id === "limine") {
    renderLimineMarkerUI();
  }
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function toast(msg, isErr = false) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.classList.toggle("err", Boolean(isErr));
  t.style.display = "inline-flex";
  clearTimeout(t._tid);
  t._tid = setTimeout(() => { t.style.display = "none"; }, 3200);
}

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (opts.method === "POST" && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (opts.method === "POST") {
    headers["X-Bootloom-Token"] = TOKEN;
  }
  const r = await fetch(path, Object.assign({}, opts, { headers }));
  let j = {};
  try { j = await r.json(); } catch (_) {}
  if (!r.ok) {
    const err = new Error(j.error || `Request failed (${r.status})`);
    err.status = r.status;
    err.hint = j.hint || "";
    err.field = j.field || "";
    throw err;
  }
  return j;
}

function hexRgb(h) {
  const s = (h || "#C4FF45").replace("#", "");
  if (s.length !== 6) return [196, 255, 69];
  return [0, 2, 4].map(i => parseInt(s.slice(i, i + 2), 16));
}

function miniGrubHtml(spec) {
  const sw = spec.swatches || {};
  const dark = spec.mode !== "light";
  const acc = spec.acc || sw.accent || "#C4FF45";
  const fg = sw.text || (dark ? "#F5F1E8" : "#111111");
  const panelHex = sw.panel || (dark ? "#111111" : "#F5F1E8");
  const selHex = sw.sel || acc;
  const [r, g, b] = hexRgb(acc);
  const [pr, pg, pb] = hexRgb(panelHex);
  const bg = sw.panel
    ? `radial-gradient(circle at 75% 25%, rgba(${r},${g},${b},0.22), transparent 55%), linear-gradient(155deg, ${panelHex} 0%, ${selHex} 100%)`
    : (dark
      ? "linear-gradient(180deg,#111111 0%,#202020 65%,#2B2D25 100%)"
      : "linear-gradient(180deg,#F5F1E8 0%,#EAE6DD 68%,#DDD7C8 100%)");
  const panelBg = (spec.layout === "minimal" || spec.layout === "clean-minimal")
    ? "transparent"
    : `rgba(${pr},${pg},${pb},0.88)`;
  const pos = LAYOUT_THUMBS[spec.layout] || LAYOUT_THUMBS.box;
  const rows = ["Ubuntu", "Windows Boot Manager", "UEFI Settings", "Restart"];
  const n = (spec.layout === "bottom" || spec.layout === "dock") ? 3 : 4;
  const rowsHtml = rows.slice(0, n).map((name, i) => {
    const on = i === 0;
    let rbg = "transparent", rfg = fg, shadow = "none";
    if (on) {
      if (spec.sel === "outline" || spec.sel === "bracket") shadow = `inset 0 0 0 0.2cqw ${acc}`;
      else if (spec.sel === "stripe" || spec.sel === "underline") rbg = `rgba(${r},${g},${b},0.24)`;
      else { rbg = acc; rfg = dark ? "#111111" : "#FFFFFF"; }
    }
    return `<div class="mini-grub-row" style="border-radius:0.5cqw;background:${rbg};color:${rfg};box-shadow:${shadow}">
      <span class="mini-grub-ico" style="border:0.12cqw solid ${on && spec.sel !== "outline" && spec.sel !== "bracket" && spec.sel !== "stripe" && spec.sel !== "underline" ? rfg : acc};color:${on && spec.sel !== "outline" && spec.sel !== "bracket" && spec.sel !== "stripe" && spec.sel !== "underline" ? rfg : acc}">${esc(name[0])}</span>
      <span>${esc(name)}</span>
    </div>`;
  }).join("");
  return `<div class="mini-grub" style="background:${bg};font-family:${esc(spec.font || "Inter")},sans-serif">
    <div class="mini-grub-panel" style="left:${pos.l};top:${pos.t};width:${pos.w};height:${pos.h};background:${panelBg};border-radius:1cqw;border:${panelBg === "transparent" ? "0" : `0.12cqw solid rgba(${r},${g},${b},0.55)`}">
      ${rowsHtml}
    </div>
  </div>`;
}

const mainMenu = document.getElementById("mainMenuBtn");
mainMenu.addEventListener("click", () => {
  mainMenu.setAttribute("aria-expanded", String(mainMenu.getAttribute("aria-expanded") !== "true"));
});
document.addEventListener("focusin", e => {
  if (!e.target.closest("#mainMenuBtn, #mainNav")) mainMenu.setAttribute("aria-expanded", "false");
});
document.addEventListener("click", e => {
  if (!e.target.closest("#mainMenuBtn, #mainNav")) mainMenu.setAttribute("aria-expanded", "false");
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && mainMenu.getAttribute("aria-expanded") === "true") {
    mainMenu.setAttribute("aria-expanded", "false");
    mainMenu.focus();
  }
});

const studioPage = document.getElementById("page-studio");
const paneSwitch = document.getElementById("switchPane");
const categoryPicker = document.getElementById("categoryPicker");
const categoryScroll = new Map();
for (const button of document.querySelectorAll(".cat-btn")) {
  categoryPicker.add(new Option(button.textContent.trim(), button.dataset.cat));
}
categoryPicker.addEventListener("change", () => selectCategory(categoryPicker.value));
function showPreviewPane(show) {
  studioPage.classList.toggle("show-preview", show);
  paneSwitch.textContent = show ? "Edit" : "Preview";
  if (show) document.getElementById("designerPreview").scrollTop = 0;
}
paneSwitch.addEventListener("click", () => showPreviewPane(!studioPage.classList.contains("show-preview")));
matchMedia("(max-width: 760px)").addEventListener("change", () => showPreviewPane(false));

function showPage(pageId, savedPath = "") {
  const fromMenu = mainMenu.getAttribute("aria-expanded") === "true";
  mainMenu.setAttribute("aria-expanded", "false");
  document.querySelector(".draft-tools").hidden = pageId === "review";
  document.getElementById("designerActions").hidden = pageId !== "studio";
  if (pageId === "studio") showPreviewPane(false);
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  document.getElementById("page-" + pageId).classList.add("active");
  document.querySelectorAll(".nav-tab").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.page === pageId);
    if (btn.dataset.page === pageId) btn.setAttribute("aria-current", "page");
    else btn.removeAttribute("aria-current");
  });
  if (fromMenu) mainMenu.focus({preventScroll:true});
  if (pageId === "review") {
    const receipt = document.getElementById("saveReceipt");
    receipt.hidden = !savedPath;
    receipt.textContent = savedPath ? "Saved to " + savedPath + ". Your boot menu hasn’t changed." : "";
    document.getElementById("page-review").scrollTop = 0;
    document.getElementById("reviewHeading").focus({preventScroll:true});
    refreshReviewPage();
  }
  else reviewSequence++;
  if (pageId === "health") loadDoctor();
  if (pageId === "setup" && META) {
    const target = document.getElementById("homeThemes");
    target.replaceChildren();
    const themes = META.themes || [];
    const recent = themes.filter(t => !t.builtin).sort((a,b) => b.modified - a.modified).slice(0,3);
    const starters = themes.filter(t => t.builtin).slice(0, 3);
    target.parentElement.hidden = !recent.length && !starters.length;
    for (const theme of [...recent, ...starters]) {
      const card = document.createElement("button");
      card.className = "btn soft";
      card.type = "button";
      if (theme.has_preview) {
        const img = document.createElement("img");
        img.src = themePreviewUrl(theme);
        img.alt = "";
        card.append(img);
      }
      card.append(document.createTextNode(theme.name));
      card.onclick = () => {
        if (!theme.builtin) return applyThemeSlug(theme.slug, theme.name);
        themeFilter = "builtin";
        themeSearch = document.getElementById("themesSearch").value = "";
        selectedThemeSlug = theme.slug;
        showPage("themes");
        document.getElementById("themeSpotlight").scrollIntoView({block:"nearest"});
      };
      target.append(card);
    }
  }
  if (pageId === "themes") {
    renderThemesLibrary();
    updateThemeExportSummary();
  }
}

function selectCategory(cat) {
  showPreviewPane(false);
  const options = document.getElementById("designerOptions");
  const previous = options.querySelector(".cat-pane.active");
  if (previous) categoryScroll.set(previous.id, options.scrollTop);
  categoryPicker.value = cat;
  document.querySelectorAll(".cat-btn").forEach(b => {
    b.classList.toggle("active", b.dataset.cat === cat);
    b.setAttribute("aria-current", b.dataset.cat === cat ? "true" : "false");
  });
  document.querySelectorAll(".cat-pane").forEach(p => p.classList.toggle("active", p.id === "cat-" + cat));
  const pane = document.getElementById("cat-" + cat);
  options.scrollTop = categoryScroll.get(pane.id) || 0;
  if (!options.scrollTop && document.activeElement?.matches(".cat-btn, #categoryPicker, #startAdvanced, #startGuided")) {
    const heading = pane.querySelector(".cat-h");
    heading.tabIndex = -1;
    heading.focus({preventScroll:true});
  }
}

function setSwitchState(btnId, checked, chkId) {
  const b = document.getElementById(btnId);
  const c = chkId ? document.getElementById(chkId) : null;
  if (b) b.setAttribute("aria-checked", checked ? "true" : "false");
  if (c) c.checked = Boolean(checked);
}

function updateDirtyUI() {
  if (!CFG) return;
  const snapshot = JSON.stringify(CFG);
  const dirty = snapshot !== (savedSnapshot || initialSnapshot);
  const busy = saving || Boolean(wallTransfer) || Boolean(iconTransfer) || !effectiveBootloaderState().supported;
  document.getElementById("btnSave").disabled = busy;
  document.getElementById("btnReviewNav").disabled = busy;
  document.getElementById("saveDot").classList.toggle("show", dirty);
  document.getElementById("railSaveStatus").textContent = saving ? "Saving…" : wallTransfer ? "Uploading wallpaper…" :
    iconTransfer ? "Uploading icon…" : dirty ? "Unsaved changes" : savedSnapshot ? "Saved to theme.conf" : "New draft";
}

function updateHistoryButtons() {
  document.getElementById("btnUndo").disabled = historyIdx <= 0;
  document.getElementById("btnRedo").disabled = historyIdx < 0 || historyIdx >= historyStack.length - 1;
}

function pushHistory(immediate = true) {
  if (!CFG) return;
  clearTimeout(histDebounce);
  updateDirtyUI();
  document.getElementById("btnRedo").disabled = true;
  document.getElementById("btnUndo").disabled = historyIdx <= 0 && historyStack[historyIdx] === JSON.stringify(CFG);
  if (document.getElementById("page-review").classList.contains("active")) refreshReviewPage();
  const run = () => {
    const snap = JSON.stringify(CFG);
    if (historyIdx >= 0 && historyStack[historyIdx] === snap) {
      updateDirtyUI();
      return;
    }
    historyStack = historyStack.slice(0, historyIdx + 1);
    historyStack.push(snap);
    if (historyStack.length > 40) historyStack.shift();
    historyIdx = historyStack.length - 1;
    updateHistoryButtons();
    updateDirtyUI();
  };
  if (immediate) run();
  else histDebounce = setTimeout(run, 360);
}

function undo() {
  if (historyStack[historyIdx] !== JSON.stringify(CFG)) pushHistory(true);
  if (historyIdx <= 0) return;
  clearTimeout(histDebounce);
  historyIdx -= 1;
  CFG = JSON.parse(historyStack[historyIdx]);
  writeCfgToForm();
  updateHistoryButtons();
  updateDirtyUI();
  schedulePreview();
}

function redo() {
  if (historyIdx >= historyStack.length - 1) return;
  clearTimeout(histDebounce);
  historyIdx += 1;
  CFG = JSON.parse(historyStack[historyIdx]);
  writeCfgToForm();
  updateHistoryButtons();
  updateDirtyUI();
  schedulePreview();
}

function schedulePreview(keepMenu = false) {
  previewRevision++;
  // Avoid flashing a blank frame between arrow presses or slider movements.
  // Always invalidate generated files and contrast results immediately.
  clearPreview(keepMenu === true && previewView === "menu" && document.getElementById("returnLive").hidden);
  previewQueued = false;
  clearTimeout(timer);
  timer = setTimeout(runPreview, 200);
}

// Only an edited field writes to the draft. Reading every control on Save or
// Review would round imported values and overwrite unlisted fonts.
function readField(el) {
  const key = el.id.slice(2);
  let value = el.value;
  if (el.type === "checkbox") value = el.checked;
  else if (el.type === "range") value = value === "" ? null : Number(value);
  else if (el.type === "number") value = value.trim() === "" ? null : Number(value);
  else if (key === "accent" || key === "resolution" || key === "default_entry") value = value.trim();
  if (key === "bootloader" && invalidEntryField()) {
    // Do not let a target change strand an invalid rule in a hidden editor.
    el.value = CFG.bootloader;
    focusDraftProblem();
    return;
  }
  CFG[key] = value;
  if (key === "bootloader") syncBootloaderUI();
  if (key === "resolution" || key === "footer" || key === "accent") syncFieldChoices();
  updateLabels();
}

function syncFieldChoices() {
  const font = META.fonts.find(f => f.key === CFG.font);
  document.getElementById("currentFont").textContent = font?.family || CFG.font.split("/").pop() || "Default";
  for (const button of document.querySelectorAll("[data-font]")) {
    button.setAttribute("aria-pressed", String(button.dataset.font === CFG.font));
  }
  const choice = document.getElementById("resolutionChoice");
  const value = CFG.resolution === "auto" ? "auto" : targetResolution();
  const typing = document.activeElement?.id === "f_resolution";
  choice.value = !typing && [...choice.options].some(o => o.value === value) ? value : "custom";
  document.getElementById("customResolution").hidden = choice.value !== "custom";
  const footer = (CFG.footer || "").trim().toLowerCase();
  const custom = footer !== "none" && footer !== "default";
  document.getElementById("footDefBtn").setAttribute("aria-pressed", String(footer === "default"));
  document.getElementById("footNoneBtn").setAttribute("aria-pressed", String(footer === "none"));
  document.getElementById("footCustomBtn").setAttribute("aria-pressed", String(custom));
  document.getElementById("f_footer").hidden = !custom;
  const accent = (CFG.accent || "").replace(/^#/, "");
  document.getElementById("accentPicker").value = /^[0-9a-f]{6}$/i.test(accent) ? "#" + accent : "#c4ff45";
}

// Keep the correction path tied to the same validation used by Preview and Save.
let problemField = null;

function invalidEntryField() {
  let problem = null;
  const loader = effectiveBootloaderState().id;
  const rename = loader === "grub";
  if (!rename && (loader !== "limine" || CFG.limine_icons !== "ascii-badge")) return null;
  const selector = rename ? "#entriesList input[type=text]" : "#limineMarkerDetail input[type=text]";
  const forbidden = rename ? /['\\\x00-\x1f\x7f]/ : /['"\x00-\x1f\x7f]/;
  const message = rename ? "Remove single quotes and backslashes from the display name."
                         : "Remove quotation marks from the ASCII badge.";
  for (const input of document.querySelectorAll(selector)) {
    const invalid = forbidden.test(input.value);
    setFieldError(input, invalid ? message : "");
    if (invalid && !problem) problem = {input, message};
  }
  return problem;
}

function setFieldError(input, message) {
  input.setAttribute("aria-invalid", String(Boolean(message)));
  input.setCustomValidity(message);
  const id = "error_" + input.id.replace(/^f_/, "");
  let error = document.getElementById(id);
  if (message && !error) {
    error = document.createElement("span");
    error.id = id;
    error.className = "field-error";
    error.setAttribute("role", "alert");
    input.after(error);
  }
  if (error) {
    input.setAttribute("aria-errormessage", id);
    if (error.textContent !== message) error.textContent = message;
  }
}

function focusDraftProblem() {
  if (!draftProblem() || !problemField) return false;
  const field = problemField;
  const pane = field.closest(".cat-pane");
  selectCategory(pane.id.slice(4));
  for (let parent = field.parentElement; parent !== pane; parent = parent.parentElement) {
    if (parent.tagName === "DETAILS") parent.open = true;
  }
  if (field.id === "f_resolution") document.getElementById("customResolution").hidden = false;
  // A loader change can hide an invalid GRUB title or footer. Keep the
  // original draft intact and let the user edit that field directly.
  if (field.id === "f_footer") document.getElementById("fontAdjustments").hidden = false;
  if (field.id === "f_footer" || field.id === "f_title") field.closest(".field").hidden = false;
  field.focus({preventScroll:true});
  field.scrollIntoView({block:"center", inline:"nearest"});
  return true;
}

function draftProblem() {
  problemField = null;
  const target = String(CFG.default_entry || "").trim();
  const isKeepDef = target.toLowerCase() === "keep";
  let targetError = "";
  if (!target || /["\\\x00-\x1f\x7f]/.test(target)) {
    targetError = "Enter 'keep', a valid entry index/ID, or a title.";
  } else if (effectiveBootloaderState().id === "grub" && !CFG.remember_last && !isKeepDef && !target.includes(">")) {
    // Allow explicit IDs and nested paths. A known submenu or ambiguous
    // title alone is not a bootable destination.
    const candidates = grubEntries().filter(e => /^\d+$/.test(target)
      ? e.index === Number(target) : e.title === target);
    if (candidates.length > 1 || candidates.some(e => e.kind !== "menuentry")) {
      targetError = "Choose one bootable entry, not a submenu or duplicate title.";
    }
  }
  const match = /^(\d{2,4})x(\d{2,4})$/.exec(targetResolution());
  const [minW, minH] = META.resolution_min;
  const badSize = !match || +match[1] < minW || +match[2] < minH || +match[1] > 7680 || +match[2] > 4320;
  const maxTitleLen = (META && META.title_max_len) || 14;
  const titleRe = new RegExp((META && META.title_pattern) || "^[A-Za-z0-9 _.:-]{0,14}$");
  const titleAllowed = (META && META.title_allowed_desc) || "letters, digits, spaces, and - _ . :";
  const badTimeout = CFG.timeout !== null && (!Number.isInteger(CFG.timeout) || CFG.timeout < 0 || CFG.timeout > 3600);
  const limits = [
    ["accent", Boolean(CFG.accent) && !/^#?[0-9a-f]{6}$/i.test(CFG.accent),
      "Enter six hex digits, such as #C4FF45, or reset the accent."],
    ["resolution", badSize, "Enter a size from " + minW + "x" + minH + " to 7680x4320, such as 1920x1080."],
    ["timeout", badTimeout, "Leave blank to keep current, or enter a whole number between 0 and 3600."],
    ["default_entry", Boolean(targetError), targetError],
    ["title", !titleRe.test(CFG.title || ""), `Use up to ${maxTitleLen} characters: ${titleAllowed}.`],
    ["footer", (CFG.footer || "").length > 80 || /["\\\x00-\x1f\x7f]/.test(CFG.footer || ""),
      "Use up to 80 characters without double quotes or backslashes."],
  ];
  let problem = "";
  for (const [key, invalid, message] of limits) {
    const input = document.getElementById("f_" + key);
    setFieldError(input, invalid ? message : "");
    if (invalid && !problem) {
      problemField = input.disabled && key === "default_entry" ? document.getElementById("swRememberLast") : input;
      problem = displayName(key.replaceAll("_", "-")) + " — " + message;
    }
  }
  if (problem) return problem;
  const invalidEntry = invalidEntryField();
  if (invalidEntry) {
    problemField = invalidEntry.input;
    return invalidEntry.message;
  }
  const conflict = entryConflict();
  if (conflict) problemField = document.getElementById(CFG.remember_last ? "swRememberLast" : "f_default_entry");
  return conflict;
}

function displayName(key) {
  return key.replaceAll("-", " ").replace(/\b[a-z]/g, c => c.toUpperCase());
}

const transparency = document.getElementById("transparency");

function syncTransparency() {
  const loader = effectiveBootloaderState().id;
  const tile = loader === "refind";
  const automatic = tile && CFG.refind_tile_transparency === -1;
  const value = automatic ? META.refind_tile_defaults[CFG.selection]
    : tile ? CFG.refind_tile_transparency : 100 - CFG.min_opacity;
  transparency.value = value;
  transparency.setAttribute("aria-valuetext", value + "% transparent" + (automatic ? ", style default" : ""));
  document.getElementById("transparencyLabel").textContent = tile ? "Tile fill transparency"
    : loader === "limine" ? "Terminal transparency" : "Panel transparency";
  document.getElementById("transparencyValue").textContent = (automatic ? "Auto · " : "") + value + "%";
  document.getElementById("transparencyHint").textContent = tile
    ? "Show the wallpaper behind the selected icon. The highlight edge stays visible."
    : "Move right to reveal more wallpaper. Bootloom limits transparency to keep text readable.";
  document.getElementById("tileDefault").hidden = !tile || automatic;
}

transparency.addEventListener("input", () => {
  if (effectiveBootloaderState().id === "refind") CFG.refind_tile_transparency = transparency.valueAsNumber;
  else CFG.min_opacity = 100 - transparency.valueAsNumber;
  syncTransparency();
  pushHistory(false);
  schedulePreview(true);
});

document.getElementById("tileDefault").addEventListener("click", () => {
  CFG.refind_tile_transparency = -1;
  syncTransparency();
  transparency.focus();
  pushHistory(true);
  schedulePreview();
});

function updateLookSummaries() {
  document.getElementById("packSummary").textContent = CFG.preset ? displayName(CFG.preset) : "Custom";
  document.getElementById("layoutSummary").textContent = displayName(CFG.layout);
  document.getElementById("selectionSummary").textContent = displayName(CFG.selection);
  const layout = META.layout_surfaces[CFG.layout];
  const panel = CFG.panel_style === "auto" ? layout.auto : CFG.panel_style;
  const blur = layout.blur && ["frosted","glass"].includes(panel);
  syncTransparency();
  document.getElementById("surfaceSummary").textContent =
    (CFG.panel_style === "auto" ? "Auto · " : "") + displayName(panel);
  document.getElementById("surfaceHint").textContent = !layout.blur ? "This layout shades the area behind the text."
    : blur ? "Blur follows the wallpaper behind the panel." : "Choose Frosted or Glass for blur.";
  document.getElementById("f_blur_radius").parentElement.hidden = !blur;
  document.getElementById("f_panel_shadow").parentElement.hidden = !layout.shadow || panel === "transparent";
  const summary = document.getElementById("colorSummary");
  const sample = document.querySelector('.swatch-tile[aria-pressed="true"] .swatch-bars');
  summary.textContent = displayName(CFG.colors.split(":")[0]) + (CFG.mode !== "auto" ? " · " + displayName(CFG.mode) : "");
  if (sample) {
    const swatch = sample.cloneNode(true);
    if (/^#?[0-9a-f]{6}$/i.test(CFG.accent)) {
      swatch.children[1].style.background = "#" + CFG.accent.replace(/^#/, "");
    }
    summary.prepend(swatch);
  }
}

function targetResolution() {
  if (CFG.resolution === "auto") return META.auto_resolution;
  const key = CFG.resolution.toLowerCase();
  return Object.prototype.hasOwnProperty.call(META.resolution_aliases, key)
    ? META.resolution_aliases[key] : CFG.resolution;
}

function updateLimineScale() {
  const width = Number(targetResolution().split("x")[0]);
  const forced = width >= META.limine_double_width;
  const large = forced || CFG.font_scale >= META.limine_double_scale;
  const normal = document.getElementById("limineNormal");
  normal.disabled = forced;
  normal.setAttribute("aria-pressed", String(!large));
  document.getElementById("limineLarge").setAttribute("aria-pressed", String(large));
  document.getElementById("limineSizeHint").textContent = forced
    ? "Limine uses 2× at widths of " + META.limine_double_width + " px and above. Change the target in Boot settings to use 1×."
    : "Applies to the built-in CP437 font. Check the target-size preview for exact spacing.";
}

function updateLabels() {
  updateLookSummaries();
  updateLimineScale();
  for (const key of ["blur_radius", "panel_radius", "panel_shadow", "panel_border"]) {
    document.getElementById("v_" + key).textContent = CFG[key] + " px";
    document.getElementById("f_" + key).setAttribute("aria-valuetext", CFG[key] + " pixels");
  }
  document.getElementById("f_font_scale").setAttribute("aria-valuetext", Math.round(CFG.font_scale * 100) + "%");
  document.getElementById("v_font_scale").textContent = Number(CFG.font_scale).toFixed(2) + " \u00d7";
  const keepT = CFG.timeout === null;
  document.getElementById("keepTimeout").textContent = keepT ? "Override" : "Keep current";
  document.getElementById("keepTimeout").hidden = false;
  document.getElementById("timeoutHint").textContent = keepT
    ? "Keeping your current system timeout. Click Override or type a number (0–3600) to change it."
    : "Overriding system timeout to " + CFG.timeout + " s (0–3600). Click Keep current to preserve it.";
  const grub = effectiveBootloaderState().id === "grub";
  document.getElementById("timeoutWarn").textContent = grub
    ? "Zero timeout boots immediately. Hold Shift (BIOS) or press Esc (UEFI) to show GRUB."
    : "Zero timeout may skip the menu. Confirm you can access the bootloader before installing.";
  syncEntryState();
  document.getElementById("timeoutWarn").style.display = CFG.timeout === 0 ? "block" : "none";
  document.getElementById("resPill").textContent = targetResolution().replace("x", " × ");
  updateThemeExportSummary();
}

function writeCfgToForm() {
  const set = (id, v) => { document.getElementById(id).value = v; };
  set("f_panel_style", CFG.panel_style || "auto");
  set("f_frame", CFG.frame || "none");
  set("f_progress_style", CFG.progress_style || "auto");
  set("f_blur_radius", CFG.blur_radius);
  set("f_panel_radius", CFG.panel_radius);
  set("f_panel_shadow", CFG.panel_shadow);
  set("f_panel_border", CFG.panel_border);
  setSwitchState("dividersSwitch", CFG.dividers, "f_dividers");
  set("f_mode", CFG.mode);
  set("f_accent", CFG.accent || "");
  if (CFG.accent && /^#?[0-9a-fA-F]{6}$/.test(CFG.accent)) {
    document.getElementById("accentPicker").value = CFG.accent.startsWith("#") ? CFG.accent : "#" + CFG.accent;
  }
  set("f_selection", CFG.selection);
  set("f_font_scale", CFG.font_scale);
  set("f_title", CFG.title);
  set("f_footer", CFG.footer);
  set("f_resolution", CFG.resolution);
  set("f_bootloader", CFG.bootloader || "auto");
  set("f_timeout", CFG.timeout === null ? "" : CFG.timeout);
  set("f_default_entry", CFG.default_entry);

  setSwitchState("swOsProber", CFG.enable_os_prober, "f_enable_os_prober");
  setSwitchState("swRememberLast", CFG.remember_last, "f_remember_last");
  setSwitchState("swFlatten", CFG.flatten_submenus, "f_flatten_submenus");
  setSwitchState("swHideRecovery", CFG.hide_recovery, "f_hide_recovery");

  document.querySelectorAll(".pack-chip").forEach(b => b.setAttribute("aria-pressed", b.dataset.pack === (CFG.preset || "") ? "true" : "false"));
  document.querySelectorAll(".layout-tile").forEach(b => b.setAttribute("aria-pressed", b.dataset.layout === CFG.layout ? "true" : "false"));
  document.querySelectorAll(".swatch-tile").forEach(b => b.setAttribute("aria-pressed", b.dataset.color === CFG.colors ? "true" : "false"));
  document.querySelectorAll("[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === CFG.mode ? "true" : "false"));
  document.querySelectorAll("[data-selection]").forEach(b => b.setAttribute("aria-pressed", b.dataset.selection === CFG.selection ? "true" : "false"));
  syncFieldChoices();
  syncWallpaper();

  renderEntriesList();
  syncBootloaderUI();
  updateLabels();
}

function matchesEntry(title, prefix) {
  return title === prefix || title.startsWith(prefix + " (") || title.startsWith(prefix + ",");
}

function validRuleKey(title) {
  return title && title.length <= 80 && !/^[#;\[]|[:='\\\x00-\x1f\x7f]/.test(title);
}

function entryConflict() {
  if (effectiveBootloaderState().id !== "grub") return "";
  if (META.boot_fs?.unwritable_grubenv && (CFG.remember_last || CFG.default_entry === "saved")) {
    return "GRUB cannot save a selection on this filesystem. Turn off Remember last and choose a fixed default in Boot settings.";
  }
  const hidden = Object.keys(CFG.hide_entries).filter(k => CFG.hide_entries[k]);
  const names = Object.entries(CFG.names);
  if (!hidden.length && !names.length) return "";
  const target = CFG.default_entry.trim().split(">")[0];
  if (CFG.remember_last || target.toLowerCase() === "saved") {
    return "Choose a fixed GRUB default before hiding or renaming entries.";
  }
  if (target.toLowerCase() === "keep") return "";
  if (/^\d+$/.test(target)) {
    if (grubEntries().some(e => e.index <= Number(target) && hidden.some(k => matchesEntry(e.title, k)))) {
      return "This rule would hide or shift the numeric default. Choose a different entry first.";
    }
  } else {
    if (hidden.some(k => matchesEntry(target, k))) return "Choose a different default before hiding this entry.";
    if (names.some(([key, value]) => key !== value && (matchesEntry(target, key) || matchesEntry(target, value)))) {
      return "This rename conflicts with the default title. Use an entry ID or a unique display name.";
    }
  }
  return "";
}

function grubEntries() {
  const entries = META.entries_loader === "grub" ? META.system_entries : META.detected_grub_entries;
  return entries.filter(e => e.top_level);
}

function defaultDescription() {
  if (CFG.remember_last) return "Remember last selection";
  if (String(CFG.default_entry || "").trim().toLowerCase() === "keep") return "Keep the current default";
  if (!/^\d+$/.test(CFG.default_entry)) return CFG.default_entry;
  const index = Number(CFG.default_entry);
  if (!Number.isSafeInteger(index)) return CFG.default_entry;
  if (effectiveBootloaderState().id !== "grub") return "Entry " + (index + 1) + " (zero-based index " + index + ")";
  const entry = grubEntries().find(e => e.index === index);
  return "GRUB index " + index + (entry ? " · " + entry.title : "");
}

function syncEntryState() {
  const error = document.getElementById("entryConflict");
  error.textContent = entryConflict();
  error.hidden = !error.textContent;
  const hidden = Object.keys(CFG.hide_entries).filter(k => CFG.hide_entries[k]);
  const names = Object.keys(CFG.names).sort((a,b) => b.length - a.length);
  const isKeepDef = String(CFG.default_entry || "").trim().toLowerCase() === "keep";
  const isDefault = badge => badge.hasAttribute("data-index") && !CFG.remember_last && !isKeepDef &&
    (CFG.default_entry === badge.dataset.entry || CFG.default_entry === badge.dataset.index);
  for (const badge of document.querySelectorAll("#entriesList [data-entry]")) {
    const title = badge.dataset.entry;
    const details = [];
    if (isDefault(badge)) details.push("Default");
    if (hidden.some(k => matchesEntry(title, k))) details.push("Hidden");
    for (const prefix of names) {
      const name = CFG.names[prefix];
      if (prefix !== name && matchesEntry(title, name)) break;
      if (matchesEntry(title, prefix)) {
        if (prefix !== name) details.push("→ " + name + title.slice(prefix.length));
        break;
      }
    }
    badge.textContent = details.join(" · ");
  }
  for (const button of document.querySelectorAll("#entriesList [data-def]")) {
    const title = button.dataset.def;
    const active = isDefault(button.closest(".entry-row").querySelector("[data-entry]"));
    const changed = hidden.some(k => matchesEntry(title, k))
      || names.some(k => k !== CFG.names[k] && (matchesEntry(title, k) || matchesEntry(title, CFG.names[k])));
    button.disabled = changed;
    button.textContent = active ? "Default" : "Set default";
    button.setAttribute("aria-pressed", String(active));
    button.setAttribute("aria-label", button.textContent + " · " + title);
    button.title = changed ? "Remove conflicting hide or rename rules first." : "";
  }
  const blocked = effectiveBootloaderState().id === "grub" && META.boot_fs?.unwritable_grubenv;
  document.getElementById("swRememberLast").disabled = Boolean(blocked && !CFG.remember_last);
  document.getElementById("f_default_entry").disabled = CFG.remember_last;
  document.getElementById("keepDefault").textContent = isKeepDef ? "Override (0)" : "Keep current";
  document.getElementById("keepDefault").hidden = CFG.remember_last;
  document.getElementById("menuBackendNote").textContent = "Default · " + defaultDescription();
  document.getElementById("defaultHint").textContent = CFG.remember_last
    ? "Turn off Remember last selected OS to use a fixed default."
    : isKeepDef ? "Keeping your current default entry. No override will be written."
    : /^\d+$/.test(CFG.default_entry) ? defaultDescription() : "Use 'keep', a title, ID, or zero-based index.";
}

function renderEntriesList() {
  const box = document.getElementById("entriesList");
  const entries = grubEntries();
  const rules = new Set([...Object.keys(CFG.names), ...Object.keys(CFG.hide_entries)]);
  const unique = title => entries.filter(e => e.title === title).length === 1;
  box.replaceChildren();

  function note(text) {
    const p = document.createElement("p");
    p.className = "cat-sub";
    p.textContent = text;
    box.append(p);
  }

  function row(title, entry = null) {
    const card = document.createElement("details");
    card.className = "entry-row disclosure";
    const summary = document.createElement("summary");
    const label = document.createElement("strong");
    label.textContent = title;
    const badge = document.createElement("span");
    badge.dataset.entry = title;
    if (entry) badge.dataset.index = entry.index;
    summary.append(label, badge);
    card.append(summary);
    const actions = document.createElement("div");
    actions.className = "entry-actions";
    if (entry && title.length <= 80 && !/["\\>\x00-\x1f\x7f]/.test(title) && !/^(saved|\d+)$/.test(title)) {
      const button = document.createElement("button");
      button.className = "btn sm";
      button.dataset.def = title;
      button.addEventListener("click", () => {
        if (button.getAttribute("aria-pressed") === "true") return;
        CFG.default_entry = title;
        CFG.remember_last = false;
        document.getElementById("f_default_entry").value = title;
        setSwitchState("swRememberLast", false, "f_remember_last");
        syncEntryState();
        pushHistory(true);
        schedulePreview();
      });
      actions.append(button);
    }
    if (validRuleKey(title)) {
      const rename = document.createElement("input");
      rename.type = "text";
      rename.id = "rename_" + box.childElementCount;
      rename.maxLength = 80;
      rename.placeholder = "Display name (optional)";
      rename.setAttribute("aria-label", "Rename " + title);
      rename.value = Object.hasOwnProperty.call(CFG.names, title) ? CFG.names[title] : "";
      rename.addEventListener("input", () => {
        const value = rename.value.trim();
        if (value) CFG.names = {...CFG.names, [title]: value};
        else delete CFG.names[title];
        syncEntryState();
        pushHistory(false);
        schedulePreview();
      });
      card.append(rename);
      const hide = document.createElement("input");
      hide.type = "checkbox";
      hide.checked = Object.hasOwnProperty.call(CFG.hide_entries, title) && CFG.hide_entries[title];
      hide.setAttribute("aria-label", "Hide " + title);
      hide.addEventListener("change", () => {
        if (hide.checked) CFG.hide_entries = {...CFG.hide_entries, [title]: true};
        else delete CFG.hide_entries[title];
        const conflict = entryConflict();
        if (hide.checked && conflict) {
          delete CFG.hide_entries[title];
          hide.checked = false;
          toast(conflict, true);
          return;
        }
        syncEntryState();
        pushHistory(true);
        schedulePreview();
      });
      const wrap = document.createElement("label");
      wrap.append(hide, " Hide");
      actions.append(wrap);
    }
    if (!entry) {
      const remove = document.createElement("button");
      remove.className = "btn sm";
      remove.textContent = "Remove rule";
      remove.setAttribute("aria-label", "Remove rule for " + title);
      remove.addEventListener("click", () => {
        delete CFG.names[title];
        delete CFG.hide_entries[title];
        renderEntriesList();
        document.querySelector("#addRule summary").focus();
        pushHistory(true);
        schedulePreview();
      });
      actions.append(remove);
    }
    if (actions.childElementCount) {
      card.append(actions);
      box.append(card);
    } else note(title + " · Read only");
  }

  const entryMsg = entries.length
    ? "Detected GRUB entries"
    : (META.entries_error === "permission"
      ? "grub.cfg is protected by root permissions. Preview uses samples; enter an entry index or ID manually or run Bootloom doctor with sudo."
      : "No GRUB entries could be read. Preview examples are separate.");
  note(entryMsg);
  for (const e of entries) {
    if (e.kind !== "menuentry" || !unique(e.title)) {
      note(e.title + (e.kind === "submenu" ? " · Submenu" : " · Duplicate title"));
      continue;
    }
    row(e.title, e);
    rules.delete(e.title);
  }
  if (rules.size) note("Custom prefix rules");
  for (const key of rules) row(key);
  syncEntryState();
}

function addEntryRule(hide) {
  const prefix = document.getElementById("newEntryPrefix");
  const name = document.getElementById("newEntryName");
  const error = document.getElementById("ruleError");
  const key = prefix.value.trim();
  const value = name.value.trim();
  error.textContent = "";
  if (!validRuleKey(key)) {
    error.textContent = "Enter a prefix without quotes, backslashes or configuration delimiters.";
    prefix.focus();
    return;
  }
  if (!hide && (!value || /['\\\x00-\x1f\x7f]/.test(value))) {
    error.textContent = "Enter a display name without single quotes or backslashes.";
    name.focus();
    return;
  }
  const section = hide ? "hide_entries" : "names";
  const before = CFG[section];
  CFG[section] = {...before, [key]: hide || value};
  const conflict = entryConflict();
  if (conflict) {
    CFG[section] = before;
    error.textContent = conflict;
    return;
  }
  prefix.value = name.value = "";
  document.getElementById("addRule").open = false;
  renderEntriesList();
  const added = [...document.querySelectorAll("#entriesList [data-entry]")].find(b => b.dataset.entry === key);
  (added?.closest("summary") || document.querySelector("#addRule summary")).focus();
  pushHistory(true);
  schedulePreview();
}

function updatePreviewEntries(loader) {
  const os = document.getElementById("previewOS").value;
  const items = loader === "refind" ? META.refind_samples : META.grubSamples;
  if (!items) return;
  META.sample_entries = items.map(item => ({...item}));
  if (document.getElementById("longMenu").checked) {
    for (const item of META.extra_samples) {
      META.sample_entries.push({...item, index: META.sample_entries.length});
    }
  }
  if (os && loader !== "limine") {
    META.sample_entries[0].title = META.logo_samples[os];
    if (loader === "grub") META.sample_entries[1].title = "Advanced options for " + META.logo_samples[os];
  }
  selectedRow = Math.min(selectedRow, META.sample_entries.length - 1);
  document.getElementById("selectRow").replaceChildren(...META.sample_entries.map(e => new Option((e.index + 1) + ". " + e.title, String(e.index))));
  document.getElementById("selectRow").value = String(selectedRow);
}

function setSelectedRow(idx) {
  const entries = (META && META.sample_entries) || [];
  const maxIdx = Math.max(0, entries.length - 1);
  selectedRow = Math.max(0, Math.min(maxIdx, idx));
  document.getElementById("selectRow").value = String(selectedRow);
  schedulePreview(true);
}

function renderMenuOverlay(menuBox) {
  const overlay = document.getElementById("menuOverlay");
  overlay.innerHTML = "";
  if (!menuBox || !menuBox.rows || previewView !== "menu") {
    overlay.style.display = "none";
    return;
  }
  overlay.style.display = "block";
  overlay.style.left = (menuBox.x * 100) + "%";
  overlay.style.top = (menuBox.y * 100) + "%";
  overlay.style.width = (menuBox.w * 100) + "%";
  overlay.style.height = (menuBox.h * 100) + "%";
  const entries = (META && META.sample_entries) || [];
  const start = menuBox.start || 0;
  const rowCount = Math.min(menuBox.rows, entries.length - start);
  const relPitch = menuBox.pitch * 100 / (menuBox.horizontal ? menuBox.w : menuBox.h);
  for (let i = 0; i < rowCount; i++) {
    const hit = document.createElement("div");
    const index = i + start;
    hit.className = "menu-row-hit" + (index === selectedRow ? " is-selected" : "");
    hit.dataset.idx = String(index);
    if (menuBox.horizontal) {
      hit.style.left = (i * relPitch) + "%";
      hit.style.right = "auto";
      hit.style.width = (100 - (rowCount - 1) * relPitch) + "%";
      hit.style.top = "0";
      hit.style.height = "100%";
    } else {
      hit.style.top = (i * relPitch) + "%";
      hit.style.height = relPitch + "%";
    }
    hit.title = "Highlight: " + ((entries[index] && entries[index].title) || ("Row " + (index + 1)));
    hit.addEventListener("click", () => setSelectedRow(index));
    overlay.appendChild(hit);
  }
}

function renderReadabilityMeters(res) {
  const box = document.getElementById("meterList");
  if (!res || !res.info || !res.info.palette || !res.info.palette[0]) return;
  const p = res.info.palette[0];
  const c = p.contrasts || {};
  const tile = res.bootloader === "refind";
  const actual = tile ? res.info.tile_transparency : 100 - p.opacity;
  const target = tile ? "Tile fill" : res.bootloader === "limine" ? "Terminal" : "Panel";
  document.getElementById("transparencyResult").textContent = actual < transparency.valueAsNumber
    ? `Preview limited to ${actual}% transparency for readability.` : "";
  document.getElementById("readabilitySub").textContent =
    `${p.name} (${p.mode}) · ${target} transparency ${actual}% · Checked against wallpaper extremes`;
  const rows = [
    { label: "Menu text", val: Number(c.text || 0), need: "7 : 1", target: 7.0 },
    { label: "Hint text", val: Number(c.dim || 0), need: "4.5 : 1", target: 4.5 },
    { label: "Accent text", val: Number(c.accent || 0), need: "4.5 : 1", target: 4.5 },
  ];
  const summary = document.getElementById("contrastSummary");
  const failed = rows.filter(r => r.val < r.target).length;
  summary.textContent = failed ? failed + " below target" : "All 3 passed";
  summary.classList.toggle("warn", failed > 0);
  box.innerHTML = rows.map(r => {
    const ok = r.val >= r.target;
    const pct = Math.min(100, Math.max(12, Math.round((r.val / 13) * 100)));
    return `<div class="meter-row">
      <div class="meter-label">${esc(r.label)}</div>
      <div class="meter-track"><div class="meter-fill ${ok ? "" : "warn"}" style="width:${pct}%"></div></div>
      <div class="mono meter-value">${r.val.toFixed(1)} : 1 <span style="color:var(--muted)">needs ${esc(r.need)}</span></div>
      <div style="color:${ok ? "var(--accent-link)" : "var(--warn)"};font-weight:700">${ok ? "Pass" : "Warn"}</div>
    </div>`;
  }).join("");
}

function syncConsoleView() {
  const cm = document.getElementById("consoleMock");
  const ov = document.getElementById("menuOverlay");
  const img = document.getElementById("previewImg");
  if (!lastPreview) return;
  const st = effectiveBootloaderState();
  const blName = ({ grub: "GRUB2", refind: "rEFInd", limine: "Limine" })[st.id] || st.id;
  const selected = document.getElementById("selectRow").selectedOptions[0]?.textContent;
  monitorBox.setAttribute("aria-label", previewView === "enter" ? "Console example" :
    "Boot menu preview. " + selected + ". Use the arrow keys to change the highlighted entry.");
  document.getElementById("mockupBadge").textContent = previewView === "enter"
    ? "Console example" : (st.supported ? `Simulated ${blName} menu` : "Not supported");
  if (previewView === "enter") {
    cm.classList.add("show");
    ov.style.display = "none";
    cm.style.color = "#F5F1E8";
    cm.style.background = "linear-gradient(180deg, rgba(17,17,17,0.92), rgba(11,11,10,0.96))";
    img.style.visibility = "hidden";
  } else {
    cm.classList.remove("show");
    img.style.visibility = "visible";
    if (lastPreview) renderMenuOverlay(lastPreview.menu_box);
  }
}

function clearPreview(keepSelection = false) {
  lastPreview = null;
  if (!keepSelection) document.getElementById("previewImg").removeAttribute("src");
  document.getElementById("previewWrap").hidden = false;
  document.getElementById("previewWrap").setAttribute("aria-busy", "true");
  document.getElementById("menuOverlay").replaceChildren();
  document.getElementById("returnLive").hidden = true;
  document.getElementById("consoleMock").classList.remove("show");
  document.getElementById("warningsBox").replaceChildren();
  document.getElementById("meterList").replaceChildren();
  document.getElementById("transparencyResult").textContent = "";
  document.getElementById("contrastSummary").textContent = "Pending";
  document.getElementById("contrastSummary").classList.remove("warn");
  document.getElementById("previewQuality").textContent = "";
  document.getElementById("switchPane").classList.remove("warn");
  document.getElementById("readabilitySub").textContent = "Awaiting current preview";
  document.getElementById("confPreview").value = "";
  document.getElementById("themeTxtPreview").value = "";
  document.getElementById("generatedLabel").textContent = "Generated configuration";
  document.getElementById("outputStatus").textContent = "Waiting for the current draft…";
  for (const id of ["btnCopyConf", "btnCopyTheme", "btnQemu", "expandPreview"]) document.getElementById(id).disabled = true;
  document.getElementById("renderTarget").hidden = true;
  document.getElementById("stageError").style.display = "none";
  document.getElementById("stageErrorMsg").textContent = "";
  document.getElementById("mockupBadge").textContent = "Updating preview…";
  document.getElementById("renderBadge").classList.add("show");
}

function previewFailed(message) {
  clearPreview();
  document.getElementById("previewWrap").hidden = true;
  document.getElementById("stageErrorTitle").textContent = problemField ? "Check your draft" : "Preview unavailable";
  document.getElementById("btnRetryPreview").textContent = problemField ? "Fix in Studio" : "Retry preview";
  document.getElementById("stageError").style.display = "block";
  document.getElementById("stageErrorMsg").textContent = message;
  document.getElementById("contrastSummary").textContent = "Unavailable";
  paneSwitch.classList.add("warn");
  if (paneSwitch.offsetWidth && !studioPage.classList.contains("show-preview")) toast(message, true);
  document.getElementById("mockupBadge").textContent = "Preview unavailable";
  document.getElementById("readabilitySub").textContent = "No current measurements";
  document.getElementById("outputStatus").textContent = message;
  document.getElementById("renderBadge").classList.remove("show");
  document.getElementById("previewWrap").setAttribute("aria-busy", "false");
}

function showOutput(res) {
  const info = res.info;
  const full = info.width === info.render_width && info.height === info.render_height;
  const name = res.generated_file;
  document.getElementById("confPreview").value = res.conf_text;
  document.getElementById("btnCopyConf").disabled = false;
  document.getElementById("expandPreview").disabled = false;
  document.getElementById("generatedLabel").textContent = "Generated " + name;
  document.getElementById("outputStatus").textContent = full
    ? "Target size · " + info.width + " × " + info.height
    : "Fast preview uses " + info.render_width + " × " + info.render_height +
      ". Render at " + info.width + " × " + info.height + " to inspect and copy " + name + ".";
  document.getElementById("renderTarget").hidden = full;
  document.getElementById("themeTxtPreview").value = full ? res.theme_txt : "";
  document.getElementById("themeTxtPreview").hidden = !full;
  document.getElementById("btnCopyTheme").textContent = "Copy " + name;
  document.getElementById("btnCopyTheme").disabled = !full;
  document.getElementById("btnQemu").disabled = !META.qemu_available || res.bootloader !== "grub";
  document.getElementById("previewWrap").setAttribute("aria-busy", "false");
  document.getElementById("resPill").textContent = info.width + " × " + info.height;
  document.getElementById("previewQuality").textContent = full ? "Target size" :
    "Fast · " + info.render_width + " × " + info.render_height;
}

async function runPreview() {
  if (previewInFlight) {
    previewQueued = true;
    return;
  }
  const st = effectiveBootloaderState();
  const wrap = document.getElementById("previewWrap");
  const errBox = document.getElementById("stageError");
  const badge = document.getElementById("renderBadge");
  const problem = draftProblem();
  if (!st.supported || problem) {
    previewFailed(problem || st.activeUnsupported.name + " is not supported.");
    return;
  }
  previewInFlight = true;
  previewQueued = false;
  const revision = previewRevision;
  wrap.classList.add("is-loading");
  badge.classList.add("show");
  try {
    const fast = document.getElementById("fastMode").checked;
    const res = await api("/api/preview", {
      method: "POST",
      body: JSON.stringify({ config: CFG, selected: selectedRow, sample_os: document.getElementById("previewOS").value,
                             long_menu: document.getElementById("longMenu").checked, fast }),
    });
    if (revision !== previewRevision) return;
    lastPreview = res;
    document.getElementById("designerPreview").style.setProperty("--frame-ratio", res.info.render_width / res.info.render_height);
    wrap.style.aspectRatio = res.info.render_width + " / " + res.info.render_height;
    errBox.style.display = "none";
    document.getElementById("previewImg").src = "data:image/png;base64," + res.image_b64;
    showOutput(res);
    renderReadabilityMeters(res);
    syncConsoleView();

    const wb = document.getElementById("warningsBox");
    wb.innerHTML = (res.warnings || []).map(w => `<div class="banner-warn">${esc(w)}</div>`).join("");
  } catch (e) {
    if (revision !== previewRevision) return;
    previewFailed(e.message);
  } finally {
    if (revision === previewRevision) {
      wrap.classList.remove("is-loading");
      badge.classList.remove("show");
    }
    previewInFlight = false;
    if (previewQueued) runPreview();
  }
}

const wallPageSize = 4;
let wallPage = 0;
let wallItems = [];

function filterWallpapers() {
  const category = document.getElementById("wallCategory").value;
  wallItems = META.builtin_wallpapers.filter(item => !category || item.category === category);
  const builtin = document.getElementById("builtinWallSelect");
  const placeholder = new Option("Choose a built-in wallpaper…", "");
  placeholder.disabled = true;
  builtin.replaceChildren(placeholder, new Option("Solid charcoal", "builtin:solid"));
  for (const item of wallItems) builtin.add(new Option(item.title, "builtin:" + item.key));
  syncWallpaper(true);
}

function showWallPage(page) {
  const items = wallItems;
  const pages = Math.ceil(items.length / wallPageSize);
  wallPage = pages ? (page + pages) % pages : 0;
  const first = wallPage * wallPageSize;
  const range = document.getElementById("wallRange");
  range.parentElement.style.display = pages > 1 ? "" : "none";
  range.textContent = items.length ? `${first + 1}–${Math.min(first + wallPageSize, items.length)} / ${items.length}` : "";
  const grid = document.getElementById("builtinWallGrid");
  grid.replaceChildren();
  for (const {key, title} of items.slice(first, first + wallPageSize)) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "wall-tile";
    button.dataset.wall = "builtin:" + key;
    button.setAttribute("aria-pressed", String(button.dataset.wall === CFG.wallpaper));
    const image = document.createElement("img");
    image.alt = "";
    image.src = "/api/design-sample?kind=wallpaper&key=" + encodeURIComponent(key);
    const label = document.createElement("strong");
    label.textContent = title;
    button.append(image, label);
    button.addEventListener("click", () => chooseWallpaper(button.dataset.wall));
    grid.appendChild(button);
  }
}

function syncWallpaper(resetPage = false) {
  if (wallTransfer && wallTransfer.draft !== CFG) stopWallpaperTransfer();
  const current = META.builtin_wallpapers.find(item => "builtin:" + item.key === CFG.wallpaper);
  const builtin = CFG.wallpaper === "builtin:solid" || Boolean(current);
  const title = current?.title || (builtin ? "Solid charcoal" : CFG.wallpaper.split("/").pop());
  document.getElementById("currentWallpaper").textContent = title ? "Current · " + title : "Choose an image below.";
  document.getElementById("btnResetSolid").hidden = CFG.wallpaper === "builtin:solid";
  document.querySelector("#btnChooseWall .choose-image").textContent = builtin || !title ? "Choose image" : "Replace image";
  const index = wallItems.indexOf(current);
  const selectedPage = Math.floor(index / wallPageSize);
  if (resetPage || (index >= 0 && selectedPage !== wallPage)) showWallPage(Math.max(0, selectedPage));
  document.getElementById("builtinWallSelect").value =
    index >= 0 || CFG.wallpaper === "builtin:solid" ? CFG.wallpaper : "";
  document.querySelectorAll("#builtinWallGrid [data-wall]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.wall === CFG.wallpaper));
  });
}

function chooseWallpaper(value) {
  if (!value) return;
  stopWallpaperTransfer();
  CFG.wallpaper = value;
  syncWallpaper();
  pushHistory(true);
  schedulePreview();
}

function buildControls() {
  const fillSel = (id, opts) => {
    const s = document.getElementById(id);
    s.innerHTML = opts.map(o => typeof o === "string"
      ? `<option value="${esc(o)}">${esc(o)}</option>`
      : `<option value="${esc(o.v)}">${esc(o.l)}</option>`).join("");
  };
  fillSel("f_panel_style", META.panel_styles);
  fillSel("f_frame", META.frames);
  fillSel("f_progress_style", META.progress_styles);
  fillSel("f_selection", META.selections);
  const iconRepos = (META.icon_pack_repos || []).map(r => ({ v: r.key, l: `${r.label} (${r.license})` }));
  iconRepos.push({ v: "__custom__", l: "Custom GitHub owner/repo..." });
  fillSel("iconRepoSelect", iconRepos);
  const det = META.detection || {};
  const autoLbl = det.active
    ? `Auto (${det.active.name}${det.active.supported ? "" : " - unsupported"})`
    : "Auto (detected loader)";
  const blOpts = [{ v: "auto", l: autoLbl }, { v: "grub", l: "GRUB2" }, { v: "refind", l: "rEFInd" }, { v: "limine", l: "Limine (v8+)" }];
  fillSel("f_bootloader", blOpts);
  document.getElementById("autoResolution").textContent = "Auto · " + META.auto_resolution.replace("x", " × ");
  const category = document.getElementById("wallCategory");
  const counts = new Map();
  for (const item of META.builtin_wallpapers) counts.set(item.category, (counts.get(item.category) || 0) + 1);
  category.add(new Option(`All categories (${META.builtin_wallpapers.length})`, ""));
  for (const [name, count] of counts) category.add(new Option(`${name} (${count})`, name));
  category.addEventListener("change", filterWallpapers);
  const builtin = document.getElementById("builtinWallSelect");
  builtin.addEventListener("change", () => chooseWallpaper(builtin.value));
  document.getElementById("prevWalls").addEventListener("click", () => showWallPage(wallPage - 1));
  document.getElementById("nextWalls").addEventListener("click", () => showWallPage(wallPage + 1));
  filterWallpapers();
  fillSel("repoSelect", META.wallpaper_repos.map(r => ({ v: r.key, l: r.label })));

  META.grubSamples = META.sample_entries;
  fillSel("previewOS", [{v:"", l:"Default sample"}].concat(Object.entries(META.logo_samples).map(([v, l]) => ({v,l}))));
  updatePreviewEntries(effectiveBootloaderState().id);
  document.getElementById("previewOS").addEventListener("change", () => {
    updatePreviewEntries(effectiveBootloaderState().id);
    setSelectedRow(0);
  });

  const pg = document.getElementById("packGrid");
  function showCollection(group) {
    document.querySelectorAll("[data-collection]").forEach(button =>
      button.setAttribute("aria-pressed", String(button.dataset.collection === group)));
    for (const card of pg.children) card.hidden = card.dataset.group !== group;
    document.getElementById("keepWallpaperOnPack").closest("label").hidden = group === "classic";
  }
  document.querySelectorAll("[data-collection]").forEach(button =>
    button.addEventListener("click", () => showCollection(button.dataset.collection)));
  // Keep just one appearance gallery open, including on browsers without grouped details.
  for (const group of document.querySelectorAll(".look-group")) {
    group.addEventListener("toggle", () => {
      if (!group.open) return;
      for (const other of document.querySelectorAll(".look-group[open]")) {
        if (other !== group) other.open = false;
      }
      const pane = document.getElementById("designerOptions");
      const top = group.getBoundingClientRect().top - pane.getBoundingClientRect().top;
      if (!group.contains(document.activeElement) || document.activeElement.tagName === "SUMMARY") {
        if (top < 0 || top + group.offsetHeight > pane.clientHeight) pane.scrollTop += top - 12;
      }
    });
  }
  let presetRequest = 0;
  Object.entries(META.presets).forEach(([k, desc]) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "pack-chip";
    b.dataset.pack = k;
    b.title = desc;
    const framed = META.framed_packs.includes(k);
    const spec = META.pack_specs[k];
    b.dataset.group = framed ? "framed" : "classic";
    if (framed) {
      const sample = document.createElement("img");
      sample.src = "/api/design-sample?kind=frame&key=" + encodeURIComponent(k);
      sample.alt = "";
      sample.loading = "lazy";
      b.append(sample);
    }
    const name = document.createElement("strong");
    name.textContent = displayName(k);
    const detail = document.createElement("small");
    detail.textContent = displayName(spec.selection) + " · " + displayName(framed ? spec.frame : spec.layout);
    b.append(name, detail);
    b.addEventListener("click", async () => {
      const request = ++presetRequest;
      const draft = JSON.stringify(CFG);
      try {
        const keep = document.getElementById("keepColorsOnPack").checked;
        const keepWallpaper = document.getElementById("keepWallpaperOnPack").checked;
        const r = await api("/api/preset", {
          method: "POST",
          body: JSON.stringify({ config: CFG, preset: k, keep_colors: keep, keep_wallpaper: keepWallpaper }),
        });
        if (request !== presetRequest) return;
        if (draft !== JSON.stringify(CFG)) {
          toast("Your draft changed. Select the starter again to apply it.");
          return;
        }
        CFG = r.config;
        writeCfgToForm();
        pushHistory(true);
        schedulePreview();
        toast("Applied starter pack: " + k);
      } catch (e) { toast(e.message, true); }
    });
    pg.appendChild(b);
  });
  showCollection(CFG.preset && !META.framed_packs.includes(CFG.preset) ? "classic" : "framed");

  const lg = document.getElementById("layoutGrid");
  META.layouts.forEach(l => {
    const pos = LAYOUT_THUMBS[l] || LAYOUT_THUMBS.box;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "layout-tile";
    b.dataset.layout = l;
    b.title = pos.hint || l;
    b.innerHTML = `<span class="layout-thumb"><span class="layout-thumb-panel" style="left:${pos.l};top:${pos.t};width:${pos.w};height:${pos.h}"><i></i><i></i><i></i></span></span>
      <span style="display:block;margin-top:8px;font-weight:600;font-size:13px">${esc(l)}</span>`;
    b.addEventListener("click", () => {
      CFG.layout = l;
      CFG.preset = "";
      writeCfgToForm();
      pushHistory(true);
      schedulePreview();
    });
    lg.appendChild(b);
  });

  const sg = document.getElementById("swatchGrid");
  const frameColors = META.framed_packs.map(key => META.pack_specs[key].colors);
  const colorList = ["auto", ...Object.keys(META.palette_swatches).filter(k =>
    frameColors.includes(k) || k.endsWith("-dark") || k.endsWith("-mocha") || k.endsWith("-wave"))];
  ["pywal", "matugen"].forEach(ext => colorList.push(ext));
  const famMap = {
    "catppuccin-mocha": "catppuccin", "gruvbox-dark": "gruvbox", "nord-dark": "nord",
    "dracula-dark": "dracula", "tokyo-night-dark": "tokyo-night", "rose-pine-dark": "rose-pine",
    "kanagawa-wave": "kanagawa", "everforest-dark": "everforest", "onedark-dark": "onedark", "solarized-dark": "solarized"
  };
  colorList.forEach(key => {
    const colKey = famMap[key] || key;
    const sw = META.palette_swatches[key];
    const b = document.createElement("button");
    b.type = "button";
    b.className = "swatch-tile";
    b.dataset.color = colKey;
    const extMissing = (colKey === "pywal" && !META.pywal_available) || (colKey === "matugen" && !META.matugen_available);
    const bars = sw
      ? `<span class="swatch-bars"><i style="background:${esc(sw.panel)}"></i><i style="background:${esc(sw.accent)}"></i><i style="background:${esc(sw.text)}"></i></span>`
      : `<span class="swatch-bars"><i style="background:#202020"></i><i style="background:#C4FF45"></i><i style="background:#F5F1E8"></i></span>`;
    b.innerHTML = `${bars}<span style="display:flex;flex-direction:column"><span style="font-weight:600;font-size:13px">${esc(colKey)}</span><span style="font-size:12px;color:var(--muted)">${extMissing ? "not found" : (sw ? "palette" : "adaptive")}</span></span>`;
    if (extMissing) {
      b.disabled = true;
      b.title = colKey === "pywal" ? "Missing ~/.cache/wal/colors.json" : "Missing ~/.cache/matugen/colors.json";
    } else {
      b.addEventListener("click", () => {
        CFG.colors = colKey;
        CFG.preset = "";
        writeCfgToForm();
        pushHistory(true);
        schedulePreview();
      });
    }
    sg.appendChild(b);
  });

  const selG = document.getElementById("selectionGrid");
  const featured = META.framed_packs.map(key => META.pack_specs[key].selection);
  [...new Set([...featured, ...META.selections])].forEach(s => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice-tile";
    b.dataset.selection = s;
    const sample = document.createElement("img");
    sample.alt = "";
    sample.loading = "lazy";
    sample.src = "/api/design-sample?kind=selection&key=" + encodeURIComponent(s);
    b.append(sample, document.createTextNode(displayName(s)));
    b.addEventListener("click", () => {
      CFG.selection = s;
      writeCfgToForm();
      pushHistory(true);
      schedulePreview();
    });
    selG.appendChild(b);
  });

  buildLogoStyles();

  const grid = document.getElementById("fontGrid");
  const comparison = document.getElementById("compareFonts");
  const filter = document.getElementById("fontSearch");
  document.getElementById("fontsHeading").textContent = META.fonts.length + " bundled";
  META.fonts.forEach((font, index) => {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "font-wall-card";
    card.dataset.font = font.key;
    const label = document.createElement("strong");
    label.textContent = font.family;
    const terms = document.createElement("small");
    terms.textContent = font.license;
    const sample = document.createElement("span");
    sample.textContent = "Loading sample…";
    card.append(label, terms, sample);
    card.addEventListener("click", () => {
      CFG.font = font.key;
      syncFieldChoices();
      comparison.open = false;
      filter.value = "";
      filter.dispatchEvent(new Event("input"));
      document.getElementById("f_font").focus({preventScroll:true});
      pushHistory(true);
      schedulePreview();
    });
    grid.append(card);
    // Keep bundled fonts off the startup path. A system fallback is not a specimen.
    comparison.addEventListener("toggle", async function loadFace() {
      if (!comparison.open) return;
      comparison.removeEventListener("toggle", loadFace);
      try {
        const face = new FontFace("BootloomSample" + index,
          "url(/api/font-sample?key=" + encodeURIComponent(font.key) + ")");
        document.fonts.add(await face.load());
        sample.style.fontFamily = face.family;
        sample.textContent = "Boot Linux 6.12";
      } catch {
        sample.textContent = "Sample unavailable";
      }
    });
  });
  filter.addEventListener("input", () => {
    const query = filter.value.trim().toLowerCase();
    for (const button of grid.children) {
      button.hidden = !(button.dataset.font + " " + button.querySelector("strong").textContent).toLowerCase().includes(query);
    }
    const count = grid.querySelectorAll("button:not([hidden])").length;
    document.getElementById("fontsHeading").textContent = count
      ? count + " of " + META.fonts.length + " bundled fonts" : "No matching fonts";
  });

  if (META.boot_fs && META.boot_fs.unwritable_grubenv) {
    const banner = document.getElementById("btrfsBanner");
    banner.classList.add("banner-warn");
    banner.textContent = "GRUB cannot safely remember your last choice on " + META.boot_fs.fs + ". Use a fixed default.";
  }

  if (META.qemu_available) {
    document.getElementById("qemuHint").textContent = "Capture a GRUB sample in QEMU. This is a still image with example entries.";
  } else {
    document.getElementById("btnQemu").disabled = true;
    const miss = (META.qemu_missing_tools && META.qemu_missing_tools.length)
      ? META.qemu_missing_tools.join(", ")
      : "grub-mkrescue, xorriso, mtools, qemu-system-x86_64";
    document.getElementById("qemuHint").textContent = "Missing tools for QEMU preview: " + miss + ".";
  }

  renderSetupChecks(META.system_check);
  renderThemesLibrary();
}

function renderSetupChecks(diag) {
  const list = document.getElementById("setupCheckList");
  if (!diag || !diag.checks) return;
  document.getElementById("lockStatusBadge").textContent = diag.lock_enabled == null
    ? "Lock unknown" : diag.lock_enabled ? "Lock enabled" : "No Bootloom lock";
  const labelMap = { pass: "OK", warn: "Heads-up", fail: "Action", info: "Info", off: "Off", unknown: "Check" };
  list.innerHTML = diag.checks.slice(0, 6).map(c => `
    <div class="status-row ${c.status === "warn" ? "warn-row" : ""}">
      <span class="status-tag ${esc(c.status)}">${labelMap[c.status] || "Info"}</span>
      <div style="flex:1">
        <div style="font-weight:600">${esc(c.title)}</div>
        <div style="color:var(--muted);font-size:13px">${esc(c.detail)}</div>
      </div>
    </div>`).join("");
}

let themeFilter = "all";
let themeSearch = "";
let selectedThemeSlug = "";
let installOption = "";
const GRUB_SETUP = "sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v \"$t\" >/dev/null || { echo \"Install $t and retry\" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap \"rm -f $f\" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://raw.githubusercontent.com/r4gnir/bootloom/01b8a5cc42f01b3ae3a479dac04828380dcf708b/packaging/setup-grub.sh -o \"$f\"; echo \"16e2c20620f1d63df1de814707257f1c53cd206560b9e82c700cce25ce8ee5c9  $f\" | sha256sum -c -; sh \"$f\" \"$@\"' bootloom-setup";

function githubThemeCommand(item) {
  if (!item.builtin || item.bootloader !== "grub" || !item.install_command) return "";
  // Keep the release URL pinned even when Studio is serving older theme metadata.
  if (!/^[a-z0-9][a-z0-9-]{0,47}$/.test(item.slug)) return "";
  return "sh -c 'set -eu; for t in curl mktemp sha256sum; do command -v \"$t\" >/dev/null || { echo \"Install $t and retry\" >&2; exit 1; }; done; f=$(mktemp /tmp/bootloom.XXXXXXXX); trap \"rm -f $f\" EXIT; curl -qfsSL --proto =https --retry 2 --max-time 90 https://github.com/r4gnir/bootloom/releases/download/grub-v3/get.sh -o \"$f\"; echo \"bdcb2226e04661ca13de0bd43b302a1fd6ec44dabeff282a5b819ca875ce799a  $f\" | sha256sum -c -; sh \"$f\" \"$@\"' bootloom " + item.slug;
}

function installRow(id, command, label, primary = false) {
  return `<div class="install-row">
    <div class="install-line"><span aria-hidden="true">$</span><code id="${id}">${esc(command)}</code></div>
    <button type="button" id="copy${id[0].toUpperCase()}${id.slice(1)}" class="btn ${primary ? "primary" : "soft"} sm">${label}</button>
  </div>`;
}

function themeInstallPanel(item, direct) {
  if (!item.install_command) return "";
  if (!direct) return `<div class="theme-install">${installRow("themeCommand", item.install_command, "Copy command", true)}</div>`;
  const protections = ["Verified release", "Automatic backup", "Rollback"];
  return `<section class="theme-install" aria-labelledby="themeInstallTitle">
    <div class="install-heading">
      <h3 id="themeInstallTitle">Install ${esc(item.name)}</h3>
      <ul>${protections.map(label => `<li><svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none">
        <path d="M3 8.5 6.5 12 13 4.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>${label}</li>`).join("")}</ul>
    </div>
    ${installRow("themeCommand", "bootloom-grub " + item.slug, "Copy command", true)}
    <div class="install-options">
      <button type="button" id="showSetup" aria-controls="setupPanel" aria-expanded="false"><span>First time?</span> Set up bootloom-grub</button>
      <button type="button" id="showDirect" aria-controls="directPanel" aria-expanded="false">Install directly with curl</button>
      <button type="button" id="showLocal" aria-controls="localPanel" aria-expanded="false">Local checkout</button>
    </div>
    <div id="setupPanel" hidden>
      <p>Run once as your normal user. Setup verifies the installer and adds bootloom-grub to ~/.local/bin without sudo. It leaves boot files and shell profiles alone.</p>
      ${installRow("setupCommand", GRUB_SETUP, "Copy setup")}
      <p>Try <kbd>bootloom-grub list</kbd> next. If the command is missing, follow the PATH instructions in your terminal.</p>
    </div>
    <div id="directPanel" hidden>
      <p>Run this one-time command without setup. It verifies the same installer and downloads only the selected package.</p>
      ${installRow("directCommand", direct, "Copy curl command")}
    </div>
    <div id="localPanel" hidden>
      <p>Run from your Bootloom checkout. This uses the local Python installer and GRUB font compiler.</p>
      ${installRow("localCommand", item.install_command, "Copy local command")}
    </div>
  </section>`;
}

function bindThemeInstall(spot, direct) {
  copyOnClick("copyThemeCommand", "themeCommand");
  if (!direct) return;
  const controls = spot.querySelectorAll(".install-options button");
  function renderOptions() {
    controls.forEach(button => {
      const open = button.id === installOption;
      button.setAttribute("aria-expanded", String(open));
      document.getElementById(button.getAttribute("aria-controls")).hidden = !open;
    });
  }
  controls.forEach(button => button.addEventListener("click", () => {
    installOption = installOption === button.id ? "" : button.id;
    renderOptions();
  }));
  renderOptions();
  copyOnClick("copySetupCommand", "setupCommand");
  copyOnClick("copyDirectCommand", "directCommand");
  copyOnClick("copyLocalCommand", "localCommand");
}

function themePreviewUrl(item) {
  return "/api/themes/preview?" + new URLSearchParams({slug: item.slug, v: item.modified});
}

function themeVisualCover(item) {
  if (item.has_preview) {
    return `<img loading="lazy" class="theme-cover" src="${esc(themePreviewUrl(item))}" alt="${esc(item.name)} preview">`;
  }
  const sw = item.swatches || {};
  return miniGrubHtml({
    layout: item.layout,
    mode: item.mode === "light" ? "light" : "dark",
    sel: item.selection || "pill",
    font: item.font,
    acc: sw.accent,
    swatches: sw,
  });
}

function themeSwatchList(item) {
  const sw = item.swatches || {};
  return [
    ["bg", sw.panel || "#181817"],
    ["sel", sw.sel || "#2F2F2B"],
    ["text", sw.text || "#F5F1E8"],
    ["dim", sw.dim || "#A2A19A"],
    ["accent", sw.accent || "#C4FF45"],
  ];
}

async function applyThemeSlug(slug, label) {
  try {
    const res = await api("/api/themes/apply", { method: "POST", body: JSON.stringify({ slug, config: CFG }) });
    CFG = res.config;
    let switchedLoader = false;
    if (res.theme.builtin && res.theme.bootloader === "grub" && effectiveBootloaderState().id !== "grub") {
      CFG.bootloader = "grub";
      switchedLoader = true;
    }
    META.icon_packs = res.icon_packs || META.icon_packs;
    if (res.local_wallpapers) META.local_wallpapers = res.local_wallpapers;
    buildLogoStyles();
    writeCfgToForm();
    pushHistory(true);
    schedulePreview();
    showPage("studio");
    toast(switchedLoader
      ? `Applied GRUB theme: ${label || slug} (switched target bootloader to GRUB2)`
      : `Applied theme: ${label || slug}`);
  } catch (e) { toast(e.message, true); }
}

async function deleteThemeSlug(slug, label) {
  try {
    const res = await api("/api/themes/delete", { method: "POST", body: JSON.stringify({ slug }) });
    META.themes = res.themes || [];
    if (selectedThemeSlug === slug) selectedThemeSlug = "";
    renderThemesLibrary();
    toast("Removed theme: " + (label || slug));
  } catch (e) { toast(e.message, true); }
}

function filteredThemesList() {
  const all = (META && META.themes) || [];
  const q = themeSearch.trim().toLowerCase();
  return all.filter(item => {
    if (themeFilter === "builtin" && !item.builtin) return false;
    if (themeFilter === "user" && item.builtin) return false;
    if (themeFilter === "dark" && item.mode === "light") return false;
    if (themeFilter === "light" && item.mode !== "light") return false;
    if (!q) return true;
    const hay = [item.name, item.author, item.layout, item.colors, item.panel_style, item.selection, item.icon_pack, item.font, (item.tags || []).join(" ")].join(" ").toLowerCase();
    return hay.includes(q);
  });
}

function renderThemesLibrary() {
  const spot = document.getElementById("themeSpotlight");
  const grid = document.getElementById("themesGrid");
  const badge = document.getElementById("themesCountBadge");
  if (!grid || !spot) return;

  const all = (META && META.themes) || [];
  const shown = filteredThemesList();
  if (badge) badge.textContent = `${shown.length} theme${shown.length === 1 ? "" : "s"}`;

  document.querySelectorAll("[data-theme-filter]").forEach(btn => {
    btn.setAttribute("aria-pressed", btn.dataset.themeFilter === themeFilter ? "true" : "false");
  });

  if (!shown.length) {
    spot.style.display = "none";
    spot.innerHTML = "";
    grid.innerHTML = all.length
      ? `<div class="state-box" style="grid-column:1/-1">No themes match your current filter or search. Clear filters to inspect all ${all.length} themes.</div>`
      : `<div class="state-box" style="grid-column:1/-1">Your library is empty. Choose <strong>Save to Themes</strong> below to keep a copy of the current design, or import a theme. For GRUB starter packs, open Studio → Look.</div>`;
    return;
  }

  let selIdx = shown.findIndex(t => t.slug === selectedThemeSlug);
  if (selIdx < 0) {
    selIdx = 0;
    selectedThemeSlug = shown[0].slug;
  }
  const active = shown[selIdx];
  const githubCommand = githubThemeCommand(active);
  const swPairs = themeSwatchList(active);
  const grub = active.builtin && active.bootloader === "grub";
  const transparency = Number.isInteger(active.preview_opacity) ? 100 - active.preview_opacity : null;
  const restoreFocus = spot.contains(document.activeElement) ? document.activeElement.id : "";
  const subParts = [active.author ? `by ${active.author}` : "", active.version ? `v${active.version}` : "", active.license].filter(Boolean).join(" · ");

  spot.style.display = "grid";
  spot.innerHTML = `
    <div class="spotlight-frame">
      ${grub && active.has_preview
        ? `<a href="${esc(themePreviewUrl(active))}" target="_blank" rel="noopener" title="Open full preview in a new tab">${themeVisualCover(active)}</a>`
        : themeVisualCover(active)}
      <span class="thumb-pill-badge">${grub ? "GRUB 2" : active.builtin ? "Built-in" : "My library"}</span>
    </div>
    <div class="spotlight-meta">
      <div style="display:flex;flex-direction:column;gap:8px;min-width:0">
        <div style="display:flex;justify-content:space-between;align-items:baseline;gap:8px">
          <div style="font-family:var(--display);font-size:20px;font-weight:700;line-height:1.18;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(active.name)}</div>
          <span class="mono" style="font-size:11.5px;color:var(--muted);flex-shrink:0">${selIdx + 1}/${shown.length}</span>
        </div>
        <div style="font-size:12.5px;color:var(--muted)">${esc(subParts || `${active.layout} · ${active.colors}`)}</div>
        <div class="omarchy-palette" aria-label="Theme color swatches">
          ${swPairs.map(([k, hex]) => `<span class="swatch-pill" title="${esc(k)}: ${esc(hex)}"><span class="swatch-chip" style="background:${esc(hex)}"></span><span>${esc(hex)}</span></span>`).join("")}
        </div>
        <div class="spotlight-specs">
          <div><span>Layout</span><strong>${esc(active.layout)} · ${esc(active.panel_style || "auto")}</strong></div>
          <div><span>Palette</span><strong>${esc(active.colors)} (${esc(active.mode)})</strong></div>
          ${grub
            ? `<div><span>Highlight</span><strong>${esc(displayName(active.selection))}</strong></div>`
            : `<div><span>Icons</span><strong>${esc(active.icon_pack || "builtin")} (${esc(active.icon_style)})</strong></div>`}
          ${transparency !== null ? `<div><span>Preview transparency</span><strong>${transparency}%</strong></div>` : ""}
          ${grub ? `<div><span>Artwork</span><strong>4K · ${esc(active.tags[0])}</strong></div>` : ""}
          <div><span>Font</span><strong>${esc(active.font)}</strong></div>
        </div>
        ${active.description ? `<div style="font-size:12.5px;color:var(--ink-soft);line-height:1.45">${esc(active.description)}</div>` : ""}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        ${shown.length > 1 ? `<button type="button" class="btn soft sm" id="btnPrevTheme" title="Previous theme (Left arrow)" aria-label="Previous theme">&lsaquo;</button>` : ""}
        <button type="button" class="btn soft sm" id="btnSpotApply" style="flex:1">${grub ? "Edit for GRUB" : "Apply theme"}</button>
        ${shown.length > 1 ? `<button type="button" class="btn soft sm" id="btnNextTheme" title="Next theme (Right arrow)" aria-label="Next theme">&rsaquo;</button>` : ""}
        ${active.builtin ? "" : `<button type="button" class="btn sm" id="btnSpotDelete">Remove</button>`}
      </div>
    </div>
    ${themeInstallPanel(active, githubCommand)}`;

  if (active.install_command) bindThemeInstall(spot, githubCommand);
  if (restoreFocus) document.getElementById(restoreFocus)?.focus({preventScroll:true});
  const prevBtn = document.getElementById("btnPrevTheme");
  const nextBtn = document.getElementById("btnNextTheme");
  if (prevBtn) prevBtn.addEventListener("click", () => {
    selectedThemeSlug = shown[(selIdx - 1 + shown.length) % shown.length].slug;
    renderThemesLibrary();
  });
  if (nextBtn) nextBtn.addEventListener("click", () => {
    selectedThemeSlug = shown[(selIdx + 1) % shown.length].slug;
    renderThemesLibrary();
  });
  document.getElementById("btnSpotApply").addEventListener("click", () => applyThemeSlug(active.slug, active.name));
  const delBtn = document.getElementById("btnSpotDelete");
  if (delBtn) delBtn.addEventListener("click", () => deleteThemeSlug(active.slug, active.name));

  grid.innerHTML = "";
  shown.forEach(item => {
    const isSel = item.slug === active.slug;
    const swDots = themeSwatchList(item).map(([, hex]) => `<i style="background:${esc(hex)}"></i>`).join("");
    const card = document.createElement("button");
    card.type = "button";
    card.className = "card theme-card" + (isSel ? " is-selected" : "");
    card.setAttribute("aria-pressed", String(isSel));
    card.setAttribute("aria-controls", "themeSpotlight");
    card.dataset.themeSlug = item.slug;
    card.innerHTML = `
      <span class="theme-thumb-wrap">
        ${themeVisualCover(item)}
        <span class="thumb-palette-dots" aria-hidden="true">${swDots}</span>
      </span>
      <strong>${esc(item.name)}</strong>
      <span>${esc(displayName(item.layout))} · ${esc(displayName(item.selection))}</span>`;
    card.addEventListener("click", () => {
      selectedThemeSlug = item.slug;
      renderThemesLibrary();
      (document.getElementById("copyThemeCommand") || document.getElementById("btnSpotApply")).focus({preventScroll:true});
      spot.scrollIntoView({block:"nearest"});
    });
    grid.appendChild(card);
  });
}

/*studio_review.js*/

async function loadDoctor() {
  const chain = document.getElementById("doctorChain");
  const restore = document.getElementById("restoreCard");
  restore.hidden = true;
  document.getElementById("copyRestoreCmd").disabled = true;
  document.getElementById("restoreCmdText").textContent = "";
  const rep = document.getElementById("doctorReportBox");
  chain.innerHTML = `<div class="state-box">Running unprivileged boot health checks...</div>`;
  try {
    const bl = (CFG && CFG.bootloader) || "auto";
    const d = await api("/api/doctor?bootloader=" + encodeURIComponent(bl));
    if (!d.pending && !d.fixture_root && (d.recovery_command || d.installed) && d.bootloader_supported) {
      document.getElementById("restoreInfoText").textContent = d.recovery_command
        ? "Check the previous GRUB backup in a terminal. If the plan matches, run the same command without --dry-run to restore it."
        : "Preview removing Bootloom. This does not restore an earlier Bootloom design.";
      document.getElementById("restoreCmdText").textContent = d.recovery_command ||
        "./bootloom uninstall --bootloader " + d.active_bootloader + " --dry-run";
      document.getElementById("copyRestoreCmd").disabled = false;
      restore.hidden = false;
    }
    const tagMap = { pass: "Pass", warn: "Check", fail: "Fail", info: "Info", off: "Off" };
    chain.innerHTML = d.checks.map((c, idx) => `
      <div class="status-row ${c.status === "warn" ? "warn-row" : ""}">
        <span style="flex:0 0 24px;font-weight:700;color:${c.status === "warn" ? "var(--warn)" : "var(--muted)"}">${idx + 1}</span>
        <div style="flex:1">
          <div style="display:flex;justify-content:space-between;gap:8px">
            <span style="font-weight:600">${esc(c.title)}</span>
            <span class="status-tag ${esc(c.status)}" style="flex:none">${tagMap[c.status] || "Info"}</span>
          </div>
          <div style="color:var(--muted);font-size:13px">${esc(c.detail)}</div>
          ${c.fix ? `<div class="mono" style="margin-top:6px;font-size:12px;color:var(--accent-link)">${esc(c.fix)}</div>` : ""}
        </div>
      </div>`).join("");
    rep.textContent = d.report_text;
  } catch (e) {
    chain.innerHTML = `<div class="state-box err">${esc(e.message)}</div>`;
  }
}

function readExportMetadata() {
  return {
    name: (document.getElementById("expThemeName").value || "").trim(),
    author: (document.getElementById("expThemeAuthor").value || "").trim(),
    version: (document.getElementById("expThemeVersion").value || "").trim() || "1.0.0",
    license: (document.getElementById("expThemeLicense").value || "").trim() || "Unspecified",
    description: (document.getElementById("expThemeDesc").value || "").trim(),
  };
}

function validateExportMetadata(meta, requireName = false) {
  const errEl = document.getElementById("expThemeMetaError");
  const msg = requireName && !meta.name
    ? "Enter a theme name before saving or exporting."
    : meta.version.length > 32
      ? "Version must be 32 characters or fewer."
      : "";
  if (errEl) errEl.textContent = msg;
  if (msg) {
    toast(msg, true);
    return false;
  }
  return true;
}

function updateThemeExportSummary() {
  if (!CFG) return;
  document.getElementById("themeExpLayoutColors").textContent = `${CFG.layout} · ${CFG.colors}`;
  document.getElementById("themeExpIcons").textContent = `${CFG.icon_pack || "builtin"} (${CFG.icon_style})`;
  document.getElementById("themeExpFont").textContent = CFG.font;
  const wpLabel = CFG.wallpaper === "builtin:solid" ? "Solid charcoal" : CFG.wallpaper;
  document.getElementById("themeExpWall").textContent = wpLabel;
  const swAll = (META && META.palette_swatches) || {};
  const col = (CFG.colors || "auto").toLowerCase();
  const modeKey = CFG.mode === "light" ? "light" : "dark";
  const lightAlias = { catppuccin: "catppuccin-latte", kanagawa: "kanagawa-lotus", "rose-pine": "rose-pine-dawn", "tokyo-night": "tokyo-night-day" };
  const darkAlias = { catppuccin: "catppuccin-mocha", kanagawa: "kanagawa-wave" };
  const resolvedKey = modeKey === "light" ? (lightAlias[col] || col + "-light") : (darkAlias[col] || col + "-dark");
  const sw = swAll[col] || swAll[resolvedKey] || null;
  document.getElementById("exportMiniPreview").innerHTML = miniGrubHtml({
    layout: CFG.layout, mode: modeKey,
    acc: CFG.accent || (sw && sw.accent) || "#C4FF45",
    sel: CFG.selection, font: CFG.font, swatches: sw || undefined,
  });
}

async function handleBundleFile(file) {
  if (!file) return;
  const seq = ++bundleInspectSeq;
  const st = document.getElementById("bundleInspectStatus");
  const body = document.getElementById("bundleInspectBody");
  st.textContent = "Inspecting...";
  body.innerHTML = `<div class="state-box">Validating archive safety &amp; config values...</div>`;
  const rd = new FileReader();
  rd.onload = async () => {
    try {
      if (seq !== bundleInspectSeq) return;
      const bytes = new Uint8Array(rd.result);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 32768) {
        bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
      }
      const r = await api("/api/bundles/inspect", {
        method: "POST",
        body: JSON.stringify({ zip_b64: btoa(bin), apply: false }),
      });
      if (seq !== bundleInspectSeq) return;
      pendingBundleInspectId = r.inspect_id || "";
      const ic = r.config;
      const man = r.manifest || {};
      const conflict = r.conflict || {};
      const tname = man.name || file.name.replace(/\.(bootloom|zip)$/i, "");
      st.textContent = "Validated safely";
      const prevHtml = r.preview_b64
        ? `<img class="theme-cover" src="data:image/png;base64,${r.preview_b64}" alt="${esc(tname)} cover">`
        : "";
      const conflictNote = conflict.exists
        ? (conflict.builtin
          ? `<div class="banner-warn" style="font-size:12px">Built-in theme <strong>${esc(conflict.slug)}</strong> already uses this name. Change the name below before saving to Themes.</div>`
          : `<label style="display:flex;align-items:center;gap:8px;font-size:12px;cursor:pointer"><input type="checkbox" id="bundleOverwrite"> Overwrite existing saved theme (<code>${esc(conflict.slug)}</code>)</label>`)
        : "";
      body.innerHTML = `
        ${prevHtml}
        <div class="field" style="gap:4px">
          <label for="bundleSaveName" style="font-size:12px">Theme name when saving</label>
          <input type="text" id="bundleSaveName" value="${esc(tname)}" maxlength="80">
        </div>
        ${conflictNote}
        <div style="display:grid;grid-template-columns:auto minmax(0,1fr);gap:6px 12px;font-size:12.5px">
          <div style="color:var(--muted)">Theme</div><div style="font-weight:700;overflow:hidden;text-overflow:ellipsis">${esc(tname)} ${man.version ? "v" + esc(man.version) : ""}</div>
          ${man.author ? `<div style="color:var(--muted)">Creator</div><div style="font-weight:600;overflow:hidden;text-overflow:ellipsis">${esc(man.author)} ${man.license ? "· " + esc(man.license) : ""}</div>` : ""}
          <div style="color:var(--muted)">Look</div><div style="font-weight:600">${esc(ic.layout)}, ${esc(ic.colors)}</div>
          <div style="color:var(--muted)">Icons</div><div style="font-weight:600;overflow:hidden;text-overflow:ellipsis">${esc(ic.icon_pack || "builtin")} · ${esc(ic.font)}</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;padding:10px;border-radius:8px;background:var(--bg-well);border:1px solid var(--border-inner)">
          ${(r.checks || []).map(ch => `<div style="display:flex;gap:8px;font-size:12px"><span style="color:var(--accent-link);font-weight:700">Pass</span><span>${esc(ch)}</span></div>`).join("")}
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn primary sm" id="btnApplyBundleOnly" style="flex:1">Apply to Studio</button>
          <button type="button" class="btn soft sm" id="btnApplyBundleToStudio">Import &amp; save</button>
          <button type="button" class="btn sm" id="btnSaveBundleOnly">Save to Themes</button>
        </div>`;
      const finishImport = async (applyFlag, saveFlag) => {
        const chosenName = (document.getElementById("bundleSaveName").value || "").trim() || tname;
        const overwrite = Boolean(document.getElementById("bundleOverwrite")?.checked);
        try {
          const applied = await api("/api/bundles/inspect", {
            method: "POST",
            body: JSON.stringify({
              inspect_id: pendingBundleInspectId, config: CFG,
              apply: applyFlag, save_to_library: saveFlag,
              overwrite, name: chosenName,
            }),
          });
          META.themes = applied.themes || META.themes;
          META.icon_packs = applied.icon_packs || META.icon_packs;
          if (applied.local_wallpapers) META.local_wallpapers = applied.local_wallpapers;
          renderThemesLibrary();
          buildLogoStyles();
          if (applyFlag) {
            CFG = applied.config;
            writeCfgToForm();
            pushHistory(true);
            schedulePreview();
            showPage("studio");
            toast((saveFlag ? "Imported and saved theme: " : "Applied theme to Studio: ") + chosenName);
          } else {
            toast("Saved theme to library: " + chosenName);
          }
        } catch (err) { toast(err.message + (err.hint ? " " + err.hint : ""), true); }
      };
      document.getElementById("btnApplyBundleOnly").addEventListener("click", () => finishImport(true, false));
      document.getElementById("btnApplyBundleToStudio").addEventListener("click", () => finishImport(true, true));
      document.getElementById("btnSaveBundleOnly").addEventListener("click", () => finishImport(false, true));
    } catch (e) {
      if (seq !== bundleInspectSeq) return;
      st.textContent = "Rejected";
      body.innerHTML = `<div class="state-box err">${esc(e.message)}</div>`;
    }
  };
  rd.readAsArrayBuffer(file);
}

function setStudioTheme(theme) {
  const next = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  try { localStorage.setItem("bootloom_studio_theme", next); } catch (_) {}
  document.querySelectorAll("[data-studio-theme]").forEach(btn => {
    btn.setAttribute("aria-pressed", btn.dataset.studioTheme === next ? "true" : "false");
  });
}

async function init() {
  setStudioTheme(document.documentElement.getAttribute("data-theme") || "dark");
  document.querySelectorAll("[data-studio-theme]").forEach(btn => {
    btn.addEventListener("click", () => setStudioTheme(btn.dataset.studioTheme));
  });
  try {
    META = await api("/api/meta");
    const c = await api("/api/config");
    CFG = c.config;
    initialSnapshot = JSON.stringify(CFG);
    savedSnapshot = c.saved ? initialSnapshot : "";
    buildControls();
    selectCategory("look");
    writeCfgToForm();
    pushHistory(true);
    updateDirtyUI();
    runPreview();
  } catch (e) {
    previewFailed(e.message);
  }
}

document.querySelectorAll(".nav-tab[data-page]").forEach(b => b.addEventListener("click", () => showPage(b.dataset.page)));
document.getElementById("brandBtn").addEventListener("click", () => showPage("setup"));
document.getElementById("btnReviewNav").addEventListener("click", () => showPage("review"));
document.getElementById("startGuided").addEventListener("click", () => { showPage("studio"); selectCategory("look"); });
document.getElementById("startAdvanced").addEventListener("click", () => { showPage("studio"); selectCategory("advanced"); });
document.getElementById("startPacks").addEventListener("click", () => showPage("themes"));
document.getElementById("linkToHealth").addEventListener("click", e => { e.preventDefault(); showPage("health"); });
document.getElementById("reviewToHealth").addEventListener("click", e => { e.preventDefault(); showPage("health"); });

document.querySelectorAll(".cat-btn[data-cat]").forEach(b => b.addEventListener("click", () => selectCategory(b.dataset.cat)));

[
  "f_panel_style", "f_frame", "f_progress_style", "f_blur_radius", "f_panel_radius",
  "f_panel_shadow", "f_panel_border", "f_dividers", "f_mode", "f_accent", "f_selection",
  "f_font_scale", "f_title", "f_footer",
  "f_resolution", "f_bootloader", "f_timeout", "f_default_entry", "f_enable_os_prober", "f_remember_last",
  "f_flatten_submenus", "f_hide_recovery"
].forEach(id => {
  const el = document.getElementById(id);
  const isTextOrRange = ["range", "text", "number"].includes(el.type);
  el.addEventListener(isTextOrRange ? "input" : "change", () => {
    readField(el);
    pushHistory(!isTextOrRange);
    schedulePreview();
  });
});

document.querySelectorAll("[data-limine-icon]").forEach(btn => {
  btn.addEventListener("click", () => {
    const prevMode = CFG.limine_icons || "default";
    const nextMode = btn.dataset.limineIcon;
    if (prevMode === nextMode) return;
    limineModeStash[prevMode] = {
      symbol: CFG.limine_symbol || "",
      badges: Object.assign({}, CFG.limine_badges || {}),
    };
    const restored = limineModeStash[nextMode] || { symbol: "", badges: {} };
    CFG.limine_icons = nextMode;
    CFG.limine_symbol = restored.symbol;
    CFG.limine_badges = Object.assign({}, restored.badges);
    renderLimineMarkerUI();
    pushHistory(true);
    schedulePreview();
  });
});

document.querySelectorAll("[data-limine-scope]").forEach(btn => {
  btn.addEventListener("click", () => {
    if (invalidEntryField()) return focusDraftProblem();
    CFG.limine_scope = btn.dataset.limineScope;
    renderLimineMarkerUI();
    pushHistory(true);
    schedulePreview();
  });
});

function wireSwitch(btnId, chkId) {
  document.getElementById(btnId).addEventListener("click", () => {
    const chk = document.getElementById(chkId);
    chk.checked = !chk.checked;
    setSwitchState(btnId, chk.checked, chkId);
    readField(chk);
    pushHistory(true);
    schedulePreview();
  });
}
wireSwitch("dividersSwitch", "f_dividers");
wireSwitch("swOsProber", "f_enable_os_prober");
wireSwitch("swRememberLast", "f_remember_last");
wireSwitch("swFlatten", "f_flatten_submenus");
wireSwitch("swHideRecovery", "f_hide_recovery");

document.querySelectorAll("#secLimineFontNote [data-scale]").forEach(button => {
  button.addEventListener("click", () => {
    if (button.getAttribute("aria-pressed") === "true") return;
    CFG.font_scale = button.dataset.scale === "2" ? META.limine_double_scale : 1;
    document.getElementById("f_font_scale").value = CFG.font_scale;
    updateLabels();
    pushHistory(true);
    schedulePreview();
  });
});

document.querySelectorAll("[data-mode]").forEach(b => b.addEventListener("click", () => {
  CFG.mode = b.dataset.mode;
  writeCfgToForm();
  pushHistory(true);
  schedulePreview();
}));
document.getElementById("resolutionChoice").addEventListener("change", e => {
  const field = document.getElementById("f_resolution");
  if (e.target.value === "custom") {
    document.getElementById("customResolution").hidden = false;
    field.focus();
    field.select();
  } else {
    field.value = e.target.value;
    field.dispatchEvent(new Event("input"));
    pushHistory(true);
  }
});

document.getElementById("keepTimeout").addEventListener("click", () => {
  const input = document.getElementById("f_timeout");
  input.value = CFG.timeout === null ? "10" : "";
  input.dispatchEvent(new Event("input"));
  pushHistory(true);
  input.focus();
});
document.getElementById("keepDefault").addEventListener("click", () => {
  const input = document.getElementById("f_default_entry");
  const isKeep = String(CFG.default_entry || "").trim().toLowerCase() === "keep";
  input.value = isKeep ? "0" : "keep";
  input.dispatchEvent(new Event("input"));
  pushHistory(true);
  input.focus();
});
document.getElementById("btnResetSolid").addEventListener("click", () => chooseWallpaper("builtin:solid"));
document.getElementById("helpCmdSearch")?.addEventListener("input", e => {
  const q = (e.target.value || "").trim().toLowerCase();
  document.querySelectorAll("#helpCmdTable tbody tr").forEach(tr => {
    tr.hidden = Boolean(q) && !tr.textContent.toLowerCase().includes(q);
  });
});
document.querySelectorAll("[data-recover-mode]").forEach(btn => {
  btn.addEventListener("click", () => {
    const mode = btn.dataset.recoverMode;
    document.querySelectorAll("[data-recover-mode]").forEach(b => {
      b.setAttribute("aria-pressed", String(b.dataset.recoverMode === mode));
    });
    document.getElementById("helpRecoverLocal").hidden = mode !== "local";
    document.getElementById("helpRecoverGallery").hidden = mode !== "gallery";
  });
});

for (const [button, category, field] of [["detectedBlPill","advanced","f_bootloader"],
                                       ["goBootSettings","behavior","f_timeout"]]) {
  document.getElementById(button).addEventListener("click", () => {
    selectCategory(category);
    document.getElementById("designerOptions").scrollTop = 0;
    document.getElementById(field).focus();
  });
}

document.getElementById("footDefBtn").addEventListener("click", () => {
  CFG.footer = "default";
  writeCfgToForm(); pushHistory(true); schedulePreview();
});
document.getElementById("footCustomBtn").addEventListener("click", () => {
  if (["none", "default"].includes(CFG.footer.toLowerCase())) CFG.footer = "";
  writeCfgToForm(); pushHistory(true); schedulePreview();
  document.getElementById("f_footer").focus();
});
document.getElementById("footNoneBtn").addEventListener("click", () => {
  CFG.footer = "none";
  writeCfgToForm(); pushHistory(true); schedulePreview();
});

document.getElementById("accentPicker").addEventListener("input", e => {
  document.getElementById("f_accent").value = e.target.value;
  readField(document.getElementById("f_accent")); pushHistory(false); schedulePreview();
});
document.getElementById("clearAccent").addEventListener("click", () => {
  document.getElementById("f_accent").value = "";
  readField(document.getElementById("f_accent")); pushHistory(true); schedulePreview();
});

document.getElementById("viewMenuBtn").addEventListener("click", () => {
  if (!document.getElementById("returnLive").hidden) schedulePreview();
  previewView = "menu";
  document.getElementById("viewMenuBtn").setAttribute("aria-pressed", "true");
  document.getElementById("viewEnterBtn").setAttribute("aria-pressed", "false");
  syncConsoleView();
});
document.getElementById("viewEnterBtn").addEventListener("click", () => {
  if (!document.getElementById("returnLive").hidden) schedulePreview();
  previewView = "enter";
  document.getElementById("viewMenuBtn").setAttribute("aria-pressed", "false");
  document.getElementById("viewEnterBtn").setAttribute("aria-pressed", "true");
  syncConsoleView();
});

document.getElementById("selectRow").addEventListener("change", e => setSelectedRow(Number(e.target.value)));
document.getElementById("renderTarget").addEventListener("click", () => {
  document.getElementById("fastMode").checked = false;
  schedulePreview();
});
document.getElementById("fastMode").addEventListener("change", schedulePreview);
document.getElementById("longMenu").addEventListener("change", e => {
  updatePreviewEntries(effectiveBootloaderState().id);
  setSelectedRow(e.target.checked ? META.sample_entries.length - 1 : 0);
});
document.getElementById("btnRetryPreview").addEventListener("click", () => {
  if (!CFG) return init();
  if (!focusDraftProblem()) runPreview();
});

// Reuse the live preview and its hit targets at either size.
const monitorBox = document.getElementById("monitorBox");
const previewDialog = document.getElementById("previewDialog");
const expandPreview = document.getElementById("expandPreview");
expandPreview.addEventListener("click", () => {
  previewDialog.append(monitorBox);
  previewDialog.showModal();
  monitorBox.focus();
});
document.getElementById("closePreview").addEventListener("click", () => previewDialog.close());
previewDialog.addEventListener("close", () => {
  previewDialog.after(monitorBox);
  expandPreview.focus({preventScroll:true});
});
monitorBox.addEventListener("keydown", e => {
  if (previewView !== "menu" || !document.getElementById("returnLive").hidden ||
      !document.getElementById("previewImg").hasAttribute("src")) return;
  const horizontal = effectiveBootloaderState().id === "refind";
  if (e.key === "ArrowDown" || (horizontal && e.key === "ArrowRight")) {
    e.preventDefault();
    setSelectedRow(selectedRow + 1);
  } else if (e.key === "ArrowUp" || (horizontal && e.key === "ArrowLeft")) {
    e.preventDefault();
    setSelectedRow(selectedRow - 1);
  }
});

document.addEventListener("keydown", e => {
  const inInput = document.activeElement?.matches("input:not([type=range]), textarea, select");
  if (inInput || previewDialog.open || !document.getElementById("page-studio").classList.contains("active")) return;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    if (e.shiftKey) redo(); else undo();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
    e.preventDefault(); redo();
  }
});
document.getElementById("btnUndo").addEventListener("click", undo);
document.getElementById("btnRedo").addEventListener("click", redo);

document.getElementById("btnSave").addEventListener("click", async () => {
  if (!CFG || saving || !effectiveBootloaderState().supported) return;
  if (focusDraftProblem()) return;
  const submitted = JSON.stringify(CFG);
  saving = true;
  updateDirtyUI();
  try {
    const r = await api("/api/save", {method: "POST", body: JSON.stringify({config: CFG})});
    savedSnapshot = submitted;
    if (JSON.stringify(CFG) !== submitted || wallTransfer) {
      toast("Saved. More recent edits are still unsaved.");
    } else if (studioPage.classList.contains("active")) {
      showPage("review", r.saved);
    } else {
      toast("Saved " + r.saved + ". Open Review for installation steps.");
    }
  } catch (e) { toast(e.message, true); }
  finally {
    saving = false;
    updateDirtyUI();
  }
});

window.addEventListener("beforeunload", e => {
  if (wallTransfer) wallTransfer.controller.abort();
  if (iconTransfer) iconTransfer.controller.abort();
  if (!CFG || (!saving && !wallTransfer && !iconTransfer && (savedSnapshot || initialSnapshot) === JSON.stringify(CFG))) return;
  e.preventDefault();
  e.returnValue = "";
});

async function exportCurrentTheme(fmt = "bootloom") {
  try {
    const metadata = readExportMetadata();
    if (!metadata.name) metadata.name = (CFG && CFG.preset) || "Custom Theme";
    if (!validateExportMetadata(metadata, false)) return;
    const r = await api("/api/export", {
      method: "POST",
      body: JSON.stringify({ config: CFG, metadata, format: fmt }),
    });
    const a = document.createElement("a");
    a.href = "data:application/zip;base64," + r.zip_b64;
    a.download = r.filename;
    a.click();
    toast("Downloaded " + r.filename);
  } catch (e) { toast(e.message + (e.hint ? " " + e.hint : ""), true); }
}
document.getElementById("btnExportBootloom").addEventListener("click", () => exportCurrentTheme("bootloom"));
document.getElementById("btnExportZip").addEventListener("click", () => exportCurrentTheme("zip"));
document.getElementById("btnExportInline").addEventListener("click", () => exportCurrentTheme("bootloom"));
document.querySelectorAll("[data-theme-filter]").forEach(btn => {
  btn.addEventListener("click", () => {
    themeFilter = btn.dataset.themeFilter || "all";
    renderThemesLibrary();
  });
});
document.getElementById("themesSearch").addEventListener("input", e => {
  themeSearch = e.target.value || "";
  renderThemesLibrary();
});
document.getElementById("themesViewerRegion").addEventListener("keydown", e => {
  if (["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName)) return;
  const shown = filteredThemesList();
  if (!shown.length) return;
  const idx = Math.max(0, shown.findIndex(t => t.slug === selectedThemeSlug));
  if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    if (shown.length < 2) return;
    e.preventDefault();
    const step = e.key === "ArrowRight" ? 1 : -1;
    selectedThemeSlug = shown[(idx + step + shown.length) % shown.length].slug;
    renderThemesLibrary();
  } else if (e.key === "Enter" && e.target.id === "themesViewerRegion") {
    e.preventDefault();
    applyThemeSlug(shown[idx].slug, shown[idx].name);
  }
});

document.getElementById("btnSaveThemeToLib").addEventListener("click", async () => {
  try {
    const metadata = readExportMetadata();
    if (!metadata.name) metadata.name = (CFG && CFG.preset) || "";
    if (!validateExportMetadata(metadata, true)) {
      document.getElementById("expThemeName").focus();
      return;
    }
    const existing = ((META && META.themes) || []).find(t =>
      t.slug === metadata.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""));
    let overwrite = false;
    if (existing) {
      if (existing.builtin) {
        const msg = `'${metadata.name}' matches a built-in theme. Choose another name.`;
        document.getElementById("expThemeMetaError").textContent = msg;
        toast(msg, true);
        return;
      }
      if (!confirm(`Replace your saved theme '${existing.name}'?`)) return;
      overwrite = true;
    }
    const r = await api("/api/themes/save", {
      method: "POST",
      body: JSON.stringify({ config: CFG, metadata, overwrite }),
    });
    META.themes = r.themes || META.themes;
    if (r.theme && r.theme.slug) selectedThemeSlug = r.theme.slug;
    document.getElementById("expThemeMetaError").textContent = "";
    renderThemesLibrary();
    toast("Saved to My Themes: " + (r.theme ? r.theme.name : metadata.name));
  } catch (e) {
    document.getElementById("expThemeMetaError").textContent = e.message;
    toast(e.message + (e.hint ? " " + e.hint : ""), true);
  }
});

document.getElementById("btnResetDefaults").addEventListener("click", async () => {
  const draft = JSON.stringify(CFG);
  try {
    const r = await api("/api/preset", { method: "POST", body: JSON.stringify({ config: CFG, preset: "frosted-nord", keep_colors: false }) });
    if (draft !== JSON.stringify(CFG)) {
      toast("Your draft changed. Select the starter again to apply it.");
      return;
    }
    CFG = r.config;
    writeCfgToForm(); pushHistory(true); schedulePreview();
    toast("Applied Frosted Nord");
  } catch (e) { toast(e.message, true); }
});

document.getElementById("btnAddName").addEventListener("click", () => addEntryRule(false));
document.getElementById("btnAddHide").addEventListener("click", () => addEntryRule(true));
document.getElementById("cancelRule").addEventListener("click", () => {
  document.getElementById("newEntryPrefix").value = "";
  document.getElementById("newEntryName").value = "";
  document.getElementById("ruleError").textContent = "";
  document.getElementById("addRule").open = false;
  document.querySelector("#addRule summary").focus();
});

function copyOnClick(buttonId, sourceId) {
  const button = document.getElementById(buttonId);
  button.addEventListener("click", async () => {
    const source = document.getElementById(sourceId);
    const text = source.value ?? source.textContent;
    if (!text || button.disabled) return;
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied to clipboard");
    } catch {
      if (source.select) source.select();
      toast("Clipboard unavailable. Select the text and copy it manually.", true);
    }
  });
}
copyOnClick("btnCopyConf", "confPreview");
copyOnClick("btnCopyTheme", "themeTxtPreview");
copyOnClick("copyDryCmd", "dryCmdText");
copyOnClick("copyApplyCmd", "applyCmdText");
copyOnClick("copyDoctorCmd", "doctorCmdText");
copyOnClick("copyRestoreCmd", "restoreCmdText");
copyOnClick("copyReviewRestore", "reviewRestoreText");
copyOnClick("copyHelpRecoverDry", "helpRecoverDryCmd");
copyOnClick("copyHelpRecover", "helpRecoverCmd");
copyOnClick("copyHelpUninstallDry", "helpUninstallDryCmd");
copyOnClick("copyHelpGalleryRecoverDry", "helpGalleryRecoverDryCmd");
copyOnClick("copyHelpGalleryRecover", "helpGalleryRecoverCmd");
copyOnClick("copyHelpGalleryUninstallDry", "helpGalleryUninstallDryCmd");
copyOnClick("btnCopyReport", "doctorReportBox");
document.getElementById("btnRefreshDryRun").addEventListener("click", refreshReviewPage);
document.getElementById("btnRunDoctor").addEventListener("click", loadDoctor);

// Fast PNG IHDR header parser (33 bytes) — avoids decoding/re-encoding valid PNGs.
async function readPngHeader(file) {
  if (file.size < 33) return null;
  const buf = new Uint8Array(await file.slice(0, 33).arrayBuffer());
  const sig = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
  for (let i = 0; i < 8; i++) if (buf[i] !== sig[i]) return null;
  if (buf[12] !== 0x49 || buf[13] !== 0x48 || buf[14] !== 0x44 || buf[15] !== 0x52) return null;
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  return { width: dv.getUint32(16), height: dv.getUint32(20), bitDepth: buf[24], colorType: buf[25] };
}

function sendBinaryUpload(url, blob, headers, signal, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", url);
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.setRequestHeader("X-Bootloom-Token", TOKEN);
    for (const [k, v] of Object.entries(headers || {})) xhr.setRequestHeader(k, v);
    if (signal) {
      if (signal.aborted) { reject(new DOMException("Aborted", "AbortError")); return; }
      signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.upload.onprogress = e => {
      if (e.lengthComputable && onProgress) onProgress(Math.round((e.loaded / e.total) * 100));
    };
    xhr.onload = () => {
      let json = {};
      try { json = JSON.parse(xhr.responseText || "{}"); } catch (_) {}
      if (xhr.status >= 200 && xhr.status < 300) resolve(json);
      else {
        const err = new Error(json.error || `Upload failed (${xhr.status})`);
        err.hint = json.hint || "";
        reject(err);
      }
    };
    xhr.onerror = () => reject(new Error("Network error during upload."));
    xhr.onabort = () => reject(new DOMException("Aborted", "AbortError"));
    xhr.send(blob);
  });
}

async function decodeToCanvasBlob(file, maxDim, signal) {
  let bitmap = null;
  let img = null;
  let objUrl = "";
  try {
    if (typeof createImageBitmap === "function") {
      bitmap = await createImageBitmap(file);
    } else {
      img = new Image();
      objUrl = URL.createObjectURL(file);
      img.src = objUrl;
      await img.decode();
    }
    if (signal?.aborted) return null;
    const srcW = bitmap ? bitmap.width : img.naturalWidth;
    const srcH = bitmap ? bitmap.height : img.naturalHeight;
    if (srcW * srcH > META.max_image_pixels) {
      throw new Error("Choose an image up to " + META.max_image_pixels / 1e6 + " megapixels.");
    }
    let dstW = srcW, dstH = srcH;
    if (maxDim && Math.max(srcW, srcH) > maxDim) {
      const scale = maxDim / Math.max(srcW, srcH);
      dstW = Math.max(8, Math.round(srcW * scale));
      dstH = Math.max(8, Math.round(srcH * scale));
    }
    if (typeof OffscreenCanvas === "function") {
      const canvas = new OffscreenCanvas(dstW, dstH);
      const ctx = canvas.getContext("2d");
      ctx.drawImage(bitmap || img, 0, 0, dstW, dstH);
      return await canvas.convertToBlob({ type: "image/png" });
    }
    const canvas = document.createElement("canvas");
    canvas.width = dstW;
    canvas.height = dstH;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("Could not prepare the image. Try a smaller file.");
    ctx.drawImage(bitmap || img, 0, 0, dstW, dstH);
    const blob = await new Promise(res => canvas.toBlob(res, "image/png"));
    canvas.width = canvas.height = 0;
    return blob;
  } finally {
    bitmap?.close?.();
    if (objUrl) URL.revokeObjectURL(objUrl);
  }
}

// A later choice, including a built-in or an undo, always wins over a slow
// conversion or download. Discard a late response even if abort was too late.
const wallUploadBox = document.getElementById("wallUploadProgress");
const wallProgressBar = document.getElementById("wallProgress");
const wallStatus = document.getElementById("wallStatus");
const cancelWall = document.getElementById("cancelWall");
let wallThumbEl = null;
let wallThumbUrl = "";
function stopWallpaperTransfer(message = "") {
  wallTransfer?.controller.abort();
  wallTransfer = null;
  if (wallThumbUrl) { URL.revokeObjectURL(wallThumbUrl); wallThumbUrl = ""; }
  wallThumbEl?.remove();
  wallThumbEl = null;
  wallProgressBar.hidden = true;
  wallProgressBar.value = 0;
  cancelWall.hidden = true;
  wallStatus.textContent = message;
  wallStatus.classList.toggle("err", Boolean(message));
  wallUploadBox.classList.toggle("show", Boolean(message));
  document.getElementById("dropzone").classList.remove("is-uploading");
  updateDirtyUI();
}
cancelWall.addEventListener("click", () => {
  stopWallpaperTransfer();
  document.getElementById("btnChooseWall").focus();
});

async function loadWallpaper(message, getImage, thumbFile = null) {
  stopWallpaperTransfer();
  const transfer = {draft: CFG, controller: new AbortController()};
  wallTransfer = transfer;
  wallStatus.textContent = message;
  wallStatus.classList.remove("err");
  wallUploadBox.classList.add("show");
  cancelWall.hidden = false;
  document.getElementById("dropzone").classList.add("is-uploading");
  if (thumbFile) {
    wallThumbUrl = URL.createObjectURL(thumbFile);
    wallThumbEl = document.createElement("img");
    wallThumbEl.className = "upload-thumb";
    wallThumbEl.alt = "";
    wallThumbEl.src = wallThumbUrl;
    wallUploadBox.prepend(wallThumbEl);
  }
  updateDirtyUI();
  try {
    const result = await getImage(transfer.controller.signal, (phase, pct) => {
      if (wallTransfer !== transfer) return;
      wallStatus.textContent = phase;
      if (typeof pct === "number") {
        wallProgressBar.hidden = false;
        wallProgressBar.value = pct;
      }
    });
    if (wallTransfer !== transfer) return;
    if (result.local_wallpapers) META.local_wallpapers = result.local_wallpapers;
    chooseWallpaper(result.path);
    toast("Using " + result.path.split("/").pop());
  } catch (error) {
    if (wallTransfer !== transfer || error.name === "AbortError") return;
    stopWallpaperTransfer(error.message);
    toast(error.message + (error.hint ? " " + error.hint : ""), true);
  }
}

let wallIndexRequest = null;
function resetWallIndex() {
  wallIndexRequest?.abort();
  wallIndexRequest = null;
  const btn = document.getElementById("btnBrowseWalls");
  btn.disabled = false;
  btn.textContent = "Load";
  document.getElementById("repoStatus").textContent = "Select Load to see matching wallpapers.";
  document.getElementById("wallGrid").replaceChildren();
}
for (const id of ["repoSelect", "wallSearch", "pngOnly"]) {
  document.getElementById(id).addEventListener(id === "wallSearch" ? "input" : "change", resetWallIndex);
}
async function loadWallRepo() {
  wallIndexRequest?.abort();
  const request = new AbortController();
  wallIndexRequest = request;
  const repo = document.getElementById("repoSelect").value;
  const q = document.getElementById("wallSearch").value;
  const pngOnly = document.getElementById("pngOnly").checked ? "1" : "0";
  const st = document.getElementById("repoStatus");
  const gridWrap = document.getElementById("wallGrid");
  const btn = document.getElementById("btnBrowseWalls");
  btn.disabled = true; btn.textContent = "Loading...";
  st.textContent = "Loading wallpapers from GitHub…";
  gridWrap.replaceChildren();
  try {
    const params = new URLSearchParams({repo, q, png_only:pngOnly});
    const r = await api("/api/wallpapers?" + params, {signal:request.signal});
    if (request.signal.aborted) return;
    const items = r.items.filter(item => String(item.raw_url || "").startsWith("https://"));
    st.textContent = "";
    if (items.length === 0) {
      st.textContent = "No matches. Change the filters or choose another repository.";
      return;
    }
    const g = document.createElement("div");
    g.className = "wall-thumbs";
    function appendWallpaper(item) {
      const card = document.createElement("div");
      card.className = "wall-item";
      card.innerHTML = `
        <img loading="lazy" src="${esc(item.raw_url)}" alt="${esc(item.name)}">
        <div class="wall-item-foot">
          <small title="${esc(item.path)}" style="color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${esc(item.name)}</small>
          <button type="button" class="btn soft sm" aria-label="Use wallpaper · ${esc(item.name)}">Use wallpaper</button>
        </div>`;
      card.querySelector("button").addEventListener("click", async ev => {
        const b = ev.target;
        b.disabled = true; b.textContent = "Saving...";
        try {
          await loadWallpaper("Downloading " + item.name + "…", signal => api("/api/wallpapers/download", {
            method: "POST", signal,
            body: JSON.stringify({ url: item.raw_url, to_png: true }),
          }));
        } finally { b.disabled = false; b.textContent = "Use wallpaper"; }
      });
      g.appendChild(card);
    }
    const more = document.createElement("button");
    more.type = "button";
    more.className = "btn sm";
    more.textContent = "Show more";
    function showBatch() {
      const start = g.childElementCount;
      items.slice(start, start + 12).forEach(appendWallpaper);
      st.textContent = `Showing ${g.childElementCount} of ${items.length} results · ${r.total} in repository`;
      more.hidden = g.childElementCount === items.length;
    }
    more.addEventListener("click", showBatch);
    gridWrap.replaceChildren(g, more);
    showBatch();
  } catch (e) {
    if (!request.signal.aborted) st.textContent = e.message;
  } finally {
    if (wallIndexRequest === request) {
      wallIndexRequest = null;
      btn.disabled = false; btn.textContent = "Load";
    }
  }
}
document.getElementById("btnBrowseWalls").addEventListener("click", loadWallRepo);
document.getElementById("wallSearch").addEventListener("keydown", e => { if (e.key === "Enter") loadWallRepo(); });

const dz = document.getElementById("dropzone");
const fu = document.getElementById("fileUpload");
document.getElementById("btnChooseWall").addEventListener("click", () => fu.click());
dz.addEventListener("dragover", e => { e.preventDefault(); dz.classList.add("drag"); });
dz.addEventListener("dragleave", () => dz.classList.remove("drag"));
dz.addEventListener("drop", e => { e.preventDefault(); dz.classList.remove("drag"); handleFiles(e.dataTransfer.files); });
fu.addEventListener("change", () => {
  handleFiles(fu.files);
  fu.value = ""; // Allow choosing the same image again after switching wallpapers.
});
async function uploadWallpaper(file, signal, onPhase) {
  if (!/^image\/(png|jpeg|webp)$/i.test(file.type) && (file.type || !/\.(png|jpe?g|webp)$/i.test(file.name))) {
    throw new Error("Choose a PNG, JPEG or WebP image.");
  }
  const pngHdr = await readPngHeader(file);
  if (signal.aborted) return;
  let uploadBlob = file;
  let filename = file.name;
  if (pngHdr && pngHdr.width * pngHdr.height <= META.max_image_pixels && file.size <= META.max_image_bytes) {
    onPhase?.("Uploading PNG (fast pass-through)…", 0);
  } else {
    onPhase?.("Converting " + file.name + " to PNG…");
    const converted = await decodeToCanvasBlob(file, null, signal);
    if (signal.aborted || !converted) return;
    if (converted.size > META.max_image_bytes) {
      throw new Error("Choose a smaller image. The converted PNG must fit within " + META.max_image_bytes / 1e6 + " MB.");
    }
    uploadBlob = converted;
    filename = file.name.replace(/\.(jpe?g|webp)$/i, ".png");
  }
  return sendBinaryUpload(
    "/api/upload-wallpaper",
    uploadBlob,
    { "X-Bootloom-Filename": encodeURIComponent(filename) },
    signal,
    pct => onPhase?.(pct >= 100 ? "Saving & preparing preview…" : `Uploading… ${pct}%`, pct),
  );
}

function handleFiles(files) {
  const file = files?.[0];
  if (file) loadWallpaper("Reading " + file.name + "…", (signal, onPhase) => uploadWallpaper(file, signal, onPhase), file);
}

// Custom OS icon upload with live progress & <=512px auto-downscale
const iconDz = document.getElementById("iconDropzone");
const iconFu = document.getElementById("iconFileUpload");
const iconProgBox = document.getElementById("iconUploadProgress");
const iconProgBar = document.getElementById("iconUploadBar");
const iconStatusEl = document.getElementById("iconUploadStatus");
const cancelIconBtn = document.getElementById("cancelIconUpload");
let iconThumbEl = null;
let iconThumbUrl = "";
function stopIconTransfer(message = "") {
  iconTransfer?.controller.abort();
  iconTransfer = null;
  if (iconThumbUrl) { URL.revokeObjectURL(iconThumbUrl); iconThumbUrl = ""; }
  iconThumbEl?.remove();
  iconThumbEl = null;
  iconProgBar.hidden = true;
  iconProgBar.value = 0;
  cancelIconBtn.hidden = true;
  iconStatusEl.textContent = message;
  iconStatusEl.classList.toggle("err", Boolean(message));
  iconProgBox.classList.toggle("show", Boolean(message));
  iconDz?.classList.remove("is-uploading");
  updateDirtyUI();
}
cancelIconBtn?.addEventListener("click", () => stopIconTransfer());
document.getElementById("btnChooseIcon")?.addEventListener("click", () => iconFu.click());
iconDz?.addEventListener("dragover", e => { e.preventDefault(); iconDz.classList.add("drag"); });
iconDz?.addEventListener("dragleave", () => iconDz.classList.remove("drag"));
iconDz?.addEventListener("drop", e => { e.preventDefault(); iconDz.classList.remove("drag"); handleIconFile(e.dataTransfer.files?.[0]); });
iconFu?.addEventListener("change", () => {
  handleIconFile(iconFu.files?.[0]);
  iconFu.value = "";
});

async function handleIconFile(file) {
  if (!file) return;
  const clsInput = document.getElementById("customIconClass");
  const cls = (clsInput?.value || "").trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9._-]{0,40}$/.test(cls)) {
    toast("Enter a valid OS class name first (e.g. ubuntu, arch, windows).", true);
    clsInput?.focus();
    return;
  }
  stopIconTransfer();
  const transfer = { controller: new AbortController() };
  iconTransfer = transfer;
  iconStatusEl.textContent = "Preparing icon…";
  iconStatusEl.classList.remove("err");
  iconProgBox.classList.add("show");
  cancelIconBtn.hidden = false;
  iconDz.classList.add("is-uploading");
  iconThumbUrl = URL.createObjectURL(file);
  iconThumbEl = document.createElement("img");
  iconThumbEl.className = "upload-thumb";
  iconThumbEl.alt = "";
  iconThumbEl.style.width = "28px";
  iconThumbEl.style.height = "28px";
  iconThumbEl.src = iconThumbUrl;
  iconProgBox.prepend(iconThumbEl);
  updateDirtyUI();
  try {
    const hdr = await readPngHeader(file);
    let blob = file;
    if (!hdr || hdr.width > 512 || hdr.height > 512 || hdr.width < 8 || hdr.height < 8 || file.size > 1_000_000) {
      iconStatusEl.textContent = "Resizing icon to ≤512 px PNG…";
      blob = await decodeToCanvasBlob(file, 512, transfer.controller.signal);
      if (transfer.controller.signal.aborted || !blob) return;
    }
    const res = await sendBinaryUpload(
      "/api/upload-icon",
      blob,
      {
        "X-Bootloom-Icon-Class": encodeURIComponent(cls),
        "X-Bootloom-Filename": encodeURIComponent(cls + ".png"),
      },
      transfer.controller.signal,
      pct => {
        if (iconTransfer !== transfer) return;
        iconProgBar.hidden = false;
        iconProgBar.value = pct;
        iconStatusEl.textContent = pct >= 100 ? "Saving icon…" : `Uploading icon… ${pct}%`;
      },
    );
    if (iconTransfer !== transfer) return;
    CFG.icon_map = Object.assign({}, CFG.icon_map || {}, { [res.cls]: res.path });
    META.custom_icon_thumbs = Object.assign({}, META.custom_icon_thumbs || {}, { [res.cls]: res.thumb_b64 });
    stopIconTransfer();
    syncBootloaderUI();
    pushHistory(true);
    schedulePreview();
    toast("Added custom icon for " + res.cls);
  } catch (err) {
    if (iconTransfer !== transfer || err.name === "AbortError") return;
    stopIconTransfer(err.message);
    toast(err.message + (err.hint ? " " + err.hint : ""), true);
  }
}

const bdz = document.getElementById("bundleDropzone");
const bf = document.getElementById("bundleFile");
document.getElementById("btnChooseBundle").addEventListener("click", e => { e.stopPropagation(); bf.click(); });
bdz.addEventListener("click", () => bf.click());
bdz.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); bf.click(); } });
bdz.addEventListener("dragover", e => { e.preventDefault(); bdz.classList.add("drag"); });
bdz.addEventListener("dragleave", () => bdz.classList.remove("drag"));
bdz.addEventListener("drop", e => { e.preventDefault(); bdz.classList.remove("drag"); handleBundleFile(e.dataTransfer.files[0]); bf.value = ""; });
bf.addEventListener("change", () => { handleBundleFile(bf.files[0]); bf.value = ""; });

document.getElementById("returnLive").addEventListener("click", schedulePreview);
document.getElementById("btnQemu").addEventListener("click", async () => {
  if (!lastPreview || lastPreview.bootloader !== "grub") return;
  const revision = previewRevision;
  const btn = document.getElementById("btnQemu");
  btn.disabled = true;
  btn.textContent = "Booting QEMU…";
  try {
    const r = await api("/api/qemu", {method: "POST", body: JSON.stringify({config: CFG})});
    if (revision !== previewRevision) return;
    clearPreview();
    document.getElementById("renderBadge").classList.remove("show");
    document.getElementById("previewWrap").setAttribute("aria-busy", "false");
    monitorBox.setAttribute("aria-label", "GRUB sample capture from QEMU");
    document.getElementById("previewImg").style.visibility = "visible";
    document.getElementById("previewImg").src = "data:image/png;base64," + r.image_b64;
    expandPreview.disabled = false;
    document.getElementById("mockupBadge").textContent = "GRUB in QEMU · sample capture";
    document.getElementById("contrastSummary").textContent = "Unavailable";
    document.getElementById("readabilitySub").textContent = "Unavailable for QEMU captures";
    document.getElementById("outputStatus").textContent = "Return to live preview to generate configuration.";
    document.getElementById("returnLive").hidden = false;
  } catch (e) {
    if (revision === previewRevision) {
      btn.disabled = false;
      toast(e.message, true);
    }
  } finally { btn.textContent = "Render with real GRUB"; }
});

// Keep pack and style in CFG so opening a theme never replaces an unlisted pack.
function syncLogoStyle() {
  const loader = effectiveBootloaderState().id;
  const textOnly = CFG.icon_style === "none" && loader === "grub";
  const builtin = CFG.icon_pack === "builtin" || CFG.icon_pack === "auto";
  const style = META.logo_styles[CFG.icon_style] || META.logo_styles.brand;
  // rEFInd still uses the explicitly selected pack when GRUB is text-only.
  const active = textOnly ? "" : builtin ? style[1] : CFG.icon_pack;
  const row = document.getElementById("iconStyleRow");
  const more = document.getElementById("moreIcons");
  const expanded = more.getAttribute("aria-expanded") === "true";
  let extras = 0;
  for (const button of row.children) {
    const selected = button.dataset.iconPack === active;
    button.setAttribute("aria-pressed", String(selected));
    const extra = button.hasAttribute("data-extra") && !selected;
    if (extra) extras++;
    button.hidden = button.dataset.iconPack ? extra && !expanded : loader !== "grub";
  }
  more.hidden = !extras;
  more.textContent = expanded ? "Show fewer styles" : "Show " + extras + " more styles";
  const selected = row.querySelector('[aria-pressed="true"]');
  document.getElementById("savedIconStyle").hidden = !!selected;
  document.getElementById("activeIconStyle").textContent = selected?.textContent || "Saved style";
  document.getElementById("iconsSubtitle").textContent = loader === "limine"
    ? "Choose a marker to show beside each Limine entry."
    : loader === "refind" && CFG.icon_style === "none"
      ? "rEFInd shows icons even when GRUB uses text only."
      : "Try a specific OS under Preview options.";
}

document.getElementById("moreIcons").addEventListener("click", event => {
  const button = event.currentTarget;
  button.setAttribute("aria-expanded", String(button.getAttribute("aria-expanded") !== "true"));
  syncLogoStyle();
});

function buildLogoStyles() {
  const row = document.getElementById("iconStyleRow");
  row.replaceChildren();

  const displayed = new Set();
  function addChoice(label, pack, style, light = false) {
    if (displayed.has(pack)) return;
    displayed.add(pack);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "seg-btn";
    button.dataset.iconPack = pack;
    if (displayed.size > 7) button.dataset.extra = "true";
    button.textContent = label;
    if (pack) {
      const img = document.createElement("img");
      img.alt = "";
      img.loading = "lazy";
      img.width = 178;
      img.height = 38;
      if (light) img.className = "light";
      const params = style ? { pack: "builtin", style } : { pack };
      img.src = "/api/iconpacks/preview?" + new URLSearchParams(params);
      button.prepend(img);
    }
    button.addEventListener("click", () => {
      if (button.getAttribute("aria-pressed") === "true") return;
      if (pack) {
        CFG.icon_pack = style ? "builtin" : pack;
        CFG.icon_style = style || "brand";
      } else {
        // A built-in style stores the pack identity in icon_style. Preserve it
        // before switching GRUB to text only, since rEFInd still needs a pack.
        if (["builtin", "auto"].includes(CFG.icon_pack)) {
          CFG.icon_pack = (META.logo_styles[CFG.icon_style] || META.logo_styles.brand)[1];
        }
        CFG.icon_style = "none";
      }
      syncLogoStyle();
      pushHistory(true);
      schedulePreview();
    });
    row.appendChild(button);
  }

  addChoice("Text only", "");
  for (const [style, [label, pack]] of Object.entries(META.logo_styles)) {
    addChoice(label, pack, style, META.icon_packs.find(item => item.key === pack)?.light_bg);
  }
  addChoice("Cyan", "cybergrub");
  addChoice("Pixel", "minegrub");
  for (const pack of META.icon_packs) {
    if (pack.key !== "builtin") addChoice(pack.label, pack.key, null, pack.light_bg);
  }
  syncLogoStyle();
}

document.getElementById("iconRepoSelect").addEventListener("change", e => {
  const wrap = document.getElementById("iconCustomRepoWrap");
  if (wrap) wrap.style.display = e.target.value === "__custom__" ? "flex" : "none";
});

document.getElementById("btnDownloadIconPack").addEventListener("click", async () => {
  const sel = document.getElementById("iconRepoSelect").value;
  const target = sel === "__custom__" ? document.getElementById("iconRepoCustom").value.trim() : sel;
  const subdir = sel === "__custom__" ? document.getElementById("iconRepoSubdir").value.trim() : "";
  const st = document.getElementById("iconRepoStatus");
  const btn = document.getElementById("btnDownloadIconPack");
  if (!target) {
    toast("Enter an owner/repo (e.g. vinceliuice/grub2-themes)", true);
    return;
  }
  btn.disabled = true; btn.textContent = "Downloading...";
  st.textContent = "Downloading PNG icons and available notices from GitHub...";
  const draft = CFG;
  const pack = CFG.icon_pack;
  const style = CFG.icon_style;
  const loader = CFG.bootloader;
  try {
    const dl = await api("/api/iconpacks/download", {
      method: "POST",
      body: JSON.stringify({ target, subdir }),
    });
    META.icon_packs = dl.icon_packs || META.icon_packs;
    if (draft !== CFG || pack !== CFG.icon_pack || style !== CFG.icon_style || loader !== CFG.bootloader) {
      buildLogoStyles();
      st.textContent = "Downloaded " + dl.pack.key + ". Your newer icon choice is unchanged.";
      return;
    }
    CFG.icon_pack = dl.pack.key;
    if (CFG.icon_style === "none") CFG.icon_style = "brand";
    buildLogoStyles();
    writeCfgToForm();
    pushHistory(true);
    schedulePreview();
    st.textContent = `Downloaded ${dl.pack.count} icons as '${dl.pack.key}'.`;
    toast(`Added icon pack: ${dl.pack.key} (${dl.pack.count} icons)`);
  } catch (e) {
    st.textContent = e.message;
    toast(e.message, true);
  } finally {
    btn.disabled = false; btn.textContent = "Download and use";
  }
});

init();

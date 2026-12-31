// Review is a read-only snapshot. Never copy commands for a stale or unsaved draft.
let reviewSequence = 0;
document.getElementById("jumpToCommands").addEventListener("click", () => {
  document.getElementById("terminalHeading").focus();
  document.getElementById("reviewCommands").scrollIntoView({block:"start"});
});
document.getElementById("btnReviewEdit").addEventListener("click", event => {
  showPage("studio");
  const target = event.currentTarget.dataset.target;
  if (target === "fix" && focusDraftProblem()) return;
  document.getElementById(target === "save" ? "btnSave" : "btnReviewNav").focus();
});

async function refreshReviewPage() {
  const sequence = ++reviewSequence;
  const field = id => document.getElementById(id);
  const refreshBtn = field("btnRefreshDryRun");
  refreshBtn.disabled = true;
  refreshBtn.textContent = "Refreshing…";
  const safety = field("reviewSafetyList");
  const changes = field("plainChangesList");
  const status = (where, label, description, kind) => {
    const row = document.createElement("div");
    row.className = "status-row";
    const tag = document.createElement("span");
    tag.className = "status-tag " + kind;
    tag.textContent = label;
    row.append(tag, document.createTextNode(description));
    where.append(row);
  };
  safety.replaceChildren();
  changes.replaceChildren();
  const summary = field("reviewStatus");
  summary.textContent = "Checking the current draft…";
  changes.closest("section").hidden = true;
  safety.closest("section").hidden = true;
  field("reviewConfig").hidden = true;
  field("reviewRestore").hidden = true;
  field("copyReviewRestore").disabled = true;
  field("reviewRestoreText").textContent = "";
  field("reviewCommands").hidden = field("reviewInstall").hidden = true;
  field("jumpToCommands").hidden = true;
  field("doctorCmdText").textContent = "";
  const back = field("btnReviewEdit");
  back.textContent = "Back to Studio";
  back.dataset.target = "edit";
  field("grubDiffBlock").textContent = "Preparing your draft…";
  field("reviewCfgTitle").textContent = "Proposed changes";
  field("dryRunLog").textContent = "";
  field("dryCmdText").textContent = "";
  field("applyCmdText").textContent = "";
  field("copyDryCmd").disabled = field("copyApplyCmd").disabled = field("copyDoctorCmd").disabled = true;
  try {
    const problem = draftProblem();
    if (problem) {
      back.textContent = "Fix in Studio";
      back.dataset.target = "fix";
      summary.textContent = problem;
      return;
    }
    const submitted = JSON.stringify(CFG);
    const r = await api("/api/dry-run", { method: "POST", body: JSON.stringify({config: CFG}) });
    if (sequence !== reviewSequence || submitted !== JSON.stringify(CFG)) return;
    if (r.blocked) {
      summary.textContent = (r.saved ? "Design saved to theme.conf. " : "") +
        "Installation blocked by a system conflict. Your boot menu is unchanged.";
      if (r.saved) {
        status(safety, "Saved", "Your settings are saved in theme.conf. Saving did not fail.", "pass");
      }
      status(safety, "Blocked", r.blocked, "fail");
      status(safety, "Next", "Resolve the conflict above (back up first and keep old theme artwork), then click Refresh review.", "info");
      safety.closest("section").hidden = false;
      return;
    }
    field("reviewConfig").hidden = false;
    changes.closest("section").hidden = false;
    field("reviewCfgTitle").textContent = r.config_file;
    field("dryRunLog").textContent = r.plan;
    field("grubDiffBlock").textContent = r.config_block || "No managed block returned";
    status(changes, "Timeout", CFG.timeout === null ? "Keep the current timeout" : CFG.timeout + " seconds", "info");
    status(changes, "Default", defaultDescription(), "info");
    if (r.bootloader === "grub") {
      if (r.clipped_title) {
        status(safety, "Title width", "GRUB may cut off “" + r.clipped_title +
          "”. Try a wider layout, smaller font or shorter entry name.", "warn");
      }
      for (const [prefix, name] of Object.entries(CFG.names)) status(changes, "Rename", prefix + " → " + name, "info");
      for (const [prefix, hide] of Object.entries(CFG.hide_entries)) {
        if (hide) status(changes, "Hide", prefix, "info");
      }
      if (Object.keys(CFG.names).length || Object.values(CFG.hide_entries).some(Boolean)) {
        status(safety, "Rules", "GRUB verifies the final entry list during regeneration.", "info");
      }
    }
    for (const [label, desc, path] of r.changes || []) {
      status(changes, label === "Info" ? "Info" : "Planned", [desc, path].filter(Boolean).join(" · "), "info");
    }
    summary.textContent = r.bootloader_name + " · " + (r.saved ? "Saved design" : "Unsaved draft") +
      " · " + targetResolution().replace("x", " × ");
    if (!r.saved) {
      field("saveReceipt").hidden = true;
      summary.textContent += ". Save in Studio before installing.";
      status(safety, "Draft", "Save theme.conf in Studio before using a terminal command.", "warn");
      back.textContent = "Return to Save";
      back.dataset.target = "save";
    }
    for (const msg of r.unknown || []) status(safety, "Unknown", msg, "warn");
    if (CFG.timeout === 0) status(safety, "Warning", "Immediate boot needs confirmation in the terminal.", "warn");
    const checks = r.system_check?.checks || [];
    for (const check of checks) {
      const label = {pass:"Passed",warn:"Warning",fail:"Failed",off:"Off",info:"Info",unknown:"Unknown"}[check.status] || "Unknown";
      status(safety, label, check.title + " · " + check.detail, check.status);
    }
    if (r.fixture_root) status(safety, "Test root", "Terminal commands are disabled for this preview.", "info");
    if (r.dry_requires_sudo) {
      status(safety, "Notice", "Some boot files are root-only. Step 1 uses sudo so dry-run can verify them before you install.", "warn");
    }
    safety.closest("section").hidden = !safety.childElementCount;
    const canShowCommands = r.saved && !r.fixture_root && r.command && r.dry_command && !r.unresolved_loader;
    if (canShowCommands) {
      field("reviewCommands").hidden = false;
      field("jumpToCommands").hidden = false;
      field("dryCmdText").textContent = r.dry_command;
      field("copyDryCmd").disabled = false;
      if (!checks.some(check => check.status === "fail")) {
        field("reviewInstall").hidden = false;
        field("applyCmdText").textContent = r.command;
        field("doctorCmdText").textContent = r.doctor_command || ("./bootloom doctor --bootloader " + r.bootloader);
        field("copyApplyCmd").disabled = field("copyDoctorCmd").disabled = false;
        field("reviewRestoreHint").textContent = r.recovery_command
          ? "Installing saves the current GRUB setup, replacing the previous recovery point. Preview recovery first. If the plan matches, run the same command without --dry-run."
          : "Use the uninstall command to remove Bootloom.";
        field("reviewRestoreText").textContent = r.recovery_command || r.restore_command;
        field("copyReviewRestore").disabled = false;
        field("reviewRestore").hidden = false;
        summary.textContent += r.dry_requires_sudo
          ? ". Protected files require sudo in Step 1. Run Step 3 before rebooting."
          : ". Check the plan, then follow the terminal steps.";
      } else summary.textContent += ". Resolve failed safety checks before installing.";
    } else if (r.saved) {
      summary.textContent += r.fixture_root ? ". Preview only." : ". Check the warnings below before installing.";
    }
  } catch (e) {
    if (sequence !== reviewSequence) return;
    summary.textContent = "Review could not finish. " + e.message +
      (e.hint ? " " + e.hint : " Check the bootloader in Help before installing.");
  } finally {
    if (sequence === reviewSequence) {
      refreshBtn.disabled = false;
      refreshBtn.textContent = "Refresh review";
    }
  }
}

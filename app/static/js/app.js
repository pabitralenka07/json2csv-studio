(() => {
  "use strict";

  const elements = {
    modeJsonToCsv: document.getElementById("mode-json-to-csv"),
    modeCsvToJson: document.getElementById("mode-csv-to-json"),
    directionHint: document.getElementById("direction-hint"),
    statusMessage: document.getElementById("status-message"),
    errorMessage: document.getElementById("error-message"),
    jsonInput: document.getElementById("json-input"),
    csvOutput: document.getElementById("csv-output"),
    jsonRoleBadge: document.getElementById("json-role-badge"),
    csvRoleBadge: document.getElementById("csv-role-badge"),
    protectFormulas: document.getElementById("protect-formulas"),
    inferTypes: document.getElementById("infer-types"),
    excelBom: document.getElementById("excel-bom"),
    convertBtn: document.getElementById("convert-btn"),
    csvToJsonBtn: document.getElementById("csv-to-json-btn"),
    downloadBtn: document.getElementById("download-btn"),
    clearBtn: document.getElementById("clear-btn"),
    statsDisplay: document.getElementById("stats-display"),
    openPath: document.getElementById("open-path"),
    openBtn: document.getElementById("open-btn"),
    savePath: document.getElementById("save-path"),
    saveBtn: document.getElementById("save-btn"),
    overwriteConfirm: document.getElementById("overwrite-confirm"),
    overwriteConfirmText: document.getElementById("overwrite-confirm-text"),
    confirmOverwriteBtn: document.getElementById("confirm-overwrite-btn"),
    cancelOverwriteBtn: document.getElementById("cancel-overwrite-btn"),
  };

  let currentMode = "json-to-csv";
  let pendingSave = null;
  let inFlight = false;

  function setStats(rows, columns) {
    elements.statsDisplay.textContent = `Rows: ${rows} | Columns: ${columns}`;
  }

  function clearMessages() {
    elements.statusMessage.textContent = "";
    elements.statusMessage.hidden = true;
    elements.errorMessage.textContent = "";
    elements.errorMessage.hidden = true;
  }

  function clearFieldErrors() {
    const fields = [
      elements.jsonInput,
      elements.csvOutput,
      elements.openPath,
      elements.savePath,
    ];
    for (const field of fields) {
      field.classList.remove("is-error");
      field.removeAttribute("aria-invalid");
      field.removeAttribute("aria-describedby");
    }
  }

  function markFieldError(field) {
    clearFieldErrors();
    field.classList.add("is-error");
    field.setAttribute("aria-invalid", "true");
    field.setAttribute("aria-describedby", "error-message");
  }

  function showStatus(message) {
    clearMessages();
    elements.statusMessage.textContent = `Success: ${message}`;
    elements.statusMessage.hidden = false;
  }

  function showError(message, field) {
    clearMessages();
    elements.errorMessage.textContent = `Error: ${message}`;
    elements.errorMessage.hidden = false;
    if (field) {
      markFieldError(field);
    }
  }

  function hideOverwritePrompt() {
    pendingSave = null;
    elements.overwriteConfirmText.textContent = "";
    elements.overwriteConfirm.hidden = true;
  }

  function setDirectionMode(mode) {
    currentMode = mode;
    const isJsonToCsv = mode === "json-to-csv";

    elements.modeJsonToCsv.classList.toggle("is-active", isJsonToCsv);
    elements.modeJsonToCsv.setAttribute("aria-pressed", String(isJsonToCsv));
    elements.modeCsvToJson.classList.toggle("is-active", !isJsonToCsv);
    elements.modeCsvToJson.setAttribute("aria-pressed", String(!isJsonToCsv));

    elements.jsonInput.readOnly = !isJsonToCsv;
    elements.csvOutput.readOnly = isJsonToCsv;

    if (isJsonToCsv) {
      elements.jsonRoleBadge.textContent = "Input";
      elements.jsonRoleBadge.className = "badge badge-input";
      elements.csvRoleBadge.textContent = "Output (read-only)";
      elements.csvRoleBadge.className = "badge badge-readonly";
      elements.directionHint.textContent =
        "Paste or open JSON on the left, then click Convert to produce read-only CSV on the right.";
      elements.convertBtn.className = "btn btn-primary";
      elements.csvToJsonBtn.className = "btn btn-secondary";
    } else {
      elements.jsonRoleBadge.textContent = "Output (read-only)";
      elements.jsonRoleBadge.className = "badge badge-readonly";
      elements.csvRoleBadge.textContent = "Input (editable)";
      elements.csvRoleBadge.className = "badge badge-input";
      elements.directionHint.textContent =
        "Paste or edit CSV on the right, then click Convert CSV to JSON to populate read-only JSON on the left.";
      elements.convertBtn.className = "btn btn-secondary";
      elements.csvToJsonBtn.className = "btn btn-primary";
    }
  }

  function setBusy(button, busy) {
    inFlight = busy;
    const allActionButtons = [
      elements.convertBtn,
      elements.csvToJsonBtn,
      elements.openBtn,
      elements.saveBtn,
      elements.confirmOverwriteBtn,
    ];
    for (const btn of allActionButtons) {
      btn.disabled = busy;
    }
    if (button) {
      button.setAttribute("aria-busy", String(busy));
    }
  }

  async function postJson(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    return { status: response.status, ok: response.ok, data };
  }

  async function handleJsonToCsv() {
    if (inFlight) return;
    hideOverwritePrompt();
    clearFieldErrors();
    setBusy(elements.convertBtn, true);

    try {
      const { ok, data } = await postJson("/api/convert", {
        json: elements.jsonInput.value,
        protect_formulas: elements.protectFormulas.checked,
      });

      if (!ok || !data || !data.ok) {
        elements.csvOutput.value = "";
        setStats(0, 0);
        const reason = data && data.error ? data.error : "Conversion failed.";
        showError(`${reason} CSV output was cleared.`, elements.jsonInput);
        return;
      }

      elements.csvOutput.value = data.csv;
      setStats(data.rows, data.columns);
      showStatus(`Converted ${data.rows} row(s) and ${data.columns} column(s) to CSV.`);
    } catch {
      showError(
        "Could not reach the server. Please check that the app is running and try again."
      );
    } finally {
      setBusy(elements.convertBtn, false);
    }
  }

  async function handleCsvToJson() {
    if (inFlight) return;
    hideOverwritePrompt();
    clearFieldErrors();
    setBusy(elements.csvToJsonBtn, true);

    try {
      const { ok, data } = await postJson("/api/csv-to-json", {
        csv: elements.csvOutput.value,
        infer_types: elements.inferTypes.checked,
      });

      if (!ok || !data || !data.ok) {
        elements.jsonInput.value = "";
        setStats(0, 0);
        const reason = data && data.error ? data.error : "CSV conversion failed.";
        showError(`${reason} JSON output was cleared.`, elements.csvOutput);
        return;
      }

      elements.jsonInput.value = data.json;
      setStats(data.rows, data.columns);
      showStatus(`Converted ${data.rows} row(s) and ${data.columns} column(s) to JSON.`);
    } catch {
      showError(
        "Could not reach the server. Please check that the app is running and try again."
      );
    } finally {
      setBusy(elements.csvToJsonBtn, false);
    }
  }

  async function handleOpenFile() {
    if (inFlight) return;
    hideOverwritePrompt();
    clearFieldErrors();

    const path = elements.openPath.value.trim();
    if (!path) {
      showError("Enter a JSON file name inside the data folder.", elements.openPath);
      return;
    }

    setBusy(elements.openBtn, true);
    try {
      const { ok, data } = await postJson("/api/open", { path });
      if (!ok || !data || !data.ok) {
        const reason = data && data.error ? data.error : "Could not open file.";
        showError(reason, elements.openPath);
        return;
      }

      setDirectionMode("json-to-csv");
      elements.jsonInput.value = data.content;
      elements.csvOutput.value = "";
      setStats(0, 0);
      showStatus(`Loaded "${data.path}" from the data folder.`);
    } catch {
      showError(
        "Could not reach the server. Please check that the app is running and try again."
      );
    } finally {
      setBusy(elements.openBtn, false);
    }
  }

  async function submitSave(path, content, overwrite) {
    if (inFlight) return;
    clearFieldErrors();

    const triggerBtn = overwrite ? elements.confirmOverwriteBtn : elements.saveBtn;
    setBusy(triggerBtn, true);

    try {
      const { status, ok, data } = await postJson("/api/save", {
        path,
        content,
        overwrite,
        bom: elements.excelBom.checked,
      });

      if (status === 409 && data && data.exists) {
        pendingSave = { path, content };
        elements.overwriteConfirmText.textContent =
          `File "${data.path}" already exists in the data folder. Overwrite it?`;
        elements.overwriteConfirm.hidden = false;
        showError(data.error, elements.savePath);
        elements.confirmOverwriteBtn.focus();
        return;
      }

      hideOverwritePrompt();

      if (!ok || !data || !data.ok) {
        const reason = data && data.error ? data.error : "Could not save file.";
        showError(reason, elements.savePath);
        return;
      }

      showStatus(`Saved CSV to "${data.path}" inside the data folder.`);
    } catch {
      showError(
        "Could not reach the server. Please check that the app is running and try again."
      );
    } finally {
      setBusy(triggerBtn, false);
    }
  }

  function handleSaveFile() {
    hideOverwritePrompt();
    clearFieldErrors();

    const content = elements.csvOutput.value;
    if (!content.trim()) {
      showError("CSV output is empty, nothing to save.", elements.csvOutput);
      return;
    }

    const path = elements.savePath.value.trim();
    if (!path) {
      showError("Enter a CSV file name inside the data folder.", elements.savePath);
      return;
    }

    submitSave(path, content, false);
  }

  function handleDownloadCsv() {
    clearFieldErrors();
    const content = elements.csvOutput.value;
    if (!content.trim()) {
      showError("CSV output is empty, nothing to download.", elements.csvOutput);
      return;
    }

    const payload = elements.excelBom.checked ? `\uFEFF${content}` : content;
    const blob = new Blob([payload], { type: "text/csv;charset=utf-8;" });
    const objectUrl = URL.createObjectURL(blob);

    try {
      const link = document.createElement("a");
      const rawName = elements.savePath.value.trim() || "export.csv";
      const fileName = rawName.toLowerCase().endsWith(".csv")
        ? rawName.split("/").pop() || "export.csv"
        : `${rawName.split("/").pop() || "export"}.csv`;

      link.href = objectUrl;
      link.download = fileName;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      showStatus(`Downloaded "${fileName}".`);
    } finally {
      URL.revokeObjectURL(objectUrl);
    }
  }

  function handleClear() {
    elements.jsonInput.value = "";
    elements.csvOutput.value = "";
    setStats(0, 0);
    hideOverwritePrompt();
    clearFieldErrors();
    clearMessages();
    setDirectionMode("json-to-csv");
    elements.jsonInput.focus();
  }

  elements.modeJsonToCsv.addEventListener("click", () => {
    setDirectionMode("json-to-csv");
    clearFieldErrors();
    clearMessages();
  });

  elements.modeCsvToJson.addEventListener("click", () => {
    setDirectionMode("csv-to-json");
    clearFieldErrors();
    clearMessages();
  });

  elements.convertBtn.addEventListener("click", handleJsonToCsv);
  elements.csvToJsonBtn.addEventListener("click", handleCsvToJson);
  elements.downloadBtn.addEventListener("click", handleDownloadCsv);
  elements.clearBtn.addEventListener("click", handleClear);
  elements.openBtn.addEventListener("click", handleOpenFile);
  elements.saveBtn.addEventListener("click", handleSaveFile);

  elements.confirmOverwriteBtn.addEventListener("click", () => {
    if (pendingSave) {
      submitSave(pendingSave.path, pendingSave.content, true);
    }
  });

  elements.cancelOverwriteBtn.addEventListener("click", () => {
    hideOverwritePrompt();
    clearMessages();
    clearFieldErrors();
    elements.savePath.focus();
  });
})();

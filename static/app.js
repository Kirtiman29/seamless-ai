const state = {
  selectedFile: null,
  upload: null,
  analysis: null,
  tile: null,
};

const els = {
  healthStatus: document.querySelector("#healthStatus"),
  fileInput: document.querySelector("#fileInput"),
  dropZone: document.querySelector("#dropZone"),
  sourcePreview: document.querySelector("#sourcePreview"),
  uploadButton: document.querySelector("#uploadButton"),
  analyseButton: document.querySelector("#analyseButton"),
  geminiButton: document.querySelector("#geminiButton"),
  localButton: document.querySelector("#localButton"),
  downloadButton: document.querySelector("#downloadButton"),
  resetButton: document.querySelector("#resetButton"),
  clearLogButton: document.querySelector("#clearLogButton"),
  copyCssButton: document.querySelector("#copyCssButton"),
  fileIdValue: document.querySelector("#fileIdValue"),
  dimensionsValue: document.querySelector("#dimensionsValue"),
  sizeValue: document.querySelector("#sizeValue"),
  descriptionInput: document.querySelector("#descriptionInput"),
  patternStyleSelect: document.querySelector("#patternStyleSelect"),
  colorTreatmentSelect: document.querySelector("#colorTreatmentSelect"),
  outputSizeRange: document.querySelector("#outputSizeRange"),
  outputSizeInput: document.querySelector("#outputSizeInput"),
  analysisState: document.querySelector("#analysisState"),
  patternText: document.querySelector("#patternText"),
  techniqueText: document.querySelector("#techniqueText"),
  colorText: document.querySelector("#colorText"),
  cssCode: document.querySelector("#cssCode"),
  tipsList: document.querySelector("#tipsList"),
  tileState: document.querySelector("#tileState"),
  tilePreview: document.querySelector("#tilePreview"),
  tileMeta: document.querySelector("#tileMeta"),
  responseLog: document.querySelector("#responseLog"),
};

function logResponse(label, payload) {
  const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
  els.responseLog.textContent = `${label}\n${text}`;
}

function setHealth(status, text) {
  els.healthStatus.classList.remove("ok", "error");
  if (status) {
    els.healthStatus.classList.add(status);
  }
  els.healthStatus.lastChild.textContent = ` ${text}`;
}

async function readJsonResponse(response) {
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return response.json();
  }
  return { detail: await response.text() };
}

async function apiJson(path, options = {}) {
  const response = await fetch(path, options);
  const payload = await readJsonResponse(response);
  if (!response.ok) {
    throw new Error(payload.detail || `Request failed with ${response.status}`);
  }
  return payload;
}

function setButtonBusy(button, busy, label) {
  if (!button.dataset.label) {
    button.dataset.label = button.textContent.trim();
  }
  button.disabled = busy;
  button.textContent = busy ? label : button.dataset.label;
}

function selectedScale() {
  return document.querySelector("input[name='scale']:checked").value;
}

function requestPayload(includeOutputSize = false, useGemini = null) {
  if (!state.upload?.file_id) {
    throw new Error("Upload an image first.");
  }

  const payload = {
    file_id: state.upload.file_id,
    pattern_style: els.patternStyleSelect.value,
    color_treatment: els.colorTreatmentSelect.value,
    scale: selectedScale(),
  };

  const description = els.descriptionInput.value.trim();
  if (description) {
    payload.description = description;
  }

  if (includeOutputSize) {
    payload.output_size = Number(els.outputSizeInput.value);
  }

  if (useGemini !== null) {
    payload.use_gemini = useGemini;
  }

  return payload;
}

function updateActionState() {
  const hasUpload = Boolean(state.upload?.file_id);
  els.analyseButton.disabled = !hasUpload;
  els.geminiButton.disabled = !hasUpload;
  els.localButton.disabled = !hasUpload;
  els.downloadButton.disabled = !hasUpload;
  els.copyCssButton.disabled = !state.analysis?.css_code;
}

function renderSelectedFile(file) {
  if (!file) {
    els.sourcePreview.innerHTML = "<span>No image selected</span>";
    return;
  }

  const url = URL.createObjectURL(file);
  els.sourcePreview.innerHTML = "";
  const image = document.createElement("img");
  image.alt = file.name;
  image.src = url;
  image.onload = () => URL.revokeObjectURL(url);
  els.sourcePreview.appendChild(image);
}

function renderUploadMeta(upload) {
  els.fileIdValue.textContent = upload?.file_id || "Not uploaded";
  els.dimensionsValue.textContent = upload ? `${upload.width} x ${upload.height}` : "-";
  els.sizeValue.textContent = upload ? `${upload.size_kb} KB` : "-";
}

function renderAnalysis(analysis) {
  state.analysis = analysis;
  els.analysisState.textContent = "Complete";
  els.patternText.textContent = analysis.pattern_identified || "-";
  els.techniqueText.textContent = analysis.seamless_technique || "-";
  els.colorText.textContent = analysis.color_notes || "-";
  els.cssCode.textContent = analysis.css_code || ".pattern { }";
  els.tipsList.innerHTML = "";

  for (const tip of analysis.design_tips || []) {
    const item = document.createElement("li");
    item.textContent = tip;
    els.tipsList.appendChild(item);
  }

  updateActionState();
}

function renderTile(tile) {
  state.tile = tile;
  const imageUrl = `data:image/png;base64,${tile.tile_base64}`;
  els.tileState.textContent = "Complete";
  els.tilePreview.style.backgroundImage = "";
  els.tilePreview.innerHTML = "";

  const image = new Image();
  image.alt = "Processed repeat preview";
  image.onload = () => {
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    const repeatCount = 3;
    canvas.width = image.naturalWidth * repeatCount;
    canvas.height = image.naturalHeight * repeatCount;

    for (let y = 0; y < repeatCount; y += 1) {
      for (let x = 0; x < repeatCount; x += 1) {
        context.drawImage(image, x * image.naturalWidth, y * image.naturalHeight);
      }
    }

    const preview = document.createElement("img");
    preview.alt = "3 by 3 seamless repeat preview";
    preview.src = canvas.toDataURL("image/png");
    els.tilePreview.appendChild(preview);
  };
  image.src = imageUrl;
  const source = tile.generation_source === "gemini" ? "Gemini generated" : "Local processing";
  els.tileMeta.textContent = `${source} | ${tile.width} x ${tile.height}, 3x repeat preview, ${tile.pattern_style}, ${tile.color_treatment}`;
}

function resetUi() {
  state.selectedFile = null;
  state.upload = null;
  state.analysis = null;
  state.tile = null;
  els.fileInput.value = "";
  els.descriptionInput.value = "";
  els.patternStyleSelect.value = "seamless_tile";
  els.colorTreatmentSelect.value = "preserve";
  document.querySelector("input[name='scale'][value='2x']").checked = true;
  els.outputSizeRange.value = "512";
  els.outputSizeInput.value = "512";
  renderSelectedFile(null);
  renderUploadMeta(null);
  els.analysisState.textContent = "Waiting";
  els.patternText.textContent = "Upload an image and run analysis.";
  els.techniqueText.textContent = "-";
  els.colorText.textContent = "-";
  els.cssCode.textContent = ".pattern { }";
  els.tipsList.innerHTML = "";
  els.tileState.textContent = "Waiting";
  els.tilePreview.style.backgroundImage = "";
  els.tilePreview.innerHTML = "<span>No tile yet</span>";
  els.tileMeta.textContent = "Run Process tile to preview a repeat.";
  logResponse("Ready.", "");
  els.uploadButton.disabled = true;
  updateActionState();
}

function setSelectedFile(file) {
  state.selectedFile = file;
  state.upload = null;
  state.analysis = null;
  state.tile = null;
  renderSelectedFile(file);
  renderUploadMeta(null);
  els.uploadButton.disabled = !file;
  els.analysisState.textContent = "Waiting";
  els.tileState.textContent = "Waiting";
  els.tilePreview.style.backgroundImage = "";
  els.tilePreview.innerHTML = "<span>No tile yet</span>";
  updateActionState();
}

async function checkHealth() {
  try {
    const health = await apiJson("/api/health");
    setHealth(health.api_key_configured ? "ok" : "error", health.api_key_configured ? "API ready" : "Missing Gemini key");
    logResponse("GET /api/health", health);
  } catch (error) {
    setHealth("error", "API unavailable");
    logResponse("Health check failed", error.message);
  }
}

async function uploadImage() {
  if (!state.selectedFile) {
    return;
  }

  const formData = new FormData();
  formData.append("file", state.selectedFile);

  setButtonBusy(els.uploadButton, true, "Uploading");
  try {
    const upload = await apiJson("/api/upload", {
      method: "POST",
      body: formData,
    });
    state.upload = upload;
    renderUploadMeta(upload);
    logResponse("POST /api/upload", upload);
  } catch (error) {
    logResponse("Upload failed", error.message);
  } finally {
    setButtonBusy(els.uploadButton, false);
    updateActionState();
  }
}

async function analyseImage() {
  setButtonBusy(els.analyseButton, true, "Analysing");
  els.analysisState.textContent = "Running";
  try {
    const payload = requestPayload(false);
    const analysis = await apiJson("/api/analyse", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    renderAnalysis(analysis);
    logResponse("POST /api/analyse", analysis);
  } catch (error) {
    els.analysisState.textContent = "Failed";
    logResponse("Analysis failed", error.message);
  } finally {
    setButtonBusy(els.analyseButton, false);
    updateActionState();
  }
}

async function processTile(useGemini) {
  const button = useGemini ? els.geminiButton : els.localButton;
  setButtonBusy(button, true, useGemini ? "Generating" : "Processing");
  els.tileState.textContent = "Running";
  try {
    const payload = requestPayload(true, useGemini);
    const tile = await apiJson("/api/process", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    renderTile(tile);
    logResponse("POST /api/process", {
      ...tile,
      tile_base64: `${tile.tile_base64.slice(0, 80)}...`,
    });
  } catch (error) {
    els.tileState.textContent = "Failed";
    logResponse("Processing failed", error.message);
  } finally {
    setButtonBusy(button, false);
    updateActionState();
  }
}

async function downloadTile() {
  setButtonBusy(els.downloadButton, true, "Preparing");
  try {
    const payload = requestPayload(true, state.tile?.generation_source !== "local");
    const response = await fetch("/api/process/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const errorPayload = await readJsonResponse(response);
      throw new Error(errorPayload.detail || `Download failed with ${response.status}`);
    }

    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `seamless-tile-${state.upload.file_id}.png`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    logResponse("POST /api/process/download", "Download started.");
  } catch (error) {
    logResponse("Download failed", error.message);
  } finally {
    setButtonBusy(els.downloadButton, false);
    updateActionState();
  }
}

function clampOutputSize(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return 512;
  }
  return Math.min(2048, Math.max(128, Math.round(number / 128) * 128));
}

els.fileInput.addEventListener("change", () => {
  setSelectedFile(els.fileInput.files[0] || null);
});

for (const eventName of ["dragenter", "dragover"]) {
  els.dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    els.dropZone.classList.add("dragging");
  });
}

for (const eventName of ["dragleave", "drop"]) {
  els.dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    els.dropZone.classList.remove("dragging");
  });
}

els.dropZone.addEventListener("drop", (event) => {
  const file = event.dataTransfer.files[0];
  if (file) {
    els.fileInput.files = event.dataTransfer.files;
    setSelectedFile(file);
  }
});

els.outputSizeRange.addEventListener("input", () => {
  els.outputSizeInput.value = els.outputSizeRange.value;
});

els.outputSizeInput.addEventListener("change", () => {
  const size = clampOutputSize(els.outputSizeInput.value);
  els.outputSizeInput.value = String(size);
  els.outputSizeRange.value = String(size);
});

els.uploadButton.addEventListener("click", uploadImage);
els.analyseButton.addEventListener("click", analyseImage);
els.geminiButton.addEventListener("click", () => processTile(true));
els.localButton.addEventListener("click", () => processTile(false));
els.downloadButton.addEventListener("click", downloadTile);
els.resetButton.addEventListener("click", resetUi);
els.clearLogButton.addEventListener("click", () => logResponse("Ready.", ""));
els.copyCssButton.addEventListener("click", async () => {
  await navigator.clipboard.writeText(els.cssCode.textContent);
  logResponse("Copied CSS", els.cssCode.textContent);
});

checkHealth();

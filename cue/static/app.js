const els = {
  providerName: document.getElementById("providerName"),
  providerDetail: document.getElementById("providerDetail"),
  providerCard: document.getElementById("providerCard"),
  actMode: document.getElementById("actMode"),
  showMode: document.getElementById("showMode"),
  safetySummary: document.getElementById("safetySummary"),
  stageScreen: document.getElementById("stageScreen"),
  stageStatus: document.getElementById("stageStatus"),
  stagePointer: document.getElementById("stagePointer"),
  stageCaption: document.getElementById("stageCaption"),
  stageSteps: document.getElementById("stageSteps"),
  taskInput: document.getElementById("taskInput"),
  micButton: document.getElementById("micButton"),
  runButton: document.getElementById("runButton"),
  voiceHint: document.getElementById("voiceHint"),
  transcript: document.getElementById("transcript"),
  historyList: document.getElementById("historyList"),
  approvalCard: document.getElementById("approvalCard"),
  approvalReason: document.getElementById("approvalReason"),
  approvalAction: document.getElementById("approvalAction"),
  approveButton: document.getElementById("approveButton"),
  denyButton: document.getElementById("denyButton"),
  settingsButton: document.getElementById("settingsButton"),
  settingsDialog: document.getElementById("settingsDialog"),
  settingsForm: document.getElementById("settingsForm"),
  closeSettings: document.getElementById("closeSettings"),
  providerSelect: document.getElementById("providerSelect"),
  baseUrl: document.getElementById("baseUrl"),
  modelName: document.getElementById("modelName"),
  apiKey: document.getElementById("apiKey"),
  safetySelect: document.getElementById("safetySelect"),
  customInstruction: document.getElementById("customInstruction"),
  settingsStatus: document.getElementById("settingsStatus"),
  testConnection: document.getElementById("testConnection"),
  voiceToggle: document.getElementById("voiceToggle"),
  stopButton: document.getElementById("stopButton"),
};

const state = {
  mode: "act",
  running: false,
  stopRequested: false,
  socket: null,
  recognition: null,
  listening: false,
  voiceReplies: true,
  history: [],
  currentApprovalId: null,
  steps: [],
  provider: null,
  settingsOpen: false,
  lastScreen: null,
};

function loadHistory() {
  try {
    state.history = JSON.parse(localStorage.getItem("cue-history") || "[]");
  } catch (error) {
    state.history = [];
  }
  renderHistory();
}

function saveHistory(title) {
  const trimmed = title.trim();
  if (!trimmed) return;
  state.history = [trimmed, ...state.history.filter((item) => item !== trimmed)].slice(0, 8);
  localStorage.setItem("cue-history", JSON.stringify(state.history));
  renderHistory();
}

function renderHistory() {
  els.historyList.innerHTML = "";
  if (!state.history.length) {
    els.historyList.innerHTML = '<div class="rail-copy">No tasks yet.</div>';
    return;
  }
  for (const item of state.history) {
    const button = document.createElement("button");
    button.className = "history-item";
    button.textContent = item;
    button.addEventListener("click", () => {
      els.taskInput.value = item;
    });
    els.historyList.appendChild(button);
  }
}

function transcriptLine(text, kind = "system") {
  const node = document.createElement("div");
  node.className = `line ${kind}`;
  node.textContent = text;
  els.transcript.appendChild(node);
  els.transcript.scrollTop = els.transcript.scrollHeight;
}

function setStageStatus(text) {
  els.stageStatus.textContent = text;
}

function setScreen(image) {
  if (!image) return;
  state.lastScreen = image;
  els.stageScreen.style.backgroundImage = `url(data:image/jpeg;base64,${image})`;
}

function setPointer(x, y, visible) {
  els.stagePointer.hidden = !visible;
  if (!visible) return;
  const frame = els.stageFrame.getBoundingClientRect();
  const scaleX = frame.width / 1000;
  const scaleY = frame.height / 1000;
  els.stagePointer.style.left = `${x * scaleX}px`;
  els.stagePointer.style.top = `${y * scaleY}px`;
}

function renderSteps() {
  els.stageSteps.innerHTML = "";
  for (const step of state.steps) {
    const card = document.createElement("div");
    card.className = `step-card ${step.status}`;
    card.innerHTML = `<div class="title">${escapeHtml(step.title)}</div><div>${escapeHtml(step.detail || "")}</div>`;
    els.stageSteps.appendChild(card);
  }
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function updateModeButtons() {
  els.actMode.classList.toggle("active", state.mode === "act");
  els.showMode.classList.toggle("active", state.mode === "show");
}

function updateProviderCard(provider) {
  state.provider = provider;
  els.providerName.textContent = provider?.name || "Demo sandbox";
  els.providerDetail.textContent = provider?.detail || "Practice desktop";
  els.safetySummary.textContent = provider?.safety_label || "Risky steps only";
  if (provider?.provider === "demo") {
    els.providerCard.style.borderColor = "var(--accent)";
  } else {
    els.providerCard.style.borderColor = "";
  }
}

function updateRunState(running) {
  state.running = running;
  els.runButton.disabled = running;
  els.micButton.disabled = running;
  els.stopButton.hidden = !running;
  setStageStatus(running ? "Working" : "Ready");
}

function openSettings() {
  state.settingsOpen = true;
  els.settingsDialog.showModal();
}

function closeSettings() {
  state.settingsOpen = false;
  els.settingsDialog.close();
}

async function loadSettings() {
  const response = await fetch("/api/settings");
  const data = await response.json();
  els.providerSelect.value = data.provider;
  els.baseUrl.value = data.base_url || "";
  els.modelName.value = data.model || "";
  els.apiKey.value = "";
  els.apiKey.placeholder = data.has_key ? "Saved key on file (leave blank to keep)" : "Paste an API key";
  els.safetySelect.value = data.safety;
  els.customInstruction.value = data.custom_instruction || "";
  updateProviderCard({
    provider: data.provider,
    name: data.provider_name,
    detail: data.provider_detail,
    safety_label: data.safety_label,
  });
}

async function saveSettings(event) {
  event.preventDefault();
  els.settingsStatus.textContent = "Saving...";
  const payload = {
    provider: els.providerSelect.value,
    base_url: els.baseUrl.value.trim(),
    model: els.modelName.value.trim(),
    api_key: els.apiKey.value,
    safety: els.safetySelect.value,
    custom_instruction: els.customInstruction.value.trim(),
  };
  const response = await fetch("/api/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    els.settingsStatus.textContent = data.detail || "Could not save settings.";
    return;
  }
  els.settingsStatus.textContent = "Saved.";
  els.apiKey.value = "";
  els.apiKey.placeholder = data.has_key ? "Saved key on file (leave blank to keep)" : "Paste an API key";
  updateProviderCard({
    provider: data.provider,
    name: data.provider_name,
    detail: data.provider_detail,
    safety_label: data.safety_label,
  });
}

async function testConnection() {
  els.settingsStatus.textContent = "Testing...";
  const response = await fetch("/api/test-provider", { method: "POST" });
  const data = await response.json();
  els.settingsStatus.textContent = data.ok ? `OK: ${data.detail}` : `Problem: ${data.detail}`;
  if (data.hint) {
    els.settingsStatus.textContent += ` ${data.hint}`;
  }
}

function speak(text) {
  if (!state.voiceReplies || !window.speechSynthesis) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1.02;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}

function stopListening() {
  if (state.recognition && state.listening) {
    try {
      state.recognition.stop();
    } catch (error) {
      // ignore
    }
  }
  state.listening = false;
  els.micButton.classList.remove("listening");
  els.micButton.textContent = "Mic";
  els.voiceHint.textContent = "Click Mic, then speak. Click again or press Esc to stop.";
}

function startListening() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    transcriptLine("Voice input is not supported in this browser.", "system");
    return;
  }
  if (state.listening) {
    stopListening();
    return;
  }
  const recognition = new SpeechRecognition();
  recognition.lang = navigator.language || "en-US";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.onstart = () => {
    state.listening = true;
    els.micButton.classList.add("listening");
    els.micButton.textContent = "Listening";
    els.voiceHint.textContent = "Listening... click Mic or press Esc to stop.";
  };
  recognition.onresult = (event) => {
    let finalText = "";
    let interimText = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const transcript = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalText += transcript;
      else interimText += transcript;
    }
    if (finalText) {
      els.taskInput.value = finalText.trim();
      transcriptLine(`You: ${finalText.trim()}`, "user");
    } else if (interimText) {
      els.taskInput.value = interimText.trim();
    }
  };
  recognition.onerror = (event) => {
    transcriptLine(`Voice error: ${event.error}`, "system");
    stopListening();
  };
  recognition.onend = () => {
    state.listening = false;
    els.micButton.classList.remove("listening");
    els.micButton.textContent = "Mic";
    els.voiceHint.textContent = "Click Mic, then speak. Click again or press Esc to stop.";
  };
  state.recognition = recognition;
  recognition.start();
}

function handleEvent(event) {
  switch (event.type) {
    case "session":
      state.steps = [];
      renderSteps();
      setStageStatus("Working");
      transcriptLine(`Task: ${event.task}`, "user");
      break;
    case "screen":
      setScreen(event.image);
      break;
    case "step":
      if (event.status === "active") {
        state.steps.push({ title: event.title, detail: event.detail, status: "active" });
      } else {
        const last = state.steps[state.steps.length - 1];
        if (last && last.title === event.title) last.status = event.status;
        else state.steps.push({ title: event.title, detail: event.detail, status: event.status });
      }
      renderSteps();
      if (event.caption) els.stageCaption.hidden = false;
      if (event.caption) els.stageCaption.textContent = event.caption;
      break;
    case "pointer":
      setPointer(event.x, event.y, true);
      if (event.say) {
        transcriptLine(`Cue: ${event.say}`, "agent");
        speak(event.say);
      }
      break;
    case "approval":
      state.currentApprovalId = event.approval_id;
      els.approvalReason.textContent = event.reason;
      els.approvalAction.textContent = event.action_title;
      els.approvalCard.hidden = false;
      transcriptLine(`Approval needed: ${event.reason}`, "system");
      speak(`Approval needed. ${event.reason}`);
      break;
    case "message":
      transcriptLine(`Cue: ${event.text}`, "agent");
      speak(event.text);
      break;
    case "done":
      els.approvalCard.hidden = true;
      state.currentApprovalId = null;
      setPointer(0, 0, false);
      const summary = event.summary || event.message || "Done.";
      transcriptLine(`Cue: ${summary}`, "agent");
      speak(summary);
      if (event.ok) saveHistory(event.task || els.taskInput.value);
      updateRunState(false);
      break;
    case "error":
      els.approvalCard.hidden = true;
      state.currentApprovalId = null;
      transcriptLine(`Error: ${event.message}`, "system");
      speak(`Error. ${event.message}`);
      updateRunState(false);
      break;
    default:
      break;
  }
}

function connectSocket() {
  if (state.socket && state.socket.readyState <= 1) return state.socket;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const socket = new WebSocket(`${protocol}//${location.host}/ws`);
  socket.onmessage = (message) => {
    try {
      handleEvent(JSON.parse(message.data));
    } catch (error) {
      console.error(error);
    }
  };
  socket.onclose = () => {
    state.socket = null;
  };
  state.socket = socket;
  return socket;
}

async function runTask() {
  const task = els.taskInput.value.trim();
  if (!task || state.running) return;
  state.steps = [];
  renderSteps();
  els.transcript.innerHTML = "";
  els.stageCaption.hidden = true;
  setPointer(0, 0, false);
  updateRunState(true);
  const socket = connectSocket();
  if (socket.readyState !== WebSocket.OPEN) {
    await new Promise((resolve) => {
      socket.addEventListener("open", resolve, { once: true });
    });
  }
  socket.send(JSON.stringify({ action: "run", task, mode: state.mode }));
}

async function stopTask() {
  state.stopRequested = true;
  if (state.socket) {
    state.socket.send(JSON.stringify({ action: "stop" }));
  }
  updateRunState(false);
  transcriptLine("Stopped.", "system");
}

async function resolveApproval(approve) {
  if (!state.currentApprovalId) return;
  const id = state.currentApprovalId;
  state.currentApprovalId = null;
  els.approvalCard.hidden = true;
  if (state.socket) {
    state.socket.send(JSON.stringify({ action: "approval", approval_id: id, approve }));
  }
}

els.actMode.addEventListener("click", () => {
  state.mode = "act";
  updateModeButtons();
});

els.showMode.addEventListener("click", () => {
  state.mode = "show";
  updateModeButtons();
});

els.runButton.addEventListener("click", runTask);
els.micButton.addEventListener("click", startListening);
els.approveButton.addEventListener("click", () => resolveApproval(true));
els.denyButton.addEventListener("click", () => resolveApproval(false));
els.settingsButton.addEventListener("click", openSettings);
els.closeSettings.addEventListener("click", closeSettings);
els.settingsForm.addEventListener("submit", saveSettings);
els.testConnection.addEventListener("click", testConnection);
els.voiceToggle.addEventListener("click", () => {
  state.voiceReplies = !state.voiceReplies;
  els.voiceToggle.textContent = state.voiceReplies ? "Voice replies on" : "Voice replies off";
});
els.stopButton.addEventListener("click", stopTask);

document.querySelectorAll(".quick-button").forEach((button) => {
  button.addEventListener("click", () => {
    els.taskInput.value = button.dataset.task;
    runTask();
  });
});

window.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (state.listening) stopListening();
    else if (state.running) stopTask();
    else if (state.settingsOpen) closeSettings();
  }
});

loadHistory();
loadSettings();
updateModeButtons();

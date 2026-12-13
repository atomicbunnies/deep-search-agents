const form = document.querySelector("#research-form");
const questionInput = document.querySelector("#question");
const submitButton = document.querySelector("#submit-button");
const characterCount = document.querySelector("#character-count");
const formError = document.querySelector("#form-error");
const runPanel = document.querySelector("#run-panel");
const runId = document.querySelector("#run-id");
const runStage = document.querySelector("#run-stage");
const statusBadge = document.querySelector("#status-badge");
const progressTrack = document.querySelector(".progress-track");
const progressBar = document.querySelector("#progress-bar");
const runError = document.querySelector("#run-error");
const results = document.querySelector("#results");
const modeBadge = document.querySelector("#mode-badge");

loadMode();

async function loadMode() {
  try {
    const response = await fetch("/api/health");
    const payload = await response.json();
    modeBadge.textContent = payload.mode === "tavily-live"
      ? "Live Tavily search"
      : "Deterministic local demo";
  } catch (_error) {
    modeBadge.textContent = "Research mode unavailable";
  }
}

questionInput.addEventListener("input", () => {
  characterCount.textContent = `${questionInput.value.length} / 1000`;
  formError.hidden = true;
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (question.length < 3) {
    showFormError("Enter a question with at least 3 characters.");
    return;
  }
  submitButton.disabled = true;
  results.hidden = true;
  runError.hidden = true;
  try {
    const response = await fetch("/api/runs", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question}),
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error?.message || "Unable to start research.");
    }
    renderSnapshot(payload);
    if (payload.status === "pending" || payload.status === "running") {
      await pollRun(payload.run_id);
    }
  } catch (error) {
    showFormError(error.message || "Unable to start research.");
    submitButton.disabled = false;
  }
});

async function pollRun(id) {
  try {
    while (true) {
      await new Promise((resolve) => window.setTimeout(resolve, 250));
      const response = await fetch(`/api/runs/${encodeURIComponent(id)}`);
      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.error?.message || "Unable to read run status.");
      }
      renderSnapshot(payload);
      if (payload.status === "completed" || payload.status === "failed") {
        submitButton.disabled = false;
        return;
      }
    }
  } catch (error) {
    showRunError(error.message || "Status polling failed.");
    submitButton.disabled = false;
  }
}

function renderSnapshot(snapshot) {
  runPanel.hidden = false;
  runId.textContent = snapshot.run_id;
  runStage.textContent = snapshot.stage;
  statusBadge.textContent = snapshot.status;
  statusBadge.className = `status-badge ${snapshot.status}`;
  progressBar.style.width = `${snapshot.progress}%`;
  progressTrack.setAttribute("aria-valuenow", String(snapshot.progress));

  if (snapshot.error) {
    showRunError(snapshot.error.message || "Research failed.");
  } else {
    runError.hidden = true;
  }
  if (snapshot.result) {
    renderResult(snapshot.result);
  }
}

function renderResult(result) {
  results.hidden = false;
  const report = result.report;
  const content = document.querySelector("#report-content");
  const emptyReport = document.querySelector("#empty-report");
  content.replaceChildren();
  if (report && report.content.trim()) {
    emptyReport.hidden = true;
    for (const paragraph of report.content.split(/\n\s*\n/)) {
      const node = document.createElement("p");
      appendCitedText(node, paragraph);
      content.append(node);
    }
  } else {
    emptyReport.hidden = false;
  }

  renderSources(report?.citations || []);
  renderEvidence(result.evidence || []);
  renderUncertainty(result.evidence || [], report?.unresolved_questions || []);
}

function appendCitedText(container, text) {
  const pattern = /\[([A-Za-z0-9._-]+)\]/g;
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    container.append(document.createTextNode(text.slice(cursor, match.index)));
    const link = document.createElement("a");
    link.className = "citation-jump";
    link.href = `#source-${match[1]}`;
    link.textContent = `[${match[1]}]`;
    link.setAttribute("aria-label", `Jump to citation ${match[1]}`);
    container.append(link);
    cursor = match.index + match[0].length;
  }
  container.append(document.createTextNode(text.slice(cursor)));
}

function renderSources(citations) {
  const list = document.querySelector("#sources-list");
  const count = document.querySelector("#source-count");
  list.replaceChildren();
  count.textContent = String(citations.length);
  if (!citations.length) {
    list.append(stateCard("No citations were generated for this run."));
    return;
  }
  for (const citation of citations) {
    const card = document.createElement("article");
    card.className = "source-card";
    card.id = `source-${citation.citation_id}`;
    const id = document.createElement("div");
    id.className = "source-id";
    id.textContent = citation.citation_id;
    const link = document.createElement("a");
    link.href = citation.source_url;
    link.target = "_blank";
    link.rel = "noreferrer noopener";
    link.textContent = citation.title || citation.source_url;
    const location = document.createElement("p");
    location.textContent = citation.locator || "Source document";
    card.append(id, link, location);
    list.append(card);
  }
}

function renderEvidence(evidence) {
  const list = document.querySelector("#evidence-list");
  const count = document.querySelector("#evidence-count");
  list.replaceChildren();
  count.textContent = String(evidence.length);
  if (!evidence.length) {
    list.append(stateCard("No evidence passages were extracted."));
    return;
  }
  for (const item of evidence) {
    const card = document.createElement("article");
    card.className = "evidence-card";
    const topline = document.createElement("div");
    topline.className = "evidence-topline";
    const status = document.createElement("span");
    status.className = `evidence-status ${item.status}`;
    status.textContent = item.status;
    const score = document.createElement("span");
    score.className = "evidence-score";
    score.textContent = `ranking ${Number(item.ranking_score || 0).toFixed(2)}`;
    topline.append(status, score);
    const passage = document.createElement("p");
    passage.textContent = item.passage;
    const metadata = document.createElement("div");
    metadata.className = "metadata";
    const publisher = item.source_metadata?.publisher;
    metadata.textContent = [item.source_title, publisher, item.source_location].filter(Boolean).join(" · ");
    card.append(topline, passage, metadata);
    list.append(card);
  }
}

function renderUncertainty(evidence, unresolved) {
  const panel = document.querySelector("#uncertainty-panel");
  const conflictsList = document.querySelector("#conflicts-list");
  const unresolvedList = document.querySelector("#unresolved-list");
  const conflicts = evidence.filter((item) => item.status === "contradicting");
  conflictsList.replaceChildren();
  unresolvedList.replaceChildren();
  panel.hidden = conflicts.length === 0 && unresolved.length === 0;
  if (conflicts.length) {
    conflictsList.append(listBlock("Conflicting evidence", conflicts.map((item) => item.passage)));
  }
  if (unresolved.length) {
    unresolvedList.append(listBlock("Unresolved questions", unresolved));
  }
}

function listBlock(title, values) {
  const block = document.createElement("div");
  const heading = document.createElement("h3");
  heading.textContent = title;
  const list = document.createElement("ul");
  for (const value of values) {
    const item = document.createElement("li");
    item.textContent = value;
    list.append(item);
  }
  block.append(heading, list);
  return block;
}

function stateCard(message) {
  const card = document.createElement("div");
  card.className = "state-card";
  card.textContent = message;
  return card;
}

function showFormError(message) {
  formError.textContent = message;
  formError.hidden = false;
}

function showRunError(message) {
  runPanel.hidden = false;
  runError.textContent = message;
  runError.hidden = false;
}

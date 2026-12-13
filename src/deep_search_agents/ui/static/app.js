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
const reportTitle = document.querySelector("#report-title");
const limitationsTitle = document.querySelector("#limitations-title");
const limitationsCopy = document.querySelector("#limitations-copy");

const REPORT_INITIAL_LIMIT = 8;
const REPORT_CHUNK_SIZE = 8;
const EVIDENCE_INITIAL_LIMIT = 10;
const EVIDENCE_GROUP_CHUNK_SIZE = 20;
const TEXT_PREVIEW_LIMIT = 900;

loadMode();

async function loadMode() {
  try {
    const response = await fetch("/api/health");
    const payload = await response.json();
    if (payload.mode === "tavily-live") {
      const isPreview = payload.report_generation !== "model-synthesis";
      modeBadge.textContent = isPreview
        ? "Live Tavily search · evidence preview"
        : "Live Tavily search · synthesized report";
      reportTitle.textContent = isPreview ? "Evidence preview" : "Findings";
      limitationsTitle.textContent = isPreview
        ? "Live retrieval is active; model synthesis is pending"
        : "Inspect sources, evidence, and uncertainty";
      limitationsCopy.textContent = isPreview
        ? "Tavily retrieves live sources, but the current pre-M6 report is a deterministic evidence preview rather than a Gemini-written answer. Sources are live; natural-language synthesis and citation validation still require the M6 integration."
        : "The report is generated from retained evidence. Use the source, evidence, and uncertainty panels to inspect its provenance and limitations.";
    } else {
      modeBadge.textContent = "Deterministic local demo";
    }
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
  renderReport(report);
  renderSources(report?.citations || []);
  renderEvidence(result.evidence || []);
  renderUncertainty(result.evidence || [], report?.unresolved_questions || []);
}

function renderReport(report) {
  const content = document.querySelector("#report-content");
  const emptyReport = document.querySelector("#empty-report");
  const summary = document.querySelector("#report-render-summary");
  const controls = document.querySelector("#report-controls");
  const moreButton = document.querySelector("#report-more-button");
  content.replaceChildren();
  controls.hidden = true;
  summary.hidden = true;

  if (!report || !report.content.trim()) {
    emptyReport.hidden = false;
    return;
  }

  emptyReport.hidden = true;
  const sections = report.content.split(/\n\s*\n/).filter((value) => value.trim());
  let rendered = 0;

  const renderNext = () => {
    const limit = rendered === 0 ? REPORT_INITIAL_LIMIT : REPORT_CHUNK_SIZE;
    for (const section of sections.slice(rendered, rendered + limit)) {
      content.append(reportSection(section));
    }
    rendered = Math.min(sections.length, rendered + limit);
    const remaining = sections.length - rendered;
    summary.textContent = remaining
      ? `Showing ${rendered} of ${sections.length} report sections.`
      : `${sections.length} report section${sections.length === 1 ? "" : "s"}.`;
    summary.hidden = sections.length <= REPORT_INITIAL_LIMIT;
    controls.hidden = remaining === 0;
    moreButton.textContent = remaining
      ? `Show ${Math.min(REPORT_CHUNK_SIZE, remaining)} more section${Math.min(REPORT_CHUNK_SIZE, remaining) === 1 ? "" : "s"}`
      : "";
  };

  moreButton.onclick = renderNext;
  renderNext();
}

function reportSection(text) {
  const wrapper = document.createElement("div");
  wrapper.className = "report-section";
  const paragraph = document.createElement("p");
  wrapper.append(paragraph);
  appendExpandableText(paragraph, wrapper, text, true);
  return wrapper;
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
  const groups = document.querySelector("#evidence-groups");
  const count = document.querySelector("#evidence-count");
  const summary = document.querySelector("#evidence-summary");
  const groupsTitle = document.querySelector("#additional-evidence-title");
  list.replaceChildren();
  groups.replaceChildren();
  count.textContent = String(evidence.length);
  if (!evidence.length) {
    summary.textContent = "";
    groupsTitle.hidden = true;
    list.append(stateCard("No evidence passages were extracted."));
    return;
  }

  const ranked = evidence
    .map((item, index) => ({item, index}))
    .sort((left, right) =>
      Number(right.item.ranking_score || 0) - Number(left.item.ranking_score || 0)
      || left.index - right.index
    )
    .map(({item}) => item);
  const initial = ranked.slice(0, EVIDENCE_INITIAL_LIMIT);
  const remaining = ranked.slice(EVIDENCE_INITIAL_LIMIT);
  for (const item of initial) {
    list.append(evidenceCard(item));
  }
  summary.textContent = remaining.length
    ? `Showing the ${initial.length} highest-ranked passages. Expand a source below to inspect ${remaining.length} additional passage${remaining.length === 1 ? "" : "s"}.`
    : `Showing all ${initial.length} evidence passage${initial.length === 1 ? "" : "s"}.`;

  const bySource = new Map();
  for (const item of remaining) {
    const sourceKey = item.source_id || item.source_url || item.source_title || "unknown-source";
    if (!bySource.has(sourceKey)) {
      bySource.set(sourceKey, []);
    }
    bySource.get(sourceKey).push(item);
  }
  groupsTitle.hidden = bySource.size === 0;
  for (const items of bySource.values()) {
    groups.append(evidenceGroup(items));
  }
}

function evidenceCard(item) {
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
  const publisher = item.source_metadata?.publisher;
  const metadata = document.createElement("div");
  metadata.className = "metadata";
  metadata.textContent = [item.source_title, publisher, item.source_location].filter(Boolean).join(" · ");
  card.append(topline, passage, metadata);
  appendExpandableText(passage, card, item.passage || "", false, metadata);
  return card;
}

function evidenceGroup(items) {
  const details = document.createElement("details");
  details.className = "evidence-group";
  const summary = document.createElement("summary");
  const sourceName = items[0].source_title || items[0].source_url || "Untitled source";
  const label = document.createElement("span");
  label.textContent = sourceName;
  const badge = document.createElement("span");
  badge.className = "count-badge";
  badge.textContent = String(items.length);
  summary.append(label, badge);
  const body = document.createElement("div");
  body.className = "evidence-group-body stack";
  details.append(summary, body);

  let rendered = 0;
  const renderNext = () => {
    const next = items.slice(rendered, rendered + EVIDENCE_GROUP_CHUNK_SIZE);
    for (const item of next) {
      body.append(evidenceCard(item));
    }
    rendered += next.length;
    const oldButton = body.querySelector(".group-more-button");
    oldButton?.remove();
    if (rendered < items.length) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "secondary-button group-more-button";
      const nextCount = Math.min(EVIDENCE_GROUP_CHUNK_SIZE, items.length - rendered);
      button.textContent = `Show ${nextCount} more from this source`;
      button.addEventListener("click", renderNext);
      body.append(button);
    }
  };
  details.addEventListener("toggle", () => {
    if (details.open && rendered === 0) {
      renderNext();
    }
  });
  return details;
}

function appendExpandableText(container, owner, text, cited, insertBefore = null) {
  const normalized = String(text);
  const needsExpansion = normalized.length > TEXT_PREVIEW_LIMIT;
  const render = (expanded) => {
    container.replaceChildren();
    const value = needsExpansion && !expanded
      ? `${normalized.slice(0, TEXT_PREVIEW_LIMIT).trimEnd()}…`
      : normalized;
    if (cited) {
      appendCitedText(container, value);
    } else {
      container.textContent = value;
    }
  };
  render(false);
  if (!needsExpansion) {
    return;
  }
  const button = document.createElement("button");
  button.type = "button";
  button.className = "text-toggle";
  button.textContent = "Show full passage";
  button.setAttribute("aria-expanded", "false");
  let expanded = false;
  button.addEventListener("click", () => {
    expanded = !expanded;
    render(expanded);
    button.textContent = expanded ? "Collapse passage" : "Show full passage";
    button.setAttribute("aria-expanded", String(expanded));
  });
  owner.insertBefore(button, insertBefore);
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

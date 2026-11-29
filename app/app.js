const graphStatus = document.querySelector("#graph-status");
const searchInput = document.querySelector("#search-input");
const searchSummary = document.querySelector("#search-summary");
const resultsList = document.querySelector("#search-results");
const articlePanel = document.querySelector("#article-panel");
const overviewButton = document.querySelector("#overview-button");
const unresolvedButton = document.querySelector("#unresolved-button");
const pdfPath = "../inputs/ps126app1.pdf";
const svgNamespace = "http://www.w3.org/2000/svg";
const graphPageSize = 8;

let graph;
let nodesById;
let hierarchyNodesById;
let searchIndex;
let selectedId;
let matchingNodeIds = new Set();
let likelyNodeIds = new Set();
let activeSearchQuery = "";
let neighborhoodZoom = 1;

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function articleDetail(node) {
  return `Annex ${node.part.annex} · page ${node.start_page}`;
}

function normalizeArticleText(text) {
  const withUnixNewlines = text.replace(/\r\n?/g, "\n");
  const parts = withUnixNewlines.split(/\n\s*\n+/);
  return parts
    .map((part) => part.split("\n").map((line) => line.trim()).filter(Boolean).join(" "))
    .filter(Boolean)
    .join("\n\n");
}

function appendHighlightedText(container, text, query) {
  const normalized = normalizeArticleText(text);
  const terms = String(query || "")
    .trim()
    .toLocaleLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .sort((left, right) => right.length - left.length);
  if (terms.length === 0) {
    container.textContent = normalized;
    return;
  }

  const escaped = terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const pattern = new RegExp(`(${escaped.join("|")})`, "gi");
  const parts = normalized.split(pattern);
  for (const part of parts) {
    if (!part) continue;
    if (terms.some((term) => part.toLocaleLowerCase() === term)) {
      container.append(makeElement("mark", "search-highlight", part));
    } else {
      container.append(document.createTextNode(part));
    }
  }
}

function pageRanges(pages) {
  const ranges = [];
  let first = pages[0];
  let last = first;
  for (const page of pages.slice(1)) {
    if (page === last + 1) {
      last = page;
      continue;
    }
    ranges.push(first === last ? `${first}` : `${first}–${last}`);
    first = last = page;
  }
  if (first !== undefined) {
    ranges.push(first === last ? `${first}` : `${first}–${last}`);
  }
  return ranges.join(", ");
}

function createPdfLink(page, text, className) {
  const link = makeElement("a", className, text);
  link.href = `${pdfPath}#page=${page}`;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

function renderSearch() {
  const query = searchInput.value.trim().toLocaleLowerCase();
  activeSearchQuery = query;
  resultsList.replaceChildren();
  if (!query) {
    matchingNodeIds = new Set();
    likelyNodeIds = new Set();
    searchSummary.textContent = "Enter a search term to find articles.";
    return;
  }

  const terms = query.split(/\s+/);
  const matches = searchIndex.filter((entry) =>
    terms.every((term) => entry.text.includes(term))
  );
  const ordered = matches.sort((left, right) => {
    const leftLabel = left.node.label.toLocaleLowerCase();
    const rightLabel = right.node.label.toLocaleLowerCase();
    const leftScore = (left.node.id === query ? 100 : 0)
      + (leftLabel === query ? 90 : 0)
      + (leftLabel.startsWith(query) ? 70 : 0)
      + terms.filter((term) => leftLabel.includes(term)).length * 12
      + (terms.every((term) => leftLabel.includes(term)) ? 20 : 0);
    const rightScore = (right.node.id === query ? 100 : 0)
      + (rightLabel === query ? 90 : 0)
      + (rightLabel.startsWith(query) ? 70 : 0)
      + terms.filter((term) => rightLabel.includes(term)).length * 12
      + (terms.every((term) => rightLabel.includes(term)) ? 20 : 0);
    return rightScore - leftScore
      || left.node.start_page - right.node.start_page
      || leftLabel.localeCompare(rightLabel);
  });
  matchingNodeIds = new Set(ordered.map((entry) => entry.node.id));
  likelyNodeIds = new Set(ordered.slice(0, 5).map((entry) => entry.node.id));
  const visible = ordered.slice(0, 30);

  searchSummary.textContent = ordered.length > visible.length
    ? `Showing ${visible.length} of ${ordered.length} matching articles.`
    : `${ordered.length} matching article${ordered.length === 1 ? "" : "s"}.`;

  const fragment = document.createDocumentFragment();
  for (const [index, entry] of visible.entries()) {
    const item = document.createElement("li");
    const button = makeElement(
      "button",
      likelyNodeIds.has(entry.node.id) ? "result-button likely-match" : "result-button",
    );
    button.type = "button";
    button.setAttribute("aria-current", entry.node.id === selectedId ? "true" : "false");
    if (likelyNodeIds.has(entry.node.id)) {
      button.append(makeElement("span", "likely-label", `Most likely ${index + 1}`));
    }
    button.append(
      makeElement("span", "result-title", entry.node.label),
      makeElement("span", "result-detail", articleDetail(entry.node)),
    );
    button.addEventListener("click", () => selectArticle(entry.node.id));
    item.append(button);
    fragment.append(item);
  }
  resultsList.append(fragment);
}

function handleSearchInput() {
  const showOverview = Boolean(searchInput.value.trim())
    || Boolean(articlePanel.querySelector(".graph-overview-view"));
  renderSearch();
  if (showOverview) renderOverview();
}

function addArrowMarkers(svg) {
  const defs = document.createElementNS(svgNamespace, "defs");
  for (const [name, color] of [
    ["arrow-in", "#98612b"],
    ["arrow-out", "#236d91"],
  ]) {
    const marker = document.createElementNS(svgNamespace, "marker");
    marker.setAttribute("id", name);
    marker.setAttribute("viewBox", "0 0 10 10");
    marker.setAttribute("refX", "9");
    marker.setAttribute("refY", "5");
    marker.setAttribute("markerWidth", "6");
    marker.setAttribute("markerHeight", "6");
    marker.setAttribute("orient", "auto");
    const arrow = document.createElementNS(svgNamespace, "path");
    arrow.setAttribute("d", "M 0 0 L 10 5 L 0 10 z");
    arrow.setAttribute("fill", color);
    marker.append(arrow);
    defs.append(marker);
  }
  svg.append(defs);
}

function createGraphVisualization(svg, frameClass, initialZoom = 1, onZoomChange = () => {}) {
  const [baseX, baseY, baseWidth, baseHeight] = svg.getAttribute("viewBox")
    .trim()
    .split(/\s+/)
    .map(Number);
  const container = makeElement("div", "graph-visualization");
  const toolbar = makeElement("div", "graph-zoom-controls");
  toolbar.setAttribute("role", "group");
  toolbar.setAttribute("aria-label", "Graph zoom controls");
  const zoomOut = makeElement("button", "zoom-button", "−");
  zoomOut.type = "button";
  zoomOut.setAttribute("aria-label", "Zoom out");
  const zoomLevel = makeElement("output", "zoom-level");
  const zoomIn = makeElement("button", "zoom-button", "+");
  zoomIn.type = "button";
  zoomIn.setAttribute("aria-label", "Zoom in");
  const reset = makeElement("button", "zoom-reset", "Reset");
  reset.type = "button";

  let zoom = initialZoom;
  function applyZoom() {
    const width = baseWidth / zoom;
    const height = baseHeight / zoom;
    svg.setAttribute(
      "viewBox",
      `${baseX + (baseWidth - width) / 2} ${baseY + (baseHeight - height) / 2} ${width} ${height}`,
    );
    zoomLevel.value = `${Math.round(zoom * 100)}%`;
    zoomLevel.textContent = zoomLevel.value;
    zoomOut.disabled = zoom <= 0.65;
    zoomIn.disabled = zoom >= 3;
    reset.disabled = Math.abs(zoom - 1) < 0.001;
    onZoomChange(zoom);
  }

  zoomOut.addEventListener("click", () => {
    zoom = Math.max(0.65, zoom / 1.2);
    applyZoom();
  });
  zoomIn.addEventListener("click", () => {
    zoom = Math.min(3, zoom * 1.2);
    applyZoom();
  });
  reset.addEventListener("click", () => {
    zoom = 1;
    applyZoom();
  });

  toolbar.append(zoomOut, zoomLevel, zoomIn, reset);
  const frame = makeElement("div", `graph-frame ${frameClass}`);
  frame.append(svg);
  container.append(toolbar, frame);
  applyZoom();
  return container;
}

function addSvgText(parent, x, y, className, text, anchor = "middle") {
  const element = document.createElementNS(svgNamespace, "text");
  element.setAttribute("x", x);
  element.setAttribute("y", y);
  element.setAttribute("text-anchor", anchor);
  if (className) element.setAttribute("class", className);
  element.textContent = text;
  parent.append(element);
  return element;
}

function addGraphNode(svg, x, y, node, selected = false) {
  const group = document.createElementNS(svgNamespace, "g");
  group.setAttribute("class", `graph-node ${selected ? "selected" : "neighbor"}`);
  group.setAttribute("aria-label", node.label);
  const rect = document.createElementNS(svgNamespace, "rect");
  rect.setAttribute("x", x);
  rect.setAttribute("y", y - 20);
  rect.setAttribute("width", "260");
  rect.setAttribute("height", "40");
  rect.setAttribute("rx", "5");
  group.append(rect);
  const label = node.label.length > 34
    ? `${node.label.slice(0, 31)}…`
    : node.label;
  addSvgText(group, x + 130, y + 5, "", label);
  if (!selected) {
    group.setAttribute("role", "button");
    group.setAttribute("tabindex", "0");
    group.addEventListener("click", () => selectArticle(node.id));
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectArticle(node.id);
      }
    });
  }
  svg.append(group);
}

function renderNeighborhood(node, incoming, outgoing) {
  const svg = document.createElementNS(svgNamespace, "svg");
  svg.setAttribute("class", "graph-view");
  svg.setAttribute("viewBox", "0 0 1000 500");
  svg.setAttribute("role", "group");
  svg.setAttribute(
    "aria-label",
    `Article neighborhood for ${node.label}. Incoming citations on the left, outgoing citations on the right.`,
  );
  addArrowMarkers(svg);

  addSvgText(svg, 150, 25, "graph-caption", "CITES THIS ARTICLE");
  addSvgText(svg, 500, 25, "graph-caption", "SELECTED ARTICLE");
  addSvgText(svg, 850, 25, "graph-caption", "ARTICLES IT CITES");

  const visibleIncoming = incoming.slice(0, graphPageSize);
  const visibleOutgoing = outgoing.slice(0, graphPageSize);

  visibleIncoming.forEach((edge, index) => {
    const y = visibleIncoming.length === 1
      ? 250
      : 75 + index * (350 / (visibleIncoming.length - 1));
    const line = document.createElementNS(svgNamespace, "line");
    line.setAttribute("class", "graph-edge incoming");
    line.setAttribute("x1", "280");
    line.setAttribute("y1", y);
    line.setAttribute("x2", "370");
    line.setAttribute("y2", "250");
    line.setAttribute("marker-end", "url(#arrow-in)");
    svg.append(line);
  });
  visibleOutgoing.forEach((edge, index) => {
    const y = visibleOutgoing.length === 1
      ? 250
      : 75 + index * (350 / (visibleOutgoing.length - 1));
    const line = document.createElementNS(svgNamespace, "line");
    line.setAttribute("class", "graph-edge outgoing");
    line.setAttribute("x1", "630");
    line.setAttribute("y1", "250");
    line.setAttribute("x2", "720");
    line.setAttribute("y2", y);
    line.setAttribute("marker-end", "url(#arrow-out)");
    svg.append(line);
  });

  visibleIncoming.forEach((edge, index) => {
    const y = visibleIncoming.length === 1
      ? 250
      : 75 + index * (350 / (visibleIncoming.length - 1));
    addGraphNode(svg, 20, y, nodesById.get(edge.source));
  });
  addGraphNode(svg, 370, 250, node, true);
  visibleOutgoing.forEach((edge, index) => {
    const y = visibleOutgoing.length === 1
      ? 250
      : 75 + index * (350 / (visibleOutgoing.length - 1));
    addGraphNode(svg, 720, y, nodesById.get(edge.target));
  });

  if (visibleIncoming.length === 0) addSvgText(svg, 150, 270, "graph-empty", "No incoming citations.");
  if (visibleOutgoing.length === 0) addSvgText(svg, 850, 270, "graph-empty", "No outgoing citations.");
  return svg;
}

function sortedEdges(edges, nodeId) {
  return [...edges].sort((left, right) => {
    const leftNode = nodesById.get(left.source === nodeId ? left.target : left.source);
    const rightNode = nodesById.get(right.source === nodeId ? right.target : right.source);
    return leftNode.start_page - rightNode.start_page
      || leftNode.label.localeCompare(rightNode.label);
  });
}

function overviewPosition(nodes) {
  const groups = new Map();
  for (const node of nodes) {
    const annex = node.part.annex;
    if (!groups.has(annex)) groups.set(annex, []);
    groups.get(annex).push(node);
  }

  const positions = new Map();
  const columns = [];
  let x = 30;
  const rowCount = 18;
  const cellWidth = 72;
  const rowHeight = 32;
  for (const [annex, members] of [...groups].sort(([a], [b]) => a.localeCompare(b))) {
    members.sort((a, b) => a.start_page - b.start_page || a.label.localeCompare(b.label));
    const subcolumns = Math.ceil(members.length / rowCount);
    columns.push({ annex, x, width: subcolumns * cellWidth + 24 });
    members.forEach((node, index) => {
      const column = Math.floor(index / rowCount);
      const row = index % rowCount;
      positions.set(node.id, {
        x: x + 24 + column * cellWidth,
        y: 58 + row * rowHeight,
      });
    });
    x += subcolumns * cellWidth + 42;
  }
  return { positions, columns, width: x, height: 660 };
}

function renderOverview() {
  setUnresolvedView(false);
  selectedId = undefined;
  overviewButton.hidden = true;
  renderSearch();
  articlePanel.replaceChildren();

  const intro = makeElement("div", "overview-intro");
  const hasSearch = Boolean(activeSearchQuery);
  const matchingCount = matchingNodeIds.size;
  intro.append(
    makeElement(
      "h2",
      "",
      hasSearch ? "Search matches in the whole graph" : "Choose a starting article",
    ),
    makeElement(
      "p",
      "graph-note",
      hasSearch
        ? `${matchingCount} matching article${matchingCount === 1 ? "" : "s"}. The strongest matches are strongly highlighted in gold; select any node to open its citation subgraph.`
        : "This map includes every detected article and resolved citation link, grouped by Annex. Select a node to open it; search is also available above. The faint lines show the whole graph, while arrow direction and evidence are clearer in an article view.",
    ),
  );
  articlePanel.append(intro);

  const { positions, columns, width, height } = overviewPosition(graph.nodes);
  const svg = document.createElementNS(svgNamespace, "svg");
  svg.setAttribute("class", "graph-view graph-overview-view");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "group");
  svg.setAttribute("aria-label", "Whole graph overview, grouped by Annex. Select an article node.");

  for (const column of columns) {
    addSvgText(svg, column.x + column.width / 2, 28, "overview-annex", `ANNEX ${column.annex}`);
  }
  for (const edge of graph.edges) {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    if (!source || !target) continue;
    const line = document.createElementNS(svgNamespace, "line");
    line.setAttribute("class", "overview-edge");
    line.setAttribute("x1", source.x);
    line.setAttribute("y1", source.y);
    line.setAttribute("x2", target.x);
    line.setAttribute("y2", target.y);
    line.dataset.source = edge.source;
    line.dataset.target = edge.target;
    svg.append(line);
  }

  function highlightNeighborhood(nodeId) {
    const neighborIds = new Set([nodeId]);
    for (const edge of graph.edges) {
      if (edge.source === nodeId) neighborIds.add(edge.target);
      if (edge.target === nodeId) neighborIds.add(edge.source);
    }

    svg.classList.add("is-highlighting");
    for (const nodeElement of svg.querySelectorAll(".overview-node")) {
      if (nodeElement.dataset.nodeId === nodeId) {
        nodeElement.classList.add("is-focused");
      } else if (neighborIds.has(nodeElement.dataset.nodeId)) {
        nodeElement.classList.add("is-neighbor");
      } else {
        nodeElement.classList.add("is-dimmed");
      }
    }
    for (const edgeElement of svg.querySelectorAll(".overview-edge")) {
      const connected = edgeElement.dataset.source === nodeId
        || edgeElement.dataset.target === nodeId;
      edgeElement.classList.toggle("is-connected", connected);
      edgeElement.classList.toggle("is-dimmed", !connected);
    }
  }

  function clearNeighborhoodHighlight() {
    svg.classList.remove("is-highlighting");
    for (const element of svg.querySelectorAll(
      ".overview-node, .overview-edge",
    )) {
      element.classList.remove(
        "is-focused",
        "is-neighbor",
        "is-dimmed",
        "is-connected",
      );
    }
  }

  svg.addEventListener("focusin", (event) => {
    const nodeElement = event.target.closest(".overview-node");
    if (nodeElement) highlightNeighborhood(nodeElement.dataset.nodeId);
  });
  svg.addEventListener("focusout", clearNeighborhoodHighlight);

  for (const node of graph.nodes) {
    const point = positions.get(node.id);
    const group = document.createElementNS(svgNamespace, "g");
    const nodeClasses = ["overview-node"];
    if (hasSearch && likelyNodeIds.has(node.id)) {
      nodeClasses.push("search-match", "likely-match");
    } else if (hasSearch && matchingNodeIds.has(node.id)) {
      nodeClasses.push("search-match", "secondary-match");
    } else if (hasSearch) {
      nodeClasses.push("search-non-match");
    }
    group.setAttribute("class", nodeClasses.join(" "));
    group.setAttribute("role", "button");
    group.setAttribute("tabindex", "0");
    group.setAttribute("aria-label", `${node.label}; Annex ${node.part.annex}; page ${node.start_page}`);
    group.dataset.nodeId = node.id;
    group.setAttribute("transform", `translate(${point.x} ${point.y})`);
    const title = document.createElementNS(svgNamespace, "title");
    title.textContent = `${node.label} — Annex ${node.part.annex}, page ${node.start_page}`;
    const circle = document.createElementNS(svgNamespace, "circle");
    circle.setAttribute("r", "12");
    const label = document.createElementNS(svgNamespace, "text");
    label.setAttribute("text-anchor", "middle");
    label.setAttribute("dy", "3");
    label.textContent = node.article_number.slice(0, 4);
    group.append(title, circle, label);
    group.addEventListener("pointerenter", () => highlightNeighborhood(node.id));
    group.addEventListener("pointerleave", clearNeighborhoodHighlight);
    group.addEventListener("click", () => {
      group.classList.add("drilling");
      window.setTimeout(() => selectArticle(node.id), 180);
    });
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectArticle(node.id);
      }
    });
    svg.append(group);
  }

  articlePanel.append(createGraphVisualization(svg, "overview-frame"));
}

function makeNeighborhoodSection(node, incoming, outgoing) {
  const section = makeElement("section", "graph-section");
  section.append(
    makeElement("h3", "", "Article neighborhood"),
    makeElement(
      "p",
      "graph-note",
      "Arrows always point from the citing article to the cited article. The graph shows up to eight neighbors on each side; the complete connection lists and evidence remain below.",
    ),
  );
  section.append(
    createGraphVisualization(
      renderNeighborhood(node, incoming, outgoing),
      "neighborhood-frame",
      neighborhoodZoom,
      (zoom) => { neighborhoodZoom = zoom; },
    ),
  );

  return section;
}

function updateNeighborhood(node, incoming, outgoing) {
  const section = articlePanel.querySelector(".graph-section");
  const visualization = section.querySelector(".graph-visualization");
  visualization.replaceWith(
    createGraphVisualization(
      renderNeighborhood(node, incoming, outgoing),
      "neighborhood-frame",
      neighborhoodZoom,
      (zoom) => { neighborhoodZoom = zoom; },
    ),
  );
}

function renderRelationGroup(title, edges, targetForEdge) {
  const section = makeElement("section", "relation-group");
  section.append(makeElement("h4", "", `${title} (${edges.length})`));
  if (edges.length === 0) {
    section.append(makeElement("p", "muted", "None in the current graph."));
    return section;
  }

  const list = makeElement("ul", "relation-list");
  for (const edge of edges) {
    const target = nodesById.get(targetForEdge(edge));
    const item = makeElement("li", "relation-item");
    const button = makeElement("button", "relation-button", target.label);
    button.type = "button";
    button.addEventListener("click", () => selectArticle(target.id));
    item.append(button, makeElement("span", "result-detail", articleDetail(target)));

    const evidence = makeElement("ul", "evidence-list");
    for (const record of edge.evidence) {
      const evidenceItem = document.createElement("li");
      evidenceItem.append(
        createPdfLink(record.page, `PDF page ${record.page}`, "evidence-page"),
        makeElement("p", "evidence-text", record.evidence),
      );
      evidence.append(evidenceItem);
    }
    item.append(evidence);
    list.append(item);
  }
  section.append(list);
  return section;
}

function renderUnresolvedReferences(records) {
  const section = makeElement("section", "connections-section");
  section.append(makeElement("h3", "", `Unresolved citations (${records.length})`));
  section.append(makeElement(
    "p",
    "graph-note",
    "These source references are retained for review but are not linked to a graph node.",
  ));
  if (records.length === 0) {
    section.append(makeElement("p", "muted", "None recorded for this article."));
    return section;
  }

  const list = makeElement("ul", "relation-list");
  for (const record of records) {
    const item = makeElement("li", "relation-item");
    item.append(
      makeElement(
        "strong",
        "",
        `${record.reference} · Article ${record.cited_article}`,
      ),
      makeElement(
        "p",
        "result-detail",
        `${record.category} · ${record.reason.replaceAll("_", " ")}`,
      ),
      createPdfLink(record.page, `PDF page ${record.page}`, "evidence-page"),
      makeElement("p", "evidence-text", record.evidence),
    );
    list.append(item);
  }
  section.append(list);
  return section;
}

function makeHierarchyBreadcrumb(node) {
  if (!hierarchyNodesById) return null;
  const entries = [];
  if (node.section) entries.push(hierarchyNodesById.get(node.section));
  if (node.subsection) entries.push(hierarchyNodesById.get(node.subsection));
  entries.push(node);
  const visible = entries.filter(Boolean);
  if (visible.length === 0) return null;

  const nav = makeElement("nav", "article-hierarchy");
  nav.setAttribute("aria-label", "Article hierarchy");
  const list = makeElement("ol", "hierarchy-breadcrumb");
  for (const entry of visible) {
    list.append(makeElement("li", "", entry.label));
  }
  nav.append(list);
  return nav;
}

function setUnresolvedView(isUnresolvedView) {
  const workspace = document.querySelector(".workspace");
  const searchPanel = document.querySelector(".search-panel");
  const resultsPanel = document.querySelector(".results-panel");
  workspace.classList.toggle("unresolved-view", isUnresolvedView);
  searchPanel.hidden = isUnresolvedView;
  resultsPanel.hidden = isUnresolvedView;
}

function renderUnresolvedPage() {
  if (!graph) return;
  selectedId = undefined;
  neighborhoodZoom = 1;
  overviewButton.hidden = false;
  setUnresolvedView(true);
  articlePanel.replaceChildren();
  articlePanel.classList.remove("drill-in");

  const heading = makeElement("header", "article-heading");
  heading.append(
    makeElement("h2", "", `Unresolved citations (${graph.unresolved_references.length})`),
  );

  const backButton = makeElement("button", "back-to-overview", "← Whole graph");
  backButton.type = "button";
  backButton.addEventListener("click", () => {
    history.pushState(null, "", location.pathname + location.search);
    renderOverview();
  });
  heading.append(backButton);
  articlePanel.append(heading);

  const intro = makeElement(
    "p",
    "graph-note",
    "These references were found in the source text but could not be linked safely to an article node. Use the category filter to review external or source-Part groups.",
  );
  articlePanel.append(intro);

  const controls = makeElement("div", "unresolved-controls");
  const categoryLabel = makeElement("label", "", "Category");
  categoryLabel.htmlFor = "unresolved-category";
  const categorySelect = makeElement("select", "unresolved-category");
  categorySelect.id = "unresolved-category";

  const categories = [...new Set(graph.unresolved_references.map((record) =>
    record.category || "Uncategorized"
  ))].sort((left, right) => left.localeCompare(right));
  categorySelect.append(makeElement("option", "", "All categories"));
  categorySelect.options[0].value = "";
  for (const category of categories) {
    const option = makeElement("option", "", category);
    option.value = category;
    categorySelect.append(option);
  }

  const searchLabel = makeElement("label", "", "Filter citations");
  searchLabel.htmlFor = "unresolved-search";
  const search = makeElement("input", "unresolved-search");
  search.id = "unresolved-search";
  search.type = "search";
  search.placeholder = "Article, source article, category, or evidence";

  controls.append(categoryLabel, categorySelect, searchLabel, search);
  articlePanel.append(controls);

  const summary = makeElement("p", "unresolved-summary", "");
  const list = makeElement("ol", "unresolved-list");
  articlePanel.append(summary, list);

  function updateList() {
    const category = categorySelect.value;
    const terms = search.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const records = graph.unresolved_references.filter((record) => {
      if (category && (record.category || "Uncategorized") !== category) return false;
      if (terms.length === 0) return true;
      const sourceNode = nodesById.get(record.source);
      const searchable = [
        record.cited_article,
        record.reference,
        record.reason,
        record.category,
        record.evidence,
        record.page,
        sourceNode?.label,
        sourceNode?.part?.name,
      ].join(" ").toLocaleLowerCase();
      return terms.every((term) => searchable.includes(term));
    });

    summary.textContent = `${records.length} of ${graph.unresolved_references.length} unresolved citation${records.length === 1 ? "" : "s"}`;
    list.replaceChildren();

    if (records.length === 0) {
      list.append(makeElement("li", "unresolved-empty", "No citations match the current filters."));
      return;
    }

    for (const record of records) {
      const item = makeElement("li", "unresolved-record");
      const top = makeElement("div", "unresolved-record-top");

      const category = makeElement(
        "span",
        "category-badge",
        record.category || "Uncategorized",
      );
      top.append(category);

      const cited = makeElement("strong", "", `Article ${record.cited_article}`);
      top.append(cited);

      const sourceNode = nodesById.get(record.source);
      const sourceLine = makeElement("div", "unresolved-source");
      sourceLine.append(makeElement("span", "", "Cited by: "));
      if (sourceNode) {
        const sourceButton = makeElement("button", "unresolved-source-button", sourceNode.label);
        sourceButton.type = "button";
        sourceButton.addEventListener("click", () => {
          history.pushState(null, "", `${location.pathname}${location.search}#article=${encodeURIComponent(sourceNode.id)}`);
          selectArticle(sourceNode.id);
        });
        sourceLine.append(sourceButton);
      } else {
        sourceLine.append(document.createTextNode(record.source));
      }
      sourceLine.append(createPdfLink(record.page, ` · PDF page ${record.page}`, "evidence-page"));

      const reason = makeElement("p", "unresolved-reason", record.reason.replaceAll("_", " "));
      const evidence = makeElement("p", "unresolved-evidence", record.evidence);

      item.append(top, sourceLine, reason, evidence);
      list.append(item);
    }
  }

  categorySelect.addEventListener("change", updateList);
  search.addEventListener("input", updateList);
  updateList();
}

function selectArticle(id) {
  const node = nodesById.get(id);
  if (!node) return;
  setUnresolvedView(false);
  selectedId = id;
  neighborhoodZoom = 1;
  overviewButton.hidden = false;
  renderSearch();
  articlePanel.replaceChildren();
  articlePanel.classList.remove("drill-in");
  void articlePanel.offsetWidth;
  articlePanel.classList.add("drill-in");

  const heading = makeElement("header", "article-heading");
  const titleBlock = document.createElement("div");
  const backButton = makeElement("button", "back-to-overview", "← Whole graph");
  backButton.type = "button";
  backButton.addEventListener("click", () => {
    history.pushState(null, "", location.pathname + location.search);
    renderOverview();
  });
  titleBlock.append(
    backButton,
    makeElement("h2", "", node.label),
  );
  heading.append(
    titleBlock,
  );
  articlePanel.append(heading);
  const hierarchy = makeHierarchyBreadcrumb(node);
  if (hierarchy) articlePanel.append(hierarchy);

  const incoming = sortedEdges(
    graph.edges.filter((edge) => edge.target === id),
    id,
  );
  const outgoing = sortedEdges(
    graph.edges.filter((edge) => edge.source === id),
    id,
  );
  articlePanel.append(makeNeighborhoodSection(node, incoming, outgoing));

  const text = makeElement("div", "article-text");
  text.setAttribute("aria-label", "Extracted article text");
  appendHighlightedText(text, node.text, activeSearchQuery);
  articlePanel.append(text);

  const connections = makeElement("section", "connections-section");
  connections.append(makeElement("h3", "", "Connections and evidence"));
  connections.append(
    renderRelationGroup("Cites", outgoing, (edge) => edge.target),
    renderRelationGroup("Cited by", incoming, (edge) => edge.source),
    renderUnresolvedReferences(
      graph.unresolved_references.filter((reference) => reference.source === id),
    ),
  );
  articlePanel.append(connections);
}

async function loadGraph() {
  try {
    const response = await fetch(`../data/graph/pra_graph.json?v=${Date.now()}`);
    if (!response.ok) {
      throw new Error(`Graph request failed with HTTP ${response.status}`);
    }
    graph = await response.json();
    nodesById = new Map(graph.nodes.map((node) => [node.id, node]));
    hierarchyNodesById = new Map(
      (graph.hierarchy_nodes || []).map((node) => [node.id, node]),
    );
    searchIndex = graph.nodes.map((node) => ({
      node,
      text: [
        node.id,
        node.article_number,
        node.title,
        node.label,
        node.part.name,
        hierarchyNodesById.get(node.section)?.title,
        hierarchyNodesById.get(node.subsection)?.title,
        node.text,
      ].join(" ").toLocaleLowerCase(),
    }));
    graphStatus.textContent =
      `${graph.stats.node_count} articles · ${graph.stats.edge_count} resolved links · `
      + `${graph.stats.unresolved_reference_count} citations kept unresolved`;
    searchInput.disabled = false;
    overviewButton.addEventListener("click", () => {
      history.pushState(null, "", location.pathname + location.search);
      renderOverview();
    });
    unresolvedButton.addEventListener("click", () => {
      location.hash = "unresolved";
    });
    searchInput.addEventListener("input", handleSearchInput);

    const applyRoute = () => {
      if (location.hash === "#unresolved") {
        renderUnresolvedPage();
        return;
      }
      if (location.hash.startsWith("#article=")) {
        const id = decodeURIComponent(location.hash.slice("#article=".length));
        selectArticle(id);
        return;
      }
      renderOverview();
    };
    window.addEventListener("hashchange", applyRoute);
    applyRoute();
  } catch (error) {
    graphStatus.textContent = "Could not load the graph data.";
    searchSummary.textContent = error instanceof Error ? error.message : String(error);
  }
}

searchInput.disabled = true;
loadGraph();

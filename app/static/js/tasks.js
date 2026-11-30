const analysisLabels = {
  pending: "Analysis pending",
  outdated: "Analysis outdated",
  failed: "Analysis failed",
  completed: "Analysis complete",
};
const sentiments = ["positive", "neutral", "negative", "mixed"];
const formattedDate = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

export function element(tag, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

export function button(text, action, className = "", describedBy) {
  const node = element("button", "button " + className, text);
  node.type = "button";
  if (describedBy) node.setAttribute("aria-describedby", describedBy);
  node.addEventListener("click", () => action(node));
  return node;
}

function label(value) {
  return value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ");
}

function badge(value, display = label(value)) {
  return element("span", "badge " + value, display);
}

function sentimentBadge(task) {
  return task.analysis_current && task.ai_analysis
    ? badge(task.ai_analysis.sentiment)
    : badge("unknown", "Unanalyzed");
}

export function dueLabel(dueDate) {
  return dueDate ? formattedDate.format(new Date(dueDate + "T00:00:00Z")) : "No due date";
}

function dueText(task) {
  const overdue = task.status === "pending" && task.days_remaining < 0;
  return dueLabel(task.due_date) + (overdue ? " · Overdue" : "");
}

function dueClass(task) {
  return task.status === "pending" && task.days_remaining < 0 ? "overdue" : "";
}

function actionList(actions) {
  const list = element("ol", "next-actions");
  for (const action of actions) list.append(element("li", "", action));
  return list;
}

function cell(content, name, className = "") {
  const node = element("td", className);
  if (name) node.dataset.label = name;
  node.append(content);
  return node;
}

export function taskRow(task, handlers) {
  const row = element("tr");
  const name = element("button", "task-name", task.title);
  name.type = "button";
  name.addEventListener("click", () => handlers.details(task.id));
  const taskCell = cell(name);
  if (task.category) taskCell.append(element("span", "task-category", task.category));
  const date = cell(dueText(task), "Due date", "due-cell " + dueClass(task));
  const sentiment = cell(sentimentBadge(task), "Sentiment");
  if (task.ai_analysis?.model === "mock" && task.analysis_current) {
    sentiment.append(element("span", "task-analysis-hint", "Mock analysis"));
  }
  if (task.analysis_status === "failed" || task.analysis_status === "outdated") {
    sentiment.append(element("span", "task-analysis-hint", analysisLabels[task.analysis_status]));
  }
  const priority = cell(badge(task.priority_level), "Priority");
  if (task.priority_override) priority.append(element("span", "task-analysis-hint", "Manual override"));

  const actions = element("div", "row-actions");
  const complete = button(task.status === "pending" ? "Done" : "Reopen", (node) => handlers.toggle(task, node));
  complete.setAttribute("aria-label", (task.status === "pending" ? "Complete " : "Reopen ") + task.title);
  actions.append(complete, button("Edit", () => handlers.edit(task)), button("Delete", () => handlers.remove(task)));
  row.append(taskCell, date, sentiment, priority, cell(badge(task.status), "Status"), cell(actions));
  return row;
}

export function renderRecommendation(container, task, handlers, total) {
  if (!task) {
    const empty = element("div", "focus-empty");
    empty.append(element("h3", "", total ? "You’re all caught up" : "No tasks yet"));
    empty.append(element("p", "muted", total ? "All tasks are complete." : "Add a task to see your first recommendation."));
    if (!total) empty.append(button("Add your first task", handlers.add, "primary"));
    container.replaceChildren(empty);
    return;
  }
  const titleRow = element("div", "focus-topline");
  const score = element("span", "focus-score");
  score.append(element("strong", "", task.priority_score), " / 100");
  score.setAttribute("aria-label", "Calculated priority score " + task.priority_score + " out of 100");
  titleRow.append(element("h3", "focus-title", task.title), score);

  const meta = element("div", "focus-meta");
  meta.append(badge(task.priority_level), sentimentBadge(task), element("span", "muted " + dueClass(task), dueText(task)));
  if (task.ai_analysis?.model === "mock" && task.analysis_current) meta.append(badge("mock", "Mock analysis"));

  const parts = [titleRow, meta];
  const reason = task.priority_override
    ? "Your manual priority puts this task first among pending tasks."
    : "This is the top-ranked pending task by priority, score, and deadline.";
  parts.push(element("p", "focus-reason", reason));
  if (task.ai_analysis && task.analysis_current) {
    parts.push(element("p", "focus-reason", task.ai_analysis.explanation));
    parts.push(actionList(task.ai_analysis.next_actions));
  } else {
    parts.push(element("p", "focus-reason", "Analyze this task to get suggested next steps."));
  }

  const actions = element("div", "focus-actions");
  actions.append(
    button("Mark completed", (node) => handlers.toggle(task, node), "primary"),
    button("View details", () => handlers.details(task.id)),
  );
  container.replaceChildren(...parts, actions);
}

export function renderSentiments(container, stats) {
  const analyzed = stats.total - stats.unanalysed;
  container.replaceChildren(...sentiments.map((sentiment) => {
    const count = stats.sentiments[sentiment];
    const row = element("div", "chart-item sentiment-" + sentiment);
    const bar = element("progress");
    bar.max = analyzed || 1;
    bar.value = count;
    bar.setAttribute("aria-label", label(sentiment) + " tasks: " + count + " of " + analyzed + " analyzed");
    row.append(element("span", "", label(sentiment)), bar, element("span", "chart-count", count));
    return row;
  }));
}

export function renderDetails(container, task) {
  const overview = element("div", "detail-section");
  const tags = element("div", "badges");
  tags.append(badge(task.status), badge(task.priority_level), sentimentBadge(task));
  const meta = element("div", "detail-meta");
  meta.append(
    element("span", dueClass(task), dueText(task)),
    element("span", "", task.estimated_minutes === null ? "No time estimate" : task.estimated_minutes + " min"),
    element("span", "", task.category || "No category"),
  );
  overview.append(tags, meta, element("p", "detail-description", task.description || "No description."));

  const analysis = element("div", "detail-section");
  analysis.append(element("h3", "", "AI analysis"), element("p", "muted", analysisLabels[task.analysis_status]));
  if (task.ai_analysis) {
    const result = task.ai_analysis;
    if (result.model === "mock") analysis.append(element("p", "notice", "Mock analysis from offline sample results."));
    if (!task.analysis_current) {
      analysis.append(element("p", "notice", "This analysis is from an earlier version of the task."));
    } else if (task.analysis_status === "failed") {
      analysis.append(element("p", "notice", "Showing the last successful analysis."));
    }
    analysis.append(
      element("p", "", result.explanation),
      element("p", "muted", "Sentiment · " + label(result.sentiment)),
      element("p", "muted", "Language indicators · " + result.emotional_indicators.map(label).join(", ")),
      element("p", "muted", "Urgency · " + label(result.urgency) + "   |   Stress · " + result.stress_score + "/100   |   Importance · " + result.importance_score + "/100"),
      element("h3", "", "Suggested next actions"), actionList(result.next_actions),
    );
  } else {
    analysis.append(element("p", "muted", "Run analysis to see how this task’s language was classified."));
  }

  const priority = element("div", "detail-section");
  priority.append(element("h3", "", "Priority score · " + task.priority_score + "/100"));
  if (task.priority_override) {
    priority.append(element("p", "muted", "Calculated " + label(task.recommended_priority) + " · Manually set to " + label(task.priority_override)));
  }
  const factors = element("dl", "factor-list");
  for (const factor of task.priority_factors) {
    const row = element("div");
    const name = label(factor.factor) + (factor.defaulted ? " (default)" : "");
    row.append(element("dt", "", name), element("dd", "", factor.points + " / " + factor.weight + " pts"));
    factors.append(row);
  }
  priority.append(factors);

  container.replaceChildren(overview, analysis, priority);
}

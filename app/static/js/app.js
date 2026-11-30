import { api } from "./api.js";
import { button, dueLabel, element, renderDetails, renderRecommendation, renderSentiments, taskRow } from "./tasks.js";

const get = (id) => document.getElementById(id);
const taskDialog = get("task-dialog");
const taskForm = get("task-form");
const detailsDialog = get("details-dialog");
const importDialog = get("import-dialog");
const importForm = get("import-form");
const deleteDialog = get("delete-dialog");
const filters = ["status", "priority", "sentiment", "sort"];

let editingId;
let deletingId;
let importMode = "paste";
let importRows = [];
let importRevision = 0;
let listRevision = 0;
let dashboardRevision = 0;
let detailsRevision = 0;
let toastTimer;

const handlers = { details: openDetails, edit: openTask, toggle: toggleTask, remove: openDelete, add: () => openTask() };
const localDate = new Date();
get("today").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "full" }).format(localDate);
get("today").dateTime = [
  localDate.getFullYear(),
  String(localDate.getMonth() + 1).padStart(2, "0"),
  String(localDate.getDate()).padStart(2, "0"),
].join("-");

function notify(message, error = false) {
  const toast = get("toast");
  clearTimeout(toastTimer);
  toast.classList.toggle("error", error);
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, error ? 10000 : 4300);
}

function showError(id, message = "") {
  const field = get(id);
  field.textContent = message;
  field.hidden = !message;
}

async function whileBusy(control, text, action) {
  if (control.disabled) return;
  const original = Array.from(control.childNodes);
  control.disabled = true;
  control.textContent = text;
  control.setAttribute("aria-busy", "true");
  const dialog = control.closest("dialog");
  const closeButtons = [...(dialog?.querySelectorAll("[data-close]") ?? [])];
  for (const close of closeButtons) close.disabled = true;
  try {
    await action();
  } finally {
    control.disabled = false;
    control.replaceChildren(...original);
    control.removeAttribute("aria-busy");
    for (const close of closeButtons) close.disabled = false;
  }
}

async function loadList() {
  const revision = ++listRevision;
  const query = new URLSearchParams();
  for (const key of filters) {
    const value = get("filter-" + key).value;
    if (value) query.set(key, value);
  }

  const empty = get("task-empty");
  const table = get("table-wrap");
  try {
    const tasks = await api.tasks(query);
    if (revision !== listRevision) return;
    get("task-list").replaceChildren(...tasks.map((task) => taskRow(task, handlers)));
    table.hidden = !tasks.length;
    empty.hidden = Boolean(tasks.length);
    get("table-count").textContent = tasks.length + (tasks.length === 1 ? " task shown" : " tasks shown");
    const filtered = filters.slice(0, 3).some((key) => query.has(key));
    empty.replaceChildren(
      element("h3", "", filtered ? "No matching tasks" : "Your task list is empty"),
      element("p", "muted", filtered ? "Change the filters to see other tasks." : "Add a task or import a list to get started."),
    );
  } catch (error) {
    if (revision !== listRevision) return;
    table.hidden = true;
    empty.hidden = false;
    get("table-count").textContent = "Tasks unavailable";
    empty.replaceChildren(element("p", "error-text", error.message), button("Retry", loadList));
  }
}

async function loadInsights() {
  const revision = ++dashboardRevision;
  const recommendation = get("recommendation");
  try {
    const [stats, task] = await Promise.all([api.stats(), api.recommended()]);
    if (revision !== dashboardRevision) return;
    get("total").textContent = stats.total;
    get("pending").textContent = stats.pending;
    get("completed").textContent = stats.completed;
    get("high-priority").textContent = stats.high_priority;
    get("sentiment-summary").textContent = (stats.total - stats.unanalysed) + " analyzed · " + stats.unanalysed + " unanalyzed";
    renderSentiments(get("sentiment-chart"), stats);
    renderRecommendation(recommendation, task, handlers, stats.total);
  } catch (error) {
    if (revision !== dashboardRevision) return;
    get("sentiment-summary").textContent = "Sentiment data unavailable";
    get("sentiment-chart").replaceChildren();
    recommendation.replaceChildren(element("p", "error-text", error.message), button("Retry", loadInsights));
  }
}

async function refresh() {
  await Promise.all([loadList(), loadInsights()]);
}

function openTask(task = null) {
  editingId = task?.id;
  taskForm.reset();
  get("task-dialog-title").textContent = task ? "Edit Task" : "Add Task";
  get("status-field").hidden = !task;
  if (task) {
    for (const field of ["title", "description", "due_date", "estimated_minutes", "category", "status", "priority_override"]) {
      taskForm.elements[field].value = task[field] ?? "";
    }
  }
  showError("task-form-error");
  taskDialog.showModal();
}

taskForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = Object.fromEntries(new FormData(taskForm));
  payload.due_date ||= null;
  payload.priority_override ||= null;
  payload.estimated_minutes = payload.estimated_minutes ? Number(payload.estimated_minutes) : null;
  if (!editingId) delete payload.status;
  showError("task-form-error");

  await whileBusy(event.submitter ?? taskForm.querySelector('[type="submit"]'), "Saving…", async () => {
    try {
      await api.save(editingId, payload);
      taskDialog.close();
      notify(editingId ? "Task updated." : "Task added.");
      await refresh();
    } catch (error) {
      showError("task-form-error", error.message);
    }
  });
});

async function toggleTask(task, control) {
  const status = task.status === "pending" ? "completed" : "pending";
  await whileBusy(control, "Saving…", async () => {
    try {
      await api.save(task.id, { status });
      notify(status === "completed" ? "Task completed." : "Task reopened.");
      await refresh();
    } catch (error) {
      notify(error.message, true);
    }
  });
}

async function openDetails(id) {
  const content = get("details-content");
  const actions = get("details-actions");
  const revision = ++detailsRevision;
  get("details-title").textContent = "Task details";
  content.replaceChildren(element("p", "muted", "Loading task…"));
  actions.replaceChildren();
  detailsDialog.showModal();
  try {
    const task = await api.task(id);
    if (detailsDialog.open && revision === detailsRevision) showDetails(task);
  } catch (error) {
    if (detailsDialog.open && revision === detailsRevision) {
      content.replaceChildren(element("p", "error-text", error.message));
    }
  }
}

function showDetails(task) {
  get("details-title").textContent = task.title;
  renderDetails(get("details-content"), task);
  const analyze = button(
    task.ai_analysis ? "Reanalyze" : "Analyze task",
    (node) => analyzeTask(task, node),
    "primary",
    "details-disclosure",
  );
  const disclosure = element("p", "muted details-disclosure",
    document.body.dataset.aiMode === "mock"
      ? "Mock analysis runs locally."
      : "Analysis sends task details, including descriptions, to Google Gemini.");
  disclosure.id = "details-disclosure";
  get("details-actions").replaceChildren(
    disclosure,
    button("Edit", () => { detailsDialog.close(); openTask(task); }),
    analyze,
  );
}

async function analyzeTask(task, control) {
  const editControl = get("details-actions").querySelector("button");
  editControl.disabled = true;
  let finalTask;
  let failure;
  await whileBusy(control, "Analyzing…", async () => {
    try {
      finalTask = await api.analyze(task.id);
      notify("Task analysis saved.");
    } catch (error) {
      failure = error.message;
      finalTask = await api.task(task.id).catch(() => null);
    }
    await refresh();
  });
  editControl.disabled = false;
  if (finalTask) showDetails(finalTask);
  get("details-analysis-error")?.remove();
  if (failure) {
    const notice = element("p", "error-text", failure);
    notice.id = "details-analysis-error";
    notice.setAttribute("role", "alert");
    get("details-content").prepend(notice);
  }
}

function openDelete(task) {
  deletingId = task.id;
  get("delete-caption").textContent = "Delete “" + task.title + "”?";
  showError("delete-error");
  deleteDialog.showModal();
}

get("confirm-delete").addEventListener("click", (event) => whileBusy(event.currentTarget, "Deleting…", async () => {
  try {
    await api.remove(deletingId);
    deleteDialog.close();
    notify("Task deleted.");
    await refresh();
  } catch (error) {
    showError("delete-error", error.message);
  }
}));

function clearPreview() {
  importRevision++;
  importRows = [];
  get("analyze-imported").checked = false;
  get("import-preview").hidden = true;
  get("confirm-import").disabled = true;
  showError("import-error");
}

function setImportMode(mode) {
  importMode = mode;
  get("paste-mode").setAttribute("aria-pressed", mode === "paste");
  get("file-mode").setAttribute("aria-pressed", mode === "file");
  get("paste-fields").hidden = mode !== "paste";
  get("file-fields").hidden = mode !== "file";
  clearPreview();
}

function openImport() {
  importForm.reset();
  setImportMode("paste");
  importDialog.showModal();
}

function showPreview(rows) {
  importRows = rows;
  get("preview-heading").textContent = rows.length + (rows.length === 1 ? " task to import" : " tasks to import");
  const items = rows.map((task) => {
    const item = element("li");
    item.append(element("strong", "", task.title));
    const meta = [task.category, task.due_date ? dueLabel(task.due_date) : "", task.estimated_minutes ? task.estimated_minutes + " min" : ""].filter(Boolean);
    if (meta.length) item.append(element("p", "muted", meta.join(" · ")));
    if (task.description) item.append(element("p", "muted detail-description", task.description));
    return item;
  });
  get("preview-list").replaceChildren(...items);
  get("import-preview").hidden = false;
  get("confirm-import").disabled = false;
}

importForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearPreview();
  const revision = importRevision;
  let payload;
  if (importMode === "file") {
    const file = get("import-file").files[0];
    if (!file) return showError("import-error", "Choose a TXT or CSV file.");
    if (file.size > 512 * 1024) return showError("import-error", "Files must be 512 KiB or smaller.");
    payload = new FormData();
    payload.append("file", file);
  } else {
    const text = get("import-text").value;
    if (!text.trim()) return showError("import-error", "Enter at least one task.");
    payload = { text };
  }

  await whileBusy(get("preview-button"), "Preparing preview…", async () => {
    try {
      const rows = await api.preview(payload);
      if (revision === importRevision) showPreview(rows);
    } catch (error) {
      if (revision === importRevision) showError("import-error", error.message);
    }
  });
});

get("confirm-import").addEventListener("click", async (event) => {
  const rows = importRows;
  const shouldAnalyze = get("analyze-imported").checked;
  let imported;
  showError("import-error");
  const inputs = [...importForm.querySelectorAll("textarea, input, .segmented button, #preview-button")];
  for (const input of inputs) input.disabled = true;
  await whileBusy(event.currentTarget, "Saving tasks…", async () => {
    try {
      imported = await api.import(rows);
      importDialog.close();
      notify(imported.length === 1 ? "1 task imported." : imported.length + " tasks imported.");
    } catch (error) {
      showError("import-error", error.message);
    }
  });
  for (const input of inputs) input.disabled = false;
  if (!imported) return;
  await refresh();
  if (shouldAnalyze) await analyzeBatch(get("analyze-all"), imported.map((task) => task.id));
});

async function analyzeBatch(control, ids) {
  await whileBusy(control, "Analyzing tasks…", async () => {
    try {
      const batch = await api.analyzeAll(ids);
      const remaining = batch.remaining ? " Run analysis again for " + batch.remaining + " remaining." : "";
      const summary = batch.analyzed === 1 ? "1 task analyzed." : batch.analyzed + " tasks analyzed.";
      notify(batch.analyzed ? summary + remaining : "No pending tasks need analysis.");
    } catch (error) {
      const partial = error.details?.analyzed;
      const prefix = partial ? partial + " saved. " : "";
      notify(prefix + error.message, true);
    }
    await refresh();
  });
}

for (const dialog of document.querySelectorAll("dialog")) {
  for (const close of dialog.querySelectorAll("[data-close]")) {
    close.addEventListener("click", () => dialog.close());
  }
  dialog.addEventListener("cancel", (event) => {
    if (dialog.querySelector('[aria-busy="true"]')) event.preventDefault();
  });
}
for (const key of filters) get("filter-" + key).addEventListener("change", loadList);
get("open-add").addEventListener("click", () => openTask());
get("open-import").addEventListener("click", openImport);
get("paste-mode").addEventListener("click", () => setImportMode("paste"));
get("file-mode").addEventListener("click", () => setImportMode("file"));
get("import-text").addEventListener("input", clearPreview);
get("import-file").addEventListener("change", clearPreview);
get("analyze-all").addEventListener("click", (event) => analyzeBatch(event.currentTarget));
refresh();

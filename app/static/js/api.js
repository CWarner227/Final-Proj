async function request(path, { method = "GET", body } = {}) {
  const options = { method, headers: { Accept: "application/json" } };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch("/api" + path, options);
  } catch {
    throw new Error("Could not reach TaskPulse. Check that the application is running.");
  }
  if (response.status === 204) return null;
  const payload = await response.json().catch(() => null);
  if (!response.ok || payload === null) {
    const error = new Error(payload?.error?.message ?? "TaskPulse could not complete the request.");
    error.details = payload?.error?.details;
    throw error;
  }
  return payload.data;
}

export const api = {
  tasks: (filters) => request("/tasks?" + filters),
  stats: () => request("/stats"),
  recommended: () => request("/tasks/recommended"),
  task: (id) => request("/tasks/" + id),
  save: (id, body) => request(id ? "/tasks/" + id : "/tasks", { method: id ? "PATCH" : "POST", body }),
  remove: (id) => request("/tasks/" + id, { method: "DELETE" }),
  analyze: (id) => request("/tasks/" + id + "/analyze", { method: "POST" }),
  analyzeAll: (ids) => request("/tasks/analyze-all", { method: "POST", body: ids ? { ids } : undefined }),
  preview: (body) => request("/tasks/import?preview=true", { method: "POST", body }),
  import: (tasks) => request("/tasks/import", { method: "POST", body: { tasks } }),
};

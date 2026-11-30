# TaskPulse

**GitHub Repository URL** — [Add the GitHub repository URL after publishing]

**Canvas Video Link** — [Add the Canvas demonstration video link after submission]

TaskPulse is an AI-powered task management application that analyzes task sentiment, determines priority, and recommends actionable next steps.

## Tech Stack

| Component | Version or implementation |
|---|---|
| Python | 3.14.7, pinned in the Dockerfile |
| Flask | 3.1.3 |
| MongoDB | 8.0.38 (official `mongo:8.0.38-noble` image) |
| PyMongo | 4.16.0 |
| Docker | Docker Desktop with Linux containers or Docker Engine with the Docker Compose v2.24+ plugin |
| Frontend | HTML5, CSS3, vanilla JavaScript ES modules, and Fetch API. No JavaScript libraries. |
| Google Gen AI Python SDK | `google-genai` 1.72.0 |
| Gemini | `gemini-3.1-flash-lite` by default, configurable with `GEMINI_MODEL` |
| JSON validation and HTTP errors | Pydantic 2.12.5 and HTTPX 0.28.1 |
| Testing | Pytest 9.0.2 and mongomock 4.3.0 |

## How to Run Locally

1. Replace `YOUR_USERNAME` with the account hosting the repository, then clone it.

   ```sh
   git clone https://github.com/YOUR_USERNAME/taskpulse.git
   cd taskpulse
   ```

2. Copy the configuration template.

   PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

   macOS or Linux:

   ```sh
   cp .env.example .env
   ```

3. Obtain a Gemini API key through [Google AI Studio](https://aistudio.google.com/app/apikey). Open `.env` in a text editor and paste the key after `GEMINI_API_KEY=`. Keep `GEMINI_MODEL=gemini-3.1-flash-lite`, `AI_MODE=real`, and `MONGO_URI=mongodb://mongo:27017/taskpulse` for the standard setup. Task management works with the API key blank. Set `AI_MODE=mock` for the labeled offline demo.
4. Start Docker Desktop or Docker Engine, then run:

   ```sh
   docker compose up --build
   ```

5. Open [TaskPulse](http://localhost:5000). The dashboard starts empty. Download or import either sample from [examples](examples/) to try it. The CSV includes fixed due dates that you can update for a later demo.

Compose starts Flask after MongoDB reports healthy. MongoDB runs on the internal Docker network and stores data in the named `mongo_data` volume. The web port is bound to loopback for the single-user workspace.

```sh
docker compose logs -f
docker compose down
```

Running `docker compose up --build` again reuses the volume. The `-v` option to `docker compose down` deletes that volume and its tasks. After changing `.env`, run `docker compose up -d` to apply the new configuration.

## How to Run Tests

With the services running:

```sh
docker compose exec web pytest
```

The tests exercise Flask routes, strict Gemini response validation and failures, the priority calculation, and file imports. They use a new in-memory mongomock database per fixture and stub the SDK’s external request. API credentials are unnecessary. For a live integration check, start in real mode, create a harmless task, request analysis, and check the returned sentiment, explanation, and actions.

## Using the Dashboard

- **Add Task** creates one task. Use **Edit** to update fields, set a priority override, or return to calculated priority. Use **Done** or **Reopen** to change the task’s status.
- **Import Tasks** previews pasted lines or a UTF-8 TXT or CSV file. Check the preview before saving. The import accepts up to 50 tasks and files up to 512 KiB. The CSV header may contain `title,description,due_date,estimated_minutes,category`. Only `title` is required. To analyze imported tasks, opt in on the preview or use **Analyze pending** afterward.
- Open a task by its title to see its description, analysis, and weighted priority factors. **Analyze task** and **Reanalyze** send the task title, description, due date, category, and estimated minutes to Google Gemini in real mode when those fields are present.
- **Analyze pending** processes up to 50 open tasks per request. It includes unanalysed, edited, and failed tasks and tasks analyzed with a different model. Gemini requests run sequentially, so large batches can take time. The batch stops at the first error. Completed results are retained and remaining tasks can be retried.
- Editing a task’s content makes its previous analysis outdated. Task details preserve that result and label it. If a retry fails and the task inputs are still current, the last successful analysis continues to contribute to its score. Emotional indicators describe the language in the task.

## Priority and Recommendation

Flask recalculates scores using the current UTC date whenever task data is returned. MongoDB stores score snapshots on writes and indexes status, due date, and priority score. The live task list, counts, and recommendation use current scores.

| Factor | Weight | Input range and defaults |
|---|---:|---|
| Deadline proximity | 35% | 100 for today or overdue, declining linearly to 0 at 30 days. A missing deadline uses 50. |
| Urgency | 25% | Low 20, Medium 50, High 75, Critical 100. The default is 50. |
| Importance | 25% | Validated Gemini score from 0 to 100. The default is 50. |
| Stress | 15% | Validated Gemini score from 0 to 100. The default is 0. |

The weighted sum is rounded to the nearest integer, with halves rounded up. Scores of 80–100 are Critical, 60–79 High, 35–59 Medium, and 0–34 Low. Manual overrides set the effective priority level and leave the calculated score visible. Among incomplete tasks, TaskPulse ranks by effective level, calculated score, earliest due date, then earliest creation time. Sentiment is displayed separately from the calculation. Due dates are entered as structured fields in the task form or CSV.

## REST API Documentation

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/tasks` | List tasks with optional filters and sorting |
| GET | `/api/tasks/:id` | Fetch an individual task |
| POST | `/api/tasks` | Create a task |
| PATCH | `/api/tasks/:id` | Update selected fields or mark the task completed |
| DELETE | `/api/tasks/:id` | Delete a task |
| POST | `/api/tasks/import` | Import a file, pasted lines, or validated task objects. Add `?preview=true` to preview. |
| POST | `/api/tasks/:id/analyze` | Request or retry an individual analysis |
| POST | `/api/tasks/analyze-all` | Analyze up to 50 eligible open tasks. Optionally submit `{"ids":["…"]}` to scope the batch. |
| GET | `/api/tasks/recommended` | Get the highest-ranked incomplete task or `null` |
| GET | `/api/stats` | Get totals, open high/critical count, and sentiment breakdown |
| GET | `/api/health` | Ping MongoDB and check service readiness |

**Collection query parameters** — `status=pending|completed`, `priority=low|medium|high|critical`, `sentiment=positive|neutral|negative|mixed|unanalysed`, `category` (exact match), `sort=priority|due_date|title|created_at|updated_at`, and `order=asc|desc`. Priority defaults to descending. Title and due date default to ascending when selected, and undated tasks sort last in either direction.

**Task input** — JSON fields `title`, `description`, `due_date`, `estimated_minutes`, `category`, `status`, and `priority_override`. Only `title` is required on creation. Use ISO dates (`YYYY-MM-DD`), an integer estimate from 1 to 10080 minutes, and `null` to clear the date, estimate, or override. Return values use string task IDs and UTC timestamps.

**Import input** — Submit `multipart/form-data` with a `file` field, JSON `{"text":"Task one\nTask two"}`, or JSON `{"tasks":[{"title":"Task one"}]}`. Preview returns normalized rows ready for confirmation. The server validates the entire input before inserting rows.

**Response format** — Successful JSON resource responses use `{"data": ...}`. Health returns `{"status":"ok","database":"ok"}`, and deletion returns an empty 204. Errors include `{"error":{"code":"…","message":"…"}}`. A partial bulk analysis error also includes `error.details` with progress counts. Create and import return 201, invalid input returns 400, missing tasks return 404, concurrent edits return 409, oversized requests return 413, rate or concurrency limits return 429, unexpected failures return 500, and an unavailable external service returns 503.

## Academic Reflection

### 1. What is cool about your project?

A conventional to-do list usually records what needs to happen. TaskPulse also identifies clues such as stress, frustration, or motivation in the way a task is written and offers one to three practical steps. The score combines the current deadline, urgency, importance, and stress using visible weights. That makes it possible to see why an important, neutral task due tomorrow can outrank a stressful task due much later. The user can override the recommendation and track how completing a task changes the next suggestion.

### 2. What AI tool(s) did you use, and for what specific tasks?

- **ChatGPT** supported initial project planning and the application-generation prompt. The original prompt is preserved in [docs/AI_USAGE.md](docs/AI_USAGE.md).
- **Codex - GPT6.2 Sol High Effort** supported application generation and implementation, including the Flask API, dashboard, automated tests, and documentation.
- **Google Gemini** handles runtime sentiment analysis, indicators, urgency, stress, importance, and recommended actions. The server uses the Google Gen AI SDK’s `client.models.generate_content()` method with `gemini-3.1-flash-lite` by default. It sends a JSON task payload and requests `application/json` with `response_json_schema`. [Gemini model documentation](https://ai.google.dev/gemini-api/docs/models) · [Structured output documentation](https://ai.google.dev/gemini-api/docs/structured-output)

The exact system prompt used by the application is loaded from [app/prompts/task_analysis.txt](app/prompts/task_analysis.txt).

### 3. What did you learn by applying the code / building the project?

**AI vs Hard Wired** 

I learned how to decide which parts of an app should use AI and which parts should use ordinary code. In TaskPulse, Gemini can pick up on stress in a task description, but that doesn’t tell me whether the task needs to happen today. I used Flask to calculate how close each deadline was and combine that with Gemini’s scores using fixed weights. That made it easier to debug the recommendations. If a stressful task due next month ranked above an assignment due tomorrow, I could look at the points from each factor and see exactly why.

### 4. What were the main technical challenges? How did you solve them?

- **Keeping past analysis useful after task changes.** A successful result can describe task content that has since been edited. The app marks that result outdated, keeps it available in the details view, and recalculates with default inputs until a new result is saved. A failed retry on unchanged inputs keeps the last successful result. The tests exercise both transitions.
- **Handling imperfect structured responses.** Implementing a JSON schema exposed several failure cases that needed different handling, including malformed JSON, duplicate keys, missing fields, timeouts, and provider rate limits. The service validates before persistence and returns a short error the UI can display while task CRUD remains available.
- **Parsing CSV with optional data.** A task title can contain a comma and a description can span multiple lines. The importer uses Python’s CSV reader for quoting and UTF-8 BOM handling, then applies the same validation as the manual task form. The preview and save requests both validate the data.

## Demonstration

[Sample CSV](examples/sample_tasks.csv) · [Sample TXT](examples/sample_tasks.txt)

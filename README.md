# Studyspace — AI Study Assistant

A beginner-friendly Flask web app that turns lecture notes into summaries and flashcards, answers questions about notes, and saves study sets in SQLite.

## Features

- Paste notes or upload a text-based PDF or UTF-8 TXT file.
- Generate a summary and revealable flashcards.
- Ask questions about a saved study set.
- Reopen saved sets from the home page.
- Delete a saved set from the library or its detail page after confirming.
- Use optional local Ollama or OpenAI generation, with a built-in text-based fallback.
- Browse a formatted study outline with numbered sections, bullet points, and code blocks.
- Switch between dark and light themes, with your preference remembered in the browser.
- Generate multiple-choice quizzes, review explanations, and save scores.
- Explore expandable mind maps and view a dashboard of study activity and quiz accuracy.

## Run locally

Install Python 3.10 or newer, then open a terminal in this folder.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**macOS / Linux**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). Enter a title and paste notes, then select **Generate study set**.

## Optional local AI with Ollama

Install [Ollama](https://ollama.com/download), then download a model in a terminal

```powershell
ollama run qwen3:1.7b
```

After it responds, type `/bye`. Keep the Ollama application running. In the project terminal, start Studyspace with

```powershell
$env:OLLAMA_MODEL = "qwen3:1.7b"
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux, use `export OLLAMA_MODEL=qwen3:1.7b` and `.venv/bin/python app.py`. Local inference requires disk space and memory, with no paid API key. If Ollama is unavailable or returns an invalid guide, the app falls back to local study mode. Create a new study set to see the generation mode.

## Optional OpenAI mode

The app works without an API key. To enable AI generation, set the `OPENAI_API_KEY` environment variable in the terminal before starting the app. Optionally set `OPENAI_MODEL` to a model available to your API account. The default is `gpt-4o-mini`.

PowerShell example with a placeholder

```powershell
$env:OPENAI_API_KEY = "your-api-key"
.\.venv\Scripts\python.exe app.py
```

AI mode sends the notes and any question to the OpenAI API and may incur usage charges. Use notes you are allowed to share. If the API is unavailable, the app falls back to local processing. Keep API keys out of committed files.

## How it works

### Study tools

Open any saved set and choose **Practice quiz** or **Mind map**. Quizzes use the configured AI model when available and fall back to simple local questions. The dashboard records distinct sets opened or practiced per UTC day and stores quiz results in SQLite. Mind maps group recognized headings and points from the notes. Deleting a set also removes its quizzes and activity records.

The theme toggle saves the choice in browser local storage. Dark mode is the default. Existing databases are updated automatically with new tables when the app starts.

1. The browser submits the study set form to Flask.
2. Flask reads pasted text or extracts text from a PDF with pypdf.
3. With Ollama configured or an API key set, the app requests a summary and flashcards from the AI model. Otherwise it ranks sentences by word frequency and creates fill-in-the-blank cards.
4. Flask saves the notes and generated study guide in a local SQLite database.
5. The detail page displays the guide. Questions use the AI model when available or retrieve a passage by matching words in the notes.

The local mode uses simple English word matching. It cannot reliably answer questions requiring inference. Scanned PDFs need OCR first, which this project does not provide. Uploads are limited to 25 MB. Extracted text is saved in full without a separate character limit. Pasted notes are subject to the overall request limit of 26 MiB.

The study outline uses `note_format.py` to recognize common headings, lists, and code lines. Formatting is automatic and may need review when PDF extraction mixes columns or tables. The original extracted text remains available on each study set page.

For long notes, the AI receives a bounded selection of excerpts. Guide generation samples across the document, and questions select excerpts by matching words across the notes. The model does not read the entire document in one request. AI outputs can contain mistakes, so compare them with the original notes.

### Data flow

```text
Browser form → Flask route → Text extraction → Study guide generator
                       ↓                            ↓
                  SQLite database ←─────────────────┘
                       ↓
                  Study set page → Question → AI or local retrieval
```

### Code walkthrough

| Component | Responsibility |
| --- | --- |
| `create_app` | Creates the Flask app and initializes the database table. |
| `add_note` | Validates input, reads uploaded files, generates a guide, and saves it. |
| `local_guide` | Ranks sentences and creates fill-in-the-blank cards. |
| `ai_response` | Calls the optional AI API and returns a result when available. |
| `local_answer` | Finds a passage sharing words with the question. |
| `detail` | Loads a saved set and handles questions. |
| `templates/` | Renders the home and study set pages with Jinja. |
| `static/style.css` | Styles the interface for desktop and mobile. |

## Project structure

```text
app.py                 Flask routes, study logic, and SQLite storage
templates/             HTML pages
static/style.css       Responsive styling
tests/test_app.py      Automated tests
requirements.txt       Python dependencies
```

## Try a demo

Paste the following notes into a new study set

> Photosynthesis converts light energy into chemical energy. Chlorophyll absorbs light in the chloroplasts of plant cells. The light-dependent reactions produce ATP and NADPH. The Calvin cycle uses these molecules to help build sugars.

Open a flashcard, then ask “What does chlorophyll absorb?”

## Run tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

On macOS or Linux, use `.venv/bin/python` instead.

## Publish your own copy to GitHub

Create an empty repository named `ai-study-assistant` on GitHub. Then open a terminal in this project folder and run the following commands, replacing `YOUR_USERNAME` with your GitHub username.

```bash
git init
git add .
git commit -m "Build Studyspace AI study assistant"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/ai-study-assistant.git
git push -u origin main
```

The local database and virtual environment are excluded by `.gitignore`. The README is displayed automatically on the repository home page.

## Learning notes

Start with the routes in `app.py`, then follow the form actions in `templates/`. Try changing the summary length or adding a topic label. This is a local learning project and is not designed as a multi-user hosted service.

## Résumé description

Built a Flask study assistant with PDF text extraction, SQLite persistence, optional AI-generated study guides, and an offline text-based fallback.

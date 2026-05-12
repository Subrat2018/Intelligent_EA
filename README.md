# Intelligent Enterprise Analyst

Intelligent Enterprise Analyst is a Streamlit-based multi-agent application that answers enterprise questions by combining structured data, graph-style employee relationships, and unstructured project context.

The app is designed to answer questions such as:

- Why is Project Phoenix over budget and who is blocking it?
- Who reports to Elena Rodriguez?
- How many open tickets does this project have?
- Which delayed projects have critical blockers?
- What is Marcus Thorne working on, and who manages him?

## Architecture

The application uses three data sources:

1. **SQLite**
   - File: `enterprise_analyst.db`
   - Tables:
     - `Departments`
     - `Projects`
     - `Tickets`
   - Used for structured project, department, ticket, status, budget, and assignment queries.

2. **LanceDB Employee VKG**
   - Folder: `lancedb_vkg/vkg_nodes.lance`
   - Stores employee information, roles, departments, managers, and reporting relationships.
   - Used by the virtual knowledge graph agent.

3. **LanceDB RAG Context**
   - Folders:
     - `lancedb_vkg/project_charters.lance`
     - `lancedb_vkg/comm_logs.lance`
   - Source files:
     - `charters/*.md`
     - `communication_logs/communication_logs.json`
   - Used to explain why projects are delayed, over budget, blocked, or dependent on other work.

## Agent Flow

The LangGraph workflow is defined in `Planner_Agent.py`.

```text
supervisor
   |
   v
executor <----+
   |          |
   v          |
supervisor ---+
   |
   v
synthesizer
   |
   v
critic
   |
   +--> END
   |
   +--> supervisor, one retry max
```

### Agents

#### `supervisor_node`

Routes the user request to the next best tool. It decides whether to use:

- `vkg_architect`
- `sql_analyst`
- `rag_researcher`

It also applies cheap loop guards for no-data results and repeated instructions.

#### `vkg_architect`

Handles employee and relationship questions.

It uses:

- LanceDB for fuzzy employee/entity resolution.
- An in-memory RDF graph with SPARQL-style traversal using `rdflib`.

Typical questions:

- Who reports to Elena?
- Who is Marcus's manager?
- What department is Jordan in?
- Which projects does Sarah lead?
- What tickets are assigned to Marcus?

#### `sql_analyst`

Converts natural language to SQLite and queries:

- `Departments`
- `Projects`
- `Tickets`

It includes normalization logic for project names. For example:

```text
Project Phoenix -> Phoenix
```

Typical questions:

- Which projects are delayed?
- How many open tickets does Phoenix have?
- Show critical tickets for Titan.

#### `rag_researcher`

Searches project charters and communication logs in LanceDB.

Typical questions:

- Why is Phoenix over budget?
- What is blocking Titan?
- What communication confirms the blocker?

#### `synthesizer_node`

Creates the final structured answer from the gathered evidence. It is instructed to:

- Answer only the requested entity.
- Avoid unrelated projects and tickets.
- Use structured sections such as Summary, Key Findings, and Recommendation.

#### `critic_node`

Reviews the final answer for quality and completeness.

If the answer is missing required evidence, the critic can send the workflow back to the supervisor once. Retry is limited to one pass to control latency and cost.

## Streamlit UI

The UI is implemented in `App.py`.

Features:

- Chat interface.
- Sidebar chat selector.
- New chat button.
- Last 3 chats.
- Persistent chat history.
- Agent execution status and expandable technical outputs.

## Memory Management

The app uses `chat_memory.py` for local chat and memory management.

It creates `chat_memory.db` with:

- `ChatSessions`
- `ChatMessages`
- `SemanticMemories`

The app uses persistent `chat_id` values for user-facing chats, while each graph execution uses a fresh LangGraph thread to avoid old tool results leaking into new answers.

Memory context is retrieved for follow-up questions. For example, if the user asks:

```text
Why is Phoenix over budget?
```

and then asks:

```text
How many tickets are open for this project?
```

the memory layer resolves `this project` to `Phoenix`.

## Logging

Structured logs are written by `agent_logger.py`.

Log files:

- `logs/agent_flow.jsonl`
- `logs/app.log`

Useful logged events include:

- `turn_start`
- `memory_retrieved`
- `supervisor_start`
- `supervisor_plan`
- `tool_start`
- `tool_result`
- `synthesizer_result`
- `critic_decision`
- `turn_complete`
- `turn_error`

These logs are intended to make agent flow and context debugging easier.

## Project Structure

```text
.
├── App.py
├── Planner_Agent.py
├── agent_logger.py
├── chat_memory.py
├── enterprise_analyst.db
├── checkpoints.db
├── chat_memory.db
├── charters/
│   ├── P-101_Phoenix.md
│   ├── P-102_Titan.md
│   └── ...
├── communication_logs/
│   └── communication_logs.json
├── lancedb_vkg/
│   ├── vkg_nodes.lance/
│   ├── project_charters.lance/
│   └── comm_logs.lance/
├── Scripts/
│   ├── Create_SQL_data.py
│   ├── TestData.py
│   ├── RAG_load.py
│   └── CheckDb.py
└── logs/
    ├── agent_flow.jsonl
    └── app.log
```

## Setup

### 1. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Set Anthropic API key

The app reads the Anthropic key from the environment.

Windows PowerShell:

```powershell
$env:ANTHROPIC_API_KEY="your_anthropic_api_key"
```

macOS/Linux:

```bash
export ANTHROPIC_API_KEY="your_anthropic_api_key"
```

### 4. Run the app

```bash
streamlit run App.py
```

## Regenerating Sample Data

The repository includes scripts for rebuilding the sample data.

Create SQLite data:

```bash
python Scripts/Create_SQL_data.py
```

Create employee VKG LanceDB data:

```bash
python Scripts/TestData.py
```

Create RAG LanceDB tables:

```bash
python Scripts/RAG_load.py
```

Inspect SQLite data:

```bash
python Scripts/CheckDb.py
```

## Notes Before Publishing

Before pushing to GitHub:

- Do not commit real API keys.
- Consider excluding runtime files such as:
  - `chat_memory.db`
  - `checkpoints.db`
  - `logs/`
  - `__pycache__/`
- Keep sample data only if it is safe to publish.

## Recommended `.gitignore`

```gitignore
__pycache__/
*.pyc
.venv/
.env
logs/
chat_memory.db
checkpoints.db
checkpoints.db-shm
checkpoints.db-wal
```

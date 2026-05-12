import os
import sqlite3
import lancedb
import pandas as pd
import operator
import re
import json
from typing import List, TypedDict, Optional, Annotated
from pydantic import BaseModel
from langgraph.checkpoint.sqlite import SqliteSaver

try:
    from rdflib import Graph, Literal, Namespace, URIRef
    from rdflib.namespace import RDF
except ImportError:
    Graph = Literal = Namespace = URIRef = RDF = None

# LangChain & Anthropic
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.tools import tool
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, END
from agent_logger import compact, log_event, setup_logging


setup_logging()

# --- 1. CONFIGURATION ---
if not os.getenv("ANTHROPIC_API_KEY"):
    raise RuntimeError("ANTHROPIC_API_KEY environment variable is not set.")

DB_SQL_PATH = 'enterprise_analyst.db'
DB_LANCE_PATH = "./lancedb_vkg"
MODEL_NAME = "claude-haiku-4-5-20251001" # Use the latest version

from sentence_transformers import SentenceTransformer
embed_model = SentenceTransformer('all-MiniLM-L6-v2')
db_vkg = lancedb.connect(DB_LANCE_PATH)
EA = Namespace("http://intelligent-ea.local/kg/") if Namespace else None
_rdf_graph = None
_employee_df = None

# --- 2. SCHEMAS ---

class AgentTask(BaseModel):
    task_id: int
    target_agent: str
    instruction: str
    reasoning: str

class MultiAgentPlan(BaseModel):
    steps: List[AgentTask] = []

class CriticDecision(BaseModel):
    passed: bool
    feedback: str = ""
    missing_action: Optional[str] = None

class AgentState(TypedDict):
    input: str
    memory_context: str
    # plan is updated by the supervisor in every loop
    plan: Optional[MultiAgentPlan]
    # results uses operator.add to APPEND new agent outputs to the history
    results: Annotated[List[str], operator.add]
    final_response: str
    critic_passed: bool
    critic_retry_count: int
    critic_feedback: str

builder = StateGraph(AgentState)

# --- 3. THE AGENT TOOLS ---

def _resource(entity_id: str):
    return EA[entity_id.replace("-", "_")]

def _literal(value):
    return Literal("" if value is None else str(value))

def _load_employee_df():
    global _employee_df
    if _employee_df is None:
        _employee_df = db_vkg.open_table("vkg_nodes").to_pandas()
    return _employee_df

def _build_virtual_knowledge_graph() -> Graph:
    """Materialize a small virtual RDF graph from LanceDB employees and SQLite facts."""
    global _rdf_graph
    if Graph is None:
        raise RuntimeError("rdflib is required for SPARQL virtual knowledge graph queries. Install it with: pip install rdflib")

    if _rdf_graph is not None:
        return _rdf_graph

    graph = Graph()
    graph.bind("ea", EA)

    employees = _load_employee_df()
    for _, employee in employees.iterrows():
        emp_id = employee["id"]
        emp_uri = _resource(emp_id)
        metadata = employee.get("metadata") or {}
        manager_id = employee.get("manager_id")

        graph.add((emp_uri, RDF.type, EA.Employee))
        graph.add((emp_uri, EA.employeeId, Literal(emp_id)))
        graph.add((emp_uri, EA.name, _literal(employee.get("name"))))
        graph.add((emp_uri, EA.role, _literal(metadata.get("role", ""))))

        dept_id = metadata.get("dept_id")
        if dept_id:
            graph.add((emp_uri, EA.belongsToDepartment, _resource(dept_id)))

        if manager_id and str(manager_id).lower() not in {"none", "board"}:
            graph.add((emp_uri, EA.reportsTo, _resource(str(manager_id))))
        elif manager_id:
            graph.add((emp_uri, EA.reportsToExternal, _literal(manager_id)))

    conn = sqlite3.connect(DB_SQL_PATH)
    conn.row_factory = sqlite3.Row
    try:
        for dept in conn.execute("SELECT * FROM Departments"):
            dept_uri = _resource(dept["dept_id"])
            graph.add((dept_uri, RDF.type, EA.Department))
            graph.add((dept_uri, EA.departmentId, Literal(dept["dept_id"])))
            graph.add((dept_uri, EA.name, Literal(dept["dept_name"])))
            if dept["head_id"]:
                graph.add((dept_uri, EA.headedBy, _resource(dept["head_id"])))

        for project in conn.execute("SELECT * FROM Projects"):
            project_uri = _resource(project["project_id"])
            graph.add((project_uri, RDF.type, EA.Project))
            graph.add((project_uri, EA.projectId, Literal(project["project_id"])))
            graph.add((project_uri, EA.name, Literal(project["name"])))
            graph.add((project_uri, EA.status, Literal(project["status"])))
            graph.add((project_uri, EA.budgetStatus, Literal(project["budget_status"])))
            graph.add((project_uri, EA.belongsToDepartment, _resource(project["dept_id"])))
            graph.add((project_uri, EA.ledBy, _resource(project["lead_id"])))

        for ticket in conn.execute("SELECT * FROM Tickets"):
            ticket_uri = _resource(ticket["ticket_id"])
            graph.add((ticket_uri, RDF.type, EA.Ticket))
            graph.add((ticket_uri, EA.ticketId, Literal(ticket["ticket_id"])))
            graph.add((ticket_uri, EA.belongsToProject, _resource(ticket["project_id"])))
            graph.add((ticket_uri, EA.assignedTo, _resource(ticket["assigned_to"])))
            graph.add((ticket_uri, EA.status, Literal(ticket["status"])))
            graph.add((ticket_uri, EA.priority, Literal(ticket["priority"])))
            graph.add((ticket_uri, EA.description, Literal(ticket["description"])))
    finally:
        conn.close()

    _rdf_graph = graph
    return graph

def _resolve_employee(instruction: str):
    employees = _load_employee_df()
    id_match = re.search(r"\bE-\d+\b", instruction, flags=re.IGNORECASE)
    if id_match:
        employee_id = id_match.group(0).upper()
        match = employees[employees["id"].str.upper() == employee_id]
        if not match.empty:
            return match.iloc[0]

    lowered = instruction.lower()
    exact_matches = employees[employees["name"].str.lower().apply(lambda name: name in lowered)]
    if not exact_matches.empty:
        return exact_matches.iloc[0]

    query_vector = embed_model.encode(instruction).tolist()
    search_results = db_vkg.open_table("vkg_nodes").search(query_vector).limit(1).to_pandas()
    if search_results.empty:
        return None
    return search_results.iloc[0]

def _query_graph(query: str, **bindings):
    graph = _build_virtual_knowledge_graph()
    init_bindings = {key: _resource(value) for key, value in bindings.items()}
    return list(graph.query(query, initBindings=init_bindings))

def _format_employee(row, id_attr="employeeId", name_attr="name", role_attr="role") -> str:
    employee_id = str(getattr(row, id_attr))
    name = str(getattr(row, name_attr))
    role = str(getattr(row, role_attr))
    return f"{name} ({employee_id}), Role: {role}"

def _employee_identity(employee) -> str:
    metadata = employee.get("metadata") or {}
    return f"IDENTITY: {employee['name']} (ID: {employee['id']}), Role: {metadata.get('role', 'N/A')}."

def _known_project_names() -> List[str]:
    conn = sqlite3.connect(DB_SQL_PATH)
    try:
        rows = conn.execute("SELECT name FROM Projects").fetchall()
        return [row[0] for row in rows]
    finally:
        conn.close()

def _normalize_project_name_literals(sql_query: str) -> str:
    """Fix common LLM literal mistakes like p.name = 'Project Phoenix'."""
    for project_name in _known_project_names():
        pattern = re.compile(
            rf"(['\"])\s*project\s+{re.escape(project_name)}\s*\1",
            flags=re.IGNORECASE,
        )
        sql_query = pattern.sub(lambda match, name=project_name: f"{match.group(1)}{name}{match.group(1)}", sql_query)

        lower_pattern = re.compile(
            rf"(LOWER\s*\([^)]*name[^)]*\)\s*=\s*)(['\"]){re.escape(project_name)}\2",
            flags=re.IGNORECASE,
        )
        sql_query = lower_pattern.sub(
            lambda match, name=project_name: f"{match.group(1)}{match.group(2)}{name.lower()}{match.group(2)}",
            sql_query,
        )
    return sql_query

def _project_name_sql_hints() -> str:
    names = ", ".join(_known_project_names())
    return f"Valid Projects.name values: {names}."

@tool
def vkg_architect(instruction: str):
    """Virtual Knowledge Graph: Use SPARQL to traverse employee hierarchy and linked project/ticket facts."""
    try:
        employee = _resolve_employee(instruction)
        if employee is None:
            return "VKG: No employee found."

        instruction_l = instruction.lower()
        target_id = employee["id"]
        identity_output = _employee_identity(employee)

        if any(phrase in instruction_l for phrase in ["who reports to", "direct report", "team", "subordinate", "under"]):
            relationship = "ALL_REPORTS" if any(w in instruction_l for w in ["all", "everyone", "entire", "full", "indirect"]) else "FOUND_REPORTS"
            path = "ea:reportsTo+" if relationship == "ALL_REPORTS" else "ea:reportsTo"
            rows = _query_graph(f"""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?employeeId ?name ?role WHERE {{
                    ?employee {path} ?target ;
                              ea:employeeId ?employeeId ;
                              ea:name ?name ;
                              ea:role ?role .
                }}
                ORDER BY ?name
            """, target=target_id)

            if not rows:
                return f"{identity_output} Note: This user has no matching reports in the virtual knowledge graph."

            report_list = [_format_employee(row) for row in rows]
            return f"{identity_output} {relationship}: {', '.join(report_list)}."

        if any(w in instruction_l for w in ["manager", "boss", "reports to"]):
            rows = _query_graph("""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?managerId ?managerName ?managerRole WHERE {
                    ?target ea:reportsTo ?manager .
                    ?manager ea:employeeId ?managerId ;
                             ea:name ?managerName ;
                             ea:role ?managerRole .
                }
            """, target=target_id)

            if not rows:
                return f"{identity_output} Note: This user has no internal manager assigned in the virtual knowledge graph."

            manager = rows[0]
            return f"{identity_output} REPORTS_TO: {manager.managerName} ({manager.managerId}), Role: {manager.managerRole}."

        if any(w in instruction_l for w in ["chain", "hierarchy", "line of command"]):
            rows = _query_graph("""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?managerId ?managerName ?managerRole WHERE {
                    ?target ea:reportsTo+ ?manager .
                    ?manager ea:employeeId ?managerId ;
                             ea:name ?managerName ;
                             ea:role ?managerRole .
                }
            """, target=target_id)

            if not rows:
                return f"{identity_output} HIERARCHY_CHAIN: No internal manager chain found."

            chain = [f"{row.managerName} ({row.managerId}), Role: {row.managerRole}" for row in rows]
            return f"{identity_output} HIERARCHY_CHAIN: {' -> '.join(chain)}."

        if "department" in instruction_l or "dept" in instruction_l:
            rows = _query_graph("""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?departmentId ?departmentName WHERE {
                    ?target ea:belongsToDepartment ?department .
                    ?department ea:departmentId ?departmentId ;
                                ea:name ?departmentName .
                }
            """, target=target_id)

            if rows:
                return f"{identity_output} DEPARTMENT: {rows[0].departmentName} ({rows[0].departmentId})."

        if "project" in instruction_l and any(w in instruction_l for w in ["lead", "leads", "leading", "own", "owns"]):
            rows = _query_graph("""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?projectId ?projectName ?status ?budgetStatus WHERE {
                    ?project ea:ledBy ?target ;
                             ea:projectId ?projectId ;
                             ea:name ?projectName ;
                             ea:status ?status ;
                             ea:budgetStatus ?budgetStatus .
                }
                ORDER BY ?projectId
            """, target=target_id)

            if not rows:
                return f"{identity_output} PROJECTS_LED: No projects found."

            projects = [f"{row.projectName} ({row.projectId}), Status: {row.status}, Budget: {row.budgetStatus}" for row in rows]
            return f"{identity_output} PROJECTS_LED: {', '.join(projects)}."

        if "ticket" in instruction_l:
            rows = _query_graph("""
                PREFIX ea: <http://intelligent-ea.local/kg/>
                SELECT ?ticketId ?status ?priority ?description ?projectId ?projectName WHERE {
                    ?ticket ea:assignedTo ?target ;
                            ea:ticketId ?ticketId ;
                            ea:status ?status ;
                            ea:priority ?priority ;
                            ea:description ?description ;
                            ea:belongsToProject ?project .
                    ?project ea:projectId ?projectId ;
                             ea:name ?projectName .
                }
                ORDER BY ?ticketId
            """, target=target_id)

            if not rows:
                return f"{identity_output} TICKETS_ASSIGNED: No tickets found."

            tickets = [
                f"{row.ticketId} on {row.projectName} ({row.projectId}), {row.priority}/{row.status}: {row.description}"
                for row in rows
            ]
            return f"{identity_output} TICKETS_ASSIGNED: {', '.join(tickets)}."

        return identity_output

    except Exception as e:
        return f"VKG Error: {str(e)}"

@tool
def sql_analyst(instruction: str):
    """Query the Projects and Tickets SQL database."""
    sql_llm = ChatAnthropic(model=MODEL_NAME, temperature=0)
    
    # We add a hint about case sensitivity to the prompt
    schema = """
    Tables:
    - Projects (project_id, name, lead_id, status, budget_status)
    - Tickets (ticket_id, project_id, assigned_to, status, priority, description)
    - Departments (dept_id ,dept_name ,dept_id ,head_id)

    Project names are stored without the word "Project".
    {project_hints}
    If the user says "Project Phoenix", query name = 'Phoenix'.
    
    CRITICAL: SQLite is case-sensitive for strings. 
    Use LOWER(column) = 'value' for string filters.
    
    """
    
    prompt = f"Convert to SQLite: {instruction}\nSchema: {schema.format(project_hints=_project_name_sql_hints())}\nReturn ONLY the raw SQL string."
    
    response = sql_llm.invoke(prompt).content
    sql_query = re.sub(r'```sql|```|sqlite', '', response, flags=re.IGNORECASE).strip()
    sql_query = _normalize_project_name_literals(sql_query)
    
    # PRINT THE QUERY FOR DEBUGGING
    print(f"    🔍 EXECUTING SQL: {sql_query}")
    
    try:
        conn = sqlite3.connect(DB_SQL_PATH)
        df = pd.read_sql_query(sql_query, conn)
        conn.close()
        
        if df.empty:
            return "SQL_RESULT: No records found for the generated query."
        
        return f"SQL_RESULT (SUCCESS):\n{df.to_string(index=False)}"
    except Exception as e:
        return f"SQL_RESULT (ERROR): {str(e)} | Query attempted: {sql_query}"

@tool
def rag_researcher(instruction: str):
    """Context Research: Use to find 'Why' or 'Reasons' for project delays in logs/charters."""
    try:
        results_text = []
        for table_name in ["project_charters", "comm_logs"]:
            if table_name in db_vkg.table_names():
                table = db_vkg.open_table(table_name)
                query_vector = embed_model.encode(instruction).tolist()
                search_res = table.search(query_vector).limit(2).to_pandas()
                if not search_res.empty:
                    results_text.append(f"--- Context from {table_name} ---")
                    results_text.extend(search_res['content'].tolist())
        return "\n".join(results_text) if results_text else "RAG: No documents found."
    except Exception as e:
        return f"RAG Error: {str(e)}"

# --- 4. THE RECURSIVE BRAIN (Supervisor) ---

tools = [vkg_architect, sql_analyst, rag_researcher]
llm = ChatAnthropic(model=MODEL_NAME, temperature=0).bind_tools(tools)
NO_DATA_MARKERS = ["no records found", "no data found", "no employee found"]

SUPERVISOR_PROMPT = """Route one next step for an enterprise data question.
Tools:
- vkg_architect: employees, IDs, managers, reports, hierarchy, departments, projects/tickets linked to an employee.
- sql_analyst: SQLite facts about Departments, Projects, Tickets.
- rag_researcher: reasons, blockers, risks, dependencies, charters, communication logs.
Rules:
- Need employee identity/relationship first? call vkg_architect.
- Need project/ticket/dept rows? call sql_analyst.
- Need explanation/why/delay/risk/dependency? call rag_researcher after basic IDs/status are known.
- Resolve follow-ups like "this project" from Memory, and include the resolved project name in tool instructions.
- Keep tool instructions scoped to the user's requested entity; do not broaden to portfolio unless asked.
- If evidence answers the user, or says no records/data/employee found, call no tools.
- Do not repeat an already completed instruction."""

CRITIC_PROMPT = """Review answer quality. Return JSON only:
{"passed": boolean, "feedback": "short reason", "missing_action": "one needed tool action or null"}
Pass if the answer is grounded and addresses the user. Fail only for missing required evidence, unanswered asks, or unsupported claims."""

def _compact_history(results: List[str], max_items: int = 3, max_chars: int = 700) -> str:
    compacted = []
    for result in results[-max_items:]:
        text = re.sub(r"\s+", " ", result).strip()
        if len(text) > max_chars:
            text = f"{text[:max_chars]}..."
        compacted.append(text)
    return "\n".join(compacted)

def supervisor_node(state: AgentState):

    history = _compact_history(state["results"])
    critic_feedback = state.get("critic_feedback", "")
    log_event(
        "supervisor_start",
        user_input=state["input"],
        memory_context=compact(state.get("memory_context") or ""),
        evidence=compact(history),
        critic_feedback=compact(critic_feedback),
    )
    
    if any(stop in history.lower() for stop in NO_DATA_MARKERS):
        log_event("supervisor_stop_no_data", evidence=compact(history))
        return {"plan": MultiAgentPlan(steps=[])}
    
    # DEBUG PRINT: See what the Supervisor sees
    print(f"\n--- 🧠 Supervisor Analysis ---")
    print(f"Current History Length: {len(state['results'])} entries")
    if state["results"]:
        print(f"Last Result: {state['results'][-1][:100]}...") 

    response = llm.invoke([
        SystemMessage(content=SUPERVISOR_PROMPT),
        HumanMessage(content=(
            f"User: {state['input']}\n"
            f"Memory: {state.get('memory_context') or 'None'}\n"
            f"Evidence: {history or 'None'}\n"
            f"Critic: {critic_feedback or 'None'}"
        ))
    ])
    #print(f"response: {response}")
    steps = []
    if response.tool_calls:
        for call in response.tool_calls:
            normalized_instr = call["args"]["instruction"].strip().lower()
            
            # Check history for this EXACT instruction (case-insensitive & stripped)
            is_repeat = any(normalized_instr in h.lower() for h in state["results"])
            
            if is_repeat:
                log_event(
                    "supervisor_stop_repeat",
                    tool=call["name"],
                    instruction=call["args"]["instruction"],
                )
                print(f"  🛑 Hard Stop: Loop detected for '{call['name']}'.")
                # Force an empty plan and stop the graph immediately
                return {"plan": MultiAgentPlan(steps=[])}
            
            steps.append(AgentTask(
                task_id=len(steps)+1,
                target_agent=call["name"],
                instruction=call["args"]["instruction"],
                reasoning="New task identified."
            ))
    log_event(
        "supervisor_plan",
        steps=[step.model_dump() if hasattr(step, "model_dump") else step.dict() for step in steps],
    )
    return {"plan": MultiAgentPlan(steps=steps)}

def executor_node(state: AgentState):
    """Executes the plan and appends to the results list."""
    new_results = []
    tool_map = {"vkg_architect": vkg_architect, "sql_analyst": sql_analyst, "rag_researcher": rag_researcher}
    
    for task in state["plan"].steps:
        log_event("tool_start", tool=task.target_agent, instruction=task.instruction, task_id=task.task_id)
        print(f"  ⚡ Running {task.target_agent}...")
        tool_func = tool_map.get(task.target_agent)
        if tool_func:
            try:
                res = tool_func.invoke(task.instruction)
            except Exception as e:
                res = f"{task.target_agent} Error: {str(e)}"
                log_event("tool_error", tool=task.target_agent, instruction=task.instruction, error=str(e))
            log_event("tool_result", tool=task.target_agent, instruction=task.instruction, result=compact(res))
            new_results.append(f"STATION_{task.target_agent}_OUTPUT:\n{res}")
            
    return {"results": new_results}

def synthesizer_node(state: AgentState):
    """Final output generation."""
    synth_llm = ChatAnthropic(model=MODEL_NAME, temperature=0)
    context = "\n\n".join(state["results"])
    prompt = (
        f"User: {state['input']}\n\n"
        f"Relevant memory:\n{state.get('memory_context') or 'None'}\n\n"
        f"Evidence:\n{context}\n\n"
        "Provide a structured expert report for the requested entity only.\n"
        "Use this format when evidence supports it:\n"
        "Summary\n"
        "A concise paragraph that directly answers the question.\n\n"
        "Key Findings\n"
        "- Include status, root cause, budget/ticket facts, responsible people, blockers, dates, and dependencies when available.\n"
        "- Tie findings to the evidence; do not invent missing facts.\n"
        "- Do not include unrelated projects, tickets, or people unless they directly explain the requested entity.\n\n"
        "Recommendation\n"
        "Include 2-3 practical next steps only for questions about why, blockers, risk, status, or recovery."
    )
    log_event(
        "synthesizer_start",
        user_input=state["input"],
        memory_context=compact(state.get("memory_context") or ""),
        evidence=compact(context, limit=2000),
    )
    final_response = synth_llm.invoke(prompt).content
    log_event("synthesizer_result", final_response=compact(final_response, limit=2000))
    return {"final_response": final_response}

def _parse_critic_decision(raw_content: str) -> CriticDecision:
    cleaned = re.sub(r"```json|```", "", raw_content, flags=re.IGNORECASE).strip()
    try:
        return CriticDecision(**json.loads(cleaned))
    except Exception:
        return CriticDecision(
            passed=True,
            feedback="Critic response was not valid JSON; accepting current answer to avoid extra cost.",
            missing_action=None,
        )

def critic_node(state: AgentState):
    """Quality gate for the synthesized answer. Allows one retry at most."""
    critic_llm = ChatAnthropic(model=MODEL_NAME, temperature=0)
    evidence = _compact_history(state["results"], max_items=5, max_chars=900)
    response = critic_llm.invoke([
        SystemMessage(content=CRITIC_PROMPT),
        HumanMessage(content=(
            f"User: {state['input']}\n"
            f"Evidence: {evidence or 'None'}\n"
            f"Answer: {state.get('final_response', '')}"
        ))
    ])
    decision = _parse_critic_decision(response.content)
    retry_count = state.get("critic_retry_count", 0)
    log_event(
        "critic_decision",
        passed=decision.passed,
        feedback=decision.feedback,
        missing_action=decision.missing_action,
        retry_count=retry_count,
        raw_response=compact(response.content),
    )

    if decision.passed:
        return {
            "critic_passed": True,
            "critic_feedback": decision.feedback or "Passed.",
        }

    feedback = decision.feedback or "Answer needs more evidence."
    if decision.missing_action:
        feedback = f"{feedback} Missing action: {decision.missing_action}"

    return {
        "critic_passed": False,
        "critic_retry_count": retry_count + 1,
        "critic_feedback": feedback,
    }

# --- 5. GRAPH ASSEMBLY (With Router Loop) ---

def router(state: AgentState):
    # If the Supervisor produced NO steps, we MUST go to the Synthesizer
    if not state.get("plan") or not state["plan"].steps:
        print("  🏁 Router: No new steps. Moving to Synthesizer.")
        return "synthesizer"
    
    # Safety: If we have too many results, stop anyway
    if len(state["results"]) > 10:
        print("  🏁 Router: History too long. Moving to Synthesizer.")
        return "synthesizer"
        
    return "executor"

def critic_router(state: AgentState):
    if state.get("critic_passed"):
        print("  ✅ Critic: Answer passed quality review.")
        return END

    if state.get("critic_retry_count", 0) <= 1:
        print("  🔁 Critic: One retry requested. Returning to Supervisor.")
        return "supervisor"

    print("  🏁 Critic: Retry limit reached. Returning best available answer.")
    return END



builder.add_node("supervisor", supervisor_node)
builder.add_node("executor", executor_node)
builder.add_node("synthesizer", synthesizer_node)
builder.add_node("critic", critic_node)

builder.set_entry_point("supervisor")

# The Core Loop: Supervisor -> Router -> Executor -> Supervisor
builder.add_conditional_edges("supervisor", router)
builder.add_edge("executor", "supervisor")
builder.add_edge("synthesizer", "critic")
builder.add_conditional_edges("critic", critic_router)

# 1. Initialize the saver context
saver_context = SqliteSaver.from_conn_string("checkpoints.db")

# 2. Manually enter the context to get the actual checkpointer object
# This keeps the connection open for the life of the script/server
memory = saver_context.__enter__()

# 3. Compile the graph with the active checkpointer
app = builder.compile(checkpointer=memory)

# --- 6. RUNTIME (Disabled for Streamlit) ---

# Only run this if the file is executed DIRECTLY (python Planner_Agent.py)
# This will NOT run when imported by app.py
if __name__ == "__main__":
    print(f"--- 🏢 Intelligent_EA | Terminal Mode ---")
    # u_input = "Who reports to Elena Rodriguez?"
    # final = app.invoke({"input": u_input, "results": []}, config={"recursion_limit": 10})
    # print(final['final_response'])
    print("Terminal mode inactive. Run 'streamlit run app.py' to launch GUI.")

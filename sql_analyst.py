import sqlite3
from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage, HumanMessage

def sql_analyst_tool(instruction: str):
    """
    Acts as the SQL_Analyst Agent.
    Converts natural language instructions into SQLite queries and executes them.
    """
    db_path = 'enterprise_analyst.db'
    
    # 1. Define the Schema for the LLM to understand your DB
    schema_context = """
    Tables:
    - Projects (project_id, name, status, budget, actual_spend, dept_id)
    - Tickets (ticket_id, title, priority, status, project_id)
    - Departments (dept_id, dept_name)
    
    Rules:
    - Return ONLY the SQL query string, nothing else.
    - Use SQLite syntax.
    """

    # 2. Use Ollama to generate the SQL
    llm = ChatOllama(model="llama3.1", temperature=0)
    
    prompt = f"Convert this instruction into a SQL query: {instruction}\n\nSchema:\n{schema_context}"
    
    # Get the SQL query from the LLM
    sql_query = llm.invoke([
        SystemMessage(content="You are a SQL expert. Output only the raw SQL query."),
        HumanMessage(content=prompt)
    ]).content.strip().replace("```sql", "").replace("```", "")

    # 3. Execute the query
    try:
        conn = sqlite3.connect(db_path)
        # Use pandas for a clean, readable table output
        import pandas as pd
        result_df = pd.read_sql_query(sql_query, conn)
        conn.close()
        
        if result_df.empty:
            return "SQL_Analyst: Query executed successfully, but no records were found."
        
        return result_df.to_string(index=False)
    
    except Exception as e:
        return f"SQL_Analyst Error: Failed to execute query. {str(e)} (Query: {sql_query})"

# --- TEST THE TOOL ---
if __name__ == "__main__":
    print("--- 🧪 Testing SQL_Analyst Tool ---")
    # Test a status query
    print(sql_analyst_tool("Show me all projects that are currently Delayed"))
    
    # Test a budget query
    print("\n--- Budget Check ---")
    print(sql_analyst_tool("List projects where actual_spend is greater than budget"))
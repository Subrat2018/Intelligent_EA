import lancedb
from sentence_transformers import SentenceTransformer
import pandas as pd

# Initialize local LanceDB and Embedding Model
db = lancedb.connect("./lancedb_vkg")
embed_model = SentenceTransformer('all-MiniLM-L6-v2')

def vkg_architect_tool(instruction: str):
    """
    Acts as the VKG_Architect Agent. 
    Performs semantic search and relationship hopping in LanceDB.
    """
    table = db.open_table("vkg_nodes")
    
    # 1. Semantic Search: Find the 'Subject' of the instruction
    # The instruction might be "Find Sarah Chen's manager"
    query_vector = embed_model.encode(instruction).tolist()
    
    # We find the top match for the person mentioned
    search_results = table.search(query_vector).limit(1).to_pandas()
    
    if search_results.empty:
        return "VKG Error: No employee or entity found matching that description."

    subject_node = search_results.iloc[0]
    subject_id = subject_node['id']
    subject_name = subject_node['name']
    manager_id = subject_node['manager_id']
    
    # 2. Logic: If the instruction mentions 'manager' or 'reports to' or 'escalate'
    if any(word in instruction.lower() for word in ["manager", "reports", "escalate", "boss"]):
        if manager_id == "Board":
            return f"{subject_name} ({subject_id}) is at the Director level and reports directly to the Board."
        
        # Perform the "Hop": Query the table for the manager's ID
        manager_data = table.to_pandas().query(f"id == '{manager_id}'")
        
        if not manager_data.empty:
            manager = manager_data.iloc[0]
            return (f"{subject_name} reports to {manager['name']} ({manager['id']}), "
                    f"who is the {manager['metadata']['role']} in {manager['metadata']['dept_id']}.")
        else:
            return f"Found {subject_name}, but manager ID {manager_id} does not exist in VKG."

    # 3. Logic: If the instruction is just about identifying the person/department
    return (f"Entity Found: {subject_name} (ID: {subject_id}). "
            f"Role: {subject_node['metadata']['role']}, Dept: {subject_node['metadata']['dept_id']}.")

# --- TEST THE TOOL ---
if __name__ == "__main__":
    print("--- 🧪 Testing VKG_Architect Tool ---")
    print(vkg_architect_tool("Who does Sarah Chen report to?"))
    print(vkg_architect_tool("Escalate the issue from Marcus Thorne"))
    print(vkg_architect_tool("Tell me about Jamie Lan"))
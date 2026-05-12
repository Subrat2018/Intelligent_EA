import lancedb
import pandas as pd
from sentence_transformers import SentenceTransformer

# Initialize local storage and embedding model
db = lancedb.connect("./lancedb_vkg")
embed_model = SentenceTransformer('all-MiniLM-L6-v2')

def migrate_employees_to_vkg():
    # 1. The Raw Data from your snippet
    raw_data = [
        ('E-900', 'Elena Rodriguez', 'Director', 'D-1', 'Board'),
        ('E-901', 'David Vark', 'VP Eng', 'D-2', 'E-900'),
        ('E-502', 'Sarah Chen', 'Project Manager', 'D-1', 'E-900'),
        ('E-505', 'Marcus Thorne', 'Lead Architect', 'D-2', 'E-901'),
        ('E-506', 'Jamie Lan', 'Senior Developer', 'D-2', 'E-505'),
        ('E-509', 'Lisa Wong', 'Marketing Lead', 'D-3', 'E-902'),
        ('E-510', 'Kevin Post', 'UI Designer', 'D-3', 'E-509'),
        ('E-512', 'Jordan Smith', 'Support Analyst', 'D-4', 'E-903'),
        ('E-902', 'Subrat Sahoo', 'Manager', 'D-3', 'E-900'),
        ('E-903', 'Ross Boss', 'Manager', 'D-4', 'E-900')
    ]

    # 2. Transform into VKG structure
    nodes = []
    for emp_id, name, role, dept, manager_id in raw_data:
        nodes.append({
            "id": emp_id,
            "label": "Employee",
            "name": name,
            "metadata": {
                "role": role,
                "dept_id": dept
            },
            # We store the "Edges" (relationships) here
            "relationships": [dept, manager_id],
            "manager_id": manager_id
        })

    df = pd.DataFrame(nodes)

    # 3. Create Embeddings for semantic lookup (Searching by Name or Role)
    print("🧠 Creating semantic vectors for employees...")
    df['vector'] = df.apply(
        lambda r: embed_model.encode(f"{r['name']} {r['metadata']['role']}").tolist(), 
        axis=1
    )

    # 4. Save to LanceDB
    table = db.create_table("vkg_nodes", data=df, mode="overwrite")
    print(f"✅ VKG Updated: {len(df)} employee nodes migrated to LanceDB.")

if __name__ == "__main__":
    migrate_employees_to_vkg()
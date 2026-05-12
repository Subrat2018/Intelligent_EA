import os
import lancedb
import pandas as pd
from sentence_transformers import SentenceTransformer

# Initialize LanceDB and Model
db = lancedb.connect("./lancedb_vkg")
embed_model = SentenceTransformer('all-MiniLM-L6-v2')

def ingest_directory(directory_path, table_name):
    """Recursively reads files, chunks them, and stores them in LanceDB."""
    data = []
    
    if not os.path.exists(directory_path):
        print(f"⚠️ Directory {directory_path} not found. Skipping.")
        return

    print(f"📂 Ingesting {directory_path}...")
    for root, dirs, files in os.walk(directory_path):
        for file in files:
            if file.endswith(('.txt', '.md', '.json')):
                file_path = os.path.join(root, file)
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                    
                    # Simple chunking: split by paragraphs or every 500 chars
                    chunks = [content[i:i+500] for i in range(0, len(content), 400)]
                    
                    for i, chunk in enumerate(chunks):
                        data.append({
                            "id": f"{file}_{i}",
                            "source": file,
                            "content": chunk.strip()
                        })

    if data:
        df = pd.DataFrame(data)
        print(f"🧠 Generating embeddings for {len(df)} chunks...")
        df['vector'] = df['content'].apply(lambda x: embed_model.encode(x).tolist())
        db.create_table(table_name, data=df, mode="overwrite")
        print(f"✅ Created table: {table_name}")

if __name__ == "__main__":
    # Point these to your actual local folders
    ingest_directory("./charters", "project_charters")
    ingest_directory("./communication_logs", "comm_logs")
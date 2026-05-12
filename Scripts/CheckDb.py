import sqlite3
import pandas as pd

def inspect_database():
    conn = sqlite3.connect('enterprise_analyst.db')
    
    # 1. List all tables to make sure they exist
    print("--- 📋 Tables in Database ---")
    tables = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table';", conn)
    print(tables)
    print("\n")

    # 2. Check the Projects table columns and data
    print("--- 🚀 Projects Table Sample ---")
    try:
        projects = pd.read_sql_query("SELECT * FROM Projects LIMIT 5;", conn)
        print(projects)
    except Exception as e:
        print(f"Error reading Projects: {e}")
    
    # 3. Check the Tickets table
    print("\n--- 🎫 Tickets Table Sample ---")
    try:
        tickets = pd.read_sql_query("SELECT * FROM Tickets LIMIT 5;", conn)
        print(tickets)
    except Exception as e:
        print(f"Error reading Tickets: {e}")

    conn.close()

if __name__ == "__main__":
    inspect_database()
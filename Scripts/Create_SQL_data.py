import sqlite3

def setup_database():
    # Connect to (or create) the database file
    conn = sqlite3.connect('enterprise_analyst.db')
    cursor = conn.cursor()

    # 1. Create Tables
    print("Creating tables...")
    cursor.executescript('''
        CREATE TABLE IF NOT EXISTS Departments (
            dept_id TEXT PRIMARY KEY,
            dept_name TEXT,
            head_id TEXT
        );

        CREATE TABLE IF NOT EXISTS Employees (
            employee_id TEXT PRIMARY KEY,
            name TEXT,
            role TEXT,
            dept_id TEXT,
            reports_to TEXT,
            FOREIGN KEY (dept_id) REFERENCES Departments(dept_id)
        );

        CREATE TABLE IF NOT EXISTS Projects (
            project_id TEXT PRIMARY KEY,
            name TEXT,
            dept_id TEXT,
            lead_id TEXT,
            status TEXT,
            budget_status TEXT,
            FOREIGN KEY (dept_id) REFERENCES Departments(dept_id),
            FOREIGN KEY (lead_id) REFERENCES Employees(employee_id)
        );

        CREATE TABLE IF NOT EXISTS Tickets (
            ticket_id TEXT PRIMARY KEY,
            project_id TEXT,
            assigned_to TEXT,
            status TEXT,
            priority TEXT,
            description TEXT,
            FOREIGN KEY (project_id) REFERENCES Projects(project_id),
            FOREIGN KEY (assigned_to) REFERENCES Employees(employee_id)
        );
    ''')

    # 2. Sample Data
    departments = [
        ('D-1', 'Operations', 'E-900'),
        ('D-2', 'Engineering', 'E-901'),
        ('D-3', 'Marketing', 'E-902'),
        ('D-4', 'Customer Success', 'E-903')
    ]

    employees = [
        ('E-900', 'Elena Rodriguez', 'Director', 'D-1', 'Board'),
        ('E-901', 'David Vark', 'VP Eng', 'D-2', 'E-900'),
        ('E-502', 'Sarah Chen', 'Project Manager', 'D-1', 'E-900'),
        ('E-505', 'Marcus Thorne', 'Lead Architect', 'D-2', 'E-901'),
        ('E-506', 'Jamie Lan', 'Senior Developer', 'D-2', 'E-505'),
        ('E-509', 'Lisa Wong', 'Marketing Lead', 'D-3', 'E-902'),
        ('E-510', 'Kevin Post', 'UI Designer', 'D-3', 'E-509'),
        ('E-512', 'Jordan Smith', 'Support Analyst', 'D-4', 'E-903')
    ]

    projects = [
        ('P-101', 'Phoenix', 'D-1', 'E-502', 'In-progress', 'Over Budget'),
        ('P-102', 'Titan', 'D-2', 'E-505', 'Delayed', 'On Track'),
        ('P-103', 'Aurora', 'D-3', 'E-509', 'Closed', 'Under Budget'),
        ('P-104', 'Iron-Clad', 'D-2', 'E-506', 'In-progress', 'On Track'),
        ('P-105', 'Velocity', 'D-4', 'E-512', 'Delayed', 'Over Budget'),
        ('P-106', 'Zenith', 'D-1', 'E-502', 'In-progress', 'On Track'),
        ('P-107', 'Nebula', 'D-3', 'E-510', 'In-progress', 'On Track'),
        ('P-108', 'Helios', 'D-2', 'E-505', 'In-progress', 'Under Budget')
    ]

    tickets = [
        ('T-801', 'P-102', 'E-505', 'Open', 'Critical', 'API Gateway latency in Titan'),
        ('T-802', 'P-102', 'E-506', 'Open', 'High', 'Auth loop bug in Titan'),
        ('T-803', 'P-101', 'E-502', 'In-progress', 'Medium', 'Dashboard migration for Phoenix'),
        ('T-804', 'P-105', 'E-512', 'Open', 'Critical', 'Data leak in Velocity staging'),
        ('T-805', 'P-105', 'E-512', 'Open', 'High', 'UI refresh for Velocity'),
        ('T-806', 'P-101', 'E-502', 'Closed', 'Low', 'Icon update for Phoenix'),
        ('T-807', 'P-102', 'E-506', 'Open', 'Medium', 'CSS Fix for Titan portal'),
        ('T-808', 'P-104', 'E-506', 'In-progress', 'Low', 'Documentation for Iron-Clad'),
        ('T-809', 'P-106', 'E-502', 'Open', 'High', 'DB Migration for Zenith'),
        ('T-810', 'P-101', 'E-505', 'Open', 'Critical', 'Cross-project bottleneck: API fix')
        # ... You can add more here to reach 30
    ]

    # 3. Insert Data
    print("Inserting data...")
    cursor.executemany('INSERT OR IGNORE INTO Departments VALUES (?,?,?)', departments)
    cursor.executemany('INSERT OR IGNORE INTO Employees VALUES (?,?,?,?,?)', employees)
    cursor.executemany('INSERT OR IGNORE INTO Projects VALUES (?,?,?,?,?,?)', projects)
    cursor.executemany('INSERT OR IGNORE INTO Tickets VALUES (?,?,?,?,?,?)', tickets)

    conn.commit()
    conn.close()
    print("Success! Database 'enterprise_analyst.db' is ready.")

if __name__ == "__main__":
    setup_database()
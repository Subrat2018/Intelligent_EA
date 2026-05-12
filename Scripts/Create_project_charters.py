import os

# Data dictionary for project charters
charters = {
    "P-101_Phoenix.md": "Project Phoenix: Logistics Overhaul. Lead: Sarah Chen. Status: In-progress. Dependency: Project Titan API. Risk: Budget is 15% over due to contractor costs.",
    "P-102_Titan.md": "Project Titan: API Gateway Foundation. Lead: Marcus Thorne. Status: Delayed. Reason: Technical debt in the Auth loop (Ticket T-801). Critical for Phoenix.",
    "P-103_Aurora.md": "Project Aurora: Marketing Refresh. Lead: Lisa Wong. Status: Closed. Successfully delivered under budget in February 2026.",
    "P-104_Iron-Clad.md": "Project Iron-Clad: Security Hardening. Lead: Jamie Lan. Priority: High. Notes: Security patches here override all other engineering tasks.",
    "P-105_Velocity.md": "Project Velocity: Support Dashboard. Lead: Jordan Smith. Status: Delayed. Reason: T-804 Critical Data Leak and regulatory compliance audit.",
    "P-106_Zenith.md": "Project Zenith: Cloud Migration. Lead: Sarah Chen. Status: In-progress. Key Task: T-809 Database Migration.",
    "P-107_Nebula.md": "Project Nebula: Creative AI. Lead: Kevin Post. Status: In-progress. Focus: Generating automated marketing templates.",
    "P-108_Helios.md": "Project Helios: Green Portal. Lead: Marcus Thorne. Status: In-progress. Note: Currently de-prioritized to focus on Titan API."
}

def create_charter_files(directory="charters"):
    if not os.path.exists(directory):
        os.makedirs(directory)
    
    for filename, content in charters.items():
        with open(os.path.join(directory, filename), "w") as f:
            f.write(content)
    print(f"Successfully created {len(charters)} charter files in /{directory}")

if __name__ == "__main__":
    create_charter_files()
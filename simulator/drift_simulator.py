import json
import os

def main():
    print("[Simulator] Enabling API Drift...")
    state_file = "state.json"
    state_data = {"drifted": True}
    
    with open(state_file, "w") as f:
        json.dump(state_data, f, indent=4)
        
    print(f"[Simulator] API Drift enabled successfully. '{state_file}' updated.")

if __name__ == "__main__":
    main()

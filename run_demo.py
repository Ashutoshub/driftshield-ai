import os
import sys
import time
import subprocess
import requests
import json

def wait_for_server(url, timeout=10):
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            res = requests.get(url, timeout=1)
            if res.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False

def clean_state():
    # Remove state.json and logs if they exist from previous runs
    for path in ["state.json", "logs/error.log", "patch_report.json"]:
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass
                
    # Restore original integration code if it was changed
    integration_path = "app/integration.py"
    backup_code = """import requests

def get_weather(base_url: str) -> dict:
    \"\"\"
    Fetches weather data from the external weather API and maps the payload
    to the internal application representation.
    \"\"\"
    url = f"{base_url}/api/external/weather"
    response = requests.get(url, timeout=5)
    response.raise_for_status()
    data = response.json()
    
    # Original field mapping. This will fail under API schema drift.
    return {
        "celsius": data["temp_c"],
        "summary": data["condition"],
        "humidity_percent": data["humidity"]
    }
"""
    with open(integration_path, "w", encoding="utf-8") as f:
        f.write(backup_code)
    print("[Demo] Cleaned state and restored original app/integration.py.")

def main():
    print("[Demo] Starting DriftShield AI End-to-End Orchestrator...")
    
    # Ensure GEMINI_API_KEY is available (or loaded from .env)
    if os.path.exists(".env"):
        print("[Demo] Found .env file, loading environment variables.")
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            print("[Demo] python-dotenv package not imported/loaded directly.")
        
    if not os.environ.get("GEMINI_API_KEY"):
        print("[Demo ERROR] GEMINI_API_KEY environment variable is not set!")
        print("Please set it in your environment or create a '.env' file in the project root with:")
        print("GEMINI_API_KEY=your_actual_api_key")
        sys.exit(1)
        
    clean_state()
    
    # 1. Start mock server in the background
    # 1. Start mock server in the background
    print("[Demo] Starting FastAPI server...")
    
    # Grab the port from Render, or use 8000 as a backup if running locally
    render_port = os.environ.get("PORT", "8000")
    
    server_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", render_port],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    
    try:
        # Wait for server to start
        print("[Demo] Waiting for server to become responsive...")
        if not wait_for_server("http://127.0.0.1:8000/api/external/weather"):
            print("[Demo ERROR] FastAPI server failed to start within timeout.")
            sys.exit(1)
        print("[Demo] Server is responsive.")
        
        # 2. Test healthy app endpoint
        print("\n--- STEP 1: Test healthy application endpoint before drift ---")
        try:
            res = requests.get("http://127.0.0.1:8000/app/weather", timeout=5)
            print(f"Status Code: {res.status_code}")
            print(f"Response Payload: {json.dumps(res.json(), indent=2)}")
        except Exception as e:
            print(f"Failed to fetch: {e}")
            
        # 3. Simulate Drift
        print("\n--- STEP 2: Trigger API schema drift ---")
        subprocess.run([sys.executable, "simulator/drift_simulator.py"], check=True)
        
        # 4. Test drifted app endpoint (expect failure and error logs)
        print("\n--- STEP 3: Request app endpoint after drift ---")
        try:
            res = requests.get("http://127.0.0.1:8000/app/weather", timeout=5)
            print(f"Status Code: {res.status_code} (Expected: 500)")
            print(f"Response Payload: {json.dumps(res.json(), indent=2)}")
        except Exception as e:
            print(f"Failed to fetch: {e}")
            
        # Let's check if log file exists and has content
        log_path = "logs/error.log"
        if os.path.exists(log_path):
            print(f"[Demo] Verified logs exist at '{log_path}'.")
        else:
            print("[Demo ERROR] Log file was not created!")
            
        # 5. Run Remediation Agent
        print("\n--- STEP 4: Run Autonomous API Drift Remediation Agent ---")
        agent_process = subprocess.run(
            [sys.executable, "agent/remediation_agent.py"],
            capture_output=True,
            text=True
        )
        
        print("[Demo] Agent stdout:")
        print(agent_process.stdout)
        if agent_process.stderr:
            print("[Demo] Agent stderr:")
            print(agent_process.stderr)
            
        if agent_process.returncode != 0:
            print(f"[Demo ERROR] Remediation agent failed with code {agent_process.returncode}")
            sys.exit(1)
            
        # 6. Test app endpoint again (expect 200 OK after patch)
        print("\n--- STEP 5: Test application endpoint after agent patch ---")
        try:
            res = requests.get("http://127.0.0.1:8000/app/weather", timeout=5)
            print(f"Status Code: {res.status_code} (Expected: 200)")
            print(f"Response Payload: {json.dumps(res.json(), indent=2)}")
            if res.status_code == 200 and res.json().get("status") == "success":
                print("[Demo Success] API Drift successfully resolved by the Autonomous Agent!")
            else:
                print("[Demo Failure] Application endpoint still failing after patch.")
        except Exception as e:
            print(f"Failed to fetch: {e}")
            
        # Check for patch_report.json
        if os.path.exists("patch_report.json"):
            print("\n[Demo] Found 'patch_report.json'. Contents:")
            with open("patch_report.json", "r", encoding="utf-8") as f:
                report = json.load(f)
                print(json.dumps(report, indent=2))
        else:
            print("[Demo ERROR] 'patch_report.json' was not generated.")

    except Exception as script_error:
        print(f"[Demo ERROR] Something went wrong during execution: {script_error}")

    finally:
        # ---- THIS IS THE FIX TO KEEP RENDER HAPPY ----
        print("\n[Demo Success] Orchestrator steps complete!")
        print("[Demo] Keeping the server alive for Render production hosting...")
        
        try:
            # Instead of stopping the server, we tell Python to just sit here 
            # and wait infinitely, keeping the background server running!
            server_process.wait() 
        except KeyboardInterrupt:
            print("\n[Demo] Manually stopping server process...")
            server_process.terminate()
            server_process.wait()
            print("[Demo] Server stopped.")

if __name__ == "__main__":
    main()

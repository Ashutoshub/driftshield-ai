import os
import sys
import json
import subprocess
import difflib
import datetime
import requests

def get_latest_error(log_path):
    if not os.path.exists(log_path):
        return None
    with open(log_path, "r", encoding="utf-8") as f:
        content = f.read()
    if not content.strip():
        return None
    
    parts = content.split("Exception in get_app_weather:")
    if len(parts) > 1:
        return "Exception in get_app_weather:" + parts[-1]
    return content[-1000:]

def locate_documentation(docs_dir):
    if not os.path.exists(docs_dir):
        return None
    for file in os.listdir(docs_dir):
        if file.endswith(".md"):
            with open(os.path.join(docs_dir, file), "r", encoding="utf-8") as f:
                return f.read()
    return None

def extract_code(model_output: str) -> str:
    if "```python" in model_output:
        model_output = model_output.split("```python")[1].split("```")[0]
    elif "```" in model_output:
        model_output = model_output.split("```")[1].split("```")[0]
    return model_output.strip()

def call_gemini(prompt: str) -> str:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("[Agent ERROR] GEMINI_API_KEY environment variable is not set!")
        print("Please set it in your shell or .env file.")
        sys.exit(1)
        
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {
        "contents": [{
            "parts": [{
                "text": prompt
            }]
        }]
    }
    
    response = requests.post(url, headers=headers, json=payload, timeout=30)
    response.raise_for_status()
    result = response.json()
    
    try:
        return result["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as e:
        raise RuntimeError(f"Unexpected response structure from Gemini API: {result}") from e

def generate_diff(old_code, new_code):
    diff = difflib.unified_diff(
        old_code.splitlines(keepends=True),
        new_code.splitlines(keepends=True),
        fromfile='app/integration.py (original)',
        tofile='app/integration.py (patched)'
    )
    return "".join(diff)

def main():
    print("[Agent] Starting API Drift Remediation Agent...")
    
    # 1. Paths
    workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log_path = os.path.join(workspace_dir, "logs", "error.log")
    integration_path = os.path.join(workspace_dir, "app", "integration.py")
    docs_dir = os.path.join(workspace_dir, "docs")
    report_path = os.path.join(workspace_dir, "patch_report.json")
    
    # Check if .env file exists in root and load it
    env_path = os.path.join(workspace_dir, ".env")
    if os.path.exists(env_path):
        print(f"[Agent] Found .env file at {env_path}. Loading environment variables.")
        try:
            from dotenv import load_dotenv
            load_dotenv(env_path)
        except ImportError:
            print("[Agent] python-dotenv not installed/used, skipping load_dotenv.")
            
    # Verify GEMINI_API_KEY
    if not os.environ.get("GEMINI_API_KEY"):
        print("[Agent ERROR] GEMINI_API_KEY is not defined in environment or .env file.")
        sys.exit(1)
        
    # 2. Scan logs for errors
    print(f"[Agent] Reading log file at '{log_path}'...")
    error_log = get_latest_error(log_path)
    if not error_log:
        print("[Agent] No error logs detected. Nothing to remediate.")
        sys.exit(0)
        
    print("[Agent] Latest error traceback captured:")
    print("-" * 50)
    print(error_log.strip())
    print("-" * 50)
    
    # 3. Read current integration code
    print(f"[Agent] Reading integration code at '{integration_path}'...")
    if not os.path.exists(integration_path):
        print(f"[Agent ERROR] Integration file '{integration_path}' not found.")
        sys.exit(1)
    with open(integration_path, "r", encoding="utf-8") as f:
        original_code = f.read()
        
    # 4. Read updated API documentation
    print(f"[Agent] Searching for updated API documentation in '{docs_dir}'...")
    api_doc = locate_documentation(docs_dir)
    if not api_doc:
        print(f"[Agent ERROR] No documentation files found in '{docs_dir}'.")
        sys.exit(1)
    print("[Agent] Documentation loaded.")
    
    # 5. Call Gemini API for patch
    print("[Agent] Generating code patch using Gemini API...")
    prompt = f"""
    You are an autonomous API Drift Remediation Agent. Your task is to update the API integration code in `app/integration.py` to fix a schema drift error.

    Here is the current code of `app/integration.py`:
    ```python
    {original_code}
    ```

    Here is the error traceback logged by the application:
    ```
    {error_log}
    ```

    Here is the updated external API specification/documentation:
    ```markdown
    {api_doc}
    ```

    Analyze the error and the updated API documentation, then modify the `get_weather` function in `app/integration.py` so that it parses the drifted schema correctly according to the updated specification.
    Maintain the same function signature `def get_weather(base_url: str) -> dict:`.
    Ensure that the return dictionary structure matches the original keys expected by the application:
    - "celsius"
    - "summary"
    - "humidity_percent"

    Output ONLY the updated, complete Python code for `app/integration.py`. Do not include any explanation or markdown formatting other than optional code fence tags. If you use code fences (e.g. ```python ... ```), ensure the code block is clean.
    """
    
    try:
        model_output = call_gemini(prompt)
        patched_code = extract_code(model_output)
    except Exception as e:
        print(f"[Agent ERROR] Failed to retrieve patch from Gemini API: {str(e)}")
        sys.exit(1)
        
    print("[Agent] Successfully received patch from Gemini.")
    
    # Generate diff
    diff_text = generate_diff(original_code, patched_code)
    print("[Agent] Proposed Code Changes:")
    print("=" * 60)
    print(diff_text)
    print("=" * 60)
    
    # Write patched code
    print(f"[Agent] Applying patch to '{integration_path}'...")
    with open(integration_path, "w", encoding="utf-8") as f:
        f.write(patched_code)
        
    # 6. Verify patch by running tests
    print("[Agent] Creating local verification test runner...")
    test_runner_code = """import requests
import sys
import json

def run_test():
    try:
        url = "http://127.0.0.1:8000/app/weather"
        print(f"[Test Runner] Sending GET request to {url}...")
        response = requests.get(url, timeout=5)
        print(f"[Test Runner] Response Status Code: {response.status_code}")
        
        if response.status_code != 200:
            print(f"[Test Runner Failed] Status code is {response.status_code}")
            print(f"[Test Runner] Body: {response.text}")
            sys.exit(1)
            
        data = response.json()
        print(f"[Test Runner] Response Payload: {json.dumps(data, indent=2)}")
        
        if data.get("status") != "success":
            print("[Test Runner Failed] Payload 'status' is not 'success'")
            sys.exit(1)
            
        weather_data = data.get("data", {})
        # The values the mock server sends, so empty or swapped fields fail too
        expected = {"celsius": 22.5, "summary": "Sunny", "humidity_percent": 60}
        for key, value in expected.items():
            if key not in weather_data:
                print(f"[Test Runner Failed] Missing key '{key}' in weather data")
                sys.exit(1)
            if weather_data[key] != value:
                print(f"[Test Runner Failed] '{key}' is {weather_data[key]!r}, expected {value!r}")
                sys.exit(1)
                
        print("[Test Runner Success] All checks passed!")
        sys.exit(0)
    except Exception as e:
        print(f"[Test Runner Error] Exception occurred: {str(e)}")
        sys.exit(1)

if __name__ == "__main__":
    run_test()
"""
    test_runner_path = os.path.join(workspace_dir, "temp_test_runner.py")
    with open(test_runner_path, "w", encoding="utf-8") as f:
        f.write(test_runner_code)
        
    print(f"[Agent] Running verification test: python {test_runner_path}...")
    test_process = subprocess.run(
        [sys.executable, test_runner_path],
        capture_output=True,
        text=True
    )
    
    print("[Agent] Test stdout:")
    print(test_process.stdout)
    if test_process.stderr:
        print("[Agent] Test stderr:")
        print(test_process.stderr)
        
    test_success = (test_process.returncode == 0)
    
    # Do not leave a patch in place if it failed verification
    if not test_success:
        print("[Agent] Patch failed verification. Restoring the original code...")
        with open(integration_path, "w", encoding="utf-8") as f:
            f.write(original_code)
    
    # 7. Generate report
    report_data = {
        "timestamp": datetime.datetime.now().isoformat(),
        "error_detected": error_log,
        "file_patched": "app/integration.py",
        "patch_applied": test_success,
        "diff": diff_text,
        "test_result": "Success" if test_success else "Failure",
        "test_runner_output": test_process.stdout.strip()
    }
    
    print(f"[Agent] Writing patch report to '{report_path}'...")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, indent=4)
        
    # Clean up temp test runner
    try:
        os.remove(test_runner_path)
    except Exception:
        pass
        
    if test_success:
        print("[Agent] Patch remediation completed and verified successfully!")
        sys.exit(0)
    else:
        print("[Agent ERROR] Verification tests failed. The patch was not kept.")
        sys.exit(1)

if __name__ == "__main__":
    main()

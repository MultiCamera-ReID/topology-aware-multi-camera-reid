import sys
import subprocess
from pathlib import Path

def run_demo():
    app_path = Path(__file__).resolve().parent.parent.parent / "app" / "ui" / "streamlit_app.py"
    print(f"Starting Streamlit app at {app_path}")
    
    try:
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(app_path)], check=True)
    except KeyboardInterrupt:
        print("\nStreamlit server stopped.")
    except Exception as e:
        print(f"Failed to start Streamlit: {e}")

if __name__ == "__main__":
    run_demo()

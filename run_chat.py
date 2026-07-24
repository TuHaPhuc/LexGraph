"""
Run Legal Chat Application
==========================
Start the FastAPI backend server
"""

import os
import sys
import webbrowser
import threading
import time

def open_browser():
    """Open browser after server starts"""
    time.sleep(2)  # Wait for server to start
    webbrowser.open("http://localhost:8032")

if __name__ == "__main__":
    # Set environment
    os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    
    # Check if --no-browser flag is passed
    open_browser_flag = "--no-browser" not in sys.argv
    
    if open_browser_flag:
        # Open browser in background thread
        threading.Thread(target=open_browser, daemon=True).start()
    
    # Run server
    import uvicorn
    uvicorn.run(
        "app.api:app",
        host="0.0.0.0",
        port=8032,
        reload=False,  # Set to True for development
        log_level="info"
    )

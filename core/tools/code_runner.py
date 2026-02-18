"""Sandboxed Python code execution."""

import subprocess
import sys
import logging

log = logging.getLogger(__name__)

TIMEOUT = 30  # seconds


def run_python(code: str) -> dict:
    """Execute Python code in a subprocess and return output."""
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            cwd=None,
        )
        output = result.stdout.strip()
        error = result.stderr.strip()
        return {
            "output": output,
            "error": error if error else None,
            "success": result.returncode == 0,
            "return_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {
            "output": "",
            "error": f"Code execution timed out after {TIMEOUT} seconds",
            "success": False,
            "return_code": -1,
        }
    except Exception as e:
        return {
            "output": "",
            "error": str(e),
            "success": False,
            "return_code": -1,
        }

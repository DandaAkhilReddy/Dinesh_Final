"""
Pytest configuration for Nimble Challenge tests.

This file adds the server directory to the Python path so that
imports work correctly during testing.
"""

import sys
from pathlib import Path

# Add server directory to Python path
server_dir = Path(__file__).parent / "server"
sys.path.insert(0, str(server_dir))

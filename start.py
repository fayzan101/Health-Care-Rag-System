#!/usr/bin/env python3
"""
Healthcare RAG System Startup Script
This script helps you start the system with proper setup and error handling
"""

import os
import sys
import subprocess
import time
from pathlib import Path

def check_python_version():
    """Check if Python version is compatible"""
    if sys.version_info < (3, 8):
        print("❌ Python 3.8+ is required. Current version:", sys.version)
        return False
    print(f"✅ Python version: {sys.version}")
    return True

def check_virtual_environment():
    """Check if virtual environment is activated"""
    if hasattr(sys, 'real_prefix') or (hasattr(sys, 'base_prefix') and sys.base_prefix != sys.prefix):
        print("✅ Virtual environment is activated")
        return True
    else:
        print("⚠️  Virtual environment is not activated")
        print("   Consider activating it: source venv/bin/activate (Linux/Mac) or venv\\Scripts\\activate (Windows)")
        return False

def check_dependencies():
    """Check if required packages are installed"""
    required_packages = [
        'fastapi', 'uvicorn', 'sqlalchemy', 'pydantic', 
        'python-jose', 'passlib', 'python-multipart'
    ]
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package.replace('-', '_'))
        except ImportError:
            missing_packages.append(package)
    
    if missing_packages:
        print(f"❌ Missing packages: {', '.join(missing_packages)}")
        print("   Install them with: pip install -r requirements.txt")
        return False
    
    print("✅ All required packages are installed")
    return True

def check_environment_file():
    """Check if .env file exists"""
    env_file = Path('.env')
    if env_file.exists():
        print("✅ Environment file (.env) exists")
        return True
    else:
        print("⚠️  Environment file (.env) not found")
        print("   Copy env.example to .env and configure it")
        return False

def create_directories():
    """Create necessary directories"""
    directories = ['uploads', 'vector_store']
    for directory in directories:
        Path(directory).mkdir(exist_ok=True)
        print(f"✅ Directory '{directory}' ready")

def start_application():
    """Start the FastAPI application"""
    print("\n🚀 Starting Healthcare RAG System...")
    print("=" * 50)
    
    try:
        # Start the application
        subprocess.run([sys.executable, "main.py"], check=True)
    except KeyboardInterrupt:
        print("\n🛑 Application stopped by user")
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Failed to start application: {e}")
        return False
    except FileNotFoundError:
        print("\n❌ main.py not found. Make sure you're in the correct directory.")
        return False
    
    return True

def main():
    """Main startup function"""
    print("🏥 Healthcare RAG System Startup")
    print("=" * 40)
    
    # Check prerequisites
    if not check_python_version():
        sys.exit(1)
    
    if not check_virtual_environment():
        print("   Continuing anyway, but virtual environment is recommended...")
    
    if not check_dependencies():
        print("\n💡 To install dependencies:")
        print("   1. Activate virtual environment")
        print("   2. Run: pip install -r requirements.txt")
        sys.exit(1)
    
    if not check_environment_file():
        print("\n💡 To create environment file:")
        print("   1. Copy env.example to .env")
        print("   2. Edit .env with your configuration")
        print("   3. At minimum, set a secure SECRET_KEY")
        print("\n   Continuing with default configuration...")
    
    # Create directories
    create_directories()
    
    # Start application
    print("\n" + "=" * 50)
    print("🎯 Ready to start! The system will:")
    print("   - Create database tables automatically")
    print("   - Initialize vector store")
    print("   - Start FastAPI server on http://localhost:8000")
    print("   - Provide API docs at http://localhost:8000/docs")
    print("\n   Press Ctrl+C to stop the application")
    print("=" * 50)
    
    # Give user time to read
    time.sleep(2)
    
    start_application()

if __name__ == "__main__":
    main()


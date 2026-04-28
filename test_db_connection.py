"""
Quick test script to verify MySQL connection and initialize database
Run: python test_db_connection.py
"""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    print("⚠️  python-dotenv not installed. Installing dependencies...")

from database import DatabaseManager

print("\n" + "=" * 60)
print("Smart Helmet - MySQL Connection Test")
print("=" * 60 + "\n")

try:
    # Create database manager
    db = DatabaseManager()

    # Initialize database and create tables
    print("🔄 Initializing database...")
    db.initialize()

    print("\n✅ SUCCESS! MySQL connection established and database ready!\n")

    # Show database info
    print("📊 Database Information:")
    print(f"   Host: {db.config['host']}")
    print(f"   Port: {db.config['port']}")
    print(f"   User: {db.config['user']}")
    print(f"   Database: {db.config['database']}")
    print()

    # Close connection
    db.close()

except Exception as e:
    print(f"\n❌ ERROR: {e}\n")
    print("Troubleshooting tips:")
    print("1. Make sure MySQL is running")
    print("2. Check your password in .env file")
    print("3. Verify MySQL credentials: host=localhost, user=root")
    print()
    sys.exit(1)

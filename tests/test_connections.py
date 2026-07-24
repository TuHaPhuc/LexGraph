"""
Test Connections - Verify Gemini & ChromaDB
============================================
"""
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment
load_dotenv()

print("=" * 60)
print("TESTING CONNECTIONS")
print("=" * 60)

# ============================================================
# Test 1: Gemini API
# ============================================================
print("\n1. Testing Gemini API...")

gemini_api_key = os.getenv("GEMINI_API_KEY")
if not gemini_api_key:
    print("  ✗ GEMINI_API_KEY not found in .env")
    sys.exit(1)

print(f"  ✓ API Key found: {gemini_api_key[:20]}...")

try:
    import google.generativeai as genai
    
    genai.configure(api_key=gemini_api_key)
    
    # Test simple request
    model = genai.GenerativeModel('gemini-2.0-flash-exp')
    response = model.generate_content("Hello, respond with 'OK' if you're working.")
    
    print(f"  ✓ Gemini response: {response.text.strip()}")
    print("  ✓ Gemini API connection successful!")
    
except Exception as e:
    print(f"  ✗ Gemini API error: {e}")
    sys.exit(1)

# ============================================================
# Test 2: ChromaDB
# ============================================================
print("\n2. Testing ChromaDB Cloud...")

chroma_api_key = os.getenv("CHROMA_API_KEY")
chroma_tenant = os.getenv("CHROMA_TENANT")
chroma_database = os.getenv("CHROMA_DATABASE")

if not all([chroma_api_key, chroma_tenant, chroma_database]):
    print("  ✗ ChromaDB credentials incomplete")
    print(f"    API Key: {'✓' if chroma_api_key else '✗'}")
    print(f"    Tenant: {'✓' if chroma_tenant else '✗'}")
    print(f"    Database: {'✓' if chroma_database else '✗'}")
    sys.exit(1)

print(f"  ✓ API Key: {chroma_api_key[:20]}...")
print(f"  ✓ Tenant: {chroma_tenant}")
print(f"  ✓ Database: {chroma_database}")

try:
    import chromadb
    
    client = chromadb.CloudClient(
        api_key=chroma_api_key,
        tenant=chroma_tenant,
        database=chroma_database,
    )
    
    # List collections
    collections = client.list_collections()
    print(f"  ✓ Connected successfully!")
    print(f"  ✓ Existing collections: {len(collections)}")
    
    for col in collections[:3]:  # Show first 3
        print(f"    - {col.name}")
    
except Exception as e:
    print(f"  ✗ ChromaDB connection error: {e}")
    sys.exit(1)

# ============================================================
# Summary
# ============================================================
print("\n" + "=" * 60)
print("✓ ALL CONNECTIONS SUCCESSFUL")
print("=" * 60)
print("\nReady to proceed with extraction!")
print("Next step: python main.py --limit 1 --verbose")

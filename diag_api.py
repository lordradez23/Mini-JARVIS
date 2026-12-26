import os
from google import genai
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("GEMINI_API_KEY")
print(f"Testing Key: {key[:5]}...{key[-5:]}")

client = genai.Client(api_key=key)

try:
    print("Sending test message...")
    response = client.models.generate_content(
        model='gemini-2.0-flash', contents="Hello, act as JARVIS and say 'Systems Online'.")
    print(f"API Response: {response.text}")
except Exception as e:
    print(f"DIAGNOSTIC FAILED: {e}")

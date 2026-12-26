from google import genai
import os
from dotenv import load_dotenv

load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=api_key)

print("Listing available models...")
try:
    for m in client.models.list():
        if 'generateContent' in (m.supported_actions or []):
            print(m.name)
except Exception as e:
    print("Error listing models:", e)

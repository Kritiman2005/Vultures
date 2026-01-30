import google.generativeai as genai
import json 
import os 
from services.nlp.language_detector import detect_language

SYSTEM_PROMPT = """
You are an intent extractor for Indian business chat.
Return ONLY valid JSON.
Do not calculate totals.
Do not execute actions.
"""

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

def extract_intent(text: str) -> dict:
    try:
        lang = detect_language(text)

        model = genai.GenerativeModel(
          model_name="gemini-flash-lite-latest",
          generation_config={
                "response_mime_type": "application/json",
                "temperature": 0.1
            }
        )

        full_prompt = f"{SYSTEM_PROMPT}\n\nDetected language: {lang}\n\nUser message:{text}"
        response = model.generate_content(full_prompt)

        return json.loads(response.text)
    
    except json.JSONDecodeError as e:
        print(f"JSON parsing error: {e}")
        return {"error": "invalid_json", "raw_response": response.text}
    except Exception as e:
        print(f"Intent extraction error: {e}")
        return {"error": str(e)}  


import base64
import json
import config

try:
    from google import genai
except ImportError:
    genai = None


async def analyze_plant_photo(image_path: str, plant_name: str, species: str) -> dict:
    """Analyze a plant photo using Google Gemini's vision capabilities."""
    if not config.GEMINI_API_KEY:
        return {
            "health_score": None,
            "issues": [],
            "recommendations": ["Configure your GEMINI_API_KEY to enable plant analysis."],
            "overall_assessment": "API key not configured. Please add your Google Gemini API key in Settings or .env file.",
            "suggested_schedules": []
        }

    if not genai:
        return {
            "health_score": None,
            "issues": [],
            "recommendations": ["Install google-genai: pip3 install google-genai"],
            "overall_assessment": "Google GenAI library not installed.",
            "suggested_schedules": []
        }

    with open(image_path, "rb") as f:
        image_data = f.read()

    ext = image_path.rsplit(".", 1)[-1].lower()
    media_types = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}
    media_type = media_types.get(ext, "image/jpeg")

    species_info = f" ({species})" if species else ""
    prompt = f"""You are an expert botanist and plant health specialist. Analyze this photo of a plant named "{plant_name}"{species_info}.

Provide your analysis as a JSON object with exactly these fields:
- "health_score": integer from 1 (dying) to 10 (thriving)
- "issues": array of strings describing any problems you observe (empty array if none)
- "recommendations": array of specific actionable care recommendations
- "overall_assessment": 1-2 sentence summary of the plant's health
- "suggested_schedules": array of objects with "task_type" (one of: water, fertilize, prune, rotate, mist, repot, clean_leaves) and "interval_days" (integer) for recommended care routines

Return ONLY the JSON object, no markdown fences or other text."""

    client = genai.Client(api_key=config.GEMINI_API_KEY)
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=[
            genai.types.Part.from_bytes(data=image_data, mime_type=media_type),
            prompt,
        ],
    )

    response_text = response.text.strip()

    # Strip markdown fences if present
    if response_text.startswith("```"):
        lines = response_text.split("\n")
        lines = lines[1:]  # Remove opening fence
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        response_text = "\n".join(lines)

    try:
        result = json.loads(response_text)
        result.setdefault("health_score", None)
        result.setdefault("issues", [])
        result.setdefault("recommendations", [])
        result.setdefault("overall_assessment", "Analysis complete.")
        result.setdefault("suggested_schedules", [])
        return result
    except json.JSONDecodeError:
        return {
            "health_score": None,
            "issues": [],
            "recommendations": [],
            "overall_assessment": response_text,
            "suggested_schedules": []
        }

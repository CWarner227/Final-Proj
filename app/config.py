import os

DEFAULT_MODEL = "gemini-3.1-flash-lite"


def environment_config():
    return {
        "MONGO_URI": os.getenv("MONGO_URI", "mongodb://mongo:27017/taskpulse"),
        "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY", "").strip(),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        "AI_MODE": os.getenv("AI_MODE", "real").strip().lower(),
        "MAX_CONTENT_LENGTH": 768 * 1024,
        "MAX_FORM_PARTS": 4,
        "TRUSTED_HOSTS": ["localhost", "127.0.0.1"],
    }

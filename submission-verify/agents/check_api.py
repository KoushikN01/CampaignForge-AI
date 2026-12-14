
import os
import sys

from dotenv import load_dotenv
from google import genai

from config import ROOT_DIR


def check_api():

    env_path = ROOT_DIR / ".env"

    if not env_path.is_file():
        print("ERROR: .env file not found.")
        print("Expected location:", env_path)
        return False

    load_dotenv(env_path, override=True)

    api_key = os.getenv(
        "GEMINI_API_KEY", ""
    ).strip()

    if not api_key:
        print("ERROR: GEMINI_API_KEY is missing or empty.")
        return False

    if api_key == "YOUR_ACTUAL_API_KEY":
        print("ERROR: Replace the API key placeholder.")
        return False

    print("Environment configuration verified.")
    print("API key loaded successfully.")

    client = None

    try:

        client = genai.Client(
            api_key=api_key
        )

        print("Gemini client initialized.")
        print("Checking available models...\n")

        models = []

        for model in client.models.list():

            actions = model.supported_actions or []

            if "generateContent" in actions:

                models.append(model.name)

                print(model.name)

        if not models:

            print("ERROR: No generation models returned.")
            return False

        print("\nAPI connectivity verified.")
        print("Generation models:", len(models))

        return True

    except Exception as exc:

        message = str(exc).replace(
            api_key,
            "[REDACTED]"
        )

        print("API check failed.")
        print("Error type:", type(exc).__name__)
        print("Details:", message)

        return False

    finally:

        if client is not None:
            client.close()


if __name__ == "__main__":

    success = check_api()

    sys.exit(0 if success else 1)

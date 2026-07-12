import requests
import os
import uuid
from dotenv import load_dotenv
from ai.gemini import get_negative_prompt

load_dotenv()

STABILITY_API_KEY = os.getenv("STABILITY_API_KEY")

def generate_image(prompt):
    """Generate image using Stability AI with optimized settings for posters."""
    try:
        response = requests.post(
            "https://api.stability.ai/v2beta/stable-image/generate/core",
            headers={
                "authorization": f"Bearer {STABILITY_API_KEY}",
                "accept": "image/*"
            },
            files={"none": ""},
            data={
                "prompt": prompt,
                "negative_prompt": get_negative_prompt(),
                "output_format": "png",
                "aspect_ratio": "9:16",
            }
        )

        if response.status_code == 200:
            # Use a unique filename per request to avoid race conditions
            image_path = f"temp_image_{uuid.uuid4().hex}.png"
            with open(image_path, "wb") as f:
                f.write(response.content)
            return image_path
        else:
            print(f"Stability error: {response.status_code} {response.text}")
            return None

    except Exception as e:
        print(f"Image gen error: {e}")
        return None
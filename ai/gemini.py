from google import genai
from google.genai import types
from dotenv import load_dotenv
import os
import re
import json
import time
import requests

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def gemini_call(model, **kwargs):
    """Wrapper around client.models.generate_content with automatic retry on 429.
    Reads the retryDelay from the error response and waits exactly that long.
    Falls back to exponential backoff if no delay is specified."""
    MAX_RETRIES = 5
    delay = 5  # seconds, starting fallback

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return client.models.generate_content(model=model, **kwargs)
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                # Try to extract retryDelay from the error message
                import re as _re
                match = _re.search(r"retryDelay.*?(\d+)s", err_str)
                wait = int(match.group(1)) + 2 if match else delay
                if attempt < MAX_RETRIES:
                    print(f"[gemini] Rate limited. Waiting {wait}s then retrying (attempt {attempt}/{MAX_RETRIES})...")
                    time.sleep(wait)
                    delay = min(delay * 2, 60)  # exponential backoff cap at 60s
                else:
                    print(f"[gemini] Rate limit: max retries reached. Giving up.")
                    raise
            else:
                raise  # non-rate-limit errors bubble up immediately

# noise words to strip from prompts
NOISE_WORDS = [
    "please", "can you", "i want", "i need", "make me", "create me",
    "could you", "i would like", "generate me", "give me", "i'd like",
    "help me", "try to", "just", "actually", "basically", "really",
    "very much", "kind of", "sort of", "you know", "like a",
    "for me", "thanks", "thank you", "okay so",
]

def compress_prompt(prompt):
    """Remove noise from prompts to save storage and tokens."""
    if not prompt:
        return prompt
    
    if len(prompt) < 150:
        cleaned = prompt.lower()
        for word in NOISE_WORDS:
            cleaned = cleaned.replace(word, "")
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        return cleaned if cleaned else prompt
    
    try:
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            Compress this image request into a short, clear prompt (max 80 words).
            Keep ONLY the essential visual details. Remove all filler words.

            Original: "{prompt}"

            Return ONLY the compressed prompt. Nothing else.
            """
        )
        compressed = response.text.strip()
        return compressed if compressed else prompt
    except:
        cleaned = prompt.lower()
        for word in NOISE_WORDS:
            cleaned = cleaned.replace(word, "")
        return re.sub(r'\s+', ' ', cleaned).strip() or prompt


def analyze_prompt(prompt, accumulated_context="", existing_task=None):
    """Check if we have enough info to generate a poster.
    Returns dict with ready_to_generate, questions, and task details."""
    
    # very short or vague prompts — always ask questions
    vague_words = ["post", "poster", "image", "picture", "design", "create", "make", "generate", "something"]
    prompt_lower = prompt.lower().strip()
    word_count = len(prompt_lower.split())
    
    if word_count <= 3 or prompt_lower in vague_words:
        print(f"[analyze] Prompt too short/vague: '{prompt}' — asking questions")
        return {
            "ready_to_generate": False,
            "questions": [
                "What type of business is this for? (e.g. shoe shop, restaurant, clothing store)",
                "What is the purpose? (e.g. sale, grand opening, festival offer)"
            ],
            "reason": "Not enough detail",
            "business_name": None,
            "business_type": None,
            "purpose": None,
            "offer": None,
            "location": None,
            "theme": None
        }
    
    try:
        context_part = ""
        if accumulated_context:
            context_part = f"\n\nPrevious context gathered: {accumulated_context}"
            
        task_status = "None"
        if existing_task:
            task_status = json.dumps(existing_task)
        
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            You are an assistant that generates professional promotional posters
            for small businesses in India.

            Analyze the user's request and decide if you have enough details
            to generate a great poster.

            We need to know:
            - What is the business type? (shoe shop, restaurant, clothing etc)
            - What is the purpose of the poster? (sale, grand opening, festival offer etc)
            - Any specific offer or message? (30% off, buy 1 get 1 etc)
            - Any location or theme? (optional)
            - What is the business name? (optional, e.g. "Puma Store", "Gupta Sweets". Set to null if not mentioned or if user hasn't provided it yet)

            Already collected details: {task_status}{context_part}

            Rules for asking questions:
            1. If business_type, purpose, or offer is missing or unclear, ask for it.
            2. If business_name is missing (and not already in 'Already collected details' as a non-null/non-empty value, and the user hasn't explicitly declined it by saying "no", "none" or "skip"), ask: "What is your business or shop name? (Reply with the name, or type 'no' to skip)".
            3. If all required details (business_type, purpose, offer, and business_name decision) are present, set ready_to_generate to true and questions to empty list.

            User's request: "{prompt}"

            Reply ONLY in this JSON format (no markdown, no code blocks):
            {{
              "ready_to_generate": true or false,
              "questions": ["question 1", "question 2"],
              "reason": "why you need more info",
              "business_name": "detected business name (or 'none' if user declined, or null if not yet asked/provided)",
              "business_type": "detected business type or null",
              "purpose": "detected purpose or null",
              "offer": "detected offer or null",
              "location": "detected location or null",
              "theme": "detected theme or null"
            }}
            """
        )

        text = response.text.strip()
        print(f"[analyze] Raw Gemini response: {text[:200]}")
        
        # clean markdown code blocks if present
        text = text.replace("```json", "").replace("```", "").strip()
        
        # try to extract JSON if there's extra text around it
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            text = json_match.group()
        
        result = json.loads(text)
        print(f"[analyze] Parsed result: ready={result.get('ready_to_generate')}")
        return result
        
    except json.JSONDecodeError as e:
        print(f"[analyze] JSON parse error: {e}")
        # if JSON fails, ask questions as fallback for safety
        return {
            "ready_to_generate": False,
            "questions": [
                "What type of business is this for?",
                "What would you like the poster to say? (any offer or message)"
            ],
            "reason": "Could not parse response",
            "business_name": None,
            "business_type": None,
            "purpose": None,
            "offer": None,
            "location": None,
            "theme": None
        }
    except Exception as e:
        print(f"[analyze] Gemini error: {e}")
        return {
            "ready_to_generate": False,
            "questions": [
                "What type of business is this for?",
                "What would you like the poster to say? (any offer or message)"
            ],
            "reason": "API error",
            "business_name": None,
            "business_type": None,
            "purpose": None,
            "offer": None,
            "location": None,
            "theme": None
        }


def analyze_reference_image(image_path, extra_request=""):
    """Use Gemini Vision to analyze a reference poster image and extract task details.
    Returns a task dict compatible with the rest of the generation pipeline."""
    try:
        import PIL.Image
        img = PIL.Image.open(image_path)

        extra_part = ""
        if extra_request and extra_request.strip():
            extra_part = f"\n\nThe user also wants these specific changes/additions: \"{extra_request.strip()}\""

        response = gemini_call(
            model="gemini-2.5-flash",
            contents=[
                img,
                f"""You are an expert poster art director analyzing a reference promotional poster image.

Study this image carefully and extract the following details to recreate and IMPROVE it:

1. Business type (e.g. bakery, clothing store, restaurant, gym, cafe)
2. Purpose of the poster (e.g. sale, grand opening, festival offer, new arrival)
3. Offer or message shown (e.g. 30% off, Buy 1 Get 1, Free delivery)
4. Color scheme and visual theme (e.g. warm golden tones, vibrant neon, minimalist white)
5. Overall mood/style (e.g. luxury, playful, professional, festive, modern)
6. Any business name visible (if any)
7. Location or event (if any){extra_part}

Reply ONLY in this JSON format (no markdown, no code blocks):
{{
  "business_name": "name if visible or null",
  "business_type": "detected business type",
  "purpose": "detected purpose",
  "offer": "detected offer or message",
  "theme": "color scheme, mood, and style description",
  "location": "location or event if any or null",
  "style_notes": "key visual style elements to replicate and improve upon"
}}"""
            ]
        )

        text = response.text.strip()
        print(f"[ref_image] Gemini Vision response: {text[:300]}")

        text = text.replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            text = json_match.group()

        result = json.loads(text)

        # merge style_notes into theme for richer prompts
        if result.get("style_notes"):
            existing_theme = result.get("theme", "")
            result["theme"] = f"{existing_theme}. Style reference: {result['style_notes']}"

        print(f"[ref_image] Extracted task: {result}")
        return result

    except Exception as e:
        print(f"[ref_image] Error analyzing reference image: {e}")
        # fallback — treat extra_request as a normal prompt
        return {
            "business_name": None,
            "business_type": "general business",
            "purpose": extra_request or "promotional poster",
            "offer": None,
            "theme": "professional, modern, vibrant",
            "location": None
        }




def build_confirmation_message(task):
    """Build a confirmation message showing what we understood."""
    lines = ["Got it! Here's what I'm creating:\n"]
    
    lines.append("- Type: Promotional poster")
    
    if task.get("business_type"):
        lines.append(f"- Business: {task['business_type']}")
    
    if task.get("purpose"):
        lines.append(f"- Purpose: {task['purpose']}")
    
    if task.get("offer"):
        lines.append(f"- Offer: {task['offer']}")
    
    if task.get("location"):
        lines.append(f"- Location: {task['location']}")
    
    if task.get("theme"):
        lines.append(f"- Theme: {task['theme']}")
    
    lines.append("\nGenerating now...")
    
    return "\n".join(lines)


def build_image_prompt(task):
    """Build an optimized, highly-detailed image generation prompt using Gemini as an Art Director."""
    try:
        # Construct detailed context
        details = []
        if task.get("business_type"):
            details.append(f"Business Type: {task['business_type']}")
        if task.get("purpose"):
            details.append(f"Purpose: {task['purpose']}")
        if task.get("offer"):
            details.append(f"Offer/Message: {task['offer']}")
        if task.get("theme"):
            details.append(f"Theme: {task['theme']}")
        if task.get("location"):
            details.append(f"Location/Style: {task['location']}")
            
        details_str = ", ".join(details)
        
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            You are a professional art director and prompt engineer for state-of-the-art AI image generators.
            
            Convert these business details into a highly-detailed, professional image generation prompt for a premium commercial advertisement background poster.
            
            Business Details: {details_str}
            
            Instructions:
            1. Describe a beautiful, cohesive, and premium scene background relevant to the business type and purpose.
            2. Describe the composition (e.g. minimalist mockup, elegant arrangement on a wooden table, product showcase), lighting (e.g. soft studio lighting, dramatic backlight, warm sunrays), camera details (e.g. macro shot, shallow depth of field, sharp focus), and colors.
            3. The image must look professional, high-end, and fit for a commercial brand.
            4. Include a clean, uncluttered space (e.g. empty wall, smooth table, negative space) designed for text overlay.
            5. CRITICAL: The image itself MUST contain NO text, NO letters, NO words, NO signage, and NO logo.
            6. Style must be "commercial photography, clean, premium, high resolution, 8k".
            
            Return ONLY the final prompt text. No explanations, no quotes, no conversational filler.
            """
        )
        refined = response.text.strip()
        print(f"[ArtDirector] Refined prompt: {refined[:250]}...")
        return refined
    except Exception as e:
        print(f"Error building image prompt: {e}")
        # fallback to the old basic behavior if API fails
        parts = ["promotional poster background"]
        if task.get("business_type"): parts.append(task["business_type"])
        if task.get("purpose"): parts.append(task["purpose"])
        if task.get("theme"): parts.append(f"{task['theme']} theme")
        if task.get("location"): parts.append(f"{task['location']} style")
        return ", ".join(parts) + ", professional commercial photography, 8k, clean empty spaces for text overlay, no text, no words"


def get_negative_prompt():
    """Return the negative prompt for Stability AI."""
    return (
        "text, words, letters, watermark, signs, labels, typography, writing, "
        "blurry, low quality, distorted, ugly, bad anatomy, noise, grainy, oversaturated, "
        "cluttered background, chaotic composition, low-resolution, artifacts"
    )


def refine_prompt(user_prompt):
    """Refine a user prompt into a vivid image generation prompt."""
    compressed = compress_prompt(user_prompt)
    try:
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            Convert this into a detailed image generation prompt for a 
            professional business poster background.
            Make it vivid, specific and visually descriptive.
            Include: sharp focus, 8k, high resolution, vivid colors, perfect lighting.
            Add: no text, no words, no letters, no watermark, clean spaces for text overlay.
            Return ONLY the prompt, nothing else.

            User input: {compressed}
            """
        )
        return response.text.strip()
    except Exception as e:
        print(f"Gemini refine error: {e}")
        return compressed


def merge_prompt_with_feedback(original_prompt, feedback):
    """Merge original prompt with user feedback. Strictly preserves original subject."""
    try:
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            You are a prompt engineer for image generation.

            You will receive:
            - ORIGINAL TASK: The user's core goal (never change this)
            - USER FEEDBACK: What the user wants changed

            Rules:
            1. ALWAYS preserve the original task and subject
            2. Only modify what the user explicitly asked to change
            3. If user says "make it Lucknow based", add Lucknow 
               elements as BACKGROUND/THEME, never change the subject
            4. Output only the improved image generation prompt
            5. Keep quality tags: sharp focus, 8k, high resolution, vivid colors
            6. Keep: no text, no words, no letters, no watermark

            ORIGINAL TASK: "{original_prompt}"
            USER FEEDBACK: "{feedback}"

            Return ONLY the improved prompt. No explanations, no quotes.
            """
        )
        return response.text.strip()
    except Exception as e:
        print(f"Gemini merge error: {e}")
        return f"{original_prompt}. {feedback}"


def check_image_quality(image_url, original_prompt):
    """Check image quality using Gemini vision."""
    try:
        img_bytes = requests.get(image_url).content

        response = gemini_call(
            model="gemini-2.5-flash",
            contents=[
                types.Part.from_bytes(
                    data=img_bytes,
                    mime_type="image/png"
                ),
                f"""
                You are a quality checker for AI generated promotional poster backgrounds.
                Original prompt: "{original_prompt}"

                Evaluate this image on:
                1. Does it match the prompt accurately?
                2. Is the quality good enough for a professional poster?
                3. Are there any obvious errors, artifacts, or unwanted text?

                Respond ONLY in this exact format:
                APPROVED: yes or no
                SCORE: a number from 1 to 10
                ISSUES: list any problems or none
                IMPROVED_PROMPT: a better prompt fixing the issues or none
                """
            ]
        )

        response_text = response.text.strip()
        lines = response_text.split("\n")

        result = {}
        for line in lines:
            if ":" in line:
                key, value = line.split(":", 1)
                result[key.strip()] = value.strip()

        return {
            "approved": result.get("APPROVED", "no").lower() == "yes",
            "score": int(result.get("SCORE", 0)),
            "issues": result.get("ISSUES", "none"),
            "improved_prompt": result.get("IMPROVED_PROMPT", "none")
        }
    except Exception as e:
        print(f"Gemini check error: {e}")
        return {
            "approved": True,
            "score": 7,
            "issues": "none",
            "improved_prompt": "none"
        }


def generate_caption_and_hashtags(prompt, task=None):
    """Generate business-specific caption and hashtags using detailed task context."""
    try:
        # Construct detailed context for the caption generator
        business_details = ""
        if task:
            details = []
            if task.get("business_name") and task.get("business_name").lower() not in ["none", "null", "no", "skip"]:
                details.append(f"Business Name: {task['business_name']}")
            if task.get("business_type"):
                details.append(f"Business Type: {task['business_type']}")
            if task.get("offer"):
                details.append(f"Offer/Message: {task['offer']}")
            if task.get("purpose"):
                details.append(f"Purpose: {task['purpose']}")
            if task.get("location"):
                details.append(f"Location: {task['location']}")
            if task.get("theme"):
                details.append(f"Theme: {task['theme']}")
            business_details = "\n".join(details)
        else:
            business_details = f"Image description: {prompt}"

        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            You are an elite social media copywriter and marketing expert.
            
            Write an incredibly engaging, premium, and professional Instagram/Facebook caption and hashtags based on the business details below.
            
            Business Details:
            {business_details}

            Rules for Caption:
            1. Keep it highly engaging, professional, and matching the brand tone.
            2. Write like a premium human copywriter—not generic, boring AI templates.
            3. Highlight the offer/message and location (if provided) naturally.
            4. Include a strong Call to Action (CTA) (e.g. "Visit us today!", "Link in bio", or contact info placeholder).
            5. Use 2-3 relevant emojis positioned beautifully.
            6. Keep the caption concise (max 250 characters).
            
            Rules for Hashtags:
            1. Generate exactly 15 hashtags.
            2. Ensure they are highly relevant to the specific business type, location, and offer.
            3. Use a mix of industry-specific tags (e.g., #LucknowEats, #GourmetBakery) and general tags. Do not use generic tags like #ai #image #stable-diffusion.

            Return in this EXACT format (no extra text, no markdown):
            CAPTION: your caption here
            HASHTAGS: #tag1 #tag2 #tag3
            """
        )

        lines = response.text.strip().split("\n")
        caption = ""
        hashtags = ""

        for line in lines:
            if line.startswith("CAPTION:"):
                caption = line.replace("CAPTION:", "").strip()
            elif line.startswith("HASHTAGS:"):
                hashtags = line.replace("HASHTAGS:", "").strip()

        return caption, hashtags
    except Exception as e:
        print(f"Gemini caption error: {e}")
        return "Amazing post!", "#business #trending #instagood"


def classify_feedback(feedback):
    """Classify user feedback to check if it only requests text/overlay changes.
    Returns True if it's text-only (no image generation needed), False otherwise."""
    try:
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            Analyze the user feedback for a promotional poster and classify if they are ONLY asking to change/edit/remove/add text content (such as shop name, offer percentage, tagline, business name, or location text).
            
            If they ask for visual changes (e.g. colors, images, theme, background, layout, brightness, style, elements, graphics), it is NOT text-only.
            
            User feedback: "{feedback}"
            
            Reply ONLY in this JSON format (no markdown, no code blocks):
            {{
              "text_only": true or false,
              "reason": "explanation of classification"
            }}
            """
        )
        text = response.text.strip().replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            text = json_match.group()
        result = json.loads(text)
        return result.get("text_only", False)
    except Exception as e:
        print(f"Error classifying feedback: {e}")
        return False


def extract_text_changes(feedback, existing_task):
    """Extract updated text details (business name, offer, tagline/location) from user feedback
    by merging it with the existing task details."""
    try:
        task_str = json.dumps(existing_task)
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=f"""
            Given the existing poster details:
            {task_str}
            
            And the user feedback requesting text changes:
            "{feedback}"
            
            Extract the updated text fields. For fields that are NOT changed or mentioned, keep the existing value.
            If the user asks to remove a field (e.g., "remove shop name"), set that field to "none" or null.
            
            Return ONLY in this JSON format (no markdown, no code blocks):
            {{
              "business_name": "updated business name (or 'none' if user asked to remove it, or null/existing value)",
              "offer": "updated offer text",
              "location": "updated location/tagline text"
            }}
            """
        )
        text = response.text.strip().replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            text = json_match.group()
        result = json.loads(text)
        return result
    except Exception as e:
        print(f"Error extracting text changes: {e}")
        return {
            "business_name": existing_task.get("business_name"),
            "offer": existing_task.get("offer"),
            "location": existing_task.get("location")
        }


def analyze_overlay_layout(image_path):
    """Analyze the generated background image and decide the best text placement, style, and colors."""
    try:
        import PIL.Image
        img = PIL.Image.open(image_path)
        
        response = gemini_call(
            model="gemini-2.5-flash",
            contents=[
                img,
                """You are a professional graphic design art director.
                Analyze this poster background image and determine the best way to overlay promotional text (shop name, offer, tagline) so it looks premium and fits perfectly.
                
                Guidelines:
                1. Find the emptiest/least-busy area where text won't cover main subjects (like food, faces, products).
                2. Choose a text layout placement: "top", "bottom", or "middle".
                3. Choose a layout style:
                   - "card": text is inside a beautiful rounded semi-transparent dark container card (best if background is busy).
                   - "scrim": text is over a full-width gradient dark fade (best for clean top/bottom placements).
                   - "minimal": text stands freely with just shadow (best if background in that zone is already solid/dark).
                4. Select a matching 3-color theme:
                   - text_color: main text (hex code, usually #FFFFFF or #000000 depending on light/dark background)
                   - accent_color: highlight color for the offer text (hex code that matches a prominent color in the image, e.g., warm orange, golden yellow, soft pink)
                   - scrim_color: color of the background card/scrim (hex code, usually dark #121212 or light #F5F5F5)
                
                Reply ONLY in this JSON format (no markdown, no code blocks):
                {
                  "placement": "top" or "bottom" or "middle",
                  "layout_style": "card" or "scrim" or "minimal",
                  "text_color": "#ffffff",
                  "accent_color": "#ffd700",
                  "scrim_color": "#000000"
                }"""
            ]
        )
        
        text = response.text.strip().replace("```json", "").replace("```", "").strip()
        json_match = re.search(r'\{.*\}', text, re.DOTALL)
        if json_match:
            text = json_match.group()
            
        result = json.loads(text)
        print(f"[layout] Art director layout plan: {result}")
        return result
    except Exception as e:
        print(f"[layout] Error analyzing layout: {e}")
        return {
            "placement": "bottom",
            "layout_style": "scrim",
            "text_color": "#ffffff",
            "accent_color": "#ffd700",
            "scrim_color": "#000000"
        }

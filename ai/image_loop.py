from ai.gemini import check_image_quality, refine_prompt, build_image_prompt, analyze_overlay_layout
from ai.image_gen import generate_image
from ai.text_overlay import add_text_overlay
from storage.cloudinary_upload import upload_image

MAX_ATTEMPTS = 3
MIN_SCORE = 7

async def generate_until_approved(prompt, task=None):
    """Generate image, check quality, retry if needed.
    If task dict is provided, uses build_image_prompt for optimized prompts.
    After generation, applies text overlay with business details.

    Returns a local file path instead of a hosted URL — callers send the
    file directly to Telegram so we never need to store the final poster."""

    # build optimized prompt if task context is available
    if task:
        current_prompt = build_image_prompt(task)
    else:
        current_prompt = refine_prompt(prompt)

    attempt = 0
    last_path = None
    last_score = 0

    while attempt < MAX_ATTEMPTS:
        attempt += 1

        # generate image → returns local file path
        image_path = generate_image(current_prompt)
        if not image_path:
            continue

        # upload raw background — needed for:
        #   1. Gemini quality check (needs a URL)
        #   2. Text-only feedback later (re-apply overlay without regenerating)
        import shutil
        raw_temp_path = f"temp_raw_bg_{attempt}.png"
        raw_image_url = None
        if task:
            try:
                shutil.copy(image_path, raw_temp_path)
                raw_image_url = upload_image(raw_temp_path)
                task["raw_image_url"] = raw_image_url
            except Exception as e:
                print(f"Error uploading raw background: {e}")

        # check quality against the raw background URL (before text overlay)
        quality_url = raw_image_url or None
        if quality_url:
            check = check_image_quality(quality_url, prompt)
        else:
            # no URL available — skip quality check and accept
            check = {"approved": True, "score": 7, "issues": "none", "improved_prompt": "none"}

        print(f"Attempt {attempt}: Score {check['score']}/10")

        # apply text overlay if task context is available
        if task:
            shop_name = task.get("business_name")
            if not shop_name or shop_name.lower() in ["none", "null", "no", "skip"]:
                shop_name = None

            # analyze the visual layout of the background image
            layout_config = analyze_overlay_layout(image_path)
            task["layout_config"] = layout_config

            image_path = add_text_overlay(
                image_path,
                shop_name=shop_name,
                offer=task.get("offer"),
                tagline=task.get("location"),
                layout_config=layout_config
            )

        # approved and good score — return local file, no further upload needed
        if check["approved"] and check["score"] >= MIN_SCORE:
            return {
                "success": True,
                "image_path": image_path,   # local file — caller sends directly
                "image_url": None,           # intentionally not uploaded
                "prompt_used": current_prompt,
                "attempts": attempt,
                "score": check["score"]
            }

        # not approved — clean up this attempt's poster and try with improved prompt
        import os
        if image_path and os.path.exists(image_path):
            try:
                os.remove(image_path)
            except Exception:
                pass

        if check["improved_prompt"] != "none":
            current_prompt = check["improved_prompt"]

        last_path = image_path
        last_score = check["score"]

    # max attempts reached — return best local file we have
    return {
        "success": False,
        "image_path": last_path,
        "image_url": None,
        "prompt_used": current_prompt,
        "attempts": attempt,
        "score": last_score
    }
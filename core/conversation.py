from storage.database import (
    get_user_by_bot_token,
    get_user_by_telegram_id,
    save_telegram_id,
    get_session,
    update_session,
    deduct_post,
    save_post
)
from ai.gemini import (
    generate_caption_and_hashtags,
    merge_prompt_with_feedback,
    compress_prompt,
    analyze_prompt,
    analyze_reference_image,
    build_confirmation_message,
    build_image_prompt,
    classify_feedback,
    extract_text_changes
)
from ai.image_loop import generate_until_approved
from social.instagram import post_to_instagram
from social.facebook import post_to_facebook
from storage.cloudinary_upload import delete_image
import json
import os

# owner email — unlimited posts
OWNER_EMAIL = "125.mohd.ali.faridi@gmail.com"

# max rounds of clarifying questions
MAX_QUESTION_ROUNDS = 2


async def handle_start(bot_token, telegram_id):
    """Handle /start command — connect account via bot token."""
    user = get_user_by_bot_token(bot_token)

    if not user:
        return (
            "Invalid link. Please sign up at our website "
            "and use your correct bot token."
        )

    save_telegram_id(user["id"], telegram_id)

    update_session(
        telegram_id,
        user_id=user["id"],
        state="idle"
    )

    posts_remaining = user["posts_remaining"]
    is_owner = user.get("email") == OWNER_EMAIL

    if is_owner:
        return (
            f"Owner account connected successfully.\n\n"
            f"You have unlimited posts.\n\n"
            f"Send me a description of the poster you want to create."
        )

    return (
        f"Account connected successfully.\n\n"
        f"Posts remaining: {posts_remaining}\n\n"
        f"Send me a description of the poster you want to create."
    )


async def handle_message(telegram_id, message_text):
    """Main message router based on session state."""
    user = get_user_by_telegram_id(telegram_id)

    if not user:
        return {
            "type": "text",
            "content": (
                "Your account is not connected.\n\n"
                "Please sign up at our website and "
                "use your bot link to connect."
            )
        }

    session = get_session(telegram_id)
    state = session["state"] if session else "idle"

    # ── AWAITING IMAGE INTENT — user answering what they want with the image ──
    if state == "awaiting_image_intent":
        return await handle_image_intent(telegram_id, user, message_text, session)

    # ── AWAITING CLARIFICATION — user answering our questions ──
    if state == "awaiting_clarification":
        return await handle_clarification(telegram_id, user, message_text, session)

    # ── AWAITING FEEDBACK — user wants changes to image ──
    if state == "awaiting_feedback":
        return await handle_feedback(telegram_id, user, message_text, session)

    # ── AWAITING APPROVAL — user typed text instead of clicking button ──
    if state == "awaiting_approval":
        return await handle_feedback(telegram_id, user, message_text, session)

    # ── IDLE — NEW REQUEST ──
    is_owner = user.get("email") == OWNER_EMAIL
    if not is_owner and user["posts_remaining"] <= 0:
        return {
            "type": "text",
            "content": (
                "You have no posts remaining.\n\n"
                "Please visit our website to log in and buy more posts:\n"
                "https://postgenie-y75j.onrender.com/"
            )
        }

    # compress and analyze the prompt
    clean_prompt = compress_prompt(message_text)
    analysis = analyze_prompt(clean_prompt)

    if not analysis.get("ready_to_generate", True):
        # not enough info — ask questions (round 1)
        questions = analysis.get("questions", [])

        # save task context and state
        task_context = json.dumps({
            "business_name": analysis.get("business_name"),
            "business_type": analysis.get("business_type"),
            "purpose": analysis.get("purpose"),
            "offer": analysis.get("offer"),
            "location": analysis.get("location"),
            "theme": analysis.get("theme"),
        })

        update_session(
            telegram_id,
            user_id=user["id"],
            state="awaiting_clarification",
            last_prompt=clean_prompt,
            last_original_prompt=clean_prompt,
            last_task_context=task_context,
            clarification_round=1
        )

        question_text = format_questions(questions)

        return {
            "type": "text",
            "content": question_text
        }

    # enough info — build task and generate
    task = {
        "business_name": analysis.get("business_name"),
        "business_type": analysis.get("business_type"),
        "purpose": analysis.get("purpose"),
        "offer": analysis.get("offer"),
        "location": analysis.get("location"),
        "theme": analysis.get("theme"),
    }

    confirmation = build_confirmation_message(task)
    full_prompt = build_image_prompt(task)

    return await generate_with_confirmation(
        telegram_id, user, full_prompt, clean_prompt, task, confirmation
    )


async def handle_clarification(telegram_id, user, answer, session):
    """User answered our clarifying questions."""

    original = session.get("last_original_prompt") or session.get("last_prompt", "")
    current_round = session.get("clarification_round", 1)

    try:
        existing_context = json.loads(session.get("last_task_context", "{}"))
    except:
        existing_context = {}

    accumulated = f"{original}. {answer}"
    compressed = compress_prompt(accumulated)

    analysis = analyze_prompt(answer, accumulated_context=original, existing_task=existing_context)

    # Check if the user declined to provide a business name
    business_name_val = analysis.get("business_name")
    if answer.strip().lower() in ["no", "none", "skip", "no business name", "no name"]:
        business_name_val = "none"

    task = {
        "business_name": business_name_val or existing_context.get("business_name"),
        "business_type": analysis.get("business_type") or existing_context.get("business_type"),
        "purpose": analysis.get("purpose") or existing_context.get("purpose"),
        "offer": analysis.get("offer") or existing_context.get("offer"),
        "location": analysis.get("location") or existing_context.get("location"),
        "theme": analysis.get("theme") or existing_context.get("theme"),
    }

    if not analysis.get("ready_to_generate", True) and current_round < MAX_QUESTION_ROUNDS:
        questions = analysis.get("questions", [])

        task_context = json.dumps(task)

        update_session(
            telegram_id,
            user_id=user["id"],
            state="awaiting_clarification",
            last_prompt=compressed,
            last_task_context=task_context,
            clarification_round=current_round + 1
        )

        question_text = format_questions(questions)
        return {
            "type": "text",
            "content": question_text
        }

    confirmation = build_confirmation_message(task)
    full_prompt = build_image_prompt(task)
    original_prompt = session.get("last_original_prompt", compressed)

    return await generate_with_confirmation(
        telegram_id, user, full_prompt, original_prompt, task, confirmation
    )


async def handle_feedback(telegram_id, user, feedback, session):
    """User wants changes to the image — check if it is text-only, otherwise regenerate."""

    original_prompt = session.get("last_original_prompt") or session.get("last_prompt", "")

    try:
        task = json.loads(session.get("last_task_context", "{}"))
    except:
        task = {}

    # Check if the user is requesting a text-only change, AND we have the raw background image URL
    raw_image_url = task.get("raw_image_url")
    is_text_only = classify_feedback(feedback)

    if is_text_only and raw_image_url:
        print(f"[feedback] Text-only change detected for {telegram_id}. Skipping Stability AI.")
        
        # Extract new text values
        updated_text = extract_text_changes(feedback, task)
        
        # Merge updated text into task
        task["business_name"] = updated_text.get("business_name", task.get("business_name"))
        task["offer"] = updated_text.get("offer", task.get("offer"))
        task["location"] = updated_text.get("location", task.get("location"))

        # Download the raw background image
        import urllib.request
        from ai.text_overlay import add_text_overlay
        from storage.cloudinary_upload import upload_image
        
        local_raw_path = f"raw_bg_{telegram_id}.png"
        try:
            req = urllib.request.Request(raw_image_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req) as resp, open(local_raw_path, "wb") as f:
                f.write(resp.read())

            # Apply new text overlay and return the local file — no upload
            shop_name = task.get("business_name")
            if not shop_name or shop_name.lower() in ["none", "null", "no", "skip"]:
                shop_name = None

            layout_config = task.get("layout_config")
            new_image_path = add_text_overlay(
                local_raw_path,
                shop_name=shop_name,
                offer=task.get("offer"),
                tagline=task.get("location"),
                layout_config=layout_config
            )

            # Generate caption and hashtags
            caption, hashtags = generate_caption_and_hashtags(original_prompt, task=task)

            # Update session — store local path so telegram.py can send it
            update_session(
                telegram_id,
                user_id=user["id"],
                state="awaiting_approval",
                last_image_url=None,
                last_caption=caption,
                last_hashtags=hashtags,
                last_task_context=json.dumps(task)
            )

            return {
                "type": "image",
                "image_path": new_image_path,
                "image_url": None,
                "caption": caption,
                "hashtags": hashtags
            }
        except Exception as e:
            print(f"[feedback] Error during instant text update: {e}")
            if os.path.exists(local_raw_path):
                os.remove(local_raw_path)
            # fallback to full generation on failure

    # --- FALLBACK: FULL GENERATION FLOW ---
    merged_prompt = merge_prompt_with_feedback(original_prompt, feedback)

    update_session(
        telegram_id,
        user_id=user["id"],
        state="generating",
        last_prompt=merged_prompt
    )

    result = await generate_until_approved(merged_prompt, task=task if task else None)

    if not result["image_url"]:
        update_session(telegram_id, user_id=user["id"], state="awaiting_feedback")
        return {
            "type": "error",
            "content": "Something went wrong. Tell me what you want and I'll try again."
        }

    caption, hashtags = generate_caption_and_hashtags(merged_prompt, task=task)

    update_session(
        telegram_id,
        user_id=user["id"],
        state="awaiting_approval",
        last_image_url=result["image_url"],
        last_caption=caption,
        last_hashtags=hashtags,
        last_prompt=merged_prompt,
        last_task_context=json.dumps(task)
    )

    return {
        "type": "image",
        "image_url": result["image_url"],
        "caption": caption,
        "hashtags": hashtags
    }


async def generate_with_confirmation(telegram_id, user, full_prompt, original_prompt, task, confirmation):
    """Generate image and return both confirmation + image."""

    task_context = json.dumps(task)

    update_session(
        telegram_id,
        user_id=user["id"],
        state="generating",
        last_prompt=full_prompt,
        last_original_prompt=original_prompt,
        last_task_context=task_context
    )

    result = await generate_until_approved(full_prompt, task=task)

    if not result["image_path"]:
        update_session(telegram_id, user_id=user["id"], state="idle")
        return {
            "type": "error",
            "content": "Something went wrong generating your poster. Please try again."
        }

    caption, hashtags = generate_caption_and_hashtags(full_prompt, task=task)

    # Store session — image_path is NOT stored in DB (local file, sent immediately)
    update_session(
        telegram_id,
        user_id=user["id"],
        state="awaiting_approval",
        last_image_url=None,
        last_caption=caption,
        last_hashtags=hashtags,
        last_prompt=full_prompt,
        last_task_context=json.dumps(task)
    )

    return {
        "type": "image",
        "image_path": result["image_path"],
        "image_url": None,
        "caption": caption,
        "hashtags": hashtags,
        "confirmation": confirmation
    }


async def handle_callback(telegram_id, callback_data):
    """Handle button callbacks (satisfied/regenerate)."""
    user = get_user_by_telegram_id(telegram_id)
    session = get_session(telegram_id)

    if not user or not session:
        return "Something went wrong. Please try again."

    if callback_data == "post_yes":
        is_owner = user.get("email") == OWNER_EMAIL

        if not is_owner:
            deducted = deduct_post(user["id"])
            if not deducted:
                return (
                    "You have no posts remaining. Please visit our website to "
                    "log in and buy more posts:\n"
                    "https://postgenie-y75j.onrender.com/"
                )

        # Save post metadata (image_url is None — user already has the image in Telegram)
        save_post(
            user["id"],
            session["last_prompt"],
            None,   # image not stored — user has it in Telegram chat
            session["last_caption"],
            session["last_hashtags"],
            []  # Empty list as we are not posting to social platforms
        )

        # Delete the raw background from Supabase now that the user is satisfied
        try:
            task_ctx = json.loads(session.get("last_task_context") or "{}")
            raw_url = task_ctx.get("raw_image_url")
            if raw_url:
                delete_image(raw_url)
        except Exception as e:
            print(f"[cleanup] Could not delete raw background: {e}")

        update_session(telegram_id, user_id=user["id"], state="idle")

        updated_user = get_user_by_telegram_id(telegram_id)
        posts_left = "unlimited" if is_owner else (updated_user["posts_remaining"] if updated_user else 0)

        return (
            "Awesome! Glad you liked the poster.\n\n"
            f"1 credit has been deducted. Remaining credits: {posts_left}.\n\n"
            "Send a new description to generate another poster!"
        )

    return "Something went wrong. Please try again."


async def handle_image_reference(telegram_id, image_path, extra_request=""):
    """Handle when user sends a reference image.
    Instead of immediately generating, save the image and ask what they want."""
    user = get_user_by_telegram_id(telegram_id)

    if not user:
        return {
            "type": "text",
            "content": (
                "Your account is not connected.\n\n"
                "Please sign up at our website and "
                "use your bot link to connect."
            )
        }

    # check credits
    is_owner = user.get("email") == OWNER_EMAIL
    if not is_owner and user["posts_remaining"] <= 0:
        return {
            "type": "text",
            "content": (
                "You have no posts remaining.\n\n"
                "Please visit our website to log in and buy more posts:\n"
                "https://postgenie-y75j.onrender.com/"
            )
        }

    # Save ref image path inside task_context JSON — no new DB column needed
    task_context = json.dumps({
        "_ref_image_path": image_path,
        "_extra_request": extra_request or ""
    })

    update_session(
        telegram_id,
        user_id=user["id"],
        state="awaiting_image_intent",
        last_task_context=task_context,
        last_original_prompt=extra_request or ""
    )

    return {
        "type": "text",
        "content": (
            "Got your image! 📸 What would you like me to do with it?\n\n"
            "Tell me what you need, for example:\n"
            "- \"Create a poster in this style for my bakery\"\n"
            "- \"Use this as a reference and make a Diwali offer poster\"\n"
            "- \"Make a similar poster for my salon with 30% off\"\n"
            "- \"Create a promotional poster inspired by this image\"\n\n"
            "Just describe what you want and I'll get started!"
        )
    }


async def handle_image_intent(telegram_id, user, user_intent, session):
    """User told us what they want done with the reference image. Now generate."""

    # Read ref image path from task_context JSON
    try:
        ctx = json.loads(session.get("last_task_context") or "{}")
    except Exception:
        ctx = {}

    image_path = ctx.get("_ref_image_path", "")
    extra_request = ctx.get("_extra_request", "") or session.get("last_original_prompt", "")

    # Combine caption (if any) with the user's new intent message
    combined_request = f"{extra_request} {user_intent}".strip() if extra_request else user_intent

    # Analyze the reference image using Gemini Vision with the user's intent
    task = analyze_reference_image(image_path, combined_request)

    # Merge the user's intent into the task offer/theme if not already set
    if combined_request and not task.get("offer"):
        task["offer"] = combined_request

    confirmation = build_confirmation_message(task)
    full_prompt = build_image_prompt(task)
    original_prompt = combined_request or "reference image based poster"

    result = await generate_with_confirmation(
        telegram_id, user, full_prompt, original_prompt, task, confirmation
    )

    # Clean up the reference image now that generation is complete
    if image_path and os.path.exists(image_path):
        try:
            os.remove(image_path)
        except Exception:
            pass

    return result


def format_questions(questions):
    """Format questions nicely for Telegram."""
    if not questions:
        return "Could you tell me more about what you need?"

    lines = ["Just a couple of quick questions before I create your poster:\n"]

    for i, q in enumerate(questions[:2], 1):
        lines.append(f"{i}. {q}")

    lines.append("\n(This helps me make it perfect for you!)")

    return "\n".join(lines)
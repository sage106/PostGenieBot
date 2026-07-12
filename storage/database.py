from supabase import create_client
from dotenv import load_dotenv
import os

load_dotenv()

supabase = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_KEY")
)

def get_user_by_bot_token(bot_token):
    try:
        result = supabase.table("users")\
            .select("*")\
            .eq("bot_token", bot_token)\
            .single()\
            .execute()
        return result.data
    except:
        return None

def get_user_by_telegram_id(telegram_id):
    try:
        result = supabase.table("users")\
            .select("*")\
            .eq("telegram_id", str(telegram_id))\
            .single()\
            .execute()
        return result.data
    except:
        return None

def save_telegram_id(user_id, telegram_id):
    try:
        # Clear this telegram_id from any other user to prevent duplicates
        supabase.table("users")\
            .update({"telegram_id": None})\
            .eq("telegram_id", str(telegram_id))\
            .execute()
        
        # Link to new user
        supabase.table("users")\
            .update({"telegram_id": str(telegram_id)})\
            .eq("id", user_id)\
            .execute()
        return True
    except:
        return False

def get_user_by_whatsapp_id(whatsapp_id):
    try:
        result = supabase.table("users")\
            .select("*")\
            .eq("whatsapp_id", str(whatsapp_id))\
            .single()\
            .execute()
        return result.data
    except:
        return None

def save_whatsapp_id(user_id, whatsapp_id):
    try:
        # Clear this whatsapp_id from any other user to prevent duplicates
        supabase.table("users")\
            .update({"whatsapp_id": None})\
            .eq("whatsapp_id", str(whatsapp_id))\
            .execute()

        # Link to new user
        supabase.table("users")\
            .update({"whatsapp_id": str(whatsapp_id)})\
            .eq("id", user_id)\
            .execute()
        return True
    except:
        return False

def get_session(platform_user_id):
    try:
        result = supabase.table("sessions")\
            .select("*")\
            .eq("platform_user_id", str(platform_user_id))\
            .single()\
            .execute()
        return result.data
    except:
        return None

def update_session(platform_user_id, user_id=None, **kwargs):
    """Update or create a session. Accepts any column as keyword args."""
    try:
        existing = get_session(platform_user_id)
        if existing:
            supabase.table("sessions")\
                .update(kwargs)\
                .eq("platform_user_id", str(platform_user_id))\
                .execute()
        else:
            supabase.table("sessions")\
                .insert({
                    "platform": "telegram",
                    "platform_user_id": str(platform_user_id),
                    "user_id": user_id,
                    **kwargs
                })\
                .execute()
        return True
    except Exception as e:
        print(f"Session error: {e}")
        return False

def deduct_post(user_id):
    try:
        user = supabase.table("users")\
            .select("*")\
            .eq("id", user_id)\
            .single()\
            .execute().data

        if user["posts_remaining"] <= 0:
            return False

        supabase.table("users")\
            .update({
                "posts_used": user["posts_used"] + 1,
                "posts_remaining": user["posts_remaining"] - 1,
                "free_trial_used": True
            })\
            .eq("id", user_id)\
            .execute()
        return True
    except Exception as e:
        print(f"Deduct error: {e}")
        return False

def save_post(user_id, prompt, image_url, caption, hashtags, platforms):
    try:
        supabase.table("posts")\
            .insert({
                "user_id": user_id,
                "prompt": prompt,
                "image_url": image_url,
                "caption": caption,
                "hashtags": hashtags,
                "platforms_posted_to": platforms
            })\
            .execute()
        return True
    except Exception as e:
        print(f"Save post error: {e}")
        return False
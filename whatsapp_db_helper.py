import argparse
import sys
import os
import json

# Add current directory to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from storage.database import get_user_by_whatsapp_id, get_user_by_bot_token, save_whatsapp_id, deduct_post

OWNER_EMAIL = "125.mohd.ali.faridi@gmail.com"

def main():
    parser = argparse.ArgumentParser(description="WhatsApp Database Helper for PostGenie")
    parser.add_argument("--action", type=str, required=True, choices=["check_credits", "link_account", "deduct"])
    parser.add_argument("--whatsapp_id", type=str, required=True)
    parser.add_argument("--bot_token", type=str, default="")

    args = parser.parse_args()

    # Clean the whatsapp_id
    whatsapp_id = args.whatsapp_id.strip()

    if args.action == "check_credits":
        user = get_user_by_whatsapp_id(whatsapp_id)
        if not user:
            print(json.dumps({"success": True, "registered": False}))
            return

        is_owner = user.get("email") == OWNER_EMAIL
        posts_remaining = 999999 if is_owner else user.get("posts_remaining", 0)

        print(json.dumps({
            "success": True,
            "registered": True,
            "posts_remaining": posts_remaining,
            "is_owner": is_owner,
            "name": user.get("name", "")
        }))

    elif args.action == "link_account":
        token = args.bot_token.strip()
        # Handle start_ prefix
        if token.startswith("start_"):
            token = token.replace("start_", "")

        user = get_user_by_bot_token(token)
        if not user:
            print(json.dumps({"success": False, "error": "Invalid bot token. Please check your token on the website dashboard."}))
            return

        success = save_whatsapp_id(user["id"], whatsapp_id)
        if not success:
            print(json.dumps({"success": False, "error": "Failed to link WhatsApp account in database."}))
            return

        print(json.dumps({
            "success": True,
            "name": user.get("name", ""),
            "posts_remaining": user.get("posts_remaining", 0)
        }))

    elif args.action == "deduct":
        user = get_user_by_whatsapp_id(whatsapp_id)
        if not user:
            print(json.dumps({"success": False, "error": "User not registered."}))
            return

        is_owner = user.get("email") == OWNER_EMAIL
        if is_owner:
            print(json.dumps({"success": True, "posts_remaining": 999999, "is_owner": True}))
            return

        success = deduct_post(user["id"])
        if not success:
            print(json.dumps({
                "success": False,
                "error": "You have no posts remaining. Please visit our website to log in and buy more posts:\nhttps://postgenie-y75j.onrender.com/"
            }))
            return

        # Fetch updated user to get new count
        updated_user = get_user_by_whatsapp_id(whatsapp_id)
        posts_remaining = updated_user.get("posts_remaining", 0) if updated_user else 0

        print(json.dumps({
            "success": True,
            "posts_remaining": posts_remaining,
            "is_owner": False
        }))

if __name__ == "__main__":
    main()

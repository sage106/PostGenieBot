import requests

def post_to_facebook(page_id, token, image_url, caption):
    try:
        result = requests.post(
            f"https://graph.facebook.com/v19.0/{page_id}/photos",
            params={
                "url": image_url,
                "caption": caption,
                "access_token": token
            }
        ).json()

        if "error" in result:
            print(f"Facebook error: {result['error']}")
            return False

        return "id" in result

    except Exception as e:
        print(f"Facebook error: {e}")
        return False
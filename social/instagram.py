import requests

def post_to_instagram(account_id, token, image_url, caption):
    try:
        # step 1 - create container
        container = requests.post(
            f"https://graph.facebook.com/v19.0/{account_id}/media",
            params={
                "image_url": image_url,
                "caption": caption,
                "access_token": token
            }
        ).json()

        if "error" in container:
            print(f"Instagram container error: {container['error']}")
            return False

        # step 2 - publish
        result = requests.post(
            f"https://graph.facebook.com/v19.0/{account_id}/media_publish",
            params={
                "creation_id": container["id"],
                "access_token": token
            }
        ).json()

        return "id" in result

    except Exception as e:
        print(f"Instagram error: {e}")
        return False
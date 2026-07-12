from supabase import create_client
from dotenv import load_dotenv
import os

load_dotenv()

supabase = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_KEY")
)

def upload_image(image_path):
    """Upload image to Supabase Storage and return public URL"""
    try:
        import uuid
        
        # detect format
        ext = os.path.splitext(image_path)[1] or ".png"
        content_type = "image/png" if ext == ".png" else "image/jpeg"
        
        file_name = f"postcraft-ai/{uuid.uuid4().hex}{ext}"
        
        with open(image_path, "rb") as f:
            file_data = f.read()
        
        supabase.storage.from_("images").upload(
            path=file_name,
            file=file_data,
            file_options={"content-type": content_type}
        )
        
        public_url = supabase.storage.from_("images").get_public_url(file_name)
        
        # delete temp file after upload
        if os.path.exists(image_path):
            os.remove(image_path)
        
        return public_url
    except Exception as e:
        print(f"Supabase Storage error: {e}")
        return None


def delete_image(file_url):
    """Delete an image from Supabase Storage given its public URL.
    Safe to call — silently ignores errors if the file is already gone."""
    try:
        if not file_url:
            return False
        # Extract file path from the public URL
        # URL format: https://<project>.supabase.co/storage/v1/object/public/images/postcraft-ai/<filename>
        marker = "/storage/v1/object/public/images/"
        if marker in file_url:
            file_path = file_url.split(marker)[1]
            supabase.storage.from_("images").remove([file_path])
            print(f"[storage] Deleted raw background: {file_path}")
            return True
        return False
    except Exception as e:
        print(f"[storage] Delete error (non-fatal): {e}")
        return False
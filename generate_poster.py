import argparse
import json
import os
import sys
from dotenv import load_dotenv

# Add current directory to path so python can find local modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from ai.image_gen import generate_image
from ai.text_overlay import add_text_overlay
from ai.gemini import generate_caption_and_hashtags, build_image_prompt

def main():
    load_dotenv()
    
    parser = argparse.ArgumentParser(description="Generate promotional poster and copy")
    parser.add_argument("--business", type=str, required=True, help="Business name/type")
    parser.add_argument("--offer", type=str, required=True, help="Offer or main text")
    parser.add_argument("--tagline", type=str, default="", help="Tagline/location")
    parser.add_argument("--theme", type=str, default="", help="Poster background theme description")
    
    args = parser.parse_args()
    
    # Construct task dictionary matching the structure expected by build_image_prompt
    task = {
        "business_type": args.business,
        "purpose": "promotional advertisement",
        "offer": args.offer,
        "location": args.tagline,
        "theme": args.theme if args.theme else f"clean commercial design for {args.business}"
    }
    
    # 1. Build optimized prompt for Stability
    image_prompt = build_image_prompt(task)
    print(f"Generated prompt: {image_prompt}", file=sys.stderr)
    
    # 2. Generate background image
    base_image_path = generate_image(image_prompt)
    if not base_image_path:
        print(json.dumps({"success": False, "error": "Stability Image Generation failed."}))
        sys.exit(1)
        
    # 3. Apply text overlay
    final_image_path = add_text_overlay(
        base_image_path,
        shop_name=args.business.title() if args.business else None,
        offer=args.offer,
        tagline=args.tagline
    )
    
    # Rename final image to a consistent path
    output_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output_poster.png")
    if os.path.exists(final_image_path):
        if os.path.exists(output_path):
            os.remove(output_path)
        os.rename(final_image_path, output_path)
    else:
        output_path = base_image_path
        
    # Also save to current working directory (the agent's workspace) so OpenClaw has permissions to read it
    workspace_output_path = os.path.abspath("output_poster.png")
    if os.path.abspath(output_path) != os.path.abspath(workspace_output_path):
        import shutil
        try:
            shutil.copy2(output_path, workspace_output_path)
        except Exception as e:
            print(f"Warning: Could not copy poster to workspace: {e}", file=sys.stderr)
            workspace_output_path = output_path

    # 4. Generate caption and hashtags
    caption, hashtags = generate_caption_and_hashtags(image_prompt)
    
    # 5. Output JSON result for the agent to parse
    result = {
        "success": True,
        "image_path": workspace_output_path,
        "caption": caption,
        "hashtags": hashtags
    }
    print(json.dumps(result))

if __name__ == "__main__":
    main()

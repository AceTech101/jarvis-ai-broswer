"""Image generation via OpenAI DALL-E."""

import logging

log = logging.getLogger(__name__)


def generate_image(openai_client, prompt: str, size: str = "1024x1024") -> dict:
    """Generate an image using DALL-E 3 and return the URL."""
    try:
        response = openai_client.images.generate(
            model="dall-e-3",
            prompt=prompt,
            size=size,
            quality="standard",
            n=1,
        )
        url = response.data[0].url
        revised_prompt = response.data[0].revised_prompt
        return {
            "url": url,
            "revised_prompt": revised_prompt,
            "size": size,
        }
    except Exception as e:
        log.error("Image generation failed: %s", e)
        return {"error": f"Image generation failed: {str(e)}"}

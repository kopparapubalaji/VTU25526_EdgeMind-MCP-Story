import os
import re
from datetime import datetime
import httpx
from dotenv import load_dotenv
from fastmcp import FastMCP

# Load environment variables from a .env file if present
load_dotenv()

# Initialize the FastMCP server with the name "EdgeMind Story Writer"
mcp = FastMCP("EdgeMind Story Writer")

# Creative writing prompt configurations
SYSTEM_PROMPT = (
    "You are a professional, creative story writer. Your goal is to write a highly creative and engaging story "
    "based on the topic provided by the user.\n\n"
    "Follow these guidelines strictly:\n"
    "- The story must have a clear beginning, middle, and ending.\n"
    "- Develop interesting, believable characters and write descriptive scenes.\n"
    "- Create a compelling and creative plot, including an unexpected twist if it fits the story naturally.\n"
    "- Avoid unnecessary repetition and clichés.\n"
    "- Write naturally and ensure the narrative flow is engaging.\n"
    "- Aim for a length of approximately 800 to 1200 words, providing rich detail and pacing.\n"
    "- Return ONLY the story. Do not include any introductory remarks, notes, conversational filler, or wrap-up commentary."
)

def sanitize_filename(filename: str, topic: str) -> str:
    """
    Sanitizes the filename to prevent directory traversal attacks and ensure it has a .txt extension.
    If no filename is provided, generates one based on the topic or timestamp.
    """
    if not filename:
        # Generate a safe filename based on the topic (alphanumeric, hyphens, and underscores only)
        clean_topic = re.sub(r'[^a-zA-Z0-9_\-]+', '_', topic.lower()).strip('_')
        if clean_topic:
            # Truncate topic part to avoid exceeding file system limits
            filename = f"{clean_topic[:50]}.txt"
        else:
            # Fallback to timestamp if topic contains no safe characters
            filename = f"story_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    else:
        # Strip directories to prevent path traversal (e.g. "../../some_file.txt" becomes "some_file.txt")
        filename = os.path.basename(filename)
        # Keep only alphanumeric characters, underscores, hyphens, and dots
        filename = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', filename)
        # Force a .txt extension
        if not filename.lower().endswith(".txt"):
            filename = f"{filename}.txt"
        # Prevent hidden files or empty names
        filename = filename.lstrip('.')
        if not filename or filename == ".txt":
            filename = f"story_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            
    return filename

@mcp.tool()
def generate_story(topic: str, filename: str = "") -> str:
    """
    Generates a creative story about a topic using the local LM Studio model and saves it as a .txt file.

    Parameters:
    - topic: The creative writing prompt or theme for the story.
    - filename: Optional custom name for the saved text file (e.g. "my_story.txt").
    """
    # 1. Configuration Validation
    model_name = os.getenv("LM_STUDIO_MODEL")
    if not model_name:
        return (
            "Error: The environment variable 'LM_STUDIO_MODEL' is not set.\n"
            "Please configure the model name in your environment or .env file, for example:\n"
            "set LM_STUDIO_MODEL=<your-model-name>\n"
            "You can find the exact model identifier in the Local Server tab of LM Studio."
        )

    base_url = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1").rstrip("/")
    url = f"{base_url}/chat/completions"

    # 2. Directory Setup & Path Traversal Verification
    stories_dir = os.path.abspath("stories")
    try:
        os.makedirs(stories_dir, exist_ok=True)
    except Exception as e:
        return f"Error: Cannot create or access the 'stories' folder. (Details: {e})"

    try:
        safe_filename = sanitize_filename(filename, topic)
        target_path = os.path.abspath(os.path.join(stories_dir, safe_filename))
        
        # Verify that target_path is strictly inside the stories directory
        if not target_path.startswith(stories_dir + os.sep):
            return "Error: Invalid filename. Path traversal detected."
    except Exception as e:
        return f"Error: Failed to process the filename. (Details: {e})"

    # 3. Payload Construction for the local API
    user_prompt = f"Write a complete, original story about this topic:\n\n\"{topic}\""
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.8,
        "max_tokens": 2048  # High max_tokens limit to allow complete 800-1200 word stories
    }

    # 4. Communicating with LM Studio
    try:
        # Use a generous 90-second timeout since local generation on CPU/GPU can take time
        response = httpx.post(url, json=payload, timeout=90.0)
    except httpx.ConnectError:
        return (
            f"Error: Could not reach LM Studio at '{base_url}'.\n"
            "Please make sure LM Studio is running and its Local Server is started (port 1234 by default)."
        )
    except httpx.TimeoutException:
        return (
            "Error: The request to LM Studio timed out. "
            "Generating the story took longer than 90 seconds."
        )
    except Exception as e:
        return f"Error: Failed to communicate with LM Studio. (Details: {e})"

    # 5. Handle HTTP API Errors
    if response.status_code != 200:
        if response.status_code == 404:
            return (
                f"Error: Received a 404 error from LM Studio at '{url}'.\n"
                "Please verify that the base URL is correct."
            )
        try:
            api_err = response.json().get("error", {}).get("message", response.text)
        except Exception:
            api_err = response.text
        return (
            f"Error: LM Studio returned HTTP status {response.status_code}.\n"
            f"API Error Details: {api_err}"
        )

    # 6. Parse Response Content
    try:
        response_data = response.json()
        choices = response_data.get("choices", [])
        if not choices:
            return "Error: LM Studio returned an empty response structure with no choices."
        
        story_content = choices[0].get("message", {}).get("content", "").strip()
        if not story_content:
            return "Error: LM Studio generated an empty response content."
            
    except Exception as e:
        return f"Error: Failed to parse the response JSON from LM Studio. (Details: {e})"

    # 7. Write the Story File
    try:
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(story_content)
    except IOError as e:
        return f"Error: The stories folder cannot be written to. (Details: {e})"
    except Exception as e:
        return f"Error: An unexpected error occurred while saving the story file. (Details: {e})"

    # 8. Return Success Response
    relative_path = os.path.join("stories", safe_filename).replace(os.sep, "/")
    return (
        f"Story generated successfully by the local LM Studio model ('{model_name}') and saved to:\n"
        f"{relative_path}\n\n"
        f"Topic: {topic}\n"
        f"File Size: {len(story_content.encode('utf-8'))} bytes\n"
        f"Approximate Word Count: {len(story_content.split())} words."
    )

if __name__ == "__main__":
    # Start the MCP server using standard stdio transport
    mcp.run()

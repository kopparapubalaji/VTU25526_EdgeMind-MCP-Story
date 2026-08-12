import os
import unittest
from unittest.mock import patch, MagicMock
import httpx

# Import the functions we want to test from server.py
from server import sanitize_filename, generate_story

class TestEdgeMindStoryWriter(unittest.TestCase):
    
    def setUp(self):
        # Set up environment variables that server.py expects
        self.original_model = os.environ.get("LM_STUDIO_MODEL")
        self.original_url = os.environ.get("LM_STUDIO_BASE_URL")
        os.environ["LM_STUDIO_MODEL"] = "test-model-llama3"
        os.environ["LM_STUDIO_BASE_URL"] = "http://localhost:1234/v1"
        
        # Ensure stories directory exists
        self.stories_dir = os.path.abspath("stories")
        os.makedirs(self.stories_dir, exist_ok=True)
        self.test_files_created = []

    def tearDown(self):
        # Restore environment variables
        if self.original_model is not None:
            os.environ["LM_STUDIO_MODEL"] = self.original_model
        else:
            os.environ.pop("LM_STUDIO_MODEL", None)
            
        if self.original_url is not None:
            os.environ["LM_STUDIO_BASE_URL"] = self.original_url
        else:
            os.environ.pop("LM_STUDIO_BASE_URL", None)
            
        # Clean up any created test files
        for filepath in self.test_files_created:
            if os.path.exists(filepath):
                try:
                    os.remove(filepath)
                except Exception:
                    pass

    def test_sanitize_filename_default(self):
        # Test default filename generation from a simple topic
        filename = sanitize_filename("", "A mysterious journey through space!")
        self.assertEqual(filename, "a_mysterious_journey_through_space.txt")

    def test_sanitize_filename_invalid_chars(self):
        # Test fallback / sanitization of special characters in topic
        filename = sanitize_filename("", "!!!???")
        self.assertTrue(filename.startswith("story_"))
        self.assertTrue(filename.endswith(".txt"))

    def test_sanitize_filename_custom(self):
        # Test custom filename sanitization
        filename = sanitize_filename("my-custom-story", "Some Topic")
        self.assertEqual(filename, "my-custom-story.txt")
        
        # Test custom filename with extension
        filename = sanitize_filename("custom.txt", "Some Topic")
        self.assertEqual(filename, "custom.txt")

    def test_sanitize_filename_path_traversal(self):
        # Test path traversal protection - sanitize_filename returns basename
        filename = sanitize_filename("../../../malicious_file.txt", "Some Topic")
        self.assertEqual(filename, "malicious_file.txt")

    @patch("httpx.post")
    def test_generate_story_success(self, mock_post):
        # Setup mock response from LM Studio API
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": "Once upon a time, in a galaxy far away, a young developer wrote an MCP server for Antigravity..."
                    }
                }
            ]
        }
        mock_post.return_value = mock_response

        topic = "A coding assistant named Antigravity"
        custom_filename = "antigravity_story.txt"
        expected_path = os.path.abspath(os.path.join(self.stories_dir, custom_filename))
        self.test_files_created.append(expected_path)

        # Call generate_story
        result = generate_story(topic, custom_filename)

        # Assertions
        self.assertIn("Story generated successfully", result)
        self.assertIn("stories/antigravity_story.txt", result)
        
        # Verify file actually created and has the mock content
        self.assertTrue(os.path.exists(expected_path))
        with open(expected_path, "r", encoding="utf-8") as f:
            content = f.read()
        self.assertIn("Antigravity", content)
        self.assertIn("MCP server", content)

    @patch("httpx.post")
    def test_generate_story_api_error(self, mock_post):
        # Setup mock error response from LM Studio API
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Invalid model identifier specified"
        mock_response.json.return_value = {"error": {"message": "Invalid model identifier specified"}}
        mock_post.return_value = mock_response

        result = generate_story("Some topic", "failed_story.txt")
        self.assertIn("Error: LM Studio returned HTTP status 400", result)
        self.assertIn("Invalid model identifier specified", result)

    @patch("httpx.post")
    def test_generate_story_connection_error(self, mock_post):
        # Setup mock network connection error
        mock_post.side_effect = httpx.ConnectError("Connection refused")

        result = generate_story("Some topic", "conn_failed.txt")
        self.assertIn("Error: Could not reach LM Studio at", result)

if __name__ == "__main__":
    unittest.main()

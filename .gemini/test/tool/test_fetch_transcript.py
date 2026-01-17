import unittest
from unittest.mock import MagicMock, patch
import sys
import os

# Add the tool directory to path so we can import the module
sys.path.append(os.path.join(os.path.dirname(__file__), "../../../.gemini/tool"))

from fetch_youtube_transcript import fetch_transcript

class TestFetchYoutubeTranscript(unittest.TestCase):

    @patch('fetch_youtube_transcript.YouTubeTranscriptApi')
    def test_fetch_success(self, mock_api_class):
        # Setup mock
        mock_instance = MagicMock()
        mock_api_class.return_value = mock_instance
        
        # Mock the transcript data
        # Based on my debug, it returns an iterable of objects/dicts
        mock_entry1 = MagicMock()
        mock_entry1.text = "Hello world"
        mock_entry2 = MagicMock()
        mock_entry2.text = "This is a test"
        
        mock_instance.fetch.return_value = [mock_entry1, mock_entry2]
        
        # Test
        result = fetch_transcript("bie734")
        
        # Assertions
        self.assertIn("Hello world", result)
        self.assertIn("This is a test", result)
        mock_instance.fetch.assert_called_with("bie734")

    def test_video_id_extraction(self):
        # We can test the logic even without mocking if we trust the string splitting,
        # but to test the split logic specifically without calling API:
        
        with patch('fetch_youtube_transcript.YouTubeTranscriptApi') as mock_api:
            mock_instance = MagicMock()
            mock_api.return_value = mock_instance
            mock_instance.fetch.return_value = []
            
            fetch_transcript("https://www.youtube.com/watch?v=12345")
            mock_instance.fetch.assert_called_with("12345")
            
            fetch_transcript("https://youtu.be/abcde?t=1")
            mock_instance.fetch.assert_called_with("abcde")

if __name__ == '__main__':
    unittest.main()

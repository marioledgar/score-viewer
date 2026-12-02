import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from backend.config import SCORES_BASE_PATH
from backend.email_service import (
    get_public_email_settings,
    load_email_settings,
    parse_recipients,
    save_email_settings,
    send_pdf_email,
)
from backend.main import (
    EmailSettingsRequest,
    SendEmailPdfRequest,
    get_email_settings_endpoint,
    save_email_settings_endpoint,
    send_email_endpoint,
)


class TestEmailService(unittest.TestCase):
    def setUp(self):
        # Use a temporary settings file path for testing
        self.test_settings_file = SCORES_BASE_PATH / ".test_email_settings.json"
        self.patcher = patch("backend.email_service.EMAIL_SETTINGS_FILE", self.test_settings_file)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.test_settings_file.exists():
            self.test_settings_file.unlink()

    def test_parse_recipients(self):
        # Single recipient
        self.assertEqual(parse_recipients("user@example.com"), ["user@example.com"])
        # Multiple with commas
        self.assertEqual(
            parse_recipients("a@b.com, c@d.org"),
            ["a@b.com", "c@d.org"]
        )
        # Multiple with semicolons and whitespace
        self.assertEqual(
            parse_recipients("  musician1@orchestra.org ; musician2@gmail.com "),
            ["musician1@orchestra.org", "musician2@gmail.com"]
        )
        # Invalid email
        with self.assertRaises(ValueError):
            parse_recipients("not-an-email")
        # Empty string
        with self.assertRaises(ValueError):
            parse_recipients("   ")

    def test_save_and_load_settings(self):
        data = {
            "host": "smtp.example.com",
            "port": 587,
            "security": "tls",
            "from_email": "sender@example.com",
            "from_name": "Score Library",
            "username": "sender@example.com",
            "password": "secret_password_123",
        }
        pub = save_email_settings(data)
        self.assertTrue(pub["configured"])
        self.assertEqual(pub["host"], "smtp.example.com")
        self.assertEqual(pub["port"], 587)
        self.assertEqual(pub["security"], "tls")
        self.assertEqual(pub["from_email"], "sender@example.com")
        self.assertEqual(pub["from_name"], "Score Library")
        self.assertTrue(pub["has_password"])
        self.assertNotIn("password", pub)

        # Check full load
        full = load_email_settings()
        self.assertEqual(full["password"], "secret_password_123")

        # Update without changing password
        update = {
            "host": "smtp.example.com",
            "port": 465,
            "security": "ssl",
            "from_email": "sender@example.com",
            "from_name": "Score Library Updated",
            "username": "sender@example.com",
            "password": "",  # Empty implies keep existing
        }
        pub2 = save_email_settings(update)
        self.assertEqual(pub2["port"], 465)
        self.assertEqual(pub2["security"], "ssl")
        self.assertTrue(pub2["has_password"])
        self.assertEqual(load_email_settings()["password"], "secret_password_123")

        # Clear password explicitly
        clear_data = {
            "clear_password": True,
        }
        pub3 = save_email_settings(clear_data)
        self.assertFalse(pub3["has_password"])
        self.assertEqual(load_email_settings()["password"], "")

    def test_send_pdf_email_validation(self):
        # 1. Unconfigured SMTP
        with self.assertRaises(ValueError):
            send_pdf_email("to@example.com", "Subject", "Body", "any/file.pdf")

        # Configure SMTP
        save_email_settings({
            "host": "smtp.example.com",
            "from_email": "sender@example.com",
        })

        # 2. Path traversal
        with self.assertRaises(PermissionError):
            send_pdf_email("to@example.com", "Subject", "Body", "../../etc/passwd")

        # 3. Non-existent file
        with self.assertRaises(FileNotFoundError):
            send_pdf_email("to@example.com", "Subject", "Body", "NonExistent/File.pdf")

    @patch("smtplib.SMTP")
    def test_mock_send_pdf_email_success(self, mock_smtp_cls):
        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = mock_server

        save_email_settings({
            "host": "smtp.example.com",
            "port": 587,
            "security": "tls",
            "from_email": "sender@example.com",
            "from_name": "Score Viewer",
            "username": "user",
            "password": "pass",
        })

        # Find any existing PDF in Scores/
        pdf_files = list(SCORES_BASE_PATH.glob("**/*.pdf"))
        if not pdf_files:
            self.skipTest("No sample PDF files found in Scores directory")

        sample_pdf = pdf_files[0]
        rel_path = sample_pdf.relative_to(SCORES_BASE_PATH).as_posix()

        res = send_pdf_email(
            to="recipient@example.com",
            subject="Test Score Subject",
            message="Please enjoy the score",
            file_path=rel_path,
        )

        self.assertTrue(res["success"])
        self.assertIn("recipient@example.com", res["recipients"])
        # Verify server calls
        mock_server.starttls.assert_called_once()
        mock_server.login.assert_called_once_with("user", "pass")
        mock_server.send_message.assert_called_once()
        sent_msg = mock_server.send_message.call_args[0][0]
        self.assertIn("recipient@example.com", sent_msg["To"])
        self.assertEqual(sent_msg["Subject"], "Test Score Subject")
        attachments = list(sent_msg.iter_attachments())
        self.assertEqual(len(attachments), 1)
        self.assertEqual(attachments[0].get_filename(), sample_pdf.name)

    @patch("smtplib.SMTP")
    def test_mock_send_as_link_success(self, mock_smtp_cls):
        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = mock_server

        save_email_settings({
            "host": "smtp.example.com",
            "port": 587,
            "security": "tls",
            "from_email": "sender@example.com",
            "from_name": "Score Viewer",
        })

        pdf_files = list(SCORES_BASE_PATH.glob("**/*.pdf"))
        if not pdf_files:
            self.skipTest("No sample PDF files found in Scores directory")

        sample_pdf = pdf_files[0]
        rel_path = sample_pdf.relative_to(SCORES_BASE_PATH).as_posix()

        res = send_pdf_email(
            to="recipient@example.com",
            subject="Test Score Link",
            message="Here is your download",
            file_path=rel_path,
            send_as_link=True,
            server_base_url="http://192.168.1.50:8000",
        )

        self.assertTrue(res["success"])
        self.assertTrue(res["sent_as_link"])
        sent_msg = mock_server.send_message.call_args[0][0]
        # Should have NO attachments
        attachments = list(sent_msg.iter_attachments())
        self.assertEqual(len(attachments), 0)
        # Content should include the link
        body_content = sent_msg.get_content()
        self.assertIn("http://192.168.1.50:8000/api/files/", body_content)


class TestEmailEndpoints(unittest.TestCase):
    def setUp(self):
        self.test_settings_file = SCORES_BASE_PATH / ".test_api_email_settings.json"
        self.patcher = patch("backend.email_service.EMAIL_SETTINGS_FILE", self.test_settings_file)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        if self.test_settings_file.exists():
            self.test_settings_file.unlink()

    def test_settings_endpoints(self):
        # GET settings initial
        data = get_email_settings_endpoint()
        self.assertIn("configured", data)

        # POST settings
        req = EmailSettingsRequest(
            host="smtp.gmail.com",
            port=587,
            security="tls",
            from_email="musician@gmail.com",
            from_name="My Scores",
            username="musician@gmail.com",
            password="app_password_123",
        )
        res = save_email_settings_endpoint(req)
        self.assertTrue(res["configured"])
        self.assertTrue(res["has_password"])
        self.assertEqual(res["from_name"], "My Scores")

    @patch("smtplib.SMTP")
    def test_send_endpoint(self, mock_smtp_cls):
        mock_server = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = mock_server

        # Save settings
        save_email_settings_endpoint(EmailSettingsRequest(
            host="smtp.test.com",
            port=587,
            from_email="me@test.com",
        ))

        pdf_files = list(SCORES_BASE_PATH.glob("**/*.pdf"))
        if not pdf_files:
            self.skipTest("No sample PDF files found in Scores directory")

        sample_pdf = pdf_files[0]
        rel_path = sample_pdf.relative_to(SCORES_BASE_PATH).as_posix()

        mock_req = MagicMock()
        mock_req.base_url = "http://localhost:8000"

        res = send_email_endpoint(
            SendEmailPdfRequest(
                to="friend@example.com",
                subject="Here is the music",
                message="See attached",
                file_path=rel_path,
            ),
            mock_req,
        )
        self.assertTrue(res["success"])


if __name__ == "__main__":
    unittest.main()

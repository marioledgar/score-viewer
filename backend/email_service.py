import json
import os
import re
import smtplib
import socket
import ssl
import urllib.parse
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .config import EMAIL_SETTINGS_FILE, SCORES_BASE_PATH

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def load_email_settings() -> Dict[str, Any]:
    """Loads email settings from file, with fallbacks to environment variables."""
    settings = {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "security": os.getenv("SMTP_SECURITY", "tls").strip().lower(),
        "from_email": os.getenv("SMTP_FROM", "").strip(),
        "from_name": os.getenv("SMTP_FROM_NAME", "Score Viewer").strip(),
        "username": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
    }

    if EMAIL_SETTINGS_FILE.exists():
        try:
            with open(EMAIL_SETTINGS_FILE, "r", encoding="utf-8") as f:
                file_settings = json.load(f)
                if isinstance(file_settings, dict):
                    for k in ["host", "security", "from_email", "from_name", "username", "password"]:
                        if k in file_settings and file_settings[k] is not None:
                            settings[k] = str(file_settings[k]).strip() if k != "password" else str(file_settings[k])
                    if "port" in file_settings and file_settings["port"] is not None:
                        try:
                            settings["port"] = int(file_settings["port"])
                        except (ValueError, TypeError):
                            pass
        except Exception as e:
            print(f"Warning: Failed to load email settings from {EMAIL_SETTINGS_FILE}: {e}")

    # Validate security setting
    if settings["security"] not in ["tls", "ssl", "none"]:
        settings["security"] = "tls"

    return settings


def get_public_email_settings() -> Dict[str, Any]:
    """Returns safe email settings to display in the UI (no raw password)."""
    settings = load_email_settings()
    is_configured = bool(settings["host"] and settings["from_email"])
    return {
        "configured": is_configured,
        "host": settings["host"],
        "port": settings["port"],
        "security": settings["security"],
        "from_email": settings["from_email"],
        "from_name": settings["from_name"],
        "username": settings["username"],
        "has_password": bool(settings["password"]),
    }


def save_email_settings(new_settings: Dict[str, Any]) -> Dict[str, Any]:
    """Saves updated email settings to EMAIL_SETTINGS_FILE."""
    current = load_email_settings()

    host = str(new_settings.get("host", current["host"])).strip()
    try:
        port = int(new_settings.get("port", current["port"]))
        if not (1 <= port <= 65535):
            raise ValueError("Port must be between 1 and 65535")
    except (ValueError, TypeError):
        raise ValueError("Invalid port number")

    security = str(new_settings.get("security", current["security"])).strip().lower()
    if security not in ["tls", "ssl", "none"]:
        raise ValueError("Security must be 'tls', 'ssl', or 'none'")

    from_email = str(new_settings.get("from_email", current["from_email"])).strip()
    if from_email and not EMAIL_REGEX.match(from_email):
        raise ValueError(f"Invalid from_email address: {from_email}")

    from_name = str(new_settings.get("from_name", current["from_name"])).strip() or "Score Viewer"
    username = str(new_settings.get("username", current["username"])).strip()

    clear_password = bool(new_settings.get("clear_password", False))
    if clear_password:
        password = ""
    else:
        new_pw = new_settings.get("password")
        if new_pw is not None and str(new_pw) != "":
            password = str(new_pw)
        else:
            password = current.get("password", "")

    saved_data = {
        "host": host,
        "port": port,
        "security": security,
        "from_email": from_email,
        "from_name": from_name,
        "username": username,
        "password": password,
    }

    EMAIL_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(EMAIL_SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(saved_data, f, indent=2)

    # Restrict permissions on POSIX systems
    try:
        os.chmod(EMAIL_SETTINGS_FILE, 0o600)
    except OSError:
        pass

    return get_public_email_settings()


def test_smtp_connection(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Tests connection and authentication with the SMTP server."""
    settings = load_email_settings()
    if overrides:
        for k, v in overrides.items():
            if v is not None:
                if k == "password" and v == "":
                    # Keep existing password if not supplied
                    continue
                settings[k] = v

    host = settings.get("host", "").strip()
    if not host:
        raise ValueError("SMTP host is required")

    try:
        port = int(settings.get("port", 587))
    except (ValueError, TypeError):
        port = 587

    security = str(settings.get("security", "tls")).lower()
    username = settings.get("username", "").strip()
    password = settings.get("password", "")

    try:
        if security == "ssl":
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as server:
                if username and password:
                    server.login(username, password)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                if security == "tls":
                    context = ssl.create_default_context()
                    server.starttls(context=context)
                    server.ehlo()
                if username and password:
                    server.login(username, password)

        return {"success": True, "message": f"Successfully connected to SMTP server ({host}:{port})"}
    except smtplib.SMTPAuthenticationError as e:
        raise ValueError("SMTP Authentication failed: check username and password (or App Password).") from e
    except smtplib.SMTPConnectError as e:
        raise ValueError(f"Failed to connect to SMTP server at {host}:{port}.") from e
    except ssl.SSLError as e:
        raise ValueError(f"SSL/TLS handshake failed ({e}). Check your security setting and port.") from e
    except (socket.timeout, TimeoutError) as e:
        raise ValueError(f"Connection timed out while connecting to {host}:{port}.") from e
    except socket.gaierror as e:
        raise ValueError(f"Could not resolve host '{host}'. Check the hostname.") from e
    except Exception as e:
        raise ValueError(f"SMTP error: {e}") from e


def parse_recipients(to_value: Union[str, List[str]]) -> List[str]:
    """Splits and validates one or more email addresses."""
    if isinstance(to_value, str):
        # Split by comma or semicolon
        raw_items = re.split(r"[,;]+", to_value)
    elif isinstance(to_value, list):
        raw_items = to_value
    else:
        raise ValueError("Invalid recipient format")

    recipients = []
    for item in raw_items:
        clean = item.strip()
        if not clean:
            continue
        if not EMAIL_REGEX.match(clean):
            raise ValueError(f"Invalid email address: '{clean}'")
        recipients.append(clean)

    if not recipients:
        raise ValueError("At least one recipient email address is required")

    return recipients


def compress_pdf_for_email(pdf_path: Path, max_target_mb: float = 17.5) -> bytes:
    """
    Compresses a PDF score by optimizing scanned page resolutions to fit within email attachment limits.
    Maintains clean sheet music legibility at 120-130 DPI while reducing multi-megabyte scans.
    """
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf

    doc = pymupdf.open(str(pdf_path))
    clean_bytes = doc.tobytes(deflate=True, garbage=4, clean=True)
    if len(clean_bytes) / (1024 * 1024) <= max_target_mb:
        doc.close()
        return clean_bytes

    # Render pages at 130 DPI (clear and sharp for sheet music notation)
    new_doc = pymupdf.open()
    for page in doc:
        pix = page.get_pixmap(dpi=130)
        img_bytes = pix.tobytes("jpeg")
        img_doc = pymupdf.open("jpeg", img_bytes)
        pdf_page_bytes = img_doc.convert_to_pdf()
        new_doc.insert_pdf(pymupdf.open("pdf", pdf_page_bytes))

    out = new_doc.tobytes(deflate=True, garbage=4, clean=True)
    doc.close()
    new_doc.close()

    # If 130 DPI is still above target, retry at 110 DPI
    if len(out) / (1024 * 1024) > max_target_mb:
        doc2 = pymupdf.open(str(pdf_path))
        new_doc2 = pymupdf.open()
        for page in doc2:
            pix = page.get_pixmap(dpi=110)
            img_bytes = pix.tobytes("jpeg")
            img_doc = pymupdf.open("jpeg", img_bytes)
            pdf_page_bytes = img_doc.convert_to_pdf()
            new_doc2.insert_pdf(pymupdf.open("pdf", pdf_page_bytes))
        out = new_doc2.tobytes(deflate=True, garbage=4, clean=True)
        doc2.close()
        new_doc2.close()

    return out


def send_pdf_email(
    to: Union[str, List[str]],
    subject: str,
    message: str,
    file_path: str,
    settings_override: Optional[Dict[str, Any]] = None,
    send_as_link: bool = False,
    compress: bool = False,
    server_base_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Composes and dispatches an email with a PDF score attachment or download link."""
    settings = load_email_settings()
    if settings_override:
        settings.update(settings_override)

    host = settings.get("host", "").strip()
    from_email = settings.get("from_email", "").strip()
    if not host or not from_email:
        raise ValueError("SMTP is not configured. Please configure SMTP settings before sending emails.")

    recipients = parse_recipients(to)

    # Validate file path
    clean_path = file_path.lstrip("/\\")
    full_path = (SCORES_BASE_PATH / clean_path).resolve()

    if not full_path.is_relative_to(SCORES_BASE_PATH):
        raise PermissionError("Access denied: invalid file path")

    if not full_path.exists() or not full_path.is_file():
        raise FileNotFoundError(f"PDF file not found: {clean_path}")

    if full_path.suffix.lower() != ".pdf":
        raise ValueError("Only PDF files can be shared via email")

    file_size_bytes = full_path.stat().st_size
    file_size_mb = file_size_bytes / (1024 * 1024)

    # Compose email
    from_name = settings.get("from_name", "Score Viewer").strip()
    from_header = formataddr((from_name, from_email)) if from_name else from_email

    msg = EmailMessage()
    msg["From"] = from_header
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject.strip() if subject else f"Score: {full_path.stem}"

    if send_as_link:
        base_url = server_base_url.rstrip("/") if server_base_url else "http://localhost:8000"
        encoded_path = "/".join(urllib.parse.quote(seg) for seg in clean_path.split("/"))
        file_url = f"{base_url}/api/files/{encoded_path}"

        body_text = message.strip() if message else f"Here is the musical score: {full_path.name}"
        body_text += (
            f"\n\n---\n"
            f"Download Score ({file_size_mb:.1f} MB):\n"
            f"{file_url}\n\n"
            f"Sent from Score Viewer (Local Network Link)."
        )
        msg.set_content(body_text)
    else:
        # If file is larger than 18.0 MB or compression requested, optimize to fit under Gmail's 25 MB ceiling
        if file_size_mb > 18.0 or compress:
            try:
                pdf_bytes = compress_pdf_for_email(full_path, max_target_mb=17.5)
                compressed_mb = len(pdf_bytes) / (1024 * 1024)
                if compressed_mb > 19.0:
                    raise ValueError(
                        f"This PDF is {file_size_mb:.1f} MB (compressed: {compressed_mb:.1f} MB), which still exceeds Gmail's 25 MB limit. "
                        f"Please share via device (Google Drive / AirDrop) or send as a local network link."
                    )
            except Exception as e:
                if isinstance(e, ValueError):
                    raise
                # Fallback to raw bytes if compression fails
                with open(full_path, "rb") as f:
                    pdf_bytes = f.read()
        else:
            with open(full_path, "rb") as f:
                pdf_bytes = f.read()

        msg.set_content(
            message.strip()
            if message
            else f"Attached is the musical score: {full_path.name}\n\nSent from Score Viewer."
        )
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=full_path.name,
        )

    port = int(settings.get("port", 587))
    security = str(settings.get("security", "tls")).lower()
    username = settings.get("username", "").strip()
    password = settings.get("password", "")

    try:
        if security == "ssl":
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as server:
                if username and password:
                    server.login(username, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=20) as server:
                server.ehlo()
                if security == "tls":
                    context = ssl.create_default_context()
                    server.starttls(context=context)
                    server.ehlo()
                if username and password:
                    server.login(username, password)
                server.send_message(msg)

        recipients_str = ", ".join(recipients)
        return {
            "success": True,
            "message": f"Email successfully sent to {recipients_str}" + (" (as download link)" if send_as_link else ""),
            "filename": full_path.name,
            "recipients": recipients,
            "sent_as_link": send_as_link,
        }
    except smtplib.SMTPAuthenticationError as e:
        raise ValueError("SMTP Authentication failed: check username and password.") from e
    except smtplib.SMTPRecipientsRefused as e:
        raise ValueError(f"Recipients were refused by the mail server: {e}") from e
    except smtplib.SMTPResponseException as e:
        if e.smtp_code == 552:
            raise ValueError(
                f"Google rejected the email because the attachment exceeded its 25 MB message limit "
                f"(this PDF is {file_size_mb:.1f} MB, which expands past 25 MB with Base64 encoding). "
                f"Please select 'Send as score download link' or use device sharing."
            ) from e
        err_msg = e.smtp_error.decode("utf-8", errors="ignore") if isinstance(e.smtp_error, bytes) else str(e.smtp_error)
        raise ValueError(f"SMTP error ({e.smtp_code}): {err_msg}") from e
    except smtplib.SMTPConnectError as e:
        raise ValueError(f"Failed to connect to SMTP server at {host}:{port}.") from e
    except ssl.SSLError as e:
        raise ValueError(f"SSL/TLS error during send ({e}). Verify port and security.") from e
    except (socket.timeout, TimeoutError) as e:
        raise ValueError("Connection timed out while sending email.") from e
    except Exception as e:
        raise ValueError(f"Failed to send email: {e}") from e

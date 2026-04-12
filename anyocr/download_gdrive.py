"""
anyocr/download_gdrive.py

Downloads PDF files from a Google Drive folder using OAuth2.
Each PDF lands in input/{stem}/{stem}.pdf (one subfolder per document).

First run opens a browser for Google sign-in; token is saved to token.json
and reused automatically on subsequent runs.

Setup:
  1. Go to Google Cloud Console → APIs & Services → Credentials
  2. Create an OAuth 2.0 Client ID (Desktop app)
  3. Download credentials.json and place it in the project root

.env keys:
    GDRIVE_FOLDER_URL=https://drive.google.com/drive/folders/...
    GDRIVE_CREDENTIALS=credentials.json   (optional, default: credentials.json)
    GDRIVE_TOKEN=token.json               (optional, default: token.json)

Usage:
    python -m anyocr.download_gdrive
    python -m anyocr.download_gdrive <folder_url_or_id>
"""

import io
import logging
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

log = logging.getLogger(__name__)

ROOT = Path(__file__).parent.parent
INPUT_DIR = ROOT / "input"
MIME_PDF = "application/pdf"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


def extract_folder_id(url_or_id: str) -> str:
    match = re.search(r"/folders/([a-zA-Z0-9_-]+)", url_or_id)
    if match:
        return match.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]+", url_or_id):
        return url_or_id
    raise ValueError(f"Cannot extract folder ID from: {url_or_id!r}")


def get_credentials(credentials_path: Path, token_path: Path) -> Credentials:
    creds = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            log.info("Refreshing OAuth token ...")
            creds.refresh(Request())
        else:
            if not credentials_path.exists():
                raise FileNotFoundError(
                    f"credentials.json not found at {credentials_path}\n"
                    "Download it from Google Cloud Console → APIs & Services → "
                    "Credentials → OAuth 2.0 Client ID (Desktop app)"
                )
            log.info("Opening browser for Google sign-in ...")
            flow = InstalledAppFlow.from_client_secrets_file(
                str(credentials_path), SCOPES
            )
            creds = flow.run_local_server(port=0)

        token_path.write_text(creds.to_json(), encoding="utf-8")
        log.info("Token saved to %s", token_path)

    return creds


def build_service(creds: Credentials):
    return build("drive", "v3", credentials=creds)


def list_pdfs(service, folder_id: str) -> list[dict]:
    query = (
        f"'{folder_id}' in parents"
        f" and mimeType='{MIME_PDF}'"
        f" and trashed=false"
    )
    results: list[dict] = []
    page_token = None
    while True:
        resp = service.files().list(
            q=query,
            fields="nextPageToken, files(id, name, size)",
            pageSize=100,
            pageToken=page_token,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        results.extend(resp.get("files", []))
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return results


def download_file(service, file_id: str, dest: Path) -> None:
    request = service.files().get_media(fileId=file_id)
    with io.FileIO(dest, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()


def run(folder_url: str) -> tuple[int, int, int]:
    """Returns (downloaded, skipped, failed)."""
    load_dotenv()
    credentials_path = ROOT / os.getenv("GDRIVE_CREDENTIALS", "credentials.json")
    token_path = ROOT / os.getenv("GDRIVE_TOKEN", "token.json")

    folder_id = extract_folder_id(folder_url)
    INPUT_DIR.mkdir(exist_ok=True)
    log.info("Drive folder ID: %s", folder_id)

    creds = get_credentials(credentials_path, token_path)
    service = build_service(creds)

    try:
        files = list_pdfs(service, folder_id)
    except HttpError as e:
        raise RuntimeError(f"Drive API error listing folder: {e}") from e

    if not files:
        log.warning("No PDF files found in folder.")
        return 0, 0, 0

    log.info("Found %d PDF file(s) in Drive folder", len(files))

    downloaded = skipped = failed = 0
    for f in files:
        name: str = f["name"]
        stem = Path(name).stem
        doc_dir = INPUT_DIR / stem
        doc_dir.mkdir(exist_ok=True)
        dest = doc_dir / name
        size_kb = int(f.get("size", 0)) // 1024

        if dest.exists():
            log.info("[skip] %s (already exists)", name)
            skipped += 1
            continue

        log.info("[dl] %s (%d KB) ...", name, size_kb)
        try:
            download_file(service, f["id"], dest)
            log.info("[ok] %s", name)
            downloaded += 1
        except HttpError as e:
            log.error("[fail] %s: %s", name, e)
            failed += 1

    return downloaded, skipped, failed


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()

    if len(sys.argv) > 1:
        folder_url = sys.argv[1]
    else:
        folder_url = os.getenv("GDRIVE_FOLDER_URL", "").strip()

    if not folder_url:
        log.error(
            "No folder URL provided. "
            "Pass as argument or set GDRIVE_FOLDER_URL in .env"
        )
        sys.exit(1)

    downloaded, skipped, failed = run(folder_url)
    print(f"Downloaded: {downloaded}  Skipped: {skipped}  Failed: {failed}")
    print(f"PDFs are in: {INPUT_DIR}")


if __name__ == "__main__":
    main()

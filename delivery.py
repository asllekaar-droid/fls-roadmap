"""Delivery receipts shared by the primary send and its 15-minute watchdog."""
import hashlib
import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import zipfile
from functools import lru_cache


@lru_cache(maxsize=256)
def receipt_archive(url, token):
    # Cache only successful reads within this process; never cache failures.
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    with requests.Session() as session:
        session.mount('https://', HTTPAdapter(max_retries=Retry(
            total=3, backoff_factor=0.5, status_forcelist=[429,500,502,503,504],
            allowed_methods=['GET'], respect_retry_after_header=True)))
        response=session.get(url, headers={'Authorization': f'Bearer {token}',
                            'Accept': 'application/vnd.github+json'}, timeout=(15,60))
        response.raise_for_status()
        return response.content


CHANNEL_ID = -1003705572727
ARTIFACT_NAME = 'FLS-QT-Delivery-Receipts'


def fingerprint(path, caption):
    return hashlib.sha256(Path(path).read_bytes() + b'\0' + caption.encode('utf-8')).hexdigest()


def find_receipt(report, digest, expected_chat_id=CHANNEL_ID):
    import requests
    token = os.environ.get('GITHUB_TOKEN')
    repo = os.environ.get('GITHUB_REPOSITORY')
    if not token or not repo:
        raise SystemExit('Missing GitHub receipt lookup credentials; no duplicate send attempted.')
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json'}
    cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    try:
        response = requests.get(f'https://api.github.com/repos/{repo}/actions/artifacts',
                                headers=headers, params={'name': ARTIFACT_NAME, 'per_page': 100},
                                timeout=(15, 30))
        response.raise_for_status()
        for artifact in response.json()['artifacts']:
            if artifact.get('expired') or artifact['created_at'] < cutoff:
                continue
            archive = receipt_archive(artifact['archive_download_url'], token)
            with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                for name in bundle.namelist():
                    if name.endswith('.receipt.json'):
                        receipt = json.loads(bundle.read(name))
                        if (receipt.get('report') == report and receipt.get('digest') == digest
                                and receipt.get('chat_id') == expected_chat_id and receipt.get('message_id')):
                            return receipt
    except (requests.RequestException, ValueError, KeyError, zipfile.BadZipFile):
        raise SystemExit('Could not verify prior Telegram receipts; no unverified duplicate sent.') from None
    return None


def deliver(path, caption, send_photo, expected_chat_id=CHANNEL_ID, report_suffix=''):
    path = Path(path)
    report = path.stem + report_suffix
    digest = fingerprint(path, caption)
    receipt = find_receipt(report, digest, expected_chat_id)
    if receipt:
        print(f"Already delivered: {path.stem}; channel: {receipt['chat_id']}; message_id: {receipt['message_id']}")
    else:
        message = send_photo(path, caption)
        receipt = {'report': report, 'digest': digest, 'chat_id': message['chat_id'],
                   'message_id': message['message_id'], 'confirmed_at': datetime.now(timezone.utc).isoformat()}
        if receipt['chat_id'] != expected_chat_id or not receipt['message_id']:
            raise SystemExit('Delivery receipt has an invalid destination or message ID.')
    path.with_name(report + '.receipt.json').write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
    return receipt


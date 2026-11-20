"""Subscription renewal and callback processing for School Data Hub updates."""

import hmac
import logging
import re
import time
from urllib.parse import urlencode, urlsplit, urlunsplit

import requests

from app import MyLogFilter, app, socketio, top_log_handle
from app.application import staff, student

log = logging.getLogger(f"{top_log_handle}.{__name__}")
log.addFilter(MyLogFilter())

UPDATE_ATTEMPTS = 3
RECORD_TOPICS = {
    "student": (student.cron_student_load_from_sdh, re.compile(r"[0-9]+")),
    "staff": (staff.cron_staff_load_from_sdh, re.compile(r"[^,|$\s\x00-\x1f\x7f]+")),
}


def subscription_tag():
    return app.config.get("SDH_UPDATE_SUBSCRIPTION_TAG", "badge-registration")


def callback_token():
    api_key = app.config.get("SDH_GET_API_KEY")
    if not api_key:
        return ""
    namespace = f"{subscription_tag()}/sdh-update-callback"
    return hmac.digest(api_key.encode(), namespace.encode(), "sha256").hex()


def cron_renew_subscription(opaque=None, **kwargs):
    subscription_url = app.config.get("SDH_UPDATE_SUBSCRIBE_URL")
    callback_url = app.config.get("SDH_UPDATE_CALLBACK_URL")
    token = callback_token()
    if not subscription_url or not callback_url or not token:
        log.warning("SDH update subscription skipped because its URLs or API key are missing")
        return False

    parts = urlsplit(callback_url)
    query = dict(pair.split("=", 1) for pair in parts.query.split("&") if "=" in pair)
    query["sdh_token"] = token
    callback_uri = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    try:
        response = requests.post(subscription_url, headers={"x-api-key": app.config["SDH_GET_API_KEY"]},
                                 json={"tag": subscription_tag(), "uri": callback_uri}, timeout=60)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict) or not result.get("status"):
            raise RuntimeError("SDH rejected the subscription")
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        log.error("Could not renew SDH update subscription for %s: %s", subscription_tag(), exc)
        return False
    log.info("Renewed SDH update subscription for %s", subscription_tag())
    return True


def _identifiers(changes, operation, pattern):
    values = changes.get(operation, [])
    if not isinstance(values, list) or any(type(value) not in (str, int) or not pattern.fullmatch(str(value)) for value in values):
        raise ValueError("Ongeldige identificatie in SDH-melding")
    return {str(value) for value in values}


def notification_jobs(notification):
    if not isinstance(notification, dict) or notification.get("tag") != subscription_tag() or not isinstance(notification.get("entry"), dict):
        raise ValueError("Ongeldige SDH-melding")

    jobs = []
    for topic, (handler, pattern) in RECORD_TOPICS.items():
        changes = notification["entry"].get(topic, {})
        if not isinstance(changes, dict):
            raise ValueError(f"Ongeldige SDH-melding voor {topic}")
        updated_ids = _identifiers(changes, "update-new", pattern)
        deleted_ids = _identifiers(changes, "delete", pattern)
        identifiers = updated_ids | deleted_ids
        if identifiers:
            jobs.append((topic, handler, identifiers, deleted_ids))
    return jobs


def process_notification(jobs):
    with app.app_context():
        for topic, handler, identifiers, deleted_ids in jobs:
            for attempt in range(1, UPDATE_ATTEMPTS + 1):
                try:
                    handler(identifiers=identifiers, deleted_ids=deleted_ids)
                    break
                except Exception as exc:
                    if attempt == UPDATE_ATTEMPTS:
                        log.exception("SDH %s update failed after %s attempts: %s", topic, attempt, exc)
                    else:
                        log.warning("SDH %s update attempt %s failed: %s. Retrying.", topic, attempt, exc)
                        time.sleep(attempt * 5)


def enqueue_notification(jobs):
    socketio.start_background_task(process_notification, jobs)

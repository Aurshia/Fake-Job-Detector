import json
import os
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

load_dotenv()
API = os.getenv("JOBSHIELD_API_URL") or "http://127.0.0.1:8000"


class ApiError(Exception):
    pass


def options():
    return {
        "headers": {"X-API-Key": os.getenv("JOBSHIELD_API_KEY") or ""},
        "trust_env": False,
        "timeout": httpx.Timeout(360, connect=5),
    }


def local_api_url(path):
    try:
        target = urlsplit(API)
        if (target.scheme not in {"http", "https"} or target.hostname not in {"127.0.0.1", "localhost", "::1"}
                or target.username is not None or target.password is not None or target.query or target.fragment
                or target.path not in {"", "/"}):
            raise ValueError
    except ValueError as error:
        raise ApiError("Configure the JobShield API on this computer before connecting.") from error
    return API.rstrip("/") + path


def check(response):
    if response.is_error:
        try:
            detail = response.json().get("detail")
        except (ValueError, AttributeError):
            detail = None
        raise ApiError(detail if isinstance(detail, str) else "Check the input and try again.")


def request(method, path, **kwargs):
    try:
        response = httpx.request(method, local_api_url(path), **(options() | kwargs))
        check(response)
        return True if response.status_code == 204 else response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise ApiError("Could not reach the JobShield API. Check that the backend is running.") from error


def binary_request(method, path, **kwargs):
    try:
        response = httpx.request(method, local_api_url(path), **(options() | kwargs))
        check(response)
        return response.content, response.headers["content-type"]
    except httpx.HTTPError as error:
        raise ApiError("Could not reach the local service.") from error


def spoken_report(token):
    return binary_request("POST", "/api/report/audio", json={"token": token})[0]


def investigate(kind, data, on_progress):
    return streamed_report(f"/api/verify/{kind}", data, on_progress)


def streamed_report(path, data, on_progress):
    try:
        with httpx.stream("POST", local_api_url(path), params={"stream": "true"},
                          json=data, **options()) as response:
            if response.is_error:
                response.read()
                check(response)
            if "application/x-ndjson" not in response.headers.get("content-type", ""):
                response.read()
                return response.json()
            for line in response.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if "error" in event:
                    raise ApiError(event["error"])
                on_progress(event["stage"], event["state"])
                if "report" in event:
                    return event["report"]
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise ApiError("The connection to the verification service was interrupted.") from error
    raise ApiError("The verification service closed the connection before returning a report.")


def readiness():
    try:
        request("GET", "/api/health", timeout=2)
    except ApiError:
        return False, None
    try:
        return True, request("GET", "/api/models/status", timeout=7)
    except ApiError:
        return True, None

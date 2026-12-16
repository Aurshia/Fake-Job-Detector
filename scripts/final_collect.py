"""Collect and freeze public recruitment examples before running inference."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from backend import retrieval

ROOT = Path("data/evaluation/final")
BOARDS = ("wikimedia", "khanacademy", "codeforamerica", "mozilla", "gitlab", "cloudflare",
          "canonical", "duolingo", "discord", "grafanalabs", "datadog")
FOLLOWUP_BOARDS = ("stripe", "sentry", "nvidia", "openai", "asana", "reddit", "twilio", "elastic", "coinbase",
                   "airbnb", "checkr", "samsara", "mongodb", "okta", "notion", "wework")


def public_jobs(client, board):
    source = f"https://boards-api.greenhouse.io/v1/boards/{board}"
    info = client.get(source)
    info.raise_for_status()
    feed = client.get(source + "/jobs", params={"content": "true"})
    feed.raise_for_status()
    employer = info.json()["name"]
    for row in sorted(feed.json()["jobs"], key=lambda job: job["id"]):
        location = row.get("location", {}).get("name")
        raw = BeautifulSoup(row.get("content", ""), "html.parser").get_text(" ", strip=True)
        body = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
        # Dataset cards use limited excerpts. The public receipt gives the original source.
        if body and retrieval.audit_url(row.get("absolute_url")):
            yield (employer, row["title"], location, row["absolute_url"], raw, str(row["id"]), source + "/jobs")


def linked_jobs(index, path_pattern):
    final, _, (_, _, _, metadata) = retrieval.fetch_job_page(index)
    links = next(item["linked_pages"] for item in metadata if "linked_pages" in item)
    return list(dict.fromkeys(urljoin(final, href) for href, _ in links if isinstance(href, str)
                              and re.fullmatch(path_pattern, urlsplit(href).path)
                              and urlsplit(urljoin(final, href)).hostname == urlsplit(final).hostname))


def read_post(url, index, government):
    final, _, (heading, _, body, schema) = retrieval.fetch_job_page(url)
    if government:
        title, marker, _ = heading.rpartition(" - National Jobs Portal")
        match = re.search(rf"(?m)^{re.escape(title.strip())}\n([^\n]+)\nGovernment of Pakistan$", body)
        if not marker or not match or re.search(r"(?im)^expired on\b|\bjob has expired\b", body):
            return None
        detail = body.split("Job Description", 1)[-1]
        return match[1], title.strip(), None, final, detail, urlsplit(final).path.rsplit("/", 1)[-1], index
    posting = next((x for x in schema if retrieval.schema_type(x, "JobPosting")), {})
    company = posting.get("hiringOrganization") or {}
    if not isinstance(company, dict) or not company.get("name") or not posting.get("title"):
        return None
    description = BeautifulSoup(posting.get("description", ""), "html.parser").get_text(" ", strip=True)
    return company["name"], posting["title"], None, final, description, None, index


def add_post(rows, seen, group, post):
    employer, title, location, url, body, reference, provenance = post
    key = re.sub(r"\W+", " ", f"{employer} {title}".casefold()).strip()
    if key in seen or not body or not title:
        return False
    seen.add(key)
    excerpt = " ".join(retrieval.redact(" ".join(body.split())).split()[:24])
    with_url = len(rows) % 3 != 0
    fields = {"company_name": employer, "job_title": title}
    lines = [f"Company: {employer}", f"Job title: {title}"]
    if location and len(location) < 120:
        fields["location"] = location
        lines.append(f"Location: {location}")
    if reference:
        fields["job_id"] = reference
        lines.append(f"Job ID: {reference}")
    if excerpt:
        lines.append(f"Job description: {excerpt}")
    if with_url:
        lines.append(f"Application URL: {url}")
    fields["application_urls"] = [url] if with_url else []
    rows.append({"id": f"public-{len(rows) + 1:02}", "group": group,
                 "label": "uncertain" if group == "public_board" else "genuine",
                 "source_url": url, "source_index": provenance, "collected_at": retrieval.now(),
                 "evidence": {"publisher": employer, "title": title, "description_excerpt": excerpt,
                              "basis": "Publisher feed or visible recruitment page read before inference."},
                 "body": {"text": "\n".join(lines), "job_url": url if with_url else None,
                          "online_confirmed": True, "retrieve_public_source": True},
                 "expected": {"fields": fields, "indicators": None,
                              "matching_listed_vacancy": True, "recruiter_verified": False}})
    return True


def main():
    ROOT.mkdir(exist_ok=True)
    destination = ROOT / "public-holdout.json"
    if destination.exists():
        raise SystemExit(f"Holdout already frozen at {destination}")
    rows, seen, errors = [], set(), []
    for index, pattern, limit, group in (
        ("https://www.njp.gov.pk/jobs/search", r"/jobs/\d+", 10, "pakistan_government"),
        ("https://www.mustakbil.com/jobs/pakistan", r"/jobs/job/\d+", 5, "public_board"),
    ):
        try:
            links = linked_jobs(index, pattern)
        except (ValueError, OSError, httpx.HTTPError) as error:
            errors.append({"url": index, "error": type(error).__name__})
            continue
        counts = Counter()
        for url in links[:35]:
            try:
                post = read_post(url, index, group == "pakistan_government")
            except (ValueError, OSError, httpx.HTTPError) as error:
                errors.append({"url": url, "error": type(error).__name__})
                continue
            if post and counts[post[0]] < 3 and add_post(rows, seen, group, post):
                counts[post[0]] += 1
                if counts.total() >= limit:
                    break
    with httpx.Client(trust_env=False, timeout=12) as client:
        for board in BOARDS:
            hits = 0
            try:
                for post in public_jobs(client, board):
                    if add_post(rows, seen, "employer_ats_feed", post):
                        hits += 1
                    if hits == 2:
                        break
            except (httpx.HTTPError, ValueError, KeyError) as error:
                errors.append({"board": board, "error": type(error).__name__})
    destination.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    (ROOT / "collection-errors.json").write_text(json.dumps(errors, indent=2), encoding="utf8")
    print(f"Froze {len(rows)} unique public examples", Counter(row["group"] for row in rows), flush=True)


def ats_followup():
    ROOT.mkdir(exist_ok=True)
    destination = ROOT / "ats-followup-inputs.json"
    if destination.exists():
        raise SystemExit(f"Follow-up already frozen at {destination}")
    rows, seen, errors = [], set(), []
    with httpx.Client(trust_env=False, timeout=7) as client:
        for board in FOLLOWUP_BOARDS:
            try:
                for post in public_jobs(client, board):
                    if urlsplit(post[3]).hostname not in {"job-boards.greenhouse.io", "boards.greenhouse.io"}:
                        continue
                    if add_post(rows, seen, "visible_ats_followup", post):
                        case = rows[-1]
                        case["id"] = f"ats-followup-{len(rows)}"
                        if not case["body"]["job_url"]:
                            case["body"]["job_url"] = case["source_url"]
                            case["body"]["text"] += f'\nApplication URL: {case["source_url"]}'
                            case["expected"]["fields"]["application_urls"] = [case["source_url"]]
                        break
            except (httpx.HTTPError, ValueError, KeyError) as error:
                errors.append({"board": board, "error": type(error).__name__})
            if len(rows) == 6:
                break
    destination.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    (ROOT / "ats-followup-collection-errors.json").write_text(json.dumps(errors, indent=2), encoding="utf8")
    print(f"Froze {len(rows)} public ATS follow-up cases.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ats-followup", action="store_true")
    (ats_followup if parser.parse_args().ats_followup else main)()

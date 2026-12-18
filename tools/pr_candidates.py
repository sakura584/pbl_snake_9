"""Select explicitly nominated PRs and freeze their committed Duel code."""
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .champion import export_revision, git
from .snake_runner import ROOT


LABEL = "duel-candidate"


class PullRequests:
    def __init__(self, repository, token=None):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
            raise ValueError("Repository must be owner/repository.")
        self.repository = repository
        self.url = f"https://api.github.com/repos/{repository}/"
        self.headers = {"Accept": "application/vnd.github+json",
                        "User-Agent": "pbl-snake-tournament"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    def get(self, path, **query):
        url = self.url + path
        if query:
            url += "?" + urlencode(query)
        try:
            with urlopen(Request(url, headers=self.headers), timeout=30) as response:
                return json.load(response)
        except (HTTPError, URLError, TimeoutError) as error:
            raise RuntimeError(f"GitHub API {path}: {error}") from error

    def pages(self, path, **query):
        page = 1
        while True:
            items = self.get(path, per_page=100, page=page, **query)
            yield from items
            if len(items) < 100:
                return
            page += 1


def parse_pr_numbers(value):
    if not value.strip():
        return None
    fields = [part.strip() for part in value.split(",")]
    if any(not re.fullmatch(r"[1-9][0-9]*", part) for part in fields):
        raise ValueError("PR numbers must be positive integers separated by commas.")
    return sorted({int(part) for part in fields})


def describe_pr(pr):
    return dict(id=f"pr-{pr['number']}", name=f"PR #{pr['number']}",
                number=pr["number"], title=pr["title"], author=pr["user"]["login"],
                branch=pr["head"]["ref"], commit=pr["head"]["sha"],
                base_commit=pr["base"]["sha"])


def exclusion_reason(pr, repository):
    if pr["state"] != "open":
        return "PR is closed"
    if pr["base"]["ref"] != "main":
        return "base branch is not main"
    if pr["draft"]:
        return "draft PR"
    if LABEL not in {label["name"] for label in pr["labels"]}:
        return f"missing {LABEL} label"
    head_repo = pr["head"]["repo"]
    if not head_repo or head_repo["full_name"].casefold() != repository.casefold():
        return "head branch is not in the team repository"
    return None


def changed_strategy(files):
    return any(path.startswith("duel/") and path.endswith(".py")
               for file in files
               for path in (file["filename"], file.get("previous_filename", "")))


def select_candidates(api, requested, manifest):
    """Record both eligible and excluded PRs; explicit exclusions fail the run."""
    listed = {pr["number"]: pr for pr in api.pages("pulls", state="open")}
    numbers = sorted(set(listed) | set(requested or []))
    for number in numbers:
        if requested is not None and number not in requested:
            manifest["excluded"].append(dict(describe_pr(listed[number]), reason="not selected"))
            continue
        pr = listed.get(number)
        if pr is None:
            try:
                pr = api.get(f"pulls/{number}")
            except RuntimeError as error:
                manifest["errors"].append(f"PR #{number}: {error}")
                continue
        candidate = describe_pr(pr)
        reason = exclusion_reason(pr, api.repository)
        if reason is None:
            # The files endpoint has its own pagination and a 3000-file limit.
            # Check both ends of the request to detect PR updates during selection.
            try:
                before = api.get(f"pulls/{number}")
                files = list(api.pages(f"pulls/{number}/files"))
                after = api.get(f"pulls/{number}")
                if (describe_pr(before) != candidate or describe_pr(after) != candidate
                        or exclusion_reason(before, api.repository)
                        or exclusion_reason(after, api.repository)
                        or before["changed_files"] != len(files)
                        or after["changed_files"] != len(files)):
                    raise RuntimeError("PR changed during selection or its file list is incomplete")
            except RuntimeError as error:
                manifest["errors"].append(f"PR #{number}: {error}")
                manifest["excluded"].append(dict(candidate, reason=str(error)))
                continue
            if not changed_strategy(files):
                reason = "no Python changes under duel/"
        if reason:
            manifest["excluded"].append(dict(candidate, reason=reason))
            if requested is not None:
                manifest["errors"].append(f"PR #{number}: {reason}")
        else:
            manifest["participants"].append(candidate)


def freeze_candidate(candidate, sources, repository=ROOT):
    """Fetch a PR head or main and export only the selected duel package."""
    is_champion = candidate["id"] == "champion"
    ref = "main" if is_champion else f"refs/pull/{candidate['number']}/head"
    git(repository, "fetch", "--no-tags", "origin", ref)
    actual = git(repository, "rev-parse", "FETCH_HEAD^{commit}").decode().strip()
    if candidate.get("commit") and actual != candidate["commit"]:
        raise RuntimeError(f"{candidate['name']} changed after selection; run again.")
    candidate["commit"] = actual
    destination = Path(sources) / candidate["id"]
    candidate["files_sha256"] = export_revision(destination, actual, repository, duel_only=True)

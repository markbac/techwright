"""Signing in with GitHub, through the server's GitHub App, and what a user may do in a space's repository.

The App's client id and secret are the server's settings. Signing in is GitHub's web flow: the page sends
the browser to GitHub, GitHub sends it back with a code, and the server swaps the code for the user's token.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

AUTHORIZE = "https://github.com/login/oauth/authorize"
TOKEN = "https://github.com/login/oauth/access_token"
API = "https://api.github.com"
TIMEOUT = 20
REMOTE = re.compile(r"github\.com[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")


class GitHubError(Exception):
    """GitHub refused, or could not be reached."""


def _request(method: str, url: str, headers: dict, data: dict | None = None) -> tuple[int, dict]:
    body = urllib.parse.urlencode(data).encode() if data else None
    request = urllib.request.Request(url, data=body, headers={"Accept": "application/json", **headers}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (OSError, ValueError) as exc:
        raise GitHubError(f"GitHub could not be reached: {exc}") from exc


def _json(method: str, url: str, headers: dict, data: dict | None = None) -> tuple[int, object]:
    """A REST or GraphQL call with a JSON body."""
    body = json.dumps(data).encode() if data is not None else None
    request = urllib.request.Request(url, data=body, method=method,
                                     headers={"Accept": "application/vnd.github+json", "Content-Type": "application/json",
                                              **headers})  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}
    except (OSError, ValueError) as exc:
        raise GitHubError(f"GitHub could not be reached: {exc}") from exc


def _upload(url: str, headers: dict, data: bytes, content_type: str) -> tuple[int, object]:
    """A file sent as the body of a POST, as GitHub's release asset upload takes it."""
    request = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Accept": "application/vnd.github+json", "Content-Type": content_type,
                                              **headers})  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT * 6) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (OSError, ValueError) as exc:
        raise GitHubError(f"GitHub could not be reached: {exc}") from exc


@dataclass
class GitHubApp:
    client_id: str
    client_secret: str
    http: object = _request  # http(method, url, headers, data) -> (status, json); replaced in tests
    api: object = _json  # api(method, url, headers, data) -> (status, json), JSON bodies; replaced in tests
    upload: object = _upload  # upload(url, headers, bytes, content type) -> (status, json); replaced in tests
    app_id: str = ""  # the App's id and private key (PEM), for acting as the App itself: see installation_token
    private_key: str = ""

    def authorize_url(self, state: str, redirect_uri: str) -> str:
        query = {"client_id": self.client_id, "redirect_uri": redirect_uri, "state": state}
        return AUTHORIZE + "?" + urllib.parse.urlencode(query)

    def user_token(self, code: str, redirect_uri: str) -> dict:
        """The user's token for a sign-in's code: access, refresh, and expires (a time, or 0 for never)."""
        data = {"client_id": self.client_id, "client_secret": self.client_secret, "code": code,
                "redirect_uri": redirect_uri}  # fmt: skip
        return self._token(data, "GitHub did not accept the sign-in")

    def refresh(self, refresh_token: str) -> dict:
        """A new token for an expired one, as user_token gives."""
        data = {"client_id": self.client_id, "client_secret": self.client_secret, "grant_type": "refresh_token",
                "refresh_token": refresh_token}  # fmt: skip
        return self._token(data, "GitHub did not renew the token: sign in with GitHub again")

    def _token(self, data: dict, refused: str) -> dict:
        status, answer = self.http("POST", TOKEN, {}, data)
        if status != 200 or "access_token" not in answer:
            raise GitHubError(answer.get("error_description") or refused)
        expires = time.time() + int(answer["expires_in"]) if answer.get("expires_in") else 0
        return {"access": answer["access_token"], "refresh": answer.get("refresh_token", ""), "expires": expires}

    def profile(self, token: str) -> dict:
        """The user's id, login, name, and the noreply email their commits are authored with."""
        status, user = self.http("GET", API + "/user", _auth(token))
        if status != 200:
            raise GitHubError("GitHub did not say who signed in")
        return {"id": user["id"], "login": user["login"], "name": user.get("name") or user["login"],
                "email": f"{user['id']}+{user['login']}@users.noreply.github.com"}  # fmt: skip

    def can_push(self, token: str, owner: str, repo: str) -> bool:
        """Whether the user can push to the repository through the App. Not when the App is not installed on it."""
        status, data = self.http("GET", f"{API}/repos/{owner}/{repo}", _auth(token))
        return status == 200 and bool(data.get("permissions", {}).get("push"))

    # --- pull requests: review and approval ----------------------------------------------------------

    def _call(self, token: str, method: str, path: str, data: dict | None = None, ok=(200, 201)) -> object:
        status, answer = self.api(method, API + path, _auth(token), data)
        if status not in ok:
            message = answer.get("message") if isinstance(answer, dict) else ""
            raise GitHubError(f"GitHub refused {method} {path}: {status} {message}".strip())
        return answer

    def find_pull(self, token: str, owner: str, repo: str, head: str) -> dict | None:
        """The open pull request of a branch, or None."""
        query = urllib.parse.urlencode({"head": f"{owner}:{head}", "state": "open"})
        found = self._call(token, "GET", f"/repos/{owner}/{repo}/pulls?{query}")
        return _pull(found[0]) if found else None

    def open_pull(self, token: str, owner: str, repo: str, head: str, base: str, title: str, body: str) -> dict:
        """The pull request of a branch: the open one, else a new one."""
        found = self.find_pull(token, owner, repo, head)
        if found:
            return found
        made = self._call(token, "POST", f"/repos/{owner}/{repo}/pulls",
                          {"title": title, "head": head, "base": base, "body": body})  # fmt: skip
        return _pull(made)

    def pull_comments(self, token: str, owner: str, repo: str, number: int) -> list[dict]:
        """The review comments of a pull request, each with whether its thread is resolved."""
        found = self._call(token, "GET", f"/repos/{owner}/{repo}/pulls/{number}/comments?per_page=100")
        resolved = self._resolved(token, owner, repo, number)
        return [{"id": c["id"], "path": c.get("path"), "line": c.get("line") or c.get("original_line"),
                 "text": c.get("body", ""), "author": (c.get("user") or {}).get("login", ""),
                 "time": c.get("created_at", ""), "reply_to": c.get("in_reply_to_id"),
                 "resolved": resolved.get(c["id"], (None, False))[1]} for c in found]  # fmt: skip

    def _threads(self, token: str, owner: str, repo: str, number: int) -> list[dict]:
        query = """query($owner:String!,$repo:String!,$number:Int!){repository(owner:$owner,name:$repo){
          pullRequest(number:$number){reviewThreads(first:100){nodes{id isResolved
          comments(first:100){nodes{databaseId}}}}}}}"""
        answer = self._call(token, "POST", "/graphql",
                            {"query": query, "variables": {"owner": owner, "repo": repo, "number": number}})  # fmt: skip
        try:
            return answer["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
        except (KeyError, TypeError):
            return []

    def _resolved(self, token: str, owner: str, repo: str, number: int) -> dict[int, tuple[str, bool]]:
        """Comment id: (its thread's id, whether the thread is resolved)."""
        found = {}
        for thread in self._threads(token, owner, repo, number):
            for comment in thread["comments"]["nodes"]:
                found[comment["databaseId"]] = (thread["id"], thread["isResolved"])
        return found

    def add_pull_comment(self, token: str, owner: str, repo: str, number: int, commit: str, path: str,
                         line: int | None, text: str) -> int:  # fmt: skip
        """A review comment on a line of a file, or on the whole file where the line is not in the pull's diff."""
        url = f"/repos/{owner}/{repo}/pulls/{number}/comments"
        if line:
            status, answer = self.api("POST", API + url, _auth(token),
                                      {"body": text, "commit_id": commit, "path": path, "line": line, "side": "RIGHT"})  # fmt: skip
            if status == 201:
                return answer["id"]
        made = self._call(token, "POST", url, {"body": text, "commit_id": commit, "path": path, "subject_type": "file"})
        return made["id"]

    def reply_pull_comment(self, token: str, owner: str, repo: str, number: int, comment: int, text: str) -> int:
        made = self._call(token, "POST", f"/repos/{owner}/{repo}/pulls/{number}/comments/{comment}/replies",
                          {"body": text})  # fmt: skip
        return made["id"]

    def resolve_thread(
        self, token: str, owner: str, repo: str, number: int, comment: int, resolved: bool = True
    ) -> None:
        thread = self._resolved(token, owner, repo, number).get(comment)
        if thread is None:
            raise GitHubError(f"No review thread holds comment {comment}")
        name = "resolveReviewThread" if resolved else "unresolveReviewThread"
        self._call(token, "POST", "/graphql",
                   {"query": f"mutation($id:ID!){{{name}(input:{{threadId:$id}}){{thread{{id}}}}}}",
                    "variables": {"id": thread[0]}})  # fmt: skip

    def comment_on_pull(self, token: str, owner: str, repo: str, number: int, text: str) -> None:
        """A comment on the pull request's conversation, such as the record of an approval."""
        self._call(token, "POST", f"/repos/{owner}/{repo}/issues/{number}/comments", {"body": text})

    def merge_pull(self, token: str, owner: str, repo: str, number: int, title: str) -> str:
        """Squash-merge the pull request; the merge commit's hash."""
        done = self._call(token, "PUT", f"/repos/{owner}/{repo}/pulls/{number}/merge",
                          {"merge_method": "squash", "commit_title": title})  # fmt: skip
        return done.get("sha", "")

    # --- releases ---------------------------------------------------------------------------------------

    def create_release(self, token: str, owner: str, repo: str, tag: str, name: str, body: str,
                       latest: bool = True) -> dict:  # fmt: skip
        """A GitHub Release for a tag that is pushed already. ``latest=False`` keeps the repository's latest
        release as it is, as a document's release in a source repository must."""
        made = self._call(token, "POST", f"/repos/{owner}/{repo}/releases",
                          {"tag_name": tag, "name": name, "body": body, "make_latest": "true" if latest else "false"})  # fmt: skip
        return {"id": made["id"], "url": made.get("html_url", ""), "upload_url": made.get("upload_url", "")}

    def upload_asset(
        self, token: str, upload_url: str, path: Path, content_type: str = "application/octet-stream"
    ) -> str:
        """Attach a file to a release; its download address."""
        url = upload_url.split("{", 1)[0] + "?" + urllib.parse.urlencode({"name": Path(path).name})
        status, answer = self.upload(url, _auth(token), Path(path).read_bytes(), content_type)
        if status != 201:
            raise GitHubError(f"GitHub did not take {Path(path).name}: {status}")
        return answer.get("browser_download_url", "")

    # --- acting as the App itself ----------------------------------------------------------------------

    def app_jwt(self, now: float | None = None) -> str:
        """The App's JSON Web Token, signed with its private key (RS256), valid for nine minutes."""
        if not (self.app_id and self.private_key):
            raise GitHubError("The GitHub App's id and private key are not set on the server")
        try:
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import padding
        except ImportError:
            raise GitHubError(
                "Acting as the GitHub App needs the cryptography package: pip install techwright[web]"
            ) from None
        now = int(now or time.time())

        def part(data: dict | bytes) -> str:
            raw = data if isinstance(data, bytes) else json.dumps(data, separators=(",", ":")).encode()
            return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

        signing = (
            part({"alg": "RS256", "typ": "JWT"})
            + "."
            + part({"iat": now - 60, "exp": now + 540, "iss": str(self.app_id)})
        )
        key = serialization.load_pem_private_key(self.private_key.encode(), password=None)
        signature = key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
        return signing + "." + part(signature)

    def installation_token(self, owner: str, repo: str) -> str:
        """A token that acts as the App on one repository: what a ruleset's bypass list lets through."""
        headers = {"Authorization": f"Bearer {self.app_jwt()}", "X-GitHub-Api-Version": "2022-11-28"}
        status, found = self.api("GET", f"{API}/repos/{owner}/{repo}/installation", headers, None)
        if status != 200:
            raise GitHubError(f"The GitHub App is not installed on {owner}/{repo}")
        status, made = self.api("POST", f"{API}/app/installations/{found['id']}/access_tokens", headers, {})
        if status != 201:
            raise GitHubError(f"GitHub did not give the App a token for {owner}/{repo}")
        return made["token"]

    def pull_files(self, token: str, owner: str, repo: str, number: int) -> list[str]:
        """The files a pull request changes, with the old name of each renamed one too."""
        found = self._call(token, "GET", f"/repos/{owner}/{repo}/pulls/{number}/files?per_page=100")
        names = []
        for entry in found:
            names.append(entry["filename"])
            if entry.get("previous_filename"):
                names.append(entry["previous_filename"])
        return names


def _pull(data: dict) -> dict:
    return {"number": data["number"], "url": data.get("html_url", ""), "head": (data.get("head") or {}).get("ref"),
            "base": (data.get("base") or {}).get("ref"), "commit": (data.get("head") or {}).get("sha")}  # fmt: skip


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": "2022-11-28"}


def repository(folder: Path) -> tuple[str, str] | None:
    """The GitHub repository a folder's Git clone pushes to, as (owner, name), or None."""
    try:
        url = subprocess.run(["git", "-C", str(folder), "remote", "get-url", "origin"], capture_output=True,
                             text=True, timeout=10).stdout.strip()  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return None
    found = REMOTE.search(url)
    return (found.group(1), found.group(2)) if found else None

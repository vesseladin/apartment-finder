"""WordPress REST client and a mock with the same interface (contracts.md section 3.1).

Both have one method: apply(output_record) -> {"result", "detail", "calls"}.
"result" is "ok", "listing_not_found" or "destination_error".
The password is read from the environment and never printed or logged.
"""
import base64
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request

from features import TAG_PREFIX, tag_label

LOCAL_SUFFIXES = (".local", ".localhost", ".test")


class DestinationError(Exception):
    def __init__(self, detail):
        super().__init__(detail)
        self.detail = detail


class WordPressDestination:
    def __init__(self, base_url=None, user=None, password=None, timeout=20):
        self.base = (base_url or os.getenv("WP_BASE_URL", "")).rstrip("/")
        self.user = user or os.getenv("WP_USER", "")
        self._password = password or os.getenv("WP_APP_PASSWORD", "")
        self.timeout = timeout
        missing = [n for n, v in (("WP_BASE_URL", self.base), ("WP_USER", self.user),
                                  ("WP_APP_PASSWORD", self._password)) if not v]
        if missing:
            raise SystemExit("Missing environment variables: " + ", ".join(missing))
        host = urllib.parse.urlparse(self.base).hostname or ""
        if not (host in ("localhost", "127.0.0.1", "::1") or host.endswith(LOCAL_SUFFIXES)):
            raise SystemExit(f"WP_BASE_URL host '{host}' is not a local test site. Stopping.")
        self.calls = []

    def _call(self, method, path, query=None, body=None):
        url = f"{self.base}/wp-json{path}"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        token = f"{self.user}:{self._password}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(token).decode("ascii")

        for attempt in (1, 2):  # one retry, on timeout only
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    status, raw = resp.status, resp.read().decode("utf-8")
                break
            except urllib.error.HTTPError as e:
                status, raw = e.code, ""
                break
            except (TimeoutError, socket.timeout):
                if attempt == 2:
                    self.calls.append({"method": method, "path": path, "body": body, "status": "timeout"})
                    raise DestinationError("timeout")
            except (urllib.error.URLError, OSError) as e:
                if isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)) and attempt == 1:
                    continue
                self.calls.append({"method": method, "path": path, "body": body, "status": type(e).__name__})
                raise DestinationError(f"no connection ({type(e).__name__})")
        self.calls.append({"method": method, "path": path, "query": query, "body": body, "status": status})
        if status not in (200, 201):
            raise DestinationError(f"HTTP {status}")
        try:
            return json.loads(raw)
        except ValueError:
            raise DestinationError("response is not JSON")

    def apply(self, output_record):
        self.calls = []
        try:
            posts = self._call("GET", "/wp/v2/posts",
                               {"slug": output_record["listing_slug"], "status": "publish,draft"})
            if not posts:
                return {"result": "listing_not_found", "detail": None, "calls": self.calls}
            post_id = posts[0]["id"]

            new_ids = []
            for slug in output_record["tags_to_set"]:
                found = self._call("GET", "/wp/v2/tags", {"slug": slug})
                if found:
                    new_ids.append(found[0]["id"])
                else:
                    created = self._call("POST", "/wp/v2/tags", body={"name": tag_label(slug), "slug": slug})
                    new_ids.append(created["id"])

            post = self._call("GET", f"/wp/v2/posts/{post_id}", {"context": "edit"})
            keep = []
            for tag_id in post.get("tags", []):
                tag = self._call("GET", f"/wp/v2/tags/{tag_id}")
                if not tag["slug"].startswith(TAG_PREFIX):
                    keep.append(tag_id)

            # tags only: title, content and all other fields are not sent
            self._call("POST", f"/wp/v2/posts/{post_id}", body={"tags": keep + new_ids})
            return {"result": "ok", "detail": None, "calls": self.calls}
        except DestinationError as e:
            return {"result": "destination_error", "detail": e.detail, "calls": self.calls}
        except (KeyError, IndexError, TypeError):
            return {"result": "destination_error", "detail": "unexpected response shape", "calls": self.calls}


class MockDestination:
    """Stands in for WordPress. Records the write it would send; nothing leaves the machine.

    listings: {slug: [tag slugs]} or None, meaning every listing exists and has no tags yet.
    fail_status: an HTTP status (for example 401 or 503) that every call returns.
    """

    def __init__(self, listings=None, fail_status=None):
        self.listings = listings
        self.fail_status = fail_status
        self.writes = []

    def apply(self, output_record):
        slug = output_record["listing_slug"]
        if self.fail_status:
            return {"result": "destination_error", "detail": f"HTTP {self.fail_status}",
                    "calls": [{"method": "GET", "path": "/wp/v2/posts", "query": {"slug": slug},
                               "status": self.fail_status}]}
        calls = [{"method": "GET", "path": "/wp/v2/posts", "query": {"slug": slug}, "status": 200}]
        if self.listings is not None and slug not in self.listings:
            return {"result": "listing_not_found", "detail": None, "calls": calls}
        current = [] if self.listings is None else self.listings[slug]
        new_tags = [t for t in current if not t.startswith(TAG_PREFIX)] + list(output_record["tags_to_set"])
        if self.listings is not None:
            self.listings[slug] = new_tags
        write = {"method": "POST", "path": f"/wp/v2/posts/(id of {slug})", "body": {"tags": new_tags}, "status": 200}
        self.writes.append(write)
        return {"result": "ok", "detail": None, "calls": calls + [write]}

"""Check that the local WordPress test site supports what contracts.md section 3.1 needs.

Reads WP_BASE_URL, WP_USER and WP_APP_PASSWORD from the environment.
Never prints the password. Standard library only.

It creates one test listing (slug property-90001) and three tags on the site.
Run it only against the local test site.

Usage:  python tools/check_wordpress.py
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TEST_SLUG = "property-90001"
TEST_TITLE = "Helle 3-Zimmer-Wohnung mit Balkon im sanierten Altbau"
TEST_CONTENT = "Testeintrag für die Schnittstellenprüfung. Preis, Fläche und Text bleiben unverändert."
FEATURE_PREFIX = "feat-"

results = []


def record(name, ok, detail=""):
    results.append((name, ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))


def get_settings():
    base = os.getenv("WP_BASE_URL", "").rstrip("/")
    user = os.getenv("WP_USER", "")
    password = os.getenv("WP_APP_PASSWORD", "")
    missing = [n for n, v in (("WP_BASE_URL", base), ("WP_USER", user), ("WP_APP_PASSWORD", password)) if not v]
    if missing:
        print("Missing environment variables: " + ", ".join(missing))
        print("Set them in this terminal, then run the script again.")
        sys.exit(2)
    host = urllib.parse.urlparse(base).hostname or ""
    local = host in ("localhost", "127.0.0.1", "::1") or host.endswith((".local", ".localhost", ".test"))
    if not local:
        print(f"WP_BASE_URL host '{host}' does not look like a local test site. Stopping.")
        sys.exit(2)
    return base, user, password


class Client:
    def __init__(self, base, user, password):
        self.base = base
        self.user = user
        self.password = password
        self.pretty = True

    def url(self, path, query=None):
        query = dict(query or {})
        if self.pretty:
            u = f"{self.base}/wp-json{path}"
        else:
            u = f"{self.base}/"
            query = {"rest_route": path, **query}
        if query:
            u += "?" + urllib.parse.urlencode(query)
        return u

    def call(self, method, path, query=None, body=None, auth=True, password=None):
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth:
            token = f"{self.user}:{password if password is not None else self.password}".encode("utf-8")
            headers["Authorization"] = "Basic " + base64.b64encode(token).decode("ascii")
        req = urllib.request.Request(self.url(path, query), data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read().decode("utf-8")
                status = resp.status
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            status = e.code
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return 0, {"error": type(e).__name__}
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, {"error": "response is not JSON"}


def tag_id(client, slug, name):
    status, found = client.call("GET", "/wp/v2/tags", {"slug": slug})
    if status == 200 and isinstance(found, list) and found:
        return found[0]["id"], "existing"
    status, created = client.call("POST", "/wp/v2/tags", body={"name": name, "slug": slug})
    if status == 201:
        return created["id"], "created"
    return None, f"status {status}, code {created.get('code') if isinstance(created, dict) else ''}"


def main():
    base, user, password = get_settings()
    client = Client(base, user, password)
    print(f"Checking {base}\n")

    # 1. REST API reachable
    status, root = client.call("GET", "/", auth=False)
    if status != 200 or not isinstance(root, dict) or "namespaces" not in root:
        client.pretty = False
        status, root = client.call("GET", "/", auth=False)
    ok = status == 200 and isinstance(root, dict) and "wp/v2" in root.get("namespaces", [])
    record("1. REST API reachable", ok,
           f"status {status}" + ("" if client.pretty else ", only via ?rest_route= (set permalinks to 'Post name')"))
    if not ok:
        return finish()

    # 2. Application password accepted
    status, me = client.call("GET", "/wp/v2/users/me", {"context": "edit"})
    ok = status == 200
    caps = me.get("capabilities", {}) if isinstance(me, dict) else {}
    record("2. Application password accepted", ok,
           f"status {status}" + ("" if ok else f", code {me.get('code') if isinstance(me, dict) else ''}"))
    if not ok:
        print("   If the code is rest_not_logged_in: application passwords may be switched off on this site.")
        return finish()
    record("2b. User may edit posts and manage tags",
           bool(caps.get("edit_posts")) and bool(caps.get("manage_categories")),
           "needs an Administrator or Editor account")

    # 3. Wrong password is rejected
    status, _ = client.call("GET", "/wp/v2/users/me", password="wrong-password-for-test")
    record("3. Wrong password gives 401", status == 401, f"status {status}")

    # 4. Unknown slug gives an empty list
    status, none = client.call("GET", "/wp/v2/posts", {"slug": "property-0-does-not-exist", "status": "publish,draft"})
    record("4. Unknown listing slug gives an empty list", status == 200 and none == [], f"status {status}")

    # 5. Find or create the test listing
    status, posts = client.call("GET", "/wp/v2/posts", {"slug": TEST_SLUG, "status": "publish,draft"})
    how = "found"
    if status == 200 and posts == []:
        status, post = client.call("POST", "/wp/v2/posts", body={
            "title": TEST_TITLE, "slug": TEST_SLUG, "content": TEST_CONTENT, "status": "publish"})
        posts = [post] if status == 201 else []
        how = "created"
    ok = bool(posts) and isinstance(posts, list)
    record("5. Test listing found by slug", ok, f"{how}, status {status}")
    if not ok:
        return finish()
    post_id = posts[0]["id"]

    # 6. Tags can be found or created
    ids = {}
    notes = []
    for slug, name in (("altbau", "Altbau"), ("feat-parquet", "Parkett"), ("feat-underfloor-heating", "Fußbodenheizung")):
        ids[slug], note = tag_id(client, slug, name)
        notes.append(f"{slug}: {note}")
    ok = all(ids.values())
    record("6. Tags found or created", ok, "; ".join(notes))
    if not ok:
        return finish()

    # 7. Set a starting state, then replace only the feature tags
    status, _ = client.call("POST", f"/wp/v2/posts/{post_id}", body={"tags": [ids["altbau"], ids["feat-parquet"]]})
    record("7a. Tags can be written to the listing", status == 200, f"status {status}")
    status, before = client.call("GET", f"/wp/v2/posts/{post_id}", {"context": "edit"})
    if status != 200:
        record("7b. Listing can be read back", False, f"status {status}")
        return finish()

    slug_of = {}
    for tid in before.get("tags", []):
        s, t = client.call("GET", f"/wp/v2/tags/{tid}")
        if s == 200:
            slug_of[tid] = t["slug"]
    keep = [tid for tid in before.get("tags", []) if not slug_of.get(tid, "").startswith(FEATURE_PREFIX)]
    new_tags = keep + [ids["feat-underfloor-heating"]]
    status, _ = client.call("POST", f"/wp/v2/posts/{post_id}", body={"tags": new_tags})
    status2, after = client.call("GET", f"/wp/v2/posts/{post_id}", {"context": "edit"})
    ok = status == 200 and status2 == 200 and set(after.get("tags", [])) == {ids["altbau"], ids["feat-underfloor-heating"]}
    record("7b. Feature tags replaced, other tags kept", ok, f"status {status}")
    if status2 == 200:
        same = (before["title"].get("raw") == after["title"].get("raw")
                and before["content"].get("raw") == after["content"].get("raw")
                and before.get("slug") == after.get("slug")
                and before.get("status") == after.get("status"))
        record("7c. Title, content, slug and status unchanged", same)

    # 8. The public can filter listings by a feature tag
    status, hits = client.call("GET", "/wp/v2/posts", {"tags": ids["feat-underfloor-heating"]}, auth=False)
    ok = status == 200 and isinstance(hits, list) and any(p.get("id") == post_id for p in hits)
    record("8. Listing is found by its feature tag without login", ok, f"status {status}")

    return finish()


def finish():
    failed = [n for n, ok in results if not ok]
    print()
    if failed:
        print(f"{len(failed)} check(s) failed: " + "; ".join(failed))
        sys.exit(1)
    print(f"All {len(results)} checks passed. Section 3.1 of contracts.md works on this site.")
    sys.exit(0)


if __name__ == "__main__":
    main()

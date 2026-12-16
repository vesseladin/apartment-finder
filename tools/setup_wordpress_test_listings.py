"""Create one neutral test listing on the local WordPress site for every record in an input file.

Each listing is a draft post with the slug property-<id> and the title "Test listing <id>".
No original title, text, price or address is sent: only the id from the input file is used.
Listings that already exist are left as they are, so the script can be run again safely.

Reads WP_BASE_URL, WP_USER and WP_APP_PASSWORD from the environment and never prints the password.
Refuses any host that is not a local test site (same check as the destination client).

Usage:  python tools/setup_wordpress_test_listings.py --input samples/property_records_local_only.json
        python tools/setup_wordpress_test_listings.py --ids samples/unit_ids_local_only.txt
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from destination_client import DestinationError, WordPressDestination  # noqa: E402
from propstack_loader import PropstackError, read_ids  # noqa: E402
from source_loader import load_records  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create neutral test listings on the local WordPress site.")
    parser.add_argument("--input", help="JSON file with one record or a list of records")
    parser.add_argument("--ids", metavar="IDS_OR_FILE",
                        help="instead of --input: ids, comma-separated, or a text file with one id per line")
    args = parser.parse_args(argv)
    if bool(args.input) == bool(args.ids):
        parser.error("give either --input FILE or --ids")

    ids = []
    if args.ids:
        try:
            ids = read_ids(args.ids)
        except PropstackError as e:
            parser.error(str(e))
    else:
        for record in load_records(args.input):
            property_id = record.get("id") if isinstance(record, dict) else None
            if isinstance(property_id, int) and not isinstance(property_id, bool) and property_id not in ids:
                ids.append(property_id)

    wp = WordPressDestination()
    created = existing = failed = 0
    for property_id in ids:
        slug = f"property-{property_id}"
        try:
            found = wp._call("GET", "/wp/v2/posts", {"slug": slug, "status": "publish,draft"})
            if found:
                existing += 1
                print(f"exists   {slug}")
                continue
            wp._call("POST", "/wp/v2/posts",
                     body={"title": f"Test listing {property_id}", "slug": slug, "status": "draft"})
            created += 1
            print(f"created  {slug}")
        except DestinationError as e:
            failed += 1
            print(f"FAILED   {slug}  ({e.detail})")
            if e.detail in ("HTTP 401", "HTTP 403") or e.detail.startswith("no connection"):
                print("Stopping: check that the site is running and the three WP_ variables are set.")
                break

    print(f"\n{len(ids)} ids: {created} created, {existing} already there, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

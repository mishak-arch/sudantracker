# ══════════════════════════════════════════════════════════════════════
# SUDAN LEGISLATIVE TRACKER: auto-feed from Congress.gov into Notion
# ══════════════════════════════════════════════════════════════════════
# Runs daily on GitHub Actions. Searches every bill and resolution in the
# current Congress for your keywords, keeps the ones with congressional
# action since START_DATE, and adds any new ones to your Notion database
# ("Legislative Tracker on Sudan Policy": Bill No. / Title / Date / Link).
#
# Free to run: Congress.gov API (free key) + Notion API + GitHub Actions.
#
# Modeled on the Foreign Affairs Tracker Apps Script:
#   same flow (fetch, keyword filter, skip duplicates, write to Notion),
#   same Notion API version, same daily schedule.
#
# Secrets are NEVER written in this file. GitHub passes them in as
# environment variables (see README.md, "Add your keys to GitHub").
# ══════════════════════════════════════════════════════════════════════

import os
import sys
import time
from datetime import datetime, timezone

import requests

# ─── YOUR CONFIG ──────────────────────────────────────────────────────
# Change these here, or override them when you run the workflow by hand.
KEYWORDS = [
    k.strip().lower()
    for k in os.getenv("KEYWORDS", "sudan,darfur,rapid support forces").split(",")
    if k.strip()
]
START_DATE = os.getenv("START_DATE", "2026-01-01")  # keep bills with action on/after this date
CONGRESS = int(os.getenv("CONGRESS", "119"))        # 119th Congress = 2025-2026
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "429918be5a9f807cb264caa7fec76ef3")
DRY_RUN = os.getenv("DRY_RUN", "false").strip().lower() == "true"  # true = print only, write nothing

# ─── Secrets (set in GitHub, never typed here) ────────────────────────
CONGRESS_API_KEY = os.getenv("CONGRESS_API_KEY", "")
NOTION_TOKEN = os.getenv("NOTION_TOKEN", "")

CONGRESS_API = "https://api.congress.gov/v3"
NOTION_API = "https://api.notion.com"
NOTION_VERSION = "2022-06-28"
PAGE_SIZE = 250  # Congress.gov maximum per request

# Bill type code -> (how it is written, Congress.gov URL slug)
BILL_TYPES = {
    "HR": ("H.R.", "house-bill"),
    "S": ("S.", "senate-bill"),
    "HJRES": ("H.J.Res.", "house-joint-resolution"),
    "SJRES": ("S.J.Res.", "senate-joint-resolution"),
    "HCONRES": ("H.Con.Res.", "house-concurrent-resolution"),
    "SCONRES": ("S.Con.Res.", "senate-concurrent-resolution"),
    "HRES": ("H.Res.", "house-resolution"),
    "SRES": ("S.Res.", "senate-resolution"),
}


# ══════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════
def main():
    check_setup()
    print(f"Keywords: {', '.join(KEYWORDS)}  |  Action since: {START_DATE}  |  {CONGRESS}th Congress")
    if DRY_RUN:
        print("DRY RUN: nothing will be written to Notion.\n")

    matches = find_matching_bills()
    print(f"\nFound {len(matches)} matching measures with action since {START_DATE}.")

    if not DRY_RUN:
        resolve_database_id()
    existing = set() if DRY_RUN else get_existing_bill_numbers()
    added = 0
    for bill in matches:
        bill_no = format_bill_number(bill)
        if bill_no.lower() in existing:
            continue
        introduced = get_introduced_date(bill)
        row = {
            "bill_no": bill_no,
            "title": bill.get("title", "").strip(),
            "date": introduced,
            "link": public_link(bill),
        }
        print(f"  + {row['bill_no']:<14} {row['date'] or '(no date)':<11} {row['title'][:80]}")
        if not DRY_RUN:
            create_notion_row(row)
            existing.add(bill_no.lower())
        added += 1

    verb = "Would add" if DRY_RUN else "Added"
    print(f"\nDone. {verb} {added} new; {len(matches) - added} already in Notion.")


# ══════════════════════════════════════════════════════════════════════
# 1) Congress.gov: find bills whose titles match the keywords
# ══════════════════════════════════════════════════════════════════════
def find_matching_bills():
    """Page through every bill updated since START_DATE and keep keyword matches."""
    matches, offset, total = [], 0, None
    params = {
        "fromDateTime": f"{START_DATE}T00:00:00Z",
        "toDateTime": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "limit": PAGE_SIZE,
    }
    while True:
        data = congress_get(f"/bill/{CONGRESS}", {**params, "offset": offset})
        bills = data.get("bills", [])
        if total is None:
            total = data.get("pagination", {}).get("count", 0)
            print(f"Scanning {total:,} bills and resolutions updated since {START_DATE}...")
        for bill in bills:
            if is_match(bill):
                matches.append(bill)
        offset += len(bills)
        if not bills or not data.get("pagination", {}).get("next"):
            break
    # Newest action first
    matches.sort(key=lambda b: (b.get("latestAction") or {}).get("actionDate", ""), reverse=True)
    return matches


def is_match(bill):
    """True if the title contains a keyword AND Congress acted on it since START_DATE."""
    title = (bill.get("title") or "").lower()
    if not any(kw in title for kw in KEYWORDS):
        return False
    last_action = (bill.get("latestAction") or {}).get("actionDate", "")
    return last_action >= START_DATE


def get_introduced_date(bill):
    """The list view has no introduced date, so ask for this one bill's details."""
    data = congress_get(f"/bill/{CONGRESS}/{bill['type'].lower()}/{bill['number']}", {})
    return (data.get("bill") or {}).get("introducedDate", "")


def congress_get(path, params):
    """GET from the Congress.gov API, retrying politely if it is busy."""
    query = {**params, "api_key": CONGRESS_API_KEY, "format": "json"}
    for attempt in range(5):
        res = requests.get(CONGRESS_API + path, params=query, timeout=60)
        if res.status_code == 200:
            return res.json()
        if res.status_code in (429, 500, 502, 503, 504):
            wait = 5 * (attempt + 1)
            print(f"  Congress.gov returned {res.status_code}; retrying in {wait}s...")
            time.sleep(wait)
            continue
        if res.status_code == 403:
            sys.exit("Congress.gov rejected the API key (403). Check the CONGRESS_API_KEY secret.")
        sys.exit(f"Congress.gov error {res.status_code} on {path}: {res.text[:300]}")
    sys.exit(f"Congress.gov kept failing on {path}. Try again later.")


def format_bill_number(bill):
    label = BILL_TYPES.get(bill["type"].upper(), (bill["type"], ""))[0]
    return f"{label} {bill['number']}"


def public_link(bill):
    slug = BILL_TYPES.get(bill["type"].upper(), ("", "bill"))[1]
    return f"https://www.congress.gov/bill/{CONGRESS}th-congress/{slug}/{bill['number']}"


# ══════════════════════════════════════════════════════════════════════
# 2) Notion: skip duplicates, then add new rows
# ══════════════════════════════════════════════════════════════════════
NOT_CONNECTED_HELP = (
    "Notion can't see this page or database. In Notion, open the 'Legislative Tracker on "
    "Sudan Policy' page, click ••• (top right) > Connections, and add your integration. "
    "Then run the workflow again."
)


def resolve_database_id():
    """Accept either the database ID or the ID of the page that contains it."""
    global NOTION_DATABASE_ID
    NOTION_DATABASE_ID = NOTION_DATABASE_ID.replace("-", "").strip()
    res = notion_get(f"/v1/databases/{NOTION_DATABASE_ID}")
    if res.status_code == 200:
        print(f"Notion database found: {NOTION_DATABASE_ID}")
        return
    if res.status_code == 401:
        sys.exit("Notion rejected the token (401). Re-copy the integration secret into the NOTION_TOKEN secret.")

    # Not a database we can see. Maybe it's the page that holds the database.
    page = notion_get(f"/v1/blocks/{NOTION_DATABASE_ID}/children?page_size=100")
    if page.status_code == 200:
        for block in page.json().get("results", []):
            if block.get("type") == "child_database":
                NOTION_DATABASE_ID = block["id"].replace("-", "")
                print(f"That ID is the page; using the database inside it: {NOTION_DATABASE_ID}")
                return
        sys.exit("Found the Notion page, but there's no database on it. Check the ID.")
    sys.exit(f"{NOT_CONNECTED_HELP}\n(ID tried: {NOTION_DATABASE_ID}; Notion said: {res.text[:200]})")


def notion_get(path):
    headers = {"Authorization": f"Bearer {NOTION_TOKEN}", "Notion-Version": NOTION_VERSION}
    return requests.get(NOTION_API + path, headers=headers, timeout=60)


def get_existing_bill_numbers():
    """Read every 'Bill No.' already in the database so nothing is added twice."""
    seen, cursor = set(), None
    while True:
        body = {"page_size": 100}
        if cursor:
            body["start_cursor"] = cursor
        res = notion_post(f"/v1/databases/{NOTION_DATABASE_ID}/query", body)
        for page in res.get("results", []):
            parts = (page.get("properties", {}).get("Bill No.") or {}).get("rich_text", [])
            text = "".join(p.get("plain_text", "") for p in parts).strip()
            if text:
                seen.add(text.lower())
        if not res.get("has_more"):
            return seen
        cursor = res.get("next_cursor")


def create_notion_row(row):
    props = {
        "Title": {"title": [{"text": {"content": row["title"][:1900] or row["bill_no"]}}]},
        "Bill No.": {"rich_text": [{"text": {"content": row["bill_no"]}}]},
        "Link": {"rich_text": [{"text": {"content": row["link"], "link": {"url": row["link"]}}}]},
    }
    if row["date"]:
        props["Date"] = {"date": {"start": row["date"]}}
    notion_post("/v1/pages", {"parent": {"database_id": NOTION_DATABASE_ID}, "properties": props})
    time.sleep(0.35)  # Notion allows about 3 requests per second


def notion_post(path, body):
    headers = {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Notion-Version": NOTION_VERSION,
        "Content-Type": "application/json",
    }
    for attempt in range(5):
        res = requests.post(NOTION_API + path, headers=headers, json=body, timeout=60)
        if res.status_code == 200:
            return res.json()
        if res.status_code == 429 or res.status_code >= 500:
            time.sleep(2 * (attempt + 1))
            continue
        if res.status_code == 401:
            sys.exit("Notion rejected the token (401). Re-copy the integration secret into the NOTION_TOKEN secret.")
        if res.status_code == 404:
            sys.exit(NOT_CONNECTED_HELP)
        sys.exit(f"Notion error {res.status_code} on {path}: {res.text[:300]}")
    sys.exit(f"Notion kept failing on {path}. Try again later.")


# ══════════════════════════════════════════════════════════════════════
# SETUP CHECK
# ══════════════════════════════════════════════════════════════════════
def check_setup():
    missing = [name for name, val in (("CONGRESS_API_KEY", CONGRESS_API_KEY),) if not val]
    if not DRY_RUN and not NOTION_TOKEN:
        missing.append("NOTION_TOKEN")
    if missing:
        sys.exit(
            "Missing secret(s): " + ", ".join(missing) + ". Add them in GitHub under "
            "Settings > Secrets and variables > Actions (see README.md)."
        )
    if not KEYWORDS:
        sys.exit("No keywords set. Add at least one, for example KEYWORDS=sudan.")


if __name__ == "__main__":
    main()

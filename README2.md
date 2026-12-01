# Sudan Legislative Tracker

Every morning, this finds Sudan-related bills and resolutions on Congress.gov and adds any new ones to the Notion database **Legislative Tracker on Sudan Policy** (Bill No. / Title / Date / Link).

**How it works**

1. GitHub Actions starts the script every day at 8 AM New York time (9 AM in summer).
2. The script scans every bill and resolution in the 119th Congress updated since Jan. 1, 2026.
3. It keeps the ones whose title contains a keyword (`sudan`, `darfur`, `rapid support forces`) and that Congress acted on since Jan. 1, 2026. A bill introduced in 2025 but marked up in 2026, such as H.R. 1939, is kept.
4. It skips any bill number already in Notion, then adds the rest. **Date** is the date the bill was introduced.

---

## One-time setup (about 15 minutes)

### 1. Get a free Congress.gov API key
1. Go to **https://api.congress.gov/sign-up/** and fill in the form.
2. The key arrives by email. Keep that email open for step 4.

### 2. Create a Notion integration and connect it to the tracker
1. Go to **https://www.notion.so/my-integrations**, then **+ New integration**.
2. Name it `Sudan Tracker Feed`, pick your workspace, type **Internal**, then **Save**.
3. Under **Internal Integration Secret**, click **Show** and copy the secret (it starts with `ntn_`).
4. In Notion, open the **Legislative Tracker on Sudan Policy** page, click **•••** (top right), then **Connections**, and add `Sudan Tracker Feed`. Without this step, the script can't see the database.

### 3. Put the code on GitHub
1. On github.com, click **+** (top right), then **New repository**. Name it `sudan-tracker` and choose **Private**. Click **Create repository**.
2. Click **uploading an existing file** and drag in `sudan_tracker.py`, `requirements.txt` and `README.md`. Click **Commit changes**.
3. The workflow file has to sit in a folder named `.github/workflows`. Click **Add file**, then **Create new file**, and type this name exactly: `.github/workflows/sudan-tracker.yml`. Paste in the contents of `sudan-tracker.yml` and click **Commit changes**.

### 4. Add your keys to GitHub as secrets
Secrets are stored encrypted. They never appear in the code, and GitHub blanks them out (`***`) in the run logs, so it's safe to show the repo in a demo.

1. In the repository, go to **Settings**, then **Secrets and variables** (left sidebar), then **Actions**.
2. Click **New repository secret**.
   - **Name:** `CONGRESS_API_KEY`
   - **Secret:** paste the key from the Congress.gov email
   - Click **Add secret**.
3. Click **New repository secret** again.
   - **Name:** `NOTION_TOKEN`
   - **Secret:** paste the `ntn_...` secret from step 2
   - Click **Add secret**.

The names must match exactly (all caps, underscores), because the workflow looks them up by name.

### 5. Run it
1. Open the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
2. Click **Sudan legislative tracker** (left), then **Run workflow**.
   - Tick **Dry run** the first time. The log lists what it *would* add, and nothing is written.
   - Run it again without **Dry run** to fill Notion.
3. Click the run to watch the log. Each new bill prints as a `+` line.

From then on, it runs by itself every morning.

---

## Changing what it tracks
- **For one run:** fill in the **Keywords** or **start date** boxes in the **Run workflow** form. This is handy for a live demo (`yemen`, `iran`, `arms sales`...).
- **Permanently:** edit the defaults at the top of `sudan_tracker.py` and in the workflow file.

**Good to know**
- The match is on bill titles. A large bill with a Sudan section buried inside (for example, the NDAA) won't appear unless "Sudan" is in its title.
- `sudan` also matches South Sudan bills, and `Sudanese` matches too.
- The first run scans every bill updated in 2026 (roughly a minute or two). Daily runs take about as long, which is well within the free GitHub Actions allowance.

## Running it on your own computer (optional)
```bash
pip install -r requirements.txt
export CONGRESS_API_KEY="your-key"
export NOTION_TOKEN="ntn_..."
DRY_RUN=true python sudan_tracker.py
```

## If something goes wrong
| Message in the log | Fix |
|---|---|
| `Missing secret(s)` | The secret name is misspelled or wasn't saved (step 4). |
| `Congress.gov rejected the API key (403)` | Re-copy the key from the email into `CONGRESS_API_KEY`. |
| `Notion error 401` or `404` | Re-copy the Notion secret, and make sure the integration is connected to the tracker page (step 2.4). |

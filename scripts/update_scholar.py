"""Read citations and h-index from Google Scholar and save them to stats.json.

Runs weekly from .github/workflows/update-scholar.yml. If Scholar can't be read
(for example it shows a robot check), stats.json is left unchanged and the job
reports a failure, so the site keeps showing the last good numbers.

Optional: if a SERPAPI_KEY repository secret is set (free tier at serpapi.com),
it is used as a fallback when Scholar blocks the direct request.
"""
import json, os, re, sys, time, urllib.request, urllib.error
from datetime import date

USER = "iIn1ThMAAAAJ"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "stats.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def parse_profile(html):
    """Return (citations, h_index) from a Scholar profile page, or None."""
    table = re.search(r'<table id="gsc_rsb_st".*?</table>', html, re.S)
    if not table:
        return None
    cells = re.findall(r'class="gsc_rsb_std">\s*([\d,]+)\s*<', table.group(0))
    # cell order: citations (all, since), h-index (all, since), i10 (all, since)
    if len(cells) < 4:
        return None
    return int(cells[0].replace(",", "")), int(cells[2].replace(",", ""))


def from_scholar():
    url = f"https://scholar.google.com/citations?user={USER}&hl=en"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
            with urllib.request.urlopen(req, timeout=30) as r:
                got = parse_profile(r.read().decode("utf-8", "replace"))
            if got:
                return got
            print("Scholar page had no citation table (likely a robot check)")
        except urllib.error.URLError as e:
            print("Scholar request failed:", e)
        time.sleep(20 * (attempt + 1))
    return None


def from_serpapi():
    key = os.environ.get("SERPAPI_KEY")
    if not key:
        return None
    url = ("https://serpapi.com/search.json?engine=google_scholar_author"
           f"&author_id={USER}&hl=en&api_key={key}")
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.load(r)
        rows = data["cited_by"]["table"]
        cites = next(x["citations"]["all"] for x in rows if "citations" in x)
        h = next(x["h_index"]["all"] for x in rows if "h_index" in x)
        return int(cites), int(h)
    except Exception as e:  # noqa: BLE001
        print("SerpApi fallback failed:", e)
        return None


def main():
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    got = from_scholar() or from_serpapi()
    if not got:
        print("Could not read Scholar; keeping", old)
        sys.exit(1)
    cites, h = got
    # Guard against a bad read: citation counts don't fall sharply.
    if old.get("citations") and cites < 0.8 * old["citations"]:
        print(f"Refusing suspicious drop {old['citations']} -> {cites}")
        sys.exit(1)
    new = {"citations": cites, "h_index": h, "updated": date.today().isoformat(),
           "source": f"https://scholar.google.com/citations?user={USER}"}
    if {k: old.get(k) for k in ("citations", "h_index")} == {"citations": cites, "h_index": h}:
        print("No change:", cites, h)
        return
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(new, f, indent=2)
        f.write("\n")
    print("Updated:", new)


if __name__ == "__main__":
    main()

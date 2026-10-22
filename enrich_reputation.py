"""Add Google rating/review count for each firm via Google Places API (Text Search).

Needs GOOGLE_MAPS_API_KEY. Facebook, Yelp, Houzz and BBB are best checked by the
reputation-enricher agent with a browser (their terms restrict scraping); this script
only covers the official Places API.
Usage: GOOGLE_MAPS_API_KEY=... python enrich_reputation.py --firms data/firms_li.csv --out data/firms_rep.csv
"""
import argparse, os, time
import pandas as pd, requests

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = "places.displayName,places.rating,places.userRatingCount,places.websiteUri,places.nationalPhoneNumber,places.formattedAddress,places.googleMapsUri"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firms", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--area", default="Seattle WA")
    a = ap.parse_args()
    key = os.environ["GOOGLE_MAPS_API_KEY"]
    df = pd.read_csv(a.firms)
    out = []
    for f in df["firm"]:
        r = requests.post(URL, json={"textQuery": f"{f} {a.area}"},
                          headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS}, timeout=30)
        p = (r.json().get("places") or [{}])[0] if r.ok else {}
        out.append({"g_name": (p.get("displayName") or {}).get("text"), "g_rating": p.get("rating"),
                    "g_reviews": p.get("userRatingCount"), "g_website": p.get("websiteUri"),
                    "g_phone": p.get("nationalPhoneNumber"), "g_address": p.get("formattedAddress"),
                    "g_maps": p.get("googleMapsUri")})
        time.sleep(0.2)
    pd.concat([df, pd.DataFrame(out)], axis=1).to_csv(a.out, index=False)
    print("wrote", a.out)


if __name__ == "__main__":
    main()

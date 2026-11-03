"""Makes the builder research page from the Deal Map page: the same app, started with the project and builder tables and showing only the
builder filters (kc_map_nav.py reads data-page on the <html> element).   python kc_map_builders.py <index.html> <builders.html>"""
import sys
src, out = sys.argv[1:3]; s = open(src, encoding="utf-8").read()
assert s.count("<!doctype html><html><head>") == 1 and s.count("<title>King County Deal Map</title>") + s.count("<title>King County Build Map</title>") == 1
s = s.replace("<!doctype html><html><head>", '<!doctype html><html data-page="builders"><head>', 1)
for t in ("King County Deal Map", "King County Build Map"): s = s.replace(f"<title>{t}</title>", "<title>King County Builder Research</title>")
open(out, "w", encoding="utf-8").write(s)
print("wrote", out)

# web

The WiFiScan page: plain static files, no build step, no framework, no
external CDN.

    index.html   the page
    app.js       loads the data and fills the tables
    style.css    styles

What the page shows:

- A banner with the version, git sha and color of the running `api`
  (from `/version`). The banner background is that color, and the color
  name is also written as text, so two versions are easy to tell apart
  on screen. Black or white text is chosen to stay readable.
- **Devices**: one row per board from `/api/boards` - id, type,
  firmware, status (`online` / `stale` / `offline`, as text and color),
  time since the last message, networks in the last scan, last seq.
- **Networks**: one row per BSSID from `/api/networks` - SSID
  (`(hidden)` for hidden networks), BSSID, channel, encryption, best
  RSSI, number of boards, RSSI per board, last seen. Sorted strongest
  first. The "Board" select filters it by board.
- Everything refreshes every 5 s.
- When the api cannot be reached or answers with an error, a red message
  at the top says so (with the reason) and the last data stays visible.
  The page keeps trying every 5 s and the message goes away by itself
  when the api is back.

Works in current Chrome, Firefox and Safari.

## What it needs: same origin for the api

The page calls the api with relative URLs:

- `GET /version`
- `GET /api/boards`
- `GET /api/networks` and `GET /api/networks?board=<id>`

So these paths must reach the `api` service on the same address
(scheme, host and port) that the page itself was loaded from. Something
in front of both has to:

- serve the files of this folder at `/` (`index.html` as the index), and
- route `/api/` (with everything after it) and `/version` to the api
  (default port 8000), passing the query string on unchanged.

`/health` and `/ready` are not used by the page; whether they are
reachable from outside is a deployment decision.

That "something" (a web server or reverse proxy) is part of the
deployment and is not in this folder.

## Run it locally

Start the broker, PostgreSQL, one or more `fake-esp` boards, `ingest`
and `api` as described in their READMEs. Then serve this folder and
route `/api/` and `/version` to the api at `localhost:8000`, as
described above, and open the page in the browser.

Opening `index.html` directly from the disk (`file://...`) or serving
the folder alone (e.g. `python -m http.server`) shows the page with the
"cannot load data" message, because there is no api on that origin.

## Tests

There is no automated test for the page. To check it by hand with the
setup above:

1. Both tables fill within 5 s; the banner shows version, git sha and
   color.
2. Select a board: the Networks table shows only what that board sees.
3. Stop the api: within 5 s the red message appears. Start it again:
   the message goes away within 5 s.
4. Start the api with another `APP_COLOR` and `APP_VERSION`: the banner
   changes within 5 s.

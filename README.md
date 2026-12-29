# EV Charge Finder Australia

A charger map, trip planner and cost calculator for Australian EV drivers. It is a plain website with no build step.

- `index.html`: the app, with the Leaflet 1.9.4 map library built in
- `stations-au.js`: the built-in station list
- `sw.js`: offline use and updates
- `manifest.webmanifest`, `*.png`: home-screen install
- `netlify.toml`: Netlify settings
- `extra_stations.json`: chargers added by hand
- `known_prices.json`: prices checked by hand, shown in place of the recorded ones
- `build_stations.py`, `update_stations.py`, `.github/workflows/update-stations.yml`: the weekly rebuild of the station list

The list rebuilds itself every week. Add chargers to `extra_stations.json`, not to `stations-au.js`, which is overwritten. Add prices to `known_prices.json` in the same way, using the charger's `id` from `stations-au.js`. For a Tesla site, set `for` to `non-tesla` or `all` once you know the price applies to other cars. An optional `network` names who runs the charger when the listing doesn't, which gives motoring club members their discount there. An empty `cost` hides a recorded price known to be out of date. An optional `kw` sets the most power the site gives other cars. If a download looks incomplete the run fails and the current list stays. To update it now, open Actions, Update charger list, Run workflow.

For each release, change `APP_VERSION` in `index.html` and `VERSION` in `sw.js`.

Station data: Open Charge Map (CC BY 4.0), OpenStreetMap contributors (ODbL), AllThePlaces (CC0), Overture Maps Foundation (CDLA Permissive 2.0). Incorporates or developed using G-NAF © Geoscape Australia licensed by the Commonwealth of Australia under the Open Geo-coded National Address File (G-NAF) End User Licence Agreement.

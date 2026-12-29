# EV Charge Finder Australia

A charger map, trip planner and cost calculator for Australian EV drivers. It is a plain website with no build step.

- `index.html`: the app
- `stations-au.js`: the built-in station list
- `sw.js`: offline use and updates
- `manifest.webmanifest`, `icons/`: home-screen install
- `vendor/leaflet/`: the Leaflet 1.9.4 map library
- `netlify.toml`: Netlify settings
- `extra_stations.json`: chargers added by hand
- `build_stations.py`, `update_stations.py`, `.github/workflows/update-stations.yml`: the weekly rebuild of the station list

The list rebuilds itself every week. Add chargers to `extra_stations.json`, not to `stations-au.js`, which is overwritten. If a download looks incomplete the run fails and the current list stays. To update it now, open Actions, Update charger list, Run workflow.

For each release, change `APP_VERSION` in `index.html` and `VERSION` in `sw.js`.

Station data: Open Charge Map (CC BY 4.0), OpenStreetMap contributors (ODbL), AllThePlaces (CC0), Overture Maps Foundation (CDLA Permissive 2.0).

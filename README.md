# EV Charge Finder Australia

A charger map, trip planner and cost calculator for Australian EV drivers. It is a plain website with no build step.

- `index.html`: the app
- `stations-au.js`: the built-in station list
- `sw.js`: offline use and updates
- `manifest.webmanifest`, `icons/`: home-screen install
- `vendor/leaflet/`: the Leaflet 1.9.4 map library
- `netlify.toml`: Netlify settings

For each release, change `APP_VERSION` in `index.html` and `VERSION` in `sw.js`.

Station data: Open Charge Map (CC BY 4.0), OpenStreetMap contributors (ODbL), AllThePlaces (CC0), Overture Maps Foundation (CDLA Permissive 2.0).

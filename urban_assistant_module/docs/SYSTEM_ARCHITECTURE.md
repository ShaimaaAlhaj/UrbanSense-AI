# System architecture

One Python process on `http://localhost:8715` serves the website, the assistant, the maps and the calculations. It listens on this computer only.

```
Browser
  React site  (/platform/)           home · assistant · traffic · heat · about · projects
    └ frame: assistant, map, dashboard (/assistant/twin)
        │  same-origin requests
        ▼
api.py  (Python standard library server)
  ├ web_guard.py          host, origin and referer checks, request budget
  ├ conversation.py       one message in, one answer out
  │    message_reader  →  completes follow-ups from the session
  │    query_frame     →  what is asked: measurement, place, amount, action
  │    frame_router    →  chooses the calculation, or asks, or refuses
  │    nlp_gateway     →  the socket for the future dialect classifier (off)
  ├ selection_geometry    exact intersection of any shape with the grid
  ├ geo_service           places, boundaries, averages, rankings
  ├ analytics             dashboard numbers (same functions as the answers)
  ├ scenario_service  ──► heat_engine/backend/engine.py (unchanged copy of the research engine)
  ├ image_resolver        Sentinel-2 pictures stored on this computer
  ├ imagery_context       optional Esri pictures, key held by the server only
  └ transport_adapter     saved traffic runs of one corridor
```

## Rules the design enforces

| Rule | How |
|---|---|
| Numbers come from data, never from text generation | Each answer is filled from the calculation result. No language model writes answers. |
| One calculation per quantity | The chat, map, dashboard and scenarios call the same functions, so they cannot disagree. |
| A classifier can only propose | `nlp_gateway` checks label, places, amounts and confidence. Anything unknown is logged with its reason, and the rules take over. |
| Science is read-only | The engine, the model and the datasets are opened for reading from their own folders. |
| Requests that lack something are asked, not guessed | Missing place, amount or unit leads to one short question, and the first question is kept until the answer arrives. |

## Sessions

- A conversation lives in the server's memory for 45 minutes after the last message. The browser keeps its number, so refresh and switching tabs restore the text, the drawing, the zoom, the layer and the scenario.
- "Start over" clears everything. When a session has expired the page says so and offers the drawing again.
- Automated tests use a separate store and cannot push out a person's session.
- Restarting the server ends all conversations. Nothing is written to disk.

## Main addresses

| Address | Purpose |
|---|---|
| `POST /api/ask` | A message: `{"q": "...", "session": "..."}` |
| `POST /api/geo/selection` | Confirm a drawn polygon or circle |
| `POST /api/analytics/summary`, `/compare`, `/scenario` | Dashboard numbers |
| `GET /api/analytics/ranking`, `/grid` | Ranking and map cells |
| `GET /api/cell/identify` | The card of one cell |
| `GET /api/traffic/runs` | Saved corridor runs |

## Settings

Everything that depends on the computer is an environment variable read in `assistant/backend/config.py`, for example `URBAN_ASSISTANT_PORT`, `URBANSENSE_PLATFORM_DIR`, `URBANSENSE_CNN_ENABLED` and `URBANSENSE_IMAGERY_PROVIDER`. `start_platform.ps1` sets them.

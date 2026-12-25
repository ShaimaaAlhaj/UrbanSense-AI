# -*- coding: utf-8 -*-
"""Phase 13 - the heat website's own API, answered read-only on this server's origin.

The Heat tab of the integrated site is the heat website's page. It calls /api/scenario,
/api/eligibility, /api/population, /api/policy, /api/health and /api/docs/<file>. On port 8715
those routes did not exist, so the tab could not run anything.

Nothing is reimplemented here. The heat website's `backend/app.py` is already loaded by
scenario_service (read-only, no bytecode written), and its own request models, checks and
handler functions are called directly - the same code, the same engine state that answers the
assistant's scenarios. Only the web framework around them is missing.
"""
import json

import scenario_service

POST_ROUTES = {"/api/scenario": ("ScenarioRequest", "post_scenario"),
               "/api/eligibility": ("EligibilityRequest", "post_eligibility"),
               "/api/population": ("PopulationRequest", "post_population")}
GET_ROUTES = {"/api/policy": "get_policy", "/api/health": "get_health"}


def handles(method, path):
    if method == "POST":
        return path in POST_ROUTES
    return path in GET_ROUTES or path.startswith("/api/docs/")


def _ready():
    eng, api = scenario_service._engine()
    if eng is None:
        return None
    eng.load_state()
    return api


def call(method, path, body=None):
    """-> (http status, body, content type)"""
    api = _ready()
    if api is None:
        return 503, {"detail": "The heat engine is not available."}, None
    try:
        if method == "POST":
            model, fn = POST_ROUTES[path]
            try:
                req = getattr(api, model)(**(body or {}))
            except Exception as e:                       # pydantic's ValidationError
                errs = e.errors() if hasattr(e, "errors") else []
                return 422, {"detail": [{"loc": ["body"] + list(x.get("loc") or []),
                                         "msg": x.get("msg"), "type": x.get("type")}
                                        for x in errs] or "invalid request"}, None
            out = getattr(api, fn)(req)
        elif path in GET_ROUTES:
            out = getattr(api, GET_ROUTES[path])()
        else:
            out = api.get_public_doc(path[len("/api/docs/"):])
    except api.HTTPException as e:
        return e.status_code, {"detail": e.detail}, None
    if hasattr(out, "path"):                             # FileResponse: one allow-listed document
        with open(out.path, "rb") as f:
            return 200, f.read(), out.media_type
    if hasattr(out, "body"):                             # JSONResponse
        return 200, bytes(out.body), "application/json; charset=utf-8"
    return 200, json.dumps(out, ensure_ascii=False).encode("utf-8"), \
        "application/json; charset=utf-8"

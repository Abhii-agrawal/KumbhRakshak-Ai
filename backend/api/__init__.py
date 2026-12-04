from . import alerts, auth, dispatch, incidents, missing_persons, telemetry

routers = [auth.router, alerts.router, telemetry.router, dispatch.router, incidents.router, missing_persons.router]

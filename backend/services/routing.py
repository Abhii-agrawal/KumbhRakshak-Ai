"""Green-corridor routing: Dijkstra over the sector road graph, weighted by live crowd risk."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise

import networkx as nx

from . import risk

RED_ZONE_PENALTY_MIN = 80.0
AMBER_ZONE_PENALTY_MIN = 12.0
PRIORITY_CLEARANCE_FACTOR = 0.95  # cleared corridor beats normal travel time
MIN_ETA_MIN = 3.5


class NoRouteError(Exception):
    pass


@dataclass(frozen=True)
class SectorState:
    occupancy_pct: float
    risk_status: str


@dataclass(frozen=True)
class Road:
    a: str
    b: str
    distance_km: float
    base_minutes: float


@dataclass(frozen=True)
class Route:
    path: list[str]
    eta_minutes: float
    distance_km: float
    bypassed_red_zones: list[str]


def edge_penalty(a: SectorState | None, b: SectorState | None) -> float:
    states = [s for s in (a, b) if s is not None]
    if any(risk.is_red(s.occupancy_pct, s.risk_status) for s in states):
        return RED_ZONE_PENALTY_MIN
    if any(s.occupancy_pct > risk.AMBER_OCCUPANCY_PCT for s in states):
        return AMBER_ZONE_PENALTY_MIN
    return 0.0


def compute_route(
    sectors: dict[str, SectorState],
    roads: list[Road],
    origin: str,
    destination: str,
) -> Route:
    graph = nx.Graph()
    for road in roads:
        weight = road.base_minutes + edge_penalty(sectors.get(road.a), sectors.get(road.b))
        graph.add_edge(road.a, road.b, weight=weight, base_minutes=road.base_minutes, distance_km=road.distance_km)

    if origin == destination:
        path = [origin]
    else:
        try:
            path = nx.dijkstra_path(graph, origin, destination, weight="weight")
        except (nx.NetworkXNoPath, nx.NodeNotFound) as exc:
            raise NoRouteError(f"No open road connects {origin} to {destination}") from exc

    base = sum(graph.edges[u, v]["base_minutes"] for u, v in pairwise(path))
    distance = sum(graph.edges[u, v]["distance_km"] for u, v in pairwise(path))
    eta = round(max(MIN_ETA_MIN, base * PRIORITY_CLEARANCE_FACTOR), 1)

    red_zones = [sid for sid, s in sectors.items() if risk.is_red(s.occupancy_pct, s.risk_status)]
    bypassed = sorted(sid for sid in red_zones if sid not in path)
    return Route(path=path, eta_minutes=eta, distance_km=round(distance, 2), bypassed_red_zones=bypassed)

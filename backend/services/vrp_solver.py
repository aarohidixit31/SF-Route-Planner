"""
VRP Solver — Google OR-Tools with greedy fallback
=================================================
Objective:
  Minimise total travel distance
  Maximise revenue-weighted customer coverage (via arc cost bonus)

Greedy fallback activates automatically if ortools is not installed.
"""
import math
from typing import List


class VRPSolver:

    def solve(
        self,
        distance_matrix:        List[List[float]],
        demands:                List[int],
        revenues:               List[float],
        num_vehicles:           int,
        depot:                  int = 0,
        max_distance_per_route: int = 200_000,  # metres
    ) -> List[List[int]]:
        """
        Returns a list of routes.
        Each route = list of node indices, depot at start and end.
        """
        try:
            from ortools.constraint_solver import routing_enums_pb2
            from ortools.constraint_solver import pywrapcp
            return self._ortools(
                distance_matrix, demands, revenues,
                num_vehicles, depot, max_distance_per_route,
                routing_enums_pb2, pywrapcp,
            )
        except ImportError:
            return self._greedy(distance_matrix, revenues, num_vehicles, depot)

    # ── OR-Tools solver ────────────────────────────────────────────────

    def _ortools(
        self, dist_matrix, demands, revenues,
        num_vehicles, depot, max_dist, pb2, pywrapcp
    ):
        n          = len(dist_matrix)
        int_matrix = [[int(d) for d in row] for row in dist_matrix]

        manager = pywrapcp.RoutingIndexManager(n, num_vehicles, depot)
        routing = pywrapcp.RoutingModel(manager)

        def _arc_cost(i, j):
            fi, fj = manager.IndexToNode(i), manager.IndexToNode(j)
            base   = int_matrix[fi][fj]
            # Subtract revenue bonus to prioritise high-value customers
            bonus  = max(0, int(revenues[fj] * 5)) if fj != depot else 0
            return max(1, base - bonus)

        cb = routing.RegisterTransitCallback(_arc_cost)
        routing.SetArcCostEvaluatorOfAllVehicles(cb)
        routing.AddDimension(cb, 0, max_dist, True, "Distance")

        params = pywrapcp.DefaultRoutingSearchParameters()
        params.first_solution_strategy = (
            pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        )
        params.local_search_metaheuristic = (
            pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        )
        params.time_limit.seconds = 10

        sol = routing.SolveWithParameters(params)
        if not sol:
            return self._greedy(dist_matrix, revenues, num_vehicles, depot)

        routes = []
        for v in range(num_vehicles):
            route, idx = [], routing.Start(v)
            while not routing.IsEnd(idx):
                route.append(manager.IndexToNode(idx))
                idx = sol.Value(routing.NextVar(idx))
            route.append(manager.IndexToNode(idx))
            routes.append(route)
        return routes

    # ── Greedy fallback ────────────────────────────────────────────────

    def _greedy(self, dist_matrix, revenues, num_vehicles, depot):
        """
        Nearest-neighbour tour per vehicle.
        Customers sorted by revenue descending so best are served first.
        """
        customers = [i for i in range(len(dist_matrix)) if i != depot]
        customers.sort(
            key=lambda i: revenues[i] if i < len(revenues) else 0.0,
            reverse=True,
        )
        chunk  = math.ceil(len(customers) / max(num_vehicles, 1))
        routes = []
        for v in range(num_vehicles):
            batch = customers[v * chunk:(v + 1) * chunk]
            if not batch:
                continue
            route, remaining, cur = [depot], list(batch), depot
            while remaining:
                nxt = min(remaining, key=lambda j: dist_matrix[cur][j])
                route.append(nxt)
                remaining.remove(nxt)
                cur = nxt
            route.append(depot)
            routes.append(route)
        return routes
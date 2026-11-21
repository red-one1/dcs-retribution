from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from game.ato.flighttype import FlightType
from game.commander.tasks.packageplanningtask import PackagePlanningTask
from game.commander.missionproposals import ProposedFlight
from game.commander.theaterstate import TheaterState
from game.dcs.refuelingsystem import RefuelingSystem
from game.theater import MissionTarget


@dataclass
class PlanRefueling(PackagePlanningTask[MissionTarget]):
    #: The receiver system the theater tanker must support. None accepts any tanker.
    refueling_system: Optional[RefuelingSystem] = None

    def preconditions_met(self, state: TheaterState) -> bool:
        if (
            state.context.coalition.player.is_blue
            and not state.context.settings.auto_ato_behavior_tankers
        ):
            return False
        if not super().preconditions_met(state):
            return False
        return (self.target, self.refueling_system) in state.refueling_targets

    def apply_effects(self, state: TheaterState) -> None:
        state.refueling_targets.remove((self.target, self.refueling_system))
        # A tanker that supports more than one system (or a probe tanker planned
        # for one requirement) also satisfies any other matching requirement at the
        # same location, so don't plan a redundant tanker for it.
        tankers = [
            f.unit_type
            for f in (self.package.flights if self.package else [])
            if f.flight_type is FlightType.REFUELING
        ]
        for target, system in list(state.refueling_targets):
            if target != self.target or system is None:
                continue
            if any(t.can_refuel(system) for t in tankers):
                state.refueling_targets.remove((target, system))
        super().apply_effects(state)

    def propose_flights(self) -> None:
        self.flights.append(
            ProposedFlight(
                FlightType.REFUELING, 1, refueling_system=self.refueling_system
            )
        )
        self.propose_flight(FlightType.ESCORT, 2)

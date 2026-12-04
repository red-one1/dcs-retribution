from typing import Any
from unittest.mock import MagicMock

import pytest
from dcs.task import (
    ControlledTask,
    OptROE,
    RunScript,
    StartCommand,
    SwitchWaypoint,
    Task,
)

from game.ato import FlightType
from game.missiongenerator.aircraft.aircraftgenerator import AircraftGenerator
from game.missiongenerator.aircraft.waypoints.joinpoint import JoinPointBuilder
from game.missiongenerator.aircraft.waypoints.splitpoint import SplitPointBuilder
from game.utils import feet, nautical_miles


def _roe_values(tasks: list[Task]) -> list[int]:
    return [
        t.params["action"]["params"]["value"] for t in tasks if isinstance(t, OptROE)
    ]


def _escort_join_builder() -> Any:
    # Bypass __init__ (it needs a full flight/mission); add_tasks only consults these.
    builder: Any = object.__new__(JoinPointBuilder)
    builder.flight = MagicMock()
    builder.flight.flight_type = FlightType.ESCORT
    builder.flight.is_helo = False
    builder.flight.squadron.coalition.game.settings.ai_unlimited_fuel = False
    builder.flight.coalition.doctrine.escort_engagement_range = nautical_miles(30)
    builder.flight.coalition.doctrine.escort_spacing = feet(2000)
    builder.package = MagicMock()
    builder.package.primary_flight.group_id = 5
    builder.group = MagicMock()
    builder.group.id = 7
    return builder


def test_escort_goes_aggressive_at_join_before_the_escort_task() -> None:
    """The Escort task only designates threats to the escorted group, which under the
    transit ROE (designated targets only) leaves escorts passive. Waypoint actions run
    in order and the Escort task lasts until the split, so the ROE and the leash's join
    flag must precede it to take effect while escorting."""
    waypoint = MagicMock(tasks=[])

    _escort_join_builder().add_tasks(waypoint)

    tasks = waypoint.tasks
    escort_index = next(i for i, t in enumerate(tasks) if isinstance(t, ControlledTask))
    before_escort = tasks[:escort_index]
    assert _roe_values(before_escort) == [OptROE.Values.OpenFireWeaponFree]
    assert any(
        isinstance(t, RunScript)
        and 'setUserFlag("escort-join-7", true)'
        in t.params["action"]["params"]["command"]
        for t in before_escort
    )


def _escort_split_builder(flight_type: FlightType, point_count: int) -> Any:
    # Bypass __init__ (it needs a full flight/mission); add_tasks only consults these.
    builder: Any = object.__new__(SplitPointBuilder)
    builder.flight = MagicMock()
    builder.flight.flight_type = flight_type
    builder.flight.is_helo = False
    builder.flight.squadron.coalition.game.settings.ai_unlimited_fuel = False
    builder.flight.coalition.game.settings.plugins.get.return_value = None
    builder.package = MagicMock()  # primary_flight is some other flight
    builder.group = MagicMock()
    builder.group.points = [MagicMock() for _ in range(point_count)]
    builder.group.tasks = []
    builder.group.add_trigger_action.side_effect = builder.group.tasks.append
    return builder


@pytest.mark.parametrize("flight_type", [FlightType.ESCORT, FlightType.SEAD_ESCORT])
def test_escort_split_switches_escort_to_its_split_point(
    flight_type: FlightType,
) -> None:
    """Once the package splits the escort must jump to its own split point and stop
    engaging freely. Without the triggered switch an escort resumes its route at
    ESCORT HOLD, flying back toward the target while the package heads home."""
    builder = _escort_split_builder(flight_type, point_count=6)
    waypoint = MagicMock(tasks=[])

    builder.add_tasks(waypoint)

    switches = [t for t in builder.group.tasks if isinstance(t, SwitchWaypoint)]
    assert len(switches) == 1
    assert switches[0].params["action"]["params"]["goToWaypointIndex"] == 6
    assert _roe_values(waypoint.tasks) == [OptROE.Values.OpenFire]


@pytest.mark.parametrize(
    "triggered_actions,expected",
    [
        # A delayed cold start puts its StartCommand at index 1.
        ([StartCommand(), SwitchWaypoint(None, 6)], 2),
        ([SwitchWaypoint(None, 6)], 1),
        # Never push an unrelated action (e.g. re-sending the start command).
        ([StartCommand()], None),
    ],
)
def test_split_trigger_pushes_the_escort_switch_waypoint_action(
    triggered_actions: list[Task], expected: int | None
) -> None:
    group = MagicMock()
    group.tasks = triggered_actions

    assert AircraftGenerator._split_switch_action_index(group) == expected


def test_primary_flight_is_generated_before_its_escorts() -> None:
    """Escorts read the primary flight's DCS group ID for their escort task, leash and
    split trigger, so the primary must be generated first even if added last."""
    escort, sead, strike = MagicMock(), MagicMock(), MagicMock()
    package = MagicMock(flights=[escort, sead, strike], primary_flight=strike)

    assert AircraftGenerator._flights_in_generation_order(package) == [
        strike,
        escort,
        sead,
    ]

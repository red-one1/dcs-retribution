from dcs import Mission
from dcs.action import SetFlag
from dcs.condition import TimeAfter
from dcs.task import ControlledTask, OptROE
from dcs.triggers import TriggerOnce, Event

from game.ato import FlightType, Package

# ROE of escorts while not escorting: in transit, holding, and after the package split.
ESCORT_OFF_TASK_ROE = OptROE.Values.OpenFire


def escort_on_task_roe(flight_type: FlightType) -> int:
    """ROE of an escort from its JOIN until the package splits.

    OpenFire only allows targets designated by the group's tasks, and the DCS Escort task
    only designates threats to the escorted group, which leaves fighter escorts passive.
    Fighter escorts instead engage any air threat they detect, still prioritising the
    escort task's threat types, while the escort leash keeps them near the package.
    """
    if flight_type == FlightType.ESCORT:
        return OptROE.Values.OpenFireWeaponFree
    return ESCORT_OFF_TASK_ROE


def escort_join_flag(group_id: int) -> str:
    """User flag set once the escort group starts escorting at its JOIN waypoint."""
    return f"escort-join-{group_id}"


def create_stop_orbit_trigger(
    orbit: ControlledTask, package: Package, mission: Mission, elapsed: int
) -> None:
    orbit.stop_if_user_flag(id(package), True)
    orbits = [
        x
        for x in mission.triggerrules.triggers
        if x.comment == f"StopOrbit{id(package)}"
    ]
    if not any(orbits):
        stop_trigger = TriggerOnce(Event.NoEvent, f"StopOrbit{id(package)}")
        stop_condition = TimeAfter(elapsed)
        stop_action = SetFlag(id(package))
        stop_trigger.add_condition(stop_condition)
        stop_trigger.add_action(stop_action)
        mission.triggerrules.triggers.append(stop_trigger)

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest

from game.ato.flighttype import FlightType
from game.commander.tasks.primitive.refueling import PlanRefueling
from game.dcs.aircrafttype import AircraftType
from game.dcs.refuelingsystem import RefuelingSystem
from game.squadrons.airwing import AirWing

BOOM = RefuelingSystem.BOOM
PROBE = RefuelingSystem.PROBE


@pytest.fixture(autouse=True, scope="module")
def _saved_games_dir(tmp_path_factory: pytest.TempPathFactory) -> None:
    # Loading aircraft data looks for user weapon injections in the DCS saved
    # games folder, which must be configured.
    from game import persistency

    persistency.setup(str(tmp_path_factory.mktemp("saved_games")), False, 0)


@pytest.mark.parametrize(
    "variant_id,expected",
    [
        ("F/A-18C Hornet (Lot 20)", PROBE),
        ("F-16CM Fighting Falcon (Block 50)", BOOM),
        ("F-15E Strike Eagle", BOOM),
        ("AV-8B Harrier II Night Attack", PROBE),
        ("Su-27 Flanker-B", None),
    ],
)
def test_receiver_systems(variant_id: str, expected: Optional[RefuelingSystem]) -> None:
    assert AircraftType.named(variant_id).refueling_system is expected


def test_every_tanker_declares_a_system() -> None:
    tankers = [a for a in AircraftType.iter_all() if a.capable_of(FlightType.REFUELING)]
    assert tankers
    missing = [a.variant_id for a in tankers if not a.tanker_refueling_systems]
    assert not missing, f"Tankers without tanker_refueling_systems: {missing}"


def test_tanker_compatibility() -> None:
    kc135 = next(AircraftType.for_dcs_type(_dcs("KC-135")))
    mprs = next(AircraftType.for_dcs_type(_dcs("KC135MPRS")))
    assert kc135.can_refuel(BOOM) and not kc135.can_refuel(PROBE)
    assert mprs.can_refuel(PROBE) and not mprs.can_refuel(BOOM)


def _dcs(dcs_id: str) -> Any:
    from dcs.planes import plane_map

    return plane_map[dcs_id]


def _squadron(aircraft: AircraftType, task: FlightType, size: int = 4) -> Any:
    return SimpleNamespace(
        aircraft=aircraft,
        primary_task=task,
        expected_size_next_turn=size,
        can_auto_assign=lambda t: t is task,
    )


def _air_wing(*squadrons: Any) -> AirWing:
    wing = AirWing.__new__(AirWing)
    wing.squadrons = {}
    for s in squadrons:
        wing.squadrons.setdefault(s.aircraft, []).append(s)
    return wing


def test_air_wing_receiver_systems_ignore_tankers_and_empty_squadrons() -> None:
    hornet = AircraftType.named("F/A-18C Hornet (Lot 20)")
    viper = AircraftType.named("F-16CM Fighting Falcon (Block 50)")
    s3 = next(AircraftType.for_dcs_type(_dcs("S-3B Tanker")))
    wing = _air_wing(
        _squadron(viper, FlightType.STRIKE, size=0),
        _squadron(s3, FlightType.REFUELING),
    )
    assert wing.receiver_refueling_systems() == set()

    wing = _air_wing(
        _squadron(hornet, FlightType.STRIKE), _squadron(viper, FlightType.BARCAP)
    )
    assert wing.receiver_refueling_systems() == {BOOM, PROBE}


def test_air_wing_can_auto_plan_tanker_for() -> None:
    kc135 = next(AircraftType.for_dcs_type(_dcs("KC-135")))
    wing = _air_wing(_squadron(kc135, FlightType.REFUELING))
    assert wing.can_auto_plan_tanker_for(BOOM)
    assert not wing.can_auto_plan_tanker_for(PROBE)


def test_theater_tanker_covering_other_requirement_removes_it() -> None:
    target = object()
    mprs = next(AircraftType.for_dcs_type(_dcs("KC135MPRS")))
    state: Any = SimpleNamespace(
        refueling_targets=[(target, BOOM), (target, PROBE)],
        recovery_targets={},
    )
    task = PlanRefueling(target, BOOM)  # type: ignore[arg-type]
    flight = MagicMock(flight_type=FlightType.REFUELING, unit_type=mprs, is_helo=True)
    task.package = MagicMock(flights=[flight])
    task.apply_effects(state)
    # The planned tanker happens to be drogue-only, so it also satisfies the
    # remaining PROBE requirement and no second tanker is planned.
    assert state.refueling_targets == []

    state.refueling_targets = [(target, BOOM), (target, PROBE)]
    kc135 = next(AircraftType.for_dcs_type(_dcs("KC-135")))
    flight.unit_type = kc135
    task.apply_effects(state)
    assert state.refueling_targets == [(target, PROBE)]

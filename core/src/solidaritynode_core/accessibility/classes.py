"""``T₀`` by level, car-access classes and staff-travel services (Spec 01 §4.3, R9, R11, R12).

Three steps turn travel times per mode into the access weights that the 2SFCA allocation uses
(Spec 01 §4.3; OQ-3, OQ-5, OQ-52):

1. **``T₀`` by level** (R9, OQ-3): the cut-off of residents is set per mode and may be made more
   specific per group, per service, or both; the most specific row that matches a cell applies
   (ADR 0021, "Which row applies"). The cut-off of staff is set per mode and service (R12).
2. **Car-access classes** (R11, OQ-5): the ``car`` class takes the larger of the car and walking
   weights, the ``no_car`` class the larger of walking and public transport, or walking alone
   when the package has no public transport data.
3. **Staff-travel services** (R12, OQ-52): the staff use the fastest of their modes, the largest
   weight over the modes with travel times, each with the service's staff ``T₀`` for that mode,
   for every group and class; group mobility and car access then play no part.

Public transport times come from timetables (OQ-52, #94); until then a run has no public
transport mode and records it (:data:`NO_PUBLIC_TRANSPORT`). Walking times are the mean of the
way there and the way back, with slope (R13, OQ-36). They are the same for every group, which
differs through ``T₀`` only, until the steps of the mobility-limited group (#92).
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import numpy.typing as npt

from solidaritynode_core.accessibility.weight import WeightFunction, gaussian_weight
from solidaritynode_core.model import IndexedValues, TransportMode
from solidaritynode_core.model.notation import Dim

__all__ = [
    "NO_PUBLIC_TRANSPORT",
    "CarAccessClass",
    "MissingT0Error",
    "ServiceTravel",
    "T0Key",
    "WhoTravels",
    "access_weights",
    "class_weights",
    "resolve_t0",
    "staff_weight",
    "times_by_mode",
]

NO_PUBLIC_TRANSPORT = "no public transport data"
"""Value of the ``public_transport`` attribute of weights computed without public transport
times: the ``no_car`` class walks (Spec 01 R11; shown to users, Spec 01 §8.4)."""


class CarAccessClass(StrEnum):
    """Car-access class ``κ`` of a group (Spec 01 §3; OQ-5)."""

    CAR = "car"
    NO_CAR = "no_car"


class WhoTravels(StrEnum):
    """Who travels for a service (Spec 01 R12; ADR 0021 ``parameters/services.csv``)."""

    RESIDENTS = "residents"
    STAFF = "staff"


@dataclass(frozen=True)
class ServiceTravel:
    """How a service is reached (Spec 01 R12; OQ-5, OQ-52).

    Args:
        who_travels: Residents go to the facility, or staff go to the residents.
        visit_length_min: Length of a visit in minutes, greater than 0; public transport looks
            for the return trip after it (OQ-52, #94). Configuration, not drawn.

    Raises:
        ValueError: If the visit length is not finite and greater than 0.
    """

    who_travels: WhoTravels
    visit_length_min: float

    def __post_init__(self) -> None:
        """Check the visit length."""
        if not (np.isfinite(self.visit_length_min) and self.visit_length_min > 0):
            raise ValueError("visit length must be finite and greater than 0 minutes")


@dataclass(frozen=True)
class T0Key:
    """Key of a ``T₀`` value: a mode, and optionally a group and a service (R9; ADR 0021).

    ``None`` means "not specific" in that dimension, like an empty key column of
    ``parameters/values.csv``.
    """

    mode: TransportMode
    group: Hashable | None = None
    service: Hashable | None = None


class MissingT0Error(LookupError):
    """No ``T₀`` row matches a cell (ADR 0021: an error that names the parameter and the cell)."""


def resolve_t0[T](
    table: Mapping[T0Key, T],
    mode: TransportMode,
    group: Hashable,
    service: Hashable,
    *,
    parameter: str = "t0",
) -> T:
    """Return the ``T₀`` of the most specific row that matches a cell (Spec 01 R9; OQ-3).

    The levels are tried from the most specific: mode × group × service, mode × service,
    mode × group, mode. A service row is more specific than a group row, as ADR 0021 compares
    ``service_id`` before ``group_id``. The row is returned as written: no widening is applied
    to a fallback (ADR 0021; widths are OQ-45).

    Args:
        table: ``T₀`` values by key; a value is whatever the caller needs (a distribution, a
            row, or minutes, one per Monte Carlo draw).
        mode: Mode ``m`` of the cell.
        group: Group ``g`` of the cell (``ALL`` for all residents).
        service: Service ``s`` of the cell.
        parameter: Parameter code named in the error (``t0`` or ``t0_staff``).

    Returns:
        The value of the matching row.

    Raises:
        MissingT0Error: If no row matches; the message names the parameter and the cell.

    Spec: Spec 01 R9; ADR 0021 "Which row applies".
    """
    for key in (
        T0Key(mode, group, service),
        T0Key(mode, None, service),
        T0Key(mode, group, None),
        T0Key(mode, None, None),
    ):
        if key in table:
            return table[key]
    raise MissingT0Error(
        f"{parameter}: no row for mode {mode.value}, group {group}, service {service}"
    )


def class_weights(
    walk: npt.ArrayLike,
    car: npt.ArrayLike,
    public_transport: npt.ArrayLike | None = None,
) -> dict[CarAccessClass, npt.NDArray[np.float64]]:
    """Weights of the two car-access classes from the weights per mode (Spec 01 R11; OQ-5).

    The ``car`` class uses the larger of the car and walking weights; the ``no_car`` class the
    larger of walking and public transport, or walking alone without public transport data.

    Args:
        walk: Walking weights in ``[0, 1]``, any shape.
        car: Car weights, broadcastable against ``walk``.
        public_transport: Public transport weights (the mean over examined times, OQ-52), or
            ``None`` when the package has no public transport data.

    Returns:
        The weights of each class (dimensionless, broadcast shape of the inputs).

    Spec: Spec 01 R11, KA-3.
    """
    w_walk = np.asarray(walk, dtype=np.float64)
    w_car = np.asarray(car, dtype=np.float64)
    no_car = w_walk if public_transport is None else np.maximum(w_walk, public_transport)
    return {
        CarAccessClass.CAR: np.maximum(w_car, w_walk),
        CarAccessClass.NO_CAR: np.broadcast_to(
            no_car, np.broadcast_shapes(w_walk.shape, w_car.shape)
        ).copy(),
    }


def staff_weight(per_mode: Mapping[TransportMode, npt.ArrayLike]) -> npt.NDArray[np.float64]:
    """Weight of a staff-travel service: the largest over the staff's modes (Spec 01 R12; OQ-52).

    Each weight is already computed with the service's staff ``T₀`` for its mode.

    Args:
        per_mode: Weights per mode, broadcastable against each other; at least one mode.

    Returns:
        The element-wise maximum (dimensionless).

    Raises:
        ValueError: If no mode is given.

    Spec: Spec 01 R12, KA-4.
    """
    if not per_mode:
        raise ValueError("staff travel needs at least one mode")
    return np.asarray(
        np.maximum.reduce(
            np.broadcast_arrays(*(np.asarray(w, np.float64) for w in per_mode.values()))
        ),
        dtype=np.float64,
    )


def _draws(value: npt.ArrayLike) -> npt.NDArray[np.float64]:
    """Return a ``T₀`` as a 1-D array of draws (one element for a fixed value)."""
    array = np.atleast_1d(np.asarray(value, dtype=np.float64))
    if array.ndim != 1:
        raise ValueError("a T₀ is a number or a 1-D array of Monte Carlo draws")
    return array


def times_by_mode(
    travel_times: IndexedValues,
) -> tuple[list[TransportMode], dict[TransportMode, npt.NDArray[np.float64]], int | None]:
    """Split travel times into one array per mode, each ``(unit, facility, draws)``.

    Args:
        travel_times: Minutes with dims ``(unit, facility, mode)``, or ``(unit, facility, mode,
            sample)`` when the times vary by draw (car times with traffic and parking, OQ-53).

    Returns:
        The modes in order, the minutes per mode with a last axis of one element (fixed times)
        or of the draw count, and the draw count of the times (``None`` when they are fixed).

    Raises:
        ValueError: On other dims.

    Spec: Spec 01 §4.3, R11, R13; OQ-53.
    """
    dims = set(travel_times.dims)
    base = {Dim.UNIT, Dim.FACILITY, Dim.MODE}
    if dims not in (base, base | {Dim.SAMPLE}):
        raise ValueError("travel times need dims (unit, facility, mode[, sample])")
    order = [Dim.UNIT.value, Dim.FACILITY.value, Dim.MODE.value]
    sampled = Dim.SAMPLE in dims
    data = travel_times.to_dataarray().transpose(*order, *([Dim.SAMPLE.value] if sampled else []))
    modes = [TransportMode(str(m)) for m in data.coords[Dim.MODE.value].values]
    values = np.asarray(data.values, dtype=np.float64)
    if not sampled:
        values = values[..., np.newaxis]
    times = {m: values[:, :, k, :] for k, m in enumerate(modes)}
    return modes, times, (values.shape[-1] if sampled else None)


def access_weights(
    travel_times: IndexedValues,
    *,
    groups: Sequence[Hashable],
    services: Mapping[Hashable, ServiceTravel],
    t0: Mapping[T0Key, npt.ArrayLike],
    t0_staff: Mapping[T0Key, npt.ArrayLike],
    weight: WeightFunction = gaussian_weight,
) -> IndexedValues:
    """Access weights per unit, facility, group, car-access class and service (Spec 01 §4.3).

    For a service that residents travel to, each mode's weight uses the residents' ``T₀`` of
    the cell (R9) and the classes combine the modes (R11). For a staff-travel service, the
    weight is the largest over all modes with travel times, each with the service's staff
    ``T₀`` for that mode, and it is the same for every group and class (R12, OQ-52).

    Args:
        travel_times: Minutes with dims ``(unit, facility, mode)``, ``inf`` where unreachable;
            the modes are ``walk`` and ``car``, and ``public_transport`` when the package has
            timetables (#94). The same times serve every group (R13, first slice). A last
            ``sample`` dim gives times that vary by draw (car times with traffic and parking,
            OQ-53), with the same count as the ``T₀`` draws.
        groups: Group labels, including the all-residents lens (``ALL``) when it is needed.
        services: Travel configuration per service label.
        t0: Residents' ``T₀`` by key (mode, optional group, optional service), in minutes: a
            number or a 1-D array of Monte Carlo draws.
        t0_staff: Staff ``T₀`` by key (mode and service), same form.
        weight: The weight form, :func:`gaussian_weight` (baseline) or
            :func:`~solidaritynode_core.accessibility.cutoff_weight` (sensitivity only, R10).

    Returns:
        Dimensionless weights with dims ``(unit, facility, group, class, service)``, plus a
        last ``sample`` dim when any ``T₀`` has draws (all with the same count). The attribute
        ``public_transport`` is ``"timetables"`` or :data:`NO_PUBLIC_TRANSPORT`.

    Raises:
        ValueError: If the dims of ``travel_times`` are not ``(unit, facility, mode)``, walking
            or car times are missing, or the ``T₀`` draw counts differ.
        MissingT0Error: If a cell has no ``T₀`` row.

    Spec: Spec 01 R9, R11, R12; KA-3, KA-4.
    """
    modes, times, timed = times_by_mode(travel_times)
    data = travel_times.to_dataarray()
    if TransportMode.WALK not in modes or TransportMode.CAR not in modes:
        raise ValueError("travel times need the walk and car modes")
    has_pt = TransportMode.PUBLIC_TRANSPORT in modes

    sizes = {len(_draws(v)) for v in (*t0.values(), *t0_staff.values())} - {1}
    if timed is not None and timed > 1:
        sizes.add(timed)
    if len(sizes) > 1:
        raise ValueError(f"T₀ and travel time draws differ in count: {sorted(sizes)}")
    n = sizes.pop() if sizes else 1
    sampled = (
        n > 1
        or timed is not None
        or any(np.ndim(v) == 1 for v in (*t0.values(), *t0_staff.values()))
    )

    def w(mode: TransportMode, value: npt.ArrayLike) -> npt.NDArray[np.float64]:
        # (unit, facility, 1 or n) against (n,) gives (unit, facility, n).
        return weight(times[mode], np.broadcast_to(_draws(value), (n,)))

    n_units, n_facilities = times[TransportMode.WALK].shape[:2]
    out = np.empty((n_units, n_facilities, len(groups), 2, len(services), n), dtype=np.float64)
    for k, (service, travel) in enumerate(services.items()):
        if travel.who_travels is WhoTravels.STAFF:
            staff = staff_weight(
                {
                    m: w(m, resolve_t0(t0_staff, m, None, service, parameter="t0_staff"))
                    for m in modes
                }
            )
            out[:, :, :, :, k, :] = staff[:, :, np.newaxis, np.newaxis, :]
            continue
        for j, group in enumerate(groups):
            per_mode = {m: w(m, resolve_t0(t0, m, group, service)) for m in modes}
            classes = class_weights(
                per_mode[TransportMode.WALK],
                per_mode[TransportMode.CAR],
                per_mode.get(TransportMode.PUBLIC_TRANSPORT),
            )
            out[:, :, j, 0, k, :] = classes[CarAccessClass.CAR]
            out[:, :, j, 1, k, :] = classes[CarAccessClass.NO_CAR]

    coords: dict[Dim, Sequence[Hashable]] = {
        Dim.UNIT: list(data.coords[Dim.UNIT.value].values),
        Dim.FACILITY: list(data.coords[Dim.FACILITY.value].values),
        Dim.GROUP: list(groups),
        Dim.CAR_ACCESS_CLASS: [c.value for c in CarAccessClass],
        Dim.SERVICE: list(services),
    }
    if sampled:
        coords[Dim.SAMPLE] = list(range(n))
    values = out if sampled else out[..., 0]
    return IndexedValues(
        values,
        coords,
        name="class_weight",
        attrs={"unit": "1", "public_transport": "timetables" if has_pt else NO_PUBLIC_TRANSPORT},
    )

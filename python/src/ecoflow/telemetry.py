"""Internal telemetry state, independent of devices, codecs and transports."""

from __future__ import annotations

from copy import deepcopy
from datetime import UTC, datetime
from typing import Any, cast

Path = tuple[str, ...]


class TelemetryState:
    """Own raw readings and their local receipt times as one consistent view.

    Updates return a candidate state. An adapter can parse it before replacing
    its current state, so a malformed payload cannot poison later updates.
    Callers receive copies; neither input payloads nor returned mappings can
    mutate retained state. This class knows no units or vendor field aliases.

    Receipt times are kept per key path (a tuple of keys), so a flat key that
    contains a dot, such as ``"a.b"``, never shares a receipt time with the
    nested path ``a`` → ``b``.
    """

    def __init__(self) -> None:
        self._values: dict[str, Any] = {}
        self._received_at: dict[Path, datetime] = {}

    @property
    def values(self) -> dict[str, Any]:
        """Return an independent copy of the raw cached view."""
        return deepcopy(self._values)

    @property
    def field_received_at(self) -> dict[str, datetime]:
        """Return local receipt times for normalised raw leaves, not sample age.

        Keys are leaf paths joined with ``"."``. If a flat key containing a
        dot and a nested path render to the same string (``{"a.b": ..}`` and
        ``{"a": {"b": ..}}``), the later of their two receipt times is shown.
        """
        times: dict[str, datetime] = {}
        for path, at in self._received_at.items():
            key = ".".join(path)
            previous = times.get(key)
            if previous is None or at > previous:
                times[key] = at
        return times

    def updated(
        self, data: dict[str, Any], *, received_at: datetime | None = None
    ) -> TelemetryState:
        """Merge partial nested objects, retaining untouched values and times.

        Replacing an object with a scalar (or vice versa) removes obsolete
        leaf timestamps. Zero, False and None are preserved as supplied; the
        device's parser decides whether a value is a valid measurement.
        """
        result = TelemetryState()
        result._values = self.values
        result._received_at = self._received_at.copy()
        now = received_at if received_at is not None else datetime.now(UTC)

        def forget(path: Path) -> None:
            depth = len(path)
            for old in list(result._received_at):
                if old[:depth] == path:
                    del result._received_at[old]

        def merge(
            target: dict[str, Any], incoming: dict[str, Any], prefix: Path = ()
        ) -> None:
            for key, value in incoming.items():
                path = (*prefix, key)
                if isinstance(value, dict):
                    previous = target.get(key)
                    if not isinstance(previous, dict):
                        forget(path)
                        previous = {}
                        target[key] = previous
                    merge(
                        cast(dict[str, Any], previous),
                        cast(dict[str, Any], value),
                        path,
                    )
                else:
                    forget(path)
                    target[key] = deepcopy(value)
                    result._received_at[path] = now

        merge(result._values, data)
        return result

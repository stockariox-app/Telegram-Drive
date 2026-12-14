"""P0. Trusted host injection only. No command-line mechanism to bind a provider."""
from dataclasses import dataclass
from enum import Enum
import secrets
from threading import Event, Lock, Timer
from typing import Callable
import time
from typing import Protocol


class Role(Enum):
    SENDER = "sender"
    READER = "reader"


@dataclass(frozen=True, slots=True, repr=False)
class Binding:
    role: Role
    generation: int
    policy: bytes  # random local policy handle, never a Telegram identifier


@dataclass(frozen=True, slots=True, repr=False)
class Probe:
    binding: Binding
    challenge: bytes


@dataclass(frozen=True, slots=True, repr=False)
class Evidence:
    probe: Probe
    live_owner_matches: bool
    exact_channel_matches: bool
    private_channel: bool
    full_audience_visible: bool
    exact_audience_matches: bool


@dataclass(frozen=True, slots=True, repr=False)
class Window:
    cancelled: Event
    deadline: float
    before_io: Callable[[], None]


class Engine(Protocol):
    def inspect(self, request: Probe, window: Window) -> Evidence: ...
    def current(self, binding: Binding) -> bool: ...


NAME = "td_native_scope"


def catalog():
    return [dict(name=NAME, description="Verifica el alcance local de solo lectura",
                 inputSchema=dict(type="object", properties={}, additionalProperties=False),
                 annotations=dict(readOnlyHint=True, destructiveHint=False,
                                  idempotentHint=True, openWorldHint=True))]


class Scope:
    def __init__(self, engine: Engine, binding: Binding, ttl_seconds: int):
        if (type(binding) is not Binding or type(binding.role) is not Role
                or type(binding.generation) is not int or binding.generation < 0
                or type(binding.policy) is not bytes or len(binding.policy) != 32
                or type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 60):
            raise ValueError
        self._binding = binding
        self._engine = engine
        self._expires = time.monotonic() + ttl_seconds
        self._lock = Lock()
        self._cancelled = Event()
        self._used = False
        self._pending = False

    def revoke(self):
        with self._lock:
            self._cancelled.set()

    def _check_locked(self):
        if self._cancelled.is_set() or time.monotonic() >= self._expires:
            self._cancelled.set()
            raise PermissionError

    def authorize(self):
        with self._lock:
            self._check_locked()

    def _live(self):
        self.authorize()
        if self._engine.current(self._binding) is not True:
            self.revoke()
            raise PermissionError
        # The host check itself may have blocked or triggered revocation.
        self.authorize()

    def publish(self, line):
        try:
            self._live()
            with self._lock:
                self._check_locked()
                if not self._pending:
                    raise PermissionError
                self._pending = False
                print(line, flush=True)
        except Exception:
            raise PermissionError from None
        finally:
            self.revoke()

    def query(self, name, args):
        if name != NAME or type(args) is not dict or args:
            raise ValueError
        with self._lock:
            self._check_locked()
            if self._used:
                raise PermissionError
            self._used = True
            self._expires = min(self._expires, time.monotonic() + 5)
        b = self._binding
        request = Probe(b, secrets.token_bytes(32))
        window = Window(self._cancelled, self._expires, self._live)
        timer = Timer(max(0, self._expires - time.monotonic()), self.revoke)
        timer.daemon = True
        timer.start()
        try:
            self._live()
            reply = self._engine.inspect(request, window)
            self.authorize()
            if (type(reply) is not Evidence or type(reply.probe) is not Probe
                    or type(reply.probe.binding) is not Binding
                    or type(reply.probe.binding.generation) is not int
                    or type(reply.probe.binding.policy) is not bytes
                    or type(reply.probe.challenge) is not bytes or reply.probe != request
                    or not all(x is True for x in (
                        reply.live_owner_matches, reply.exact_channel_matches,
                        reply.private_channel, reply.full_audience_visible,
                        reply.exact_audience_matches))
                    ):
                raise PermissionError
            self._live()
            with self._lock:
                self._check_locked()
                self._pending = True
        except Exception:
            self.revoke()
            raise PermissionError from None
        finally:
            timer.cancel()
        self.authorize()
        return dict(role=b.role.value, policy_matches=True, source="candidate_provider",
                    production_verified=False, can_execute=False, backup_verified=False,
                    removal_authorized=False)


def serve_bound(scope: Scope):
    # Called by a trusted host only. Never expose an engine selector over MCP.
    from videos_stdio import serve
    if type(scope) is not Scope:
        raise PermissionError
    try:
        return serve(scope, catalog, "td-native-read-p0", publish=scope.publish)
    finally:
        scope.revoke()


if __name__ == "__main__":
    raise SystemExit(2)

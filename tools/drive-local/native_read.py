"""P0. Trusted host injection only. No command-line mechanism to bind a provider."""
from dataclasses import dataclass
from enum import Enum
import secrets
from threading import Lock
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


class Engine(Protocol):
    def inspect(self, request: Probe) -> Evidence: ...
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
        self._revoked = False

    def revoke(self):
        with self._lock:
            self._revoked = True

    def authorize(self, *, deadline=None):
        with self._lock:
            limit = self._expires if deadline is None else min(self._expires, deadline)
            if self._revoked or time.monotonic() >= limit:
                raise PermissionError

    def query(self, name, args):
        if name != NAME or type(args) is not dict or args:
            raise ValueError
        self.authorize()
        b = self._binding
        request = Probe(b, secrets.token_bytes(32))
        deadline = time.monotonic() + 5
        try:
            if self._engine.current(b) is not True:
                raise PermissionError
            # current() may have blocked while the grant was revoked or expired.
            # The host still owns cancellation of work already in flight.
            self.authorize(deadline=deadline)
            reply = self._engine.inspect(request)
            self.authorize(deadline=deadline)
            if (type(reply) is not Evidence or type(reply.probe) is not Probe
                    or type(reply.probe.binding) is not Binding
                    or type(reply.probe.binding.generation) is not int
                    or type(reply.probe.binding.policy) is not bytes
                    or type(reply.probe.challenge) is not bytes or reply.probe != request
                    or not all(x is True for x in (
                        reply.live_owner_matches, reply.exact_channel_matches,
                        reply.private_channel, reply.full_audience_visible,
                        reply.exact_audience_matches))
                    or self._engine.current(b) is not True):
                raise PermissionError
            self.authorize(deadline=deadline)
        except Exception:
            self.revoke()
            raise PermissionError from None
        return dict(role=b.role.value, policy_matches=True, source="candidate_provider",
                    production_verified=False, can_execute=False, backup_verified=False,
                    removal_authorized=False)


def serve_bound(scope: Scope):
    # Called by a trusted host only. Never expose an engine selector over MCP.
    from videos_stdio import serve
    if type(scope) is not Scope:
        raise PermissionError
    try:
        return serve(scope, catalog, "td-native-read-p0")
    finally:
        scope.revoke()


if __name__ == "__main__":
    raise SystemExit(2)

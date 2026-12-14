"""Decode the internal Rust Evidence frame. Never accept this frame from MCP callers."""
from dataclasses import fields
from typing import Protocol

from native_read import Binding, Evidence, Probe, Window


class TrustedHost(Protocol):
    def current(self, binding: Binding) -> bool: ...
    def inspect_native_scope(self, request: Probe, window: Window) -> dict: ...


def decode_native(frame: dict, request: Probe) -> Evidence:
    keys = {field.name for field in fields(Evidence)}
    if type(frame) is not dict or set(frame) != keys:
        raise PermissionError
    if not all(frame[key] is True for key in keys - {"probe"}):
        raise PermissionError
    probe = frame["probe"]
    if type(probe) is not dict or set(probe) != {"binding", "challenge"}:
        raise PermissionError
    b = probe["binding"]
    if type(b) is not dict or set(b) != {"generation", "role", "policy"}:
        raise PermissionError
    if (type(b["generation"]) is not int or b["generation"] != request.binding.generation
            or type(b["role"]) is not str or b["role"] != request.binding.role.value):
        raise PermissionError
    for items, expected in ((b["policy"], request.binding.policy),
                            (probe["challenge"], request.challenge)):
        if (type(items) is not list or len(items) != 32
                or not all(type(v) is int and 0 <= v <= 255 for v in items)
                or bytes(items) != expected or not any(items)):
            raise PermissionError
    return Evidence(probe=request, **{key: frame[key] for key in keys - {"probe"}})


class NativeAdapter:
    def __init__(self, host: TrustedHost):
        self._host = host

    def current(self, binding: Binding) -> bool:
        return self._host.current(binding) is True

    def inspect(self, request: Probe, window: Window) -> Evidence:
        window.before_io()
        return decode_native(self._host.inspect_native_scope(request, window), request)

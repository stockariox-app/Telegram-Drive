"""VIDEOS-02. Offline MCP stdio simulator. No production capability exists."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import time

STATUS = "td_video_status"
PLAN = "td_video_plan"
BATCH = "VIDEOS-01"
SCHEMA = json.loads(Path(__file__).with_name("VIDEOS-01.schema.json").read_text(encoding="utf-8"))
# Invented metadata only: (logical bytes, revision). No source files.
ITEMS = {"V01": (37, 1), "V02": (64, 2), "V03": (111, 3),
         "V04": (256, 4), "V05": (1024, 5)}
RESERVE = 10 * 1024**3
FREE = RESERVE + 512
MAX_LINE = 8192
MAX_REQUESTS = 128
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


@dataclass(frozen=True)
class Scope:
    process: int
    user: str = "example-user"
    client: str = "example-client"
    account: str = "example-account"
    folder: str = "example-folder"
    batch: str = BATCH
    revision: int = 1


class FixtureSession:
    def __init__(self):
        self.bound = self.current = Scope(os.getpid())
        self.started = time.monotonic()
        self.expires = self.started + 60
        self.revoked = False
        self.requests = {}
        self.journal = {}

    def authorize(self):
        if (self.revoked or self.current != self.bound or
                self.bound != Scope(os.getpid()) or time.monotonic() >= self.expires):
            self.revoked = True
            raise PermissionError

    def query(self, name, args):
        self.authorize()
        required = set(SCHEMA["required"])
        if name == PLAN:
            required.add("item")
        if (name not in (STATUS, PLAN) or type(args) is not dict or set(args) != required
                or args["operation"] != name or type(args["version"]) is not int
                or args["version"] != 1 or args["batch"] != BATCH
                or args["scope"] != "local-bound" or args["dry_run"] is not True
                or not isinstance(args["request_id"], str)
                or not re.fullmatch("[a-f0-9]{32}", args["request_id"])):
            raise ValueError
        item = args.get("item")
        if name == PLAN and (not isinstance(item, str) or item not in ITEMS):
            raise ValueError
        size, revision = ITEMS.get(item, (0, 0))
        key = (self.bound, name, item, size, revision)
        rid = args["request_id"]
        if rid in self.requests and self.requests[rid] != key:
            raise ValueError
        if rid not in self.requests and len(self.requests) >= MAX_REQUESTS:
            raise PermissionError
        self.requests[rid] = key
        # Single input loop, one process, no shared state. No transfer receipts.
        if key not in self.journal:
            result = dict(fixture=True, dry_run=True, can_execute=False,
                          bytes_transferred=0, cleanup_authorized=False,
                          blockers=["fixture_only", "no_real_authorization"])
            if name == STATUS:
                result.update(count=len(ITEMS), snapshot_age_seconds=int(time.monotonic()-self.started))
            else:
                minimum = RESERVE + 2 * size
                result.update(item=item, logical_bytes=size, minimum_bytes=minimum,
                              margin_bytes=FREE-minimum, theoretical_route="ordinary_document")
                if minimum > FREE:
                    result["blockers"].append("insufficient_space")
            self.journal[key] = result
        return self.journal[key]


def tools():
    result = []
    for name in (STATUS, PLAN):
        properties = dict(SCHEMA["properties"])
        properties["operation"] = {"const": name}
        required = list(SCHEMA["required"])
        if name == PLAN:
            required.append("item")
        else:
            del properties["item"]
        result.append(dict(name=name, description="Simulación local con metadatos ficticios",
                           inputSchema=dict(type="object", properties=properties,
                                            required=required, additionalProperties=False),
                           annotations=dict(readOnlyHint=True, destructiveHint=False,
                                            idempotentHint=True, openWorldHint=False)))
    return result


def unique(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError
        obj[k] = v
    return obj


def invalid_constant(_):
    raise ValueError


def serve(session, catalog=tools, name="videos-offline", *, publish=None):
    initialized = ready = False
    while line := sys.stdin.buffer.readline(MAX_LINE + 1):
        if len(line) > MAX_LINE:
            return 2
        response = {"jsonrpc": "2.0", "id": None}
        try:
            msg = json.loads(line.decode("utf-8"), object_pairs_hook=unique,
                             parse_constant=invalid_constant)
            if (type(msg) is not dict or msg.get("jsonrpc") != "2.0"
                    or set(msg) - {"jsonrpc", "method", "id", "params"}):
                raise ValueError
            method = msg["method"]
            params = msg.get("params", {})
            if type(params) is not dict:
                raise ValueError
            if "id" not in msg:
                if initialized and method == "notifications/initialized" and not params:
                    ready = True
                continue
            rid = msg["id"]
            if type(rid) not in (str, int) or len(str(rid)) > 96:
                raise ValueError
            response["id"] = rid
            # Only these local servers accept transport metadata. Never
            # forward it into the operation, authorization, logs or response.
            if (name in ("td-eva-local", "td-native-read-p0", "td-drive-live")
                    and method in ("tools/list", "tools/call")
                    and "_meta" in params):
                if type(params.pop("_meta")) is not dict:
                    raise ValueError
            if method == "initialize" and not initialized:
                version = params.get("protocolVersion")
                result = dict(protocolVersion=version if version in PROTOCOLS else PROTOCOLS[0],
                              capabilities={"tools": {}},
                              serverInfo={"name": name, "version": "0.1.0"})
                initialized = True
            elif method == "ping" and not params:
                result = {}
            elif ready and method == "tools/list" and not params:
                if session:
                    session.authorize()
                result = {"tools": catalog() if session else []}
            elif ready and method == "tools/call":
                if not session:
                    raise PermissionError
                if set(params) != {"name", "arguments"}:
                    raise ValueError
                data = session.query(params["name"], params["arguments"])
                result = {"content": [{"type": "text", "text": json.dumps(data)}]}
            else:
                raise ValueError
            if publish is not None and method == "tools/call":
                publish(json.dumps(dict(response, result=result), allow_nan=False))
                continue
            response["result"] = result
        except OSError:
            response["error"] = {"code": -32001, "message": "Capacidad no disponible"}
        except (ValueError, TypeError, KeyError, RecursionError):
            response["error"] = {"code": -32602, "message": "Solicitud no admitida"}
        print(json.dumps(response, ensure_ascii=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    if sys.argv[1:] not in ([], ["--fixture"]):
        raise SystemExit(2)
    raise SystemExit(serve(FixtureSession() if sys.argv[1:] else None))

"""Opt-in local diagnostics. No registration, network, inventory, or transfer."""
import os
from pathlib import Path
import shutil
import sys

if not sys.flags.isolated:
    raise SystemExit(2)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eva_storage import MAX_SIZE, RESERVE, layout
from videos_stdio import serve

STATUS, PLAN = "td_startup_status", "td_folder_plan"


def webclient_running():
    import ctypes as ct
    from ctypes import wintypes as w

    api = ct.WinDLL("advapi32", use_last_error=True, winmode=0x800)
    open_manager = api.OpenSCManagerW
    open_manager.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    open_manager.restype = w.HANDLE
    open_service = api.OpenServiceW
    open_service.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD]
    open_service.restype = w.HANDLE
    close = api.CloseServiceHandle
    close.argtypes = [w.HANDLE]
    close.restype = w.BOOL
    # SERVICE_STATUS is seven DWORDs. The second is dwCurrentState.
    status = (w.DWORD * 7)()
    query = api.QueryServiceStatus
    query.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
    query.restype = w.BOOL
    manager = open_manager(None, None, 1)  # SC_MANAGER_CONNECT
    if not manager:
        return None
    try:
        service = open_service(manager, "WebClient", 4)  # SERVICE_QUERY_STATUS
        if not service:
            return None
        try:
            return status[1] == 4 if query(service, status) else None
        finally:
            close(service)
    finally:
        close(manager)


def observe():
    if os.name != "nt":
        raise PermissionError
    import ctypes as ct
    kernel = ct.WinDLL("kernel32", winmode=0x800)
    kernel.GetTickCount64.restype = ct.c_ulonglong
    kernel.GetLogicalDrives.restype = ct.c_uint32
    kernel.GetDriveTypeW.argtypes = [ct.c_wchar_p]
    drives = kernel.GetLogicalDrives()
    if not drives or kernel.GetDriveTypeW("C:\\") != 3:
        raise OSError
    return dict(free_bytes=shutil.disk_usage("C:\\").free,
                uptime_seconds=kernel.GetTickCount64() // 1000,
                t_present=bool(drives & (1 << (ord("T") - ord("A")))),
                webclient_running=webclient_running())


class Diagnostics:
    def authorize(self):
        # Only aggregate local signals. No registered clients or access to files.
        if not sys.flags.isolated:
            raise PermissionError

    def catalog(self):
        sizes = dict(type="array", minItems=1, maxItems=5,
                     items=dict(type="integer", minimum=1, maximum=MAX_SIZE))
        specs = [(STATUS, "Señales de Windows, sin validar montaje ni sesión", {}),
                 (PLAN, "Plan estándar por tamaños en bytes, en orden y de uno en uno",
                  {"sizes": sizes})]
        return [dict(name=name, description=description,
                     inputSchema=dict(type="object", properties=props, required=list(props),
                                      additionalProperties=False),
                     annotations=dict(readOnlyHint=True, destructiveHint=False,
                                      idempotentHint=True, openWorldHint=False))
                for name, description, props in specs]

    def query(self, name, args):
        self.authorize()
        if type(args) is not dict:
            raise ValueError
        result = dict(can_execute=False, backup_verified=False, removal_authorized=False,
                      mount_verified=False, startup_verified=False, quota_checked=False)
        if name == STATUS and not args:
            state = observe()
            warnings = []
            if not state["t_present"]:
                warnings.append("t_missing")
            if state["webclient_running"] is not True:
                warnings.append("webclient_unknown" if state["webclient_running"] is None
                                else "webclient_stopped")
            if state["free_bytes"] < RESERVE:
                warnings.append("below_reserve")
            return dict(result, **state, warnings=warnings, reserve_bytes=RESERVE)
        if name != PLAN or set(args) != {"sizes"}:
            raise ValueError
        sizes = args["sizes"]
        if type(sizes) is not list or not 1 <= len(sizes) <= 5:
            raise ValueError
        plans = [layout(size) for size in sizes]
        free = observe()["free_bytes"]
        items = []
        for index, plan in enumerate(plans, 1):
            size = plan["bytes"]
            parts = plan["standard_parts"]
            items.append(dict(position=index, bytes=size, data_parts=parts,
                              over_folder_limit=parts > 1,
                              sender_shortfall_bytes=max(0, RESERVE + 2 * size - free),
                              restore_shortfall_bytes=max(0, RESERVE + size - free)))
        multi = sum(i["over_folder_limit"] for i in items)
        return dict(result, items=items, total_bytes=sum(sizes), free_bytes=free,
                    ordinary_count=len(items)-multi, multipart_count=multi,
                    reserve_bytes=RESERVE, sequential_estimates_only=True,
                    encryption_checked=False, folder_sync_verified=False)


def main():
    server = Diagnostics()
    return serve(server, server.catalog, "td-continuity")


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit(2)
    raise SystemExit(main())

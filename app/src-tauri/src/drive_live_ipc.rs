//! Opt-in local discovery only. Never interpret JSON, file names or commands from a peer.
use crate::native_scope::Role;
use std::{os::windows::io::AsRawHandle, time::Duration};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::windows::named_pipe::{NamedPipeServer, ServerOptions},
    time::timeout,
};
use windows_sys::Win32::{
    Foundation::{CloseHandle, HANDLE},
    Security::{GetTokenInformation, TokenStatistics, TOKEN_QUERY, TOKEN_STATISTICS},
    System::Threading::{
        GetCurrentProcess, OpenProcess, OpenProcessToken, PROCESS_QUERY_LIMITED_INFORMATION,
    },
};

#[link(name = "kernel32")]
extern "system" {
    fn GetNamedPipeClientProcessId(pipe: HANDLE, pid: *mut u32) -> i32;
}

fn logon(process: HANDLE) -> Result<(i32, u32), ()> {
    let mut token = std::ptr::null_mut();
    let mut stats = std::mem::MaybeUninit::<TOKEN_STATISTICS>::uninit();
    let mut bytes = 0;
    let size = std::mem::size_of::<TOKEN_STATISTICS>() as u32;
    // SAFETY: both process handles live throughout this call. Only query the
    // Windows logon identifier and close the returned OS handle on all paths.
    unsafe {
        if OpenProcessToken(process, TOKEN_QUERY, &mut token) == 0 {
            return Err(());
        }
        let ok = GetTokenInformation(token, TokenStatistics, stats.as_mut_ptr().cast(), size, &mut bytes);
        CloseHandle(token);
        if ok == 0 || bytes != size {
            return Err(());
        }
        let id = stats.assume_init().AuthenticationId;
        Ok((id.HighPart, id.LowPart))
    }
}

fn local_client(pipe: &NamedPipeServer) -> Result<u32, ()> {
    let mut pid = 0;
    // SAFETY: the pipe is borrowed for the call. PID supplied by Windows.
    unsafe {
        if GetNamedPipeClientProcessId(pipe.as_raw_handle(), &mut pid) == 0 || pid == 0 {
            return Err(());
        }
        let process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
        if process.is_null() {
            return Err(());
        }
        let client = logon(process);
        CloseHandle(process);
        if client? != logon(GetCurrentProcess())? {
            return Err(());
        }
    }
    Ok(pid)
}

// A matching logon grants only a short-lived, redacted query. It cannot
// attest either agent, authorize a transfer or bind a destination.
async fn once(
    app: &tauri::AppHandle,
    pipe: &mut NamedPipeServer,
    role: Role,
) -> Result<(), ()> {
    let client = local_client(pipe)?;
    let mut frame = [0u8; 37];
    timeout(Duration::from_secs(2), pipe.read_exact(&mut frame))
        .await.map_err(|_| ())?.map_err(|_| ())?;
    let tag = match role { Role::Sender => b'A', Role::Reader => b'B' };
    if &frame[..4] != b"TDQ1" || frame[4] != tag {
        return Err(());
    }
    let challenge: [u8; 32] = frame[5..].try_into().map_err(|_| ())?;
    if challenge == [0; 32] {
        return Err(());
    }
    let mut extra = [0; 1];
    let evidence = tokio::select! {
        biased;
        _ = pipe.read(&mut extra) => return Err(()),
        result = crate::drive_live_probe::inspect(app, role, challenge) => result?,
    };
    if local_client(pipe)? != client {
        return Err(());
    }
    let mut reply = serde_json::to_vec(&evidence).map_err(|_| ())?;
    if reply.len() > 2047 {
        return Err(());
    }
    reply.push(b'\n');
    pipe.write_all(&reply).await.map_err(|_| ())?;
    // Do not disconnect with unread server bytes.
    timeout(Duration::from_secs(2), pipe.read_exact(&mut extra))
        .await.map_err(|_| ())?.map_err(|_| ())?;
    if extra[0] != 1 {
        return Err(());
    }
    Ok(())
}

pub(crate) fn opt_in(app: tauri::AppHandle) {
    // An isolated driver or debug artifact must never accept discovery clients,
    // even if someone launches the executable with the release flag.
    if cfg!(any(debug_assertions, feature = "native-e2e")) {
        return;
    }
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    let [flag] = args.as_slice() else { return };
    let role = if flag == "--td-mcp-read-sender" {
        Role::Sender
    } else if flag == "--td-mcp-read-reader" {
        Role::Reader
    } else {
        return;
    };
    let name = format!(r"\\.\pipe\td460-discovery-{}", std::process::id());
    tauri::async_runtime::spawn(async move {
        let Ok(mut pipe) = ServerOptions::new()
            .first_pipe_instance(true)
            .reject_remote_clients(true)
            .max_instances(1)
            .create(name)
        else { return };
        let _ = timeout(Duration::from_secs(900), async {
            for _ in 0..8 {
                if pipe.connect().await.is_err() {
                    break;
                }
                let _ = timeout(Duration::from_secs(36), once(&app, &mut pipe, role)).await;
                if pipe.disconnect().is_err() {
                    break;
                }
                tokio::time::sleep(Duration::from_secs(1)).await;
            }
        }).await;
    });
}

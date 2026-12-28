use serde_json::{Value, json};
use std::{
    env,
    io::Write,
    process::{Command, Stdio},
};

pub fn schema() -> Value {
    let tool = |name: &str, description: &str, fields: &[&str], required: &[&str]| {
        let mut props = json!({});
        for k in fields {
            props[*k] = json!({"type":"string"})
        }
        json!({"type":"function","function":{"name":name,"description":description,
          "parameters":{"type":"object","properties":props,"required":required,"additionalProperties":false}}})
    };
    json!([
        tool(
            "read",
            "Read UTF-8 text or list directory; . for root. Use result://N/offset for prior output pages.",
            &["path"],
            &["path"]
        ),
        tool(
            "edit",
            "Create with text; for existing files replace one exact unique old with text.",
            &["path", "old", "text"],
            &["path", "text"]
        ),
        tool(
            "exec",
            "Run /bin/sh command in /work. Offline, 45 seconds. Returns exit and output.",
            &["command"],
            &["command"]
        )
    ])
}

pub fn run(ro: bool, name: &str, args: &Value) -> Result<String, String> {
    if ro && name == "edit" {
        return Err("readonly".into());
    }
    if !matches!(name, "read" | "edit" | "exec") {
        return Err("unknown tool".into());
    }
    let root = env::current_dir().map_err(|e| e.to_string())?;
    let win = env::var_os("SystemRoot").ok_or("requires Windows + WSL Ubuntu")?;
    let mut cmd = Command::new(std::path::PathBuf::from(win).join("System32/wsl.exe"));
    cmd.args(["-d", "Ubuntu", "--cd"]).arg(root).args([
        "--exec",
        "/usr/bin/bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--cap-drop",
        "ALL",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--clearenv",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "HOME",
        "/tmp",
        "--setenv",
        "LANG",
        "C.UTF-8",
        "--setenv",
        "PYTHONDONTWRITEBYTECODE",
        "1",
        if ro { "--ro-bind" } else { "--bind" },
        ".",
        "/work",
        "--chdir",
        "/work",
        "/usr/bin/timeout",
        "-k",
        "2",
        "50",
        "/usr/bin/python3",
        "-I",
        "-c",
        include_str!("worker.py"),
    ]);
    let mut child = cmd
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| e.to_string())?;
    let sent = child
        .stdin
        .take()
        .unwrap()
        .write_all(json!([name, args]).to_string().as_bytes());
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let text = String::from_utf8_lossy(&out.stdout).into_owned();
    if !out.status.success() {
        return Err(if text.is_empty() {
            format!(
                "sandbox {}: {}",
                out.status,
                String::from_utf8_lossy(&out.stderr)
            )
        } else {
            text
        });
    }
    sent.map_err(|e| e.to_string())?;
    Ok(text)
}

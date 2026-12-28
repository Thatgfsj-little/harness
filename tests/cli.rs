use std::{fs, process::Command};
#[test]
fn sandbox_roundtrip() {
    let root = std::env::temp_dir().join(format!("harness test {}", std::process::id()));
    fs::create_dir(&root).unwrap();
    let tool = |mode: &str, name: &str, args: &str| {
        let out = Command::new(env!("CARGO_BIN_EXE_harness"))
            .current_dir(&root)
            .args(["--sandbox", mode, "--tool", name, args])
            .output()
            .unwrap();
        String::from_utf8_lossy(&out.stdout).to_string() + &String::from_utf8_lossy(&out.stderr)
    };
    let file = root.join("中文.txt");
    assert!(tool("workspace", "edit", r#"{"path":"中文.txt","text":"a a"}"#).contains("saved"));
    assert!(
        tool(
            "workspace",
            "edit",
            r#"{"path":"中文.txt","old":"a","text":"b"}"#
        )
        .contains("unique")
    );
    assert!(tool("readonly", "edit", r#"{"path":"中文.txt","text":"bad"}"#).contains("readonly"));
    assert!(tool("readonly", "exec", r#"{"command":"echo bad > 中文.txt"}"#).contains("exit=2"));
    assert_eq!(fs::read_to_string(&file).unwrap(), "a a");
    assert!(
        tool(
            "workspace",
            "edit",
            r#"{"path":"中文.txt","old":"a a","text":"b"}"#
        )
        .contains("saved")
    );
    assert!(tool("readonly", "read", r#"{"path":"中文.txt"}"#).contains("b"));
    assert!(tool("workspace", "read", r#"{"path":"../outside"}"#).contains("outside workspace"));
    let out = tool(
        "workspace",
        "exec",
        r#"{"command":"test ! -e /mnt/c && test ! -e /init && echo isolated; exit 7"}"#,
    );
    assert!(out.contains("isolated") && out.contains("exit=7"), "{out}");
    fs::remove_file(file).unwrap();
    for _ in 0..50 {
        match fs::remove_dir(&root) {
            Ok(()) => return,
            Err(e) if e.raw_os_error() == Some(32) => {
                std::thread::sleep(std::time::Duration::from_millis(100))
            }
            Err(e) => panic!("{e}"),
        }
    }
    panic!("WSL did not release test directory");
}

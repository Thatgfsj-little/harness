mod model;
mod session;
mod tools;
use serde_json::{Value, json};
use session::Session;
use std::{
    env,
    io::{self, IsTerminal, Write},
};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
const HELP: &str = "harness [--sandbox workspace|readonly] [--resume ID] [PROMPT]\nharness [--sandbox MODE] --tool read|edit|exec JSON\nNo prompt: interactive or piped input. Workspace is the current directory.\nWorkspace is writable by default; files read by the agent may be sent to OpenCode Go.";
fn display(s: &str) -> String {
    s.chars()
        .filter(|c| !c.is_control() || matches!(c, '\n' | '\t'))
        .collect()
}
fn call(s: &Session, ro: bool, func: &Value) -> Result<String> {
    let args: Value = serde_json::from_str(
        func["arguments"]
            .as_str()
            .ok_or("expected argument string")?,
    )?;
    let name = func["name"].as_str().ok_or("missing name")?;
    if name == "read"
        && let Some(path) = args["path"].as_str().filter(|x| x.starts_with("result://"))
    {
        return s.result(path);
    }
    s.store(tools::run(ro, name, &args).map_err(|e| format!("tool error: {e}"))?)
}
fn turn(s: &mut Session, ro: bool, prompt: &str) -> Result<()> {
    s.push(json!({"role":"user","content":prompt}))?;
    let mut client = model::Client::new(&s.id)?;
    for _ in 0..16 {
        let msg = client.ask(&s.messages)?;
        let calls = msg["tool_calls"].as_array().cloned().unwrap_or_default();
        if calls.is_empty() {
            let answer = msg["content"]
                .as_str()
                .filter(|t| !t.is_empty())
                .ok_or("empty answer")?;
            println!("{}", display(answer));
            s.push(msg)?;
            return Ok(());
        }
        if calls.len() > 32 || calls.iter().any(|c| !c["id"].is_string()) {
            return Err("malformed or excessive calls".into());
        }
        s.push(msg)?;
        for c in calls {
            let f = &c["function"];
            let name = f["name"].as_str().unwrap_or("?");
            eprintln!("→ {}", display(name));
            let content = call(s, ro, f).unwrap_or_else(|e| format!("error: {e}"));
            if name == "exec" || content.starts_with("error:") {
                eprintln!(
                    "  {}",
                    display(content.lines().next().unwrap_or(""))
                        .chars()
                        .take(180)
                        .collect::<String>()
                )
            }
            s.push(json!({"role":"tool","tool_call_id":c["id"],"content":content}))?;
        }
    }
    Err("16 model rounds reached; check state and resume".into())
}
fn run() -> Result<()> {
    let mut args = env::args().skip(1);
    let mut ro = false;
    let mut resume = None;
    let mut prompt = Vec::new();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--help" | "-h" => {
                println!("{HELP}");
                return Ok(());
            }
            "--sandbox" => {
                ro = match args.next().as_deref() {
                    Some("readonly") => true,
                    Some("workspace") => false,
                    _ => return Err("expected workspace or readonly".into()),
                }
            }
            "--resume" => resume = Some(args.next().ok_or("expected ID")?),
            "--tool" => {
                let name = args.next().ok_or("expected tool")?;
                let params = serde_json::from_str(&args.next().ok_or("expected JSON")?)?;
                let text = tools::run(ro, &name, &params)?;
                println!("{}", display(&text));
                return Ok(());
            }
            "--" => {
                prompt.extend(args);
                break;
            }
            a if a.starts_with('-') => return Err(format!("unknown option: {a}").into()),
            _ => {
                prompt.push(arg);
                prompt.extend(args);
                break;
            }
        }
    }
    let mut s = Session::open(resume, ro)?;
    eprintln!(
        "{} · {} · session {}",
        model::MODEL,
        if ro { "readonly" } else { "workspace" },
        s.id
    );
    if !prompt.is_empty() {
        return turn(&mut s, ro, &prompt.join(" "));
    }
    let stdin = io::stdin();
    if !stdin.is_terminal() {
        let data = io::read_to_string(stdin)?;
        if !data.trim().is_empty() {
            turn(&mut s, ro, &data)?
        }
        return Ok(());
    }
    loop {
        eprint!("› ");
        io::stderr().flush()?;
        let mut line = String::new();
        if stdin.read_line(&mut line)? == 0 {
            break;
        }
        match line.trim() {
            "" => continue,
            "/exit" => break,
            "/tools" => println!("{}", tools::schema()),
            "/context" => println!(
                "{} messages · {} bytes",
                s.messages.len(),
                serde_json::to_vec(&s.messages)?.len()
            ),
            text => {
                if let Err(e) = turn(&mut s, ro, text) {
                    eprintln!("{}", display(&e.to_string()));
                    break;
                }
            }
        }
    }
    Ok(())
}
fn main() {
    if let Err(e) = run() {
        eprintln!("{}", display(&e.to_string()));
        std::process::exit(1)
    }
}

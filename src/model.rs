use serde_json::{Value, json};
use std::{
    env,
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, ChildStdout, Command, Stdio},
};
pub const MODEL: &str = "deepseek-v4.1-flash";
pub struct Client {
    child: Child,
    reader: BufReader<ChildStdout>,
}
impl Client {
    pub fn new(id: &str) -> crate::Result<Self> {
        Self::spawn(id, include_str!("go.ps1"))
    }
    fn spawn(id: &str, script: &str) -> crate::Result<Self> {
        let ps = PathBuf::from(env::var("SystemRoot")?)
            .join("System32/WindowsPowerShell/v1.0/powershell.exe");
        let mut child = Command::new(ps)
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .env("HARNESS_SESSION", id)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()?;
        let reader = BufReader::new(child.stdout.take().unwrap());
        Ok(Self { child, reader })
    }
    fn exchange(&mut self, request: &Value) -> crate::Result<Value> {
        let stdin = self.child.stdin.as_mut().ok_or("client closed")?;
        stdin.write_all(format!("{request}\n").as_bytes())?;
        let mut response = String::new();
        if self.reader.read_line(&mut response)? == 0 {
            let reason = std::io::read_to_string(self.child.stderr.take().unwrap())?;
            return Err(format!("OpenCode Go: {}", reason.trim()).into());
        }
        Ok(serde_json::from_str(&response)?)
    }
    pub fn ask(&mut self, messages: &[Value]) -> crate::Result<Value> {
        let request = json!({"model":MODEL,"messages":messages,"tools":crate::tools::schema(),"max_tokens":4096});
        let reply = self.exchange(&request)?;
        let choice = &reply["choices"][0];
        if choice["finish_reason"] == "length" {
            return Err("model output cut short".into());
        }
        let msg = &choice["message"];
        if msg["role"] != "assistant" {
            return Err("invalid model response".into());
        }
        if let Some(n) = reply["usage"]["total_tokens"].as_u64() {
            eprintln!(
                "· {} | {} tokens",
                reply["model"].as_str().unwrap_or(MODEL),
                n
            )
        }
        Ok(msg.clone())
    }
}
impl Drop for Client {
    fn drop(&mut self) {
        drop(self.child.stdin.take());
        let _ = self.child.wait();
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn two_responses_same_process() {
        let mut c=Client::spawn("offline",r#"$r=[IO.StreamReader]::new([Console]::OpenStandardInput(),[Text.Encoding]::UTF8); while($null -ne ($line=$r.ReadLine())){[Console]::WriteLine($line)}"#).unwrap();
        for input in [json!({"line":"a\nb"}), json!({"line":"b"})] {
            assert_eq!(c.exchange(&input).unwrap(), input);
        }
    }
}

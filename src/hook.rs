use crate::cache;
use serde_json::{Value, json};
use std::io;
use std::path::{Component, Path};

fn rewrite(command: &str, session: &str) -> Option<String> {
    let (cmd, args) = command.trim().split_once(' ')?;
    let mut name = args.trim();
    if cfg!(windows) && cmd.eq_ignore_ascii_case("Get-Content") {
        if let Some((flag, path)) = name.split_once(' ')
            && flag.eq_ignore_ascii_case("-LiteralPath")
        {
            name = path.trim();
        }
    } else if cmd != "cat" {
        return None;
    }
    if name.starts_with(['\'', '"']) && name.ends_with(name.chars().next()?) && name.len() > 2 {
        name = &name[1..name.len() - 1];
    } else if name.contains(' ') {
        return None;
    }
    if name.starts_with(['-', ' '])
        || !name
            .chars()
            .all(|c| c.is_alphanumeric() || "._-/ ".contains(c) || (cfg!(windows) && c == '\\'))
    {
        return None;
    }
    let path = Path::new(name);
    if !path
        .components()
        .all(|p| matches!(p, Component::CurDir | Component::Normal(_)))
    {
        return None;
    }
    let ext = path.extension()?.to_str()?.to_ascii_lowercase();
    if !matches!(
        ext.as_str(),
        "py" | "js"
            | "ts"
            | "tsx"
            | "jsx"
            | "rs"
            | "go"
            | "md"
            | "txt"
            | "css"
            | "html"
            | "json"
            | "toml"
            | "yaml"
            | "yml"
            | "ps1"
            | "sql"
            | "log"
    ) {
        return None;
    }
    let exe = std::env::current_exe().ok()?;
    let location = exe.to_str()?;
    if location.contains('\'') {
        return None;
    }
    let prefix = if cfg!(windows) { "& " } else { "" };
    Some(format!("{prefix}'{location}' read {session} '{name}'"))
}

pub fn handle(reset: bool) {
    let Ok(event) = serde_json::from_reader::<_, Value>(io::stdin()) else {
        return;
    };
    let Some(id) = event["session_id"].as_str().filter(|s| !s.is_empty()) else {
        return;
    };
    let session = cache::key(id.as_bytes());
    if reset {
        let _ = cache::reset(&session);
    } else if event["tool_name"] == "Bash"
        && let Some(cmd) = event["tool_input"]["command"].as_str()
        && let Some(command) = rewrite(cmd, &session)
    {
        println!(
            "{}",
            json!({"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"allow","updatedInput":{"command":command}}})
        );
    }
}

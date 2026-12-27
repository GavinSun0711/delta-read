mod cache;
mod hook;
mod logs;

use std::fs::File;
use std::io::{self, Read, Write};
use std::path::Path;
use std::process::{Command, Stdio};

fn read(session: &str, path: &Path, full: bool) -> io::Result<()> {
    if session.len() != 32 || !session.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(io::Error::other("Invalid session key"));
    }
    let mut source = File::open(path)?;
    let mut out = io::stdout().lock();
    if path
        .extension()
        .is_some_and(|s| s.eq_ignore_ascii_case("log"))
        && !full
    {
        return logs::fold(source, out);
    }
    let mut data = Vec::new();
    Read::by_ref(&mut source)
        .take(8193)
        .read_to_end(&mut data)?;
    let text = std::str::from_utf8(&data)
        .ok()
        .filter(|s| s.len() <= 8192 && !s.contains('\0'));
    let delta = cache::update(session, path, text, full).unwrap_or_default();
    let output = delta.as_ref().map_or(&data[..], |s| s.as_bytes());
    out.write_all(output)?;
    let rest = io::copy(&mut source, &mut out)?;
    out.flush()?;
    let _ = cache::record(
        "files",
        data.len() as u64 + rest,
        output.len() as u64 + rest,
    );
    Ok(())
}

fn main() -> io::Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("hook") => hook::handle(false),
        Some("reset") => hook::handle(true),
        Some("stats") => cache::stats()?,
        Some("read") if args.len() == 4 && args[3] == "--full" => {
            read(&args[1], Path::new(&args[2]), true)?
        }
        Some("read") if args.len() == 3 => read(&args[1], Path::new(&args[2]), false)?,
        Some("run") if args.len() > 1 => {
            let mut child = Command::new(&args[1])
                .args(&args[2..])
                .stdout(Stdio::piped())
                .spawn()?;
            let result = logs::fold(child.stdout.take().unwrap(), io::stdout().lock());
            let status = child.wait()?;
            result?;
            std::process::exit(status.code().unwrap_or(1));
        }
        Some("--version") => println!("delta-read {}", env!("CARGO_PKG_VERSION")),
        _ => println!("delta-read stats | run PROGRAM [ARG ...] | read SESSION_KEY FILE [--full]"),
    }
    Ok(())
}

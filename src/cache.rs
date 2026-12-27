use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Seek, Write};
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

pub fn key(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))[..32].to_owned()
}

fn locked(name: &str) -> io::Result<File> {
    let dir = Path::new(".delta-read");
    match fs::create_dir(dir) {
        Ok(()) => {
            File::create_new(dir.join(".gitignore"))?.write_all(b"*\n")?;
        }
        Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
        Err(e) => return Err(e),
    }
    let path = dir.join(format!("{name}.json"));
    if dir.canonicalize()? != std::env::current_dir()?.canonicalize()?.join(dir)
        || path.is_symlink()
    {
        return Err(io::Error::other("Unsafe cache path"));
    }
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(path)?;
    file.lock()?;
    Ok(file)
}

fn load(file: &mut File) -> Value {
    serde_json::from_reader(file.take(2_000_000))
        .ok()
        .filter(Value::is_object)
        .unwrap_or(json!({}))
}

fn save(file: &mut File, value: &Value) -> io::Result<()> {
    let data = serde_json::to_vec(value)?;
    file.rewind()?;
    file.set_len(0)?;
    file.write_all(&data)
}

pub fn reset(session: &str) -> io::Result<()> {
    if Path::new(".delta-read").exists() {
        locked(session)?.set_len(0)?;
    }
    Ok(())
}

fn diff(old: &[Value], new: &[Value], lines: &[&str]) -> String {
    let hint = if cfg!(windows) {
        "Get-Content -Raw"
    } else {
        "cat --"
    };
    if old == new {
        return format!("[Delta unchanged | full: {hint}]\n");
    }
    let start = old.iter().zip(new).take_while(|(a, b)| a == b).count();
    let tail = old[start..]
        .iter()
        .rev()
        .zip(new[start..].iter().rev())
        .take_while(|(a, b)| a == b)
        .count();
    let removed = old.len() - start - tail;
    let added = new.len() - start - tail;
    let body = lines[start..start + added].concat();
    format!("[Delta after line {start}: remove {removed}, insert {added} | full: {hint}]\n{body}")
}

pub fn update(
    session: &str,
    path: &Path,
    text: Option<&str>,
    force: bool,
) -> io::Result<Option<String>> {
    let name = key(path.canonicalize()?.as_os_str().as_encoded_bytes());
    let mut file = locked(session)?;
    let mut entries = load(&mut file);
    let now = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs();
    let map = entries.as_object_mut().unwrap();
    map.retain(|_, v| {
        v["time"]
            .as_u64()
            .is_some_and(|t| t <= now && now - t < 600)
    });
    let previous = map.remove(&name);
    if map.len() >= 64 || file.metadata()?.len() > 1_500_000 {
        map.clear();
    }
    let mut result = None;
    if let Some(text) = text {
        let lines: Vec<_> = text.split_inclusive('\n').collect();
        let hashes: Vec<_> = lines
            .iter()
            .map(|line| Value::String(key(line.as_bytes())))
            .collect();
        let mut count = 0;
        if !force
            && let Some(old) = previous
            && let Some(prev) = old["lines"].as_array()
            && let Some(repeats) = old["count"].as_u64()
            && repeats < 4
        {
            let delta = diff(prev, &hashes, &lines);
            if delta.len() < text.len() {
                result = Some(delta);
                count = repeats + 1;
            }
        }
        map.insert(name, json!({"lines":hashes,"time":now,"count":count}));
    }
    save(&mut file, &entries)?;
    Ok(result)
}

pub fn record(kind: &str, input: u64, output: u64) -> io::Result<()> {
    let mut file = locked("stats")?;
    let mut totals = load(&mut file);
    let row = &totals[kind];
    let calls = row["calls"].as_u64().unwrap_or(0).saturating_add(1);
    let original = row["input"].as_u64().unwrap_or(0).saturating_add(input);
    let sent = row["output"].as_u64().unwrap_or(0).saturating_add(output);
    totals[kind] = json!({"calls":calls,"input":original,"output":sent});
    save(&mut file, &totals)
}

pub fn stats() -> io::Result<()> {
    let totals = load(&mut locked("stats")?);
    println!("Source     Calls     Input B    Output B     Saved B    Saved");
    let mut sum = [0u64; 3];
    for kind in ["files", "logs", "total"] {
        let row = &totals[kind];
        let values = if kind == "total" {
            sum
        } else {
            let values = ["calls", "input", "output"].map(|field| row[field].as_u64().unwrap_or(0));
            for (total, n) in sum.iter_mut().zip(values) {
                *total = total.saturating_add(n);
            }
            values
        };
        let [calls, input, sent] = values;
        let saved = input.saturating_sub(sent);
        let percent = 100.0 * saved as f64 / input.max(1) as f64;
        println!("{kind:<10}{calls:>6}{input:>12}{sent:>12}{saved:>12}{percent:>8.1}%");
    }
    Ok(())
}

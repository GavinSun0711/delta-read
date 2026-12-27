use crate::cache;
use std::io::{self, BufRead, BufReader, Read, Write};

pub fn fold(source: impl Read, mut out: impl Write) -> io::Result<()> {
    let mut reader = BufReader::new(source);
    let mut previous = Vec::new();
    let mut line = Vec::new();
    let mut continuation = false;
    let (mut input, mut emitted, mut repeats) = (0u64, 0u64, 0usize);
    loop {
        line.clear();
        let n = reader.by_ref().take(65536).read_until(b'\n', &mut line)?;
        input += n as u64;
        if n > 0 && !continuation && line == previous {
            repeats += 1;
            continue;
        }
        if repeats > 0 {
            let marker = format!("[Delta: previous line repeated {repeats} more times]\n");
            let bytes = repeats.saturating_mul(previous.len());
            if marker.len() < bytes {
                out.write_all(marker.as_bytes())?;
                emitted += marker.len() as u64;
            } else {
                out.write_all(&previous.repeat(repeats))?;
                emitted += bytes as u64;
            }
            repeats = 0;
        }
        if n == 0 {
            break;
        }
        out.write_all(&line)?;
        out.flush()?;
        emitted += n as u64;
        previous.clear();
        let complete = line.ends_with(b"\n");
        if complete && !continuation && !line.contains(&0) && std::str::from_utf8(&line).is_ok() {
            let content = &line[..n - 1];
            if !content
                .strip_suffix(b"\r")
                .unwrap_or(content)
                .contains(&b'\r')
            {
                std::mem::swap(&mut previous, &mut line);
            }
        }
        continuation = !complete;
    }
    out.flush()?;
    let _ = cache::record("logs", input, emitted);
    Ok(())
}

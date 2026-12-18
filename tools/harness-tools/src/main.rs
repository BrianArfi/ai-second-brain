//! harness-tools: helpers for the AI Second Brain harness repo.
//!
//!   harness-tools audit [PATH] [--rev REV] [--root DIR] [--denylist FILE]
//!                       [--no-denylist] [--require-denylist] [--skip-file FILE]
//!                       [--no-skip-file]
//!
//!   harness-tools pull --source DIR --target DIR [--manifest FILE] [--psb-owned FILE]
//!                      [--apply] [--verbose]
//!
//!   harness-tools check [--root DIR] [--no-syntax]
//!
//! `check` tests the structure of the tracked tree (required files, manifest, frontmatter,
//! JSON, shell and Python syntax). Personal data is `audit`'s job. Exit 0 ok, 1 findings.
//!
//! `pull` brings the files listed in harness-manifest.toml from the harness checkout into a
//! consumer checkout (dry run by default; see pull.rs). Exit 0 ok, 1 conflicts, 2 error.
//!
//! `audit` is the leak fence. Without PATH or REV it scans the files git tracks in
//! ROOT (default: the current directory). With PATH it scans that file or directory.
//! With --rev it scans the committed tree of REV, which is what a push sends.
//! Exit 0 clean, 1 findings, 2 usage or setup error.

mod audit;
mod check;
mod pull;

use audit::{parse_skip_list, Auditor, Denylist, Finding};
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Stdio};

const MAX_FILE_BYTES: u64 = 8 * 1024 * 1024;

struct Opts {
    path: Option<PathBuf>,
    rev: Option<String>,
    root: PathBuf,
    denylist: Option<PathBuf>,
    no_denylist: bool,
    require_denylist: bool,
    skip_file: Option<PathBuf>,
    no_skip_file: bool,
}

fn usage() -> ExitCode {
    eprintln!(
        "usage: harness-tools audit [PATH] [--rev REV] [--root DIR] [--denylist FILE] \
         [--no-denylist] [--require-denylist] [--skip-file FILE] [--no-skip-file]\n       \
         harness-tools pull --source DIR --target DIR [--manifest FILE] [--psb-owned FILE] \
         [--apply] [--verbose]\n       \
         harness-tools check [--root DIR] [--no-syntax]"
    );
    ExitCode::from(2)
}

fn parse_args(args: &[String]) -> Result<Opts, String> {
    let mut o = Opts {
        path: None,
        rev: None,
        root: PathBuf::from("."),
        denylist: None,
        no_denylist: false,
        require_denylist: false,
        skip_file: None,
        no_skip_file: false,
    };
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = |name: &str| it.next().cloned().ok_or(format!("{name} needs a value"));
        match a.as_str() {
            "--rev" => o.rev = Some(val("--rev")?),
            "--root" => o.root = PathBuf::from(val("--root")?),
            "--denylist" => o.denylist = Some(PathBuf::from(val("--denylist")?)),
            "--skip-file" => o.skip_file = Some(PathBuf::from(val("--skip-file")?)),
            "--no-denylist" => o.no_denylist = true,
            "--require-denylist" => o.require_denylist = true,
            "--no-skip-file" => o.no_skip_file = true,
            s if s.starts_with("--") => return Err(format!("unknown option {s}")),
            s => {
                if o.path.is_some() {
                    return Err("only one PATH allowed".into());
                }
                o.path = Some(PathBuf::from(s));
            }
        }
    }
    Ok(o)
}

fn default_denylist() -> Option<PathBuf> {
    let base = std::env::var_os("XDG_CONFIG_HOME")
        .map(PathBuf::from)
        .or_else(|| std::env::var_os("HOME").map(|h| PathBuf::from(h).join(".config")))?;
    Some(base.join("harness-audit").join("denylist.txt"))
}

fn load_denylist(o: &Opts) -> Result<Denylist, String> {
    if o.no_denylist {
        return Ok(Denylist::default());
    }
    let (path, explicit) = match &o.denylist {
        Some(p) => (Some(p.clone()), true),
        None => (default_denylist(), false),
    };
    match path {
        Some(p) if p.is_file() => {
            let text = std::fs::read_to_string(&p).map_err(|e| format!("denylist unreadable: {e}"))?;
            Denylist::parse(&text)
        }
        _ if explicit || o.require_denylist => Err("denylist file not found".into()),
        _ => Ok(Denylist::default()),
    }
}

fn git_out(root: &Path, args: &[&str]) -> Result<Vec<u8>, String> {
    let out = Command::new("git")
        .arg("-C")
        .arg(root)
        .args(args)
        .output()
        .map_err(|e| format!("git not runnable: {e}"))?;
    if !out.status.success() {
        return Err(format!("git {} failed", args.first().unwrap_or(&"")));
    }
    Ok(out.stdout)
}

fn split_nul(b: &[u8]) -> Vec<String> {
    b.split(|c| *c == 0)
        .filter(|s| !s.is_empty())
        .map(|s| String::from_utf8_lossy(s).into_owned())
        .collect()
}

/// Scan files on disk, paths reported relative to `base`.
fn scan_disk(a: &Auditor, base: &Path, rels: &[String], findings: &mut Vec<Finding>) -> usize {
    let mut n = 0;
    for rel in rels {
        let p = base.join(rel);
        let Ok(meta) = std::fs::symlink_metadata(&p) else { continue };
        if !meta.is_file() {
            continue; // directories, symlinks, gitlinks
        }
        n += 1;
        let bytes = if meta.len() > MAX_FILE_BYTES { None } else { std::fs::read(&p).ok() };
        findings.extend(a.scan(rel, bytes.as_deref()));
    }
    n
}

fn walk(dir: &Path, base: &Path, out: &mut Vec<String>) {
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        let p = e.path();
        let name = e.file_name();
        if name == ".git" {
            continue;
        }
        let Ok(ft) = e.file_type() else { continue };
        if ft.is_dir() {
            walk(&p, base, out);
        } else if ft.is_file() {
            if let Ok(r) = p.strip_prefix(base) {
                out.push(r.to_string_lossy().replace('\\', "/"));
            }
        }
    }
}

/// Scan the committed tree of `rev` through one `git cat-file --batch` process.
fn scan_rev(a: &Auditor, root: &Path, rev: &str, findings: &mut Vec<Finding>) -> Result<usize, String> {
    let listing = git_out(root, &["ls-tree", "-r", "-z", "--name-only", rev])?;
    let paths = split_nul(&listing);
    let mut child = Command::new("git")
        .arg("-C")
        .arg(root)
        .args(["cat-file", "--batch"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("git not runnable: {e}"))?;
    let mut stdin = child.stdin.take().ok_or("no stdin")?;
    let mut stdout = BufReader::new(child.stdout.take().ok_or("no stdout")?);
    let mut n = 0;
    for p in &paths {
        writeln!(stdin, "{rev}:{p}").map_err(|e| e.to_string())?;
        stdin.flush().map_err(|e| e.to_string())?;
        let mut header = String::new();
        stdout.read_line(&mut header).map_err(|e| e.to_string())?;
        let parts: Vec<&str> = header.split_whitespace().collect();
        if parts.len() != 3 || parts[1] != "blob" {
            continue; // missing, or a gitlink
        }
        let size: u64 = parts[2].parse().map_err(|_| "bad size".to_string())?;
        let mut buf = vec![0u8; size as usize];
        stdout.read_exact(&mut buf).map_err(|e| e.to_string())?;
        let mut nl = [0u8; 1];
        stdout.read_exact(&mut nl).map_err(|e| e.to_string())?;
        n += 1;
        let bytes = if size > MAX_FILE_BYTES { None } else { Some(buf) };
        findings.extend(a.scan(p, bytes.as_deref()));
    }
    drop(stdin);
    let _ = child.wait();
    Ok(n)
}

fn run_audit(args: &[String]) -> Result<ExitCode, String> {
    let o = parse_args(args)?;
    let deny = load_denylist(&o)?;
    let deny_n = deny.len();
    let skip_path = o.skip_file.clone().unwrap_or_else(|| o.root.join(".harness-audit-skip"));
    let skip = if o.no_skip_file {
        vec![]
    } else {
        std::fs::read_to_string(&skip_path).map(|t| parse_skip_list(&t)).unwrap_or_default()
    };
    let a = Auditor::new(deny, skip);
    let mut findings = Vec::new();
    let scanned;
    let scope;
    if let Some(rev) = &o.rev {
        scope = format!("rev {rev}");
        scanned = scan_rev(&a, &o.root, rev, &mut findings)?;
    } else if let Some(p) = &o.path {
        scope = "path".to_string();
        if p.is_dir() {
            let mut rels = Vec::new();
            walk(p, p, &mut rels);
            scanned = scan_disk(&a, p, &rels, &mut findings);
        } else if p.is_file() {
            let name = p.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
            let base = p.parent().unwrap_or(Path::new("."));
            scanned = scan_disk(&a, base, &[name], &mut findings);
        } else {
            return Err("path not found".into());
        }
    } else {
        scope = "tracked files".to_string();
        let listing = git_out(&o.root, &["ls-files", "-z"])?;
        scanned = scan_disk(&a, &o.root, &split_nul(&listing), &mut findings);
    }
    findings.sort();
    for f in &findings {
        println!("{f}");
    }
    let files: std::collections::BTreeSet<&str> = findings.iter().map(|f| f.path.as_str()).collect();
    eprintln!(
        "harness-tools audit: {scope}, {scanned} files, {} finding(s) in {} file(s); \
         generic rules + {deny_n} denylist term(s)",
        findings.len(),
        files.len()
    );
    Ok(if findings.is_empty() { ExitCode::SUCCESS } else { ExitCode::from(1) })
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("audit") => match run_audit(&args[1..]) {
            Ok(c) => c,
            Err(e) => {
                eprintln!("harness-tools audit: {e}");
                ExitCode::from(2)
            }
        },
        Some("pull") => match pull::run_cli(&args[1..]) {
            Ok(c) => ExitCode::from(c),
            Err(e) => {
                eprintln!("harness-tools pull: {e}");
                ExitCode::from(2)
            }
        },
        Some("check") => match check::run_cli(&args[1..]) {
            Ok(c) => c,
            Err(e) => {
                eprintln!("harness-tools check: {e}");
                ExitCode::from(2)
            }
        },
        _ => usage(),
    }
}

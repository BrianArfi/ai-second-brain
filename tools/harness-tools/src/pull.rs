//! harness-pull: bring the files the harness repo owns into a consumer checkout.
//!
//! Inputs:
//!
//! * a manifest (TOML, kept in the harness repo, generic: no consumer names) that
//!   lists glob entries, an optional `dest` prefix per entry, and `exclude` globs;
//! * a source checkout (the harness repo);
//! * a target checkout (the consumer, for example the private workspace);
//! * a psb-owned list (kept in the TARGET repo): one glob per line, `#` comments.
//!   A target path that matches is never touched.
//!
//! Rules, per manifest file that is not psb-owned (S = source hash, T = target hash,
//! L = hash recorded in the lock file the last time the file was pulled):
//!
//! * target missing                 -> add
//! * T == S                         -> unchanged (the lock records S)
//! * T != S and L == T              -> update (nobody edited the target since the last pull)
//! * T != S and L != T or no L      -> conflict: a local edit that must move to the harness
//!                                     repo. The target file is NOT overwritten.
//!
//! Target files are never deleted. The default mode is a dry run that writes nothing,
//! not even the lock file. The lock lives at TARGET/.harness/harness.lock.json.

use globset::{Glob, GlobBuilder, GlobSet, GlobSetBuilder};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Path, PathBuf};
use std::process::Command;

pub const LOCK_REL: &str = ".harness/harness.lock.json";
pub const PSB_OWNED_REL: &str = ".harness/psb-owned.txt";

// ---------------------------------------------------------------- manifest

#[derive(Debug, Deserialize)]
pub struct Manifest {
    #[serde(default)]
    pub exclude: Vec<String>,
    #[serde(default)]
    pub entry: Vec<Entry>,
}

#[derive(Debug, Deserialize)]
pub struct Entry {
    /// Glob over source-relative paths, `/` separators. `*` stays inside one segment,
    /// `**` crosses segments.
    pub path: String,
    /// Optional destination. For a glob with a wildcard this replaces the literal
    /// directory prefix before the first wildcard; for an exact file path it is the
    /// destination file path.
    #[serde(default)]
    pub dest: Option<String>,
}

pub fn parse_manifest(text: &str) -> Result<Manifest, String> {
    let m: Manifest = toml::from_str(text).map_err(|e| format!("manifest: {e}"))?;
    if m.entry.is_empty() {
        return Err("manifest has no [[entry]]".into());
    }
    for e in &m.entry {
        if e.path.is_empty() || e.path.starts_with('/') || e.path.split('/').any(|s| s == "..") {
            return Err(format!("manifest: bad path glob {:?}", e.path));
        }
        if let Some(d) = &e.dest {
            check_rel(d).map_err(|e| format!("manifest dest: {e}"))?;
        }
    }
    Ok(m)
}

fn check_rel(p: &str) -> Result<(), String> {
    if p.starts_with('/') || p.contains('\\') || p.split('/').any(|s| s == "..") {
        return Err(format!("unsafe path {p:?}"));
    }
    if p == ".git" || p.starts_with(".git/") || p.starts_with(".harness/") {
        return Err(format!("path {p:?} is reserved"));
    }
    Ok(())
}

fn glob(pat: &str) -> Result<Glob, String> {
    GlobBuilder::new(pat)
        .literal_separator(true)
        .build()
        .map_err(|e| format!("bad glob {pat:?}: {e}"))
}

fn has_wild(seg: &str) -> bool {
    seg.chars().any(|c| matches!(c, '*' | '?' | '[' | '{'))
}

/// Literal directory prefix of a glob: the leading segments without a wildcard.
/// Returns (prefix segments joined, true when the whole glob is literal).
fn static_prefix(pat: &str) -> (String, bool) {
    let segs: Vec<&str> = pat.split('/').collect();
    let n = segs.iter().take_while(|s| !has_wild(s)).count();
    (segs[..n].join("/"), n == segs.len())
}

struct CompiledEntry {
    glob: globset::GlobMatcher,
    prefix: String,
    literal: bool,
    dest: Option<String>,
}

impl CompiledEntry {
    fn map(&self, rel: &str) -> String {
        let Some(dest) = &self.dest else { return rel.to_string() };
        if self.literal {
            return dest.clone();
        }
        let rest = if self.prefix.is_empty() {
            rel
        } else {
            rel.strip_prefix(&self.prefix).unwrap_or(rel).trim_start_matches('/')
        };
        if dest.is_empty() {
            rest.to_string()
        } else {
            format!("{}/{}", dest.trim_end_matches('/'), rest)
        }
    }
}

// ---------------------------------------------------------------- psb-owned list

pub fn parse_owned(text: &str) -> Result<GlobSet, String> {
    let mut b = GlobSetBuilder::new();
    for raw in text.lines() {
        let line = raw.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let pat = if line.ends_with('/') { format!("{line}**") } else { line.to_string() };
        b.add(glob(&pat)?);
    }
    b.build().map_err(|e| e.to_string())
}

// ---------------------------------------------------------------- lock

#[derive(Debug, Default, Serialize, Deserialize, Clone, PartialEq)]
pub struct Lock {
    #[serde(default = "one")]
    pub version: u32,
    #[serde(default)]
    pub files: BTreeMap<String, String>,
}

fn one() -> u32 {
    1
}

fn read_lock(target: &Path) -> Result<Lock, String> {
    let p = target.join(LOCK_REL);
    if !p.exists() {
        return Ok(Lock { version: 1, files: BTreeMap::new() });
    }
    let t = std::fs::read_to_string(&p).map_err(|e| format!("lock unreadable: {e}"))?;
    serde_json::from_str(&t).map_err(|e| format!("lock is not valid JSON: {e}"))
}

fn lock_text(l: &Lock) -> String {
    let mut s = serde_json::to_string_pretty(l).expect("lock serializes");
    s.push('\n');
    s
}

// ---------------------------------------------------------------- plan

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Action {
    Add,
    Update,
    Unchanged,
    SkipOwned,
    /// target edited since the last pull
    LocalEdit,
    /// target differs and the lock has no record of it
    NoBaseline,
    /// target path exists but is not a regular file
    NotAFile,
}

#[derive(Debug, Clone)]
pub struct Item {
    pub src_rel: String,
    pub dest: String,
    pub action: Action,
}

#[derive(Debug, Default)]
pub struct Report {
    pub items: Vec<Item>,
    pub lock_changed: bool,
    pub applied: bool,
}

impl Report {
    pub fn count(&self, f: impl Fn(&Action) -> bool) -> usize {
        self.items.iter().filter(|i| f(&i.action)).count()
    }
    pub fn adds(&self) -> usize {
        self.count(|a| *a == Action::Add)
    }
    pub fn updates(&self) -> usize {
        self.count(|a| *a == Action::Update)
    }
    pub fn unchanged(&self) -> usize {
        self.count(|a| *a == Action::Unchanged)
    }
    pub fn skipped(&self) -> usize {
        self.count(|a| *a == Action::SkipOwned)
    }
    pub fn conflicts(&self) -> usize {
        self.count(|a| matches!(a, Action::LocalEdit | Action::NoBaseline | Action::NotAFile))
    }
}

fn sha_bytes(b: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(b);
    let d = h.finalize();
    d.iter().map(|x| format!("{x:02x}")).collect()
}

/// Files of the source checkout: what git tracks when it is a git checkout (so an
/// untracked scratch or state file never travels), otherwise a plain walk.
fn source_files(source: &Path) -> Result<Vec<String>, String> {
    if source.join(".git").exists() {
        let out = Command::new("git")
            .arg("-C")
            .arg(source)
            .args(["ls-files", "-z"])
            .output()
            .map_err(|e| format!("git not runnable: {e}"))?;
        if !out.status.success() {
            return Err("git ls-files failed in the source".into());
        }
        let mut v: Vec<String> = out
            .stdout
            .split(|c| *c == 0)
            .filter(|s| !s.is_empty())
            .map(|s| String::from_utf8_lossy(s).into_owned())
            .collect();
        v.sort();
        v.dedup();
        return Ok(v);
    }
    let mut v = Vec::new();
    walk(source, source, &mut v);
    v.sort();
    Ok(v)
}

fn walk(dir: &Path, base: &Path, out: &mut Vec<String>) {
    let Ok(rd) = std::fs::read_dir(dir) else { return };
    for e in rd.flatten() {
        let name = e.file_name();
        if name == ".git" || name == "__pycache__" || name == "target" || name == "node_modules" {
            continue;
        }
        let Ok(ft) = e.file_type() else { continue };
        let p = e.path();
        if ft.is_dir() {
            walk(&p, base, out);
        } else if ft.is_file() {
            if let Ok(r) = p.strip_prefix(base) {
                out.push(r.to_string_lossy().replace('\\', "/"));
            }
        }
    }
}

pub struct PullArgs<'a> {
    pub manifest: &'a Manifest,
    pub owned: &'a GlobSet,
    pub source: &'a Path,
    pub target: &'a Path,
    pub apply: bool,
}

pub fn run_pull(a: &PullArgs) -> Result<Report, String> {
    let mut entries = Vec::new();
    for e in &a.manifest.entry {
        let (prefix, literal) = static_prefix(&e.path);
        entries.push(CompiledEntry {
            glob: glob(&e.path)?.compile_matcher(),
            prefix,
            literal,
            dest: e.dest.clone(),
        });
    }
    let mut ex = GlobSetBuilder::new();
    for p in &a.manifest.exclude {
        ex.add(glob(p)?);
    }
    let exclude = ex.build().map_err(|e| e.to_string())?;

    let lock = read_lock(a.target)?;
    let mut new_lock = lock.clone();
    let mut report = Report::default();
    let mut seen_dest: BTreeSet<String> = BTreeSet::new();

    for rel in source_files(a.source)? {
        if exclude.is_match(&rel) {
            continue;
        }
        let Some(entry) = entries.iter().find(|e| e.glob.is_match(&rel)) else { continue };
        let dest = entry.map(&rel);
        check_rel(&dest).map_err(|e| format!("{rel}: {e}"))?;
        if !seen_dest.insert(dest.clone()) {
            return Err(format!("two source files map to the same destination {dest:?}"));
        }
        let sp = a.source.join(&rel);
        let Ok(meta) = std::fs::symlink_metadata(&sp) else { continue };
        if !meta.is_file() {
            continue; // symlink, gitlink, or a path deleted from the working tree
        }
        let sbytes = std::fs::read(&sp).map_err(|e| format!("{rel}: unreadable: {e}"))?;
        let hash = sha_bytes(&sbytes);

        let mut item = Item { src_rel: rel.clone(), dest: dest.clone(), action: Action::Unchanged };
        if a.owned.is_match(&dest) {
            item.action = Action::SkipOwned;
            report.items.push(item);
            continue;
        }
        let tp = a.target.join(&dest);
        match std::fs::symlink_metadata(&tp) {
            Err(_) => item.action = Action::Add,
            Ok(m) if !m.is_file() => item.action = Action::NotAFile,
            Ok(_) => {
                let t = std::fs::read(&tp).map_err(|e| format!("{dest}: target unreadable: {e}"))?;
                let th = sha_bytes(&t);
                if th == hash {
                    item.action = Action::Unchanged;
                } else {
                    match lock.files.get(&dest) {
                        Some(l) if *l == th => item.action = Action::Update,
                        Some(_) => item.action = Action::LocalEdit,
                        None => item.action = Action::NoBaseline,
                    }
                }
            }
        }
        if matches!(item.action, Action::Add | Action::Update | Action::Unchanged) {
            new_lock.files.insert(dest, hash);
        }
        report.items.push(item);
    }

    let old_text = std::fs::read_to_string(a.target.join(LOCK_REL)).unwrap_or_default();
    let new_text = lock_text(&new_lock);
    report.lock_changed = old_text != new_text;

    if a.apply {
        for i in &report.items {
            if !matches!(i.action, Action::Add | Action::Update) {
                continue;
            }
            let from = a.source.join(&i.src_rel);
            let to = a.target.join(&i.dest);
            if let Some(parent) = to.parent() {
                std::fs::create_dir_all(parent).map_err(|e| format!("{}: mkdir: {e}", i.dest))?;
            }
            // Copy next to the destination, then rename: a crash never leaves half a file.
            let tmp = to.with_file_name(format!(
                ".{}.harness-tmp",
                to.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default()
            ));
            std::fs::copy(&from, &tmp).map_err(|e| format!("{}: copy: {e}", i.dest))?;
            std::fs::rename(&tmp, &to).map_err(|e| format!("{}: rename: {e}", i.dest))?;
        }
        if report.lock_changed {
            let lp = a.target.join(LOCK_REL);
            if let Some(parent) = lp.parent() {
                std::fs::create_dir_all(parent).map_err(|e| format!("lock dir: {e}"))?;
            }
            std::fs::write(&lp, new_text).map_err(|e| format!("lock write: {e}"))?;
        }
        report.applied = true;
    }
    Ok(report)
}

// ---------------------------------------------------------------- CLI

pub struct CliOpts {
    pub manifest: Option<PathBuf>,
    pub source: Option<PathBuf>,
    pub target: Option<PathBuf>,
    pub psb_owned: Option<PathBuf>,
    pub apply: bool,
    pub verbose: bool,
}

pub fn parse_cli(args: &[String]) -> Result<CliOpts, String> {
    let mut o = CliOpts { manifest: None, source: None, target: None, psb_owned: None, apply: false, verbose: false };
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = |name: &str| it.next().cloned().ok_or(format!("{name} needs a value"));
        match a.as_str() {
            "--manifest" => o.manifest = Some(PathBuf::from(val("--manifest")?)),
            "--source" => o.source = Some(PathBuf::from(val("--source")?)),
            "--target" => o.target = Some(PathBuf::from(val("--target")?)),
            "--psb-owned" => o.psb_owned = Some(PathBuf::from(val("--psb-owned")?)),
            "--apply" => o.apply = true,
            "--verbose" | "-v" => o.verbose = true,
            s => return Err(format!("unknown argument {s}")),
        }
    }
    Ok(o)
}

pub fn print_report(r: &Report, o_apply: bool, verbose: bool, source: &Path, target: &Path) {
    let (add, upd) = if o_apply { ("added", "updated") } else { ("would add", "would update") };
    println!("harness-pull ({})", if o_apply { "apply" } else { "dry run, nothing written" });
    println!("  source: {}", source.display());
    println!("  target: {}", target.display());
    println!("  {add}: {}", r.adds());
    println!("  {upd}: {}", r.updates());
    println!("  unchanged: {}", r.unchanged());
    println!("  skipped (psb-owned): {}", r.skipped());
    println!("  conflicts (local edit, not overwritten): {}", r.conflicts());
    println!(
        "  lock {}: {}",
        if o_apply { "written" } else { "would change" },
        if r.lock_changed { "yes" } else { "no" }
    );
    let list = |title: &str, f: &dyn Fn(&Action) -> bool| {
        let v: Vec<&Item> = r.items.iter().filter(|i| f(&i.action)).collect();
        if !v.is_empty() {
            println!("\n{title} ({}):", v.len());
            for i in v {
                println!("  {}", i.dest);
            }
        }
    };
    list(add, &|a| *a == Action::Add);
    list(upd, &|a| *a == Action::Update);
    let c: Vec<&Item> = r
        .items
        .iter()
        .filter(|i| matches!(i.action, Action::LocalEdit | Action::NoBaseline | Action::NotAFile))
        .collect();
    if !c.is_empty() {
        println!("\nconflicts ({}): move the change to the harness repo, then pull again", c.len());
        for i in c {
            let why = match i.action {
                Action::LocalEdit => "edited in the target since the last pull",
                Action::NoBaseline => "differs from the harness copy and the lock has no record of it",
                _ => "target path is not a regular file",
            };
            println!("  {}  [{why}]", i.dest);
        }
    }
    if verbose {
        list("unchanged", &|a| *a == Action::Unchanged);
        list("skipped (psb-owned)", &|a| *a == Action::SkipOwned);
    }
}

pub fn run_cli(args: &[String]) -> Result<u8, String> {
    let o = parse_cli(args)?;
    let source = o.source.clone().ok_or("--source is required")?;
    let target = o.target.clone().ok_or("--target is required")?;
    if !source.is_dir() {
        return Err("source is not a directory".into());
    }
    if !target.is_dir() {
        return Err("target is not a directory".into());
    }
    let manifest_path = o.manifest.clone().unwrap_or_else(|| source.join("harness-manifest.toml"));
    let mtext = std::fs::read_to_string(&manifest_path).map_err(|e| format!("manifest unreadable: {e}"))?;
    let manifest = parse_manifest(&mtext)?;
    let owned_path = o.psb_owned.clone().unwrap_or_else(|| target.join(PSB_OWNED_REL));
    // Fail closed: without the list, files PSB keeps for itself could be offered for overwrite.
    let otext = std::fs::read_to_string(&owned_path)
        .map_err(|_| format!("psb-owned list not found at {} (pass --psb-owned)", owned_path.display()))?;
    let owned = parse_owned(&otext)?;
    let report = run_pull(&PullArgs { manifest: &manifest, owned: &owned, source: &source, target: &target, apply: o.apply })?;
    print_report(&report, o.apply, o.verbose, &source, &target);
    Ok(if report.conflicts() > 0 { 1 } else { 0 })
}

// ---------------------------------------------------------------- tests

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    struct Fx {
        _d: tempfile::TempDir,
        src: PathBuf,
        tgt: PathBuf,
    }

    fn fx() -> Fx {
        let d = tempfile::tempdir().unwrap();
        let src = d.path().join("src");
        let tgt = d.path().join("tgt");
        fs::create_dir_all(&src).unwrap();
        fs::create_dir_all(&tgt).unwrap();
        Fx { _d: d, src, tgt }
    }

    fn put(root: &Path, rel: &str, body: &str) {
        let p = root.join(rel);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, body).unwrap();
    }

    fn read(root: &Path, rel: &str) -> String {
        fs::read_to_string(root.join(rel)).unwrap()
    }

    fn manifest() -> Manifest {
        parse_manifest(
            r#"
exclude = ["**/*.pyc"]
[[entry]]
path = "skills/**"
[[entry]]
path = "docs/*.md"
"#,
        )
        .unwrap()
    }

    fn pull(f: &Fx, owned: &str, apply: bool) -> Report {
        run_pull(&PullArgs { manifest: &manifest(), owned: &parse_owned(owned).unwrap(), source: &f.src, target: &f.tgt, apply }).unwrap()
    }

    /// every file under root with its bytes, for before and after comparison
    fn snapshot(root: &Path) -> BTreeMap<String, Vec<u8>> {
        let mut v = Vec::new();
        walk(root, root, &mut v);
        v.into_iter().map(|r| (r.clone(), fs::read(root.join(&r)).unwrap())).collect()
    }

    #[test]
    fn dry_run_writes_nothing() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "one");
        put(&f.tgt, "keep.txt", "mine");
        let before = snapshot(&f.tgt);
        let r = pull(&f, "", false);
        assert_eq!(r.adds(), 1);
        assert!(!r.applied);
        assert_eq!(snapshot(&f.tgt), before, "target must be byte-identical after a dry run");
        assert!(!f.tgt.join(".harness").exists());
    }

    #[test]
    fn apply_copies_and_records_lock() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "one");
        put(&f.src, "skills/a/run.pyc", "junk");
        put(&f.src, "docs/x.md", "doc");
        put(&f.src, "docs/sub/y.md", "not matched, * stays inside a segment");
        put(&f.src, "other/z.md", "not in the manifest");
        let r = pull(&f, "", true);
        assert_eq!(r.adds(), 2);
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "one");
        assert_eq!(read(&f.tgt, "docs/x.md"), "doc");
        assert!(!f.tgt.join("skills/a/run.pyc").exists());
        assert!(!f.tgt.join("docs/sub/y.md").exists());
        assert!(!f.tgt.join("other/z.md").exists());
        let lock: Lock = serde_json::from_str(&read(&f.tgt, LOCK_REL)).unwrap();
        assert_eq!(lock.files.len(), 2);
        assert_eq!(lock.files["skills/a/SKILL.md"], sha_bytes(b"one"));
        assert!(!fs::read_dir(f.tgt.join("skills/a")).unwrap().any(|e| e.unwrap().file_name().to_string_lossy().ends_with(".harness-tmp")));
    }

    #[test]
    fn psb_owned_is_skipped_even_when_missing_or_different() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "harness a");
        put(&f.src, "skills/b/SKILL.md", "harness b");
        put(&f.src, "skills/c/SKILL.md", "harness c");
        put(&f.tgt, "skills/b/SKILL.md", "merit copy of b");
        let r = pull(&f, "# comment\nskills/b/**\nskills/c/\n", true);
        assert_eq!(r.skipped(), 2);
        assert_eq!(r.adds(), 1);
        assert_eq!(r.conflicts(), 0);
        assert_eq!(read(&f.tgt, "skills/b/SKILL.md"), "merit copy of b");
        assert!(!f.tgt.join("skills/c/SKILL.md").exists());
        let lock: Lock = serde_json::from_str(&read(&f.tgt, LOCK_REL)).unwrap();
        assert!(!lock.files.contains_key("skills/b/SKILL.md"));
    }

    #[test]
    fn local_edit_is_reported_and_not_overwritten() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "v1");
        pull(&f, "", true);
        put(&f.tgt, "skills/a/SKILL.md", "edited in the target");
        put(&f.src, "skills/a/SKILL.md", "v2");
        let lock_before = read(&f.tgt, LOCK_REL);
        let r = pull(&f, "", true);
        assert_eq!(r.conflicts(), 1);
        assert_eq!(r.updates(), 0);
        assert!(r.items.iter().any(|i| i.action == Action::LocalEdit));
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "edited in the target");
        assert_eq!(read(&f.tgt, LOCK_REL), lock_before, "lock must not move for a conflict");
    }

    #[test]
    fn differing_file_without_baseline_is_a_conflict() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "harness");
        put(&f.tgt, "skills/a/SKILL.md", "something else");
        let r = pull(&f, "", true);
        assert_eq!(r.conflicts(), 1);
        assert!(r.items.iter().any(|i| i.action == Action::NoBaseline));
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "something else");
    }

    #[test]
    fn untouched_target_gets_the_update_and_the_lock_follows() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "v1");
        pull(&f, "", true);
        put(&f.src, "skills/a/SKILL.md", "v2");
        let dry = pull(&f, "", false);
        assert_eq!(dry.updates(), 1);
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "v1");
        let r = pull(&f, "", true);
        assert_eq!(r.updates(), 1);
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "v2");
        let lock: Lock = serde_json::from_str(&read(&f.tgt, LOCK_REL)).unwrap();
        assert_eq!(lock.files["skills/a/SKILL.md"], sha_bytes(b"v2"));
    }

    #[test]
    fn identical_file_is_unchanged_and_gets_a_baseline() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "same");
        put(&f.tgt, "skills/a/SKILL.md", "same");
        let dry = pull(&f, "", false);
        assert_eq!((dry.unchanged(), dry.adds(), dry.conflicts()), (1, 0, 0));
        assert!(dry.lock_changed);
        let r = pull(&f, "", true);
        assert_eq!(r.unchanged(), 1);
        let lock: Lock = serde_json::from_str(&read(&f.tgt, LOCK_REL)).unwrap();
        assert_eq!(lock.files.len(), 1);
    }

    #[test]
    fn second_apply_is_a_no_op() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "one");
        put(&f.src, "docs/x.md", "doc");
        put(&f.tgt, "skills/own/SKILL.md", "target only");
        pull(&f, "skills/own/**", true);
        let after_first = snapshot(&f.tgt);
        let r = pull(&f, "skills/own/**", true);
        assert_eq!((r.adds(), r.updates(), r.conflicts()), (0, 0, 0));
        assert_eq!(r.unchanged(), 2);
        assert!(!r.lock_changed);
        assert_eq!(snapshot(&f.tgt), after_first);
    }

    #[test]
    fn target_files_are_never_deleted() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "one");
        put(&f.tgt, "skills/old/SKILL.md", "target only");
        pull(&f, "", true);
        fs::remove_file(f.src.join("skills/a/SKILL.md")).unwrap();
        let r = pull(&f, "", true);
        assert_eq!(r.items.len(), 0);
        assert_eq!(read(&f.tgt, "skills/a/SKILL.md"), "one");
        assert_eq!(read(&f.tgt, "skills/old/SKILL.md"), "target only");
    }

    #[test]
    fn dest_prefix_maps_a_directory_and_a_file() {
        let f = fx();
        put(&f.src, "pub/skill/SKILL.md", "s");
        put(&f.src, "pub/skill/sub/run.sh", "r");
        put(&f.src, "one.md", "o");
        let m = parse_manifest(
            r#"
[[entry]]
path = "pub/skill/**"
dest = "priv/other"
[[entry]]
path = "one.md"
dest = "elsewhere/two.md"
"#,
        )
        .unwrap();
        let owned = parse_owned("").unwrap();
        run_pull(&PullArgs { manifest: &m, owned: &owned, source: &f.src, target: &f.tgt, apply: true }).unwrap();
        assert_eq!(read(&f.tgt, "priv/other/SKILL.md"), "s");
        assert_eq!(read(&f.tgt, "priv/other/sub/run.sh"), "r");
        assert_eq!(read(&f.tgt, "elsewhere/two.md"), "o");
        assert!(!f.tgt.join("pub").exists());
    }

    #[test]
    fn owned_list_matches_the_destination_path() {
        let f = fx();
        put(&f.src, "pub/skill/SKILL.md", "s");
        let m = parse_manifest("[[entry]]\npath = \"pub/**\"\ndest = \"priv\"\n").unwrap();
        let owned = parse_owned("priv/skill/**\n").unwrap();
        let r = run_pull(&PullArgs { manifest: &m, owned: &owned, source: &f.src, target: &f.tgt, apply: true }).unwrap();
        assert_eq!(r.skipped(), 1);
        assert!(!f.tgt.join("priv").exists());
    }

    #[test]
    fn unsafe_manifest_paths_are_rejected() {
        assert!(parse_manifest("[[entry]]\npath = \"../x/**\"\n").is_err());
        assert!(parse_manifest("[[entry]]\npath = \"/etc/**\"\n").is_err());
        assert!(parse_manifest("[[entry]]\npath = \"a/**\"\ndest = \"../up\"\n").is_err());
        assert!(parse_manifest("[[entry]]\npath = \"a/**\"\ndest = \".git/hooks\"\n").is_err());
        assert!(parse_manifest("exclude = []\n").is_err());
    }

    #[test]
    fn git_source_only_sends_tracked_files() {
        let f = fx();
        put(&f.src, "skills/a/SKILL.md", "tracked");
        put(&f.src, "skills/a/state.json", "untracked scratch");
        let ok = Command::new("git").arg("-C").arg(&f.src).args(["init", "-q"]).status().map(|s| s.success()).unwrap_or(false);
        if !ok {
            return; // no git here: nothing to prove
        }
        let st = Command::new("git").arg("-C").arg(&f.src).args(["add", "skills/a/SKILL.md"]).status().unwrap();
        assert!(st.success());
        let r = pull(&f, "", true);
        assert_eq!(r.adds(), 1);
        assert!(f.tgt.join("skills/a/SKILL.md").exists());
        assert!(!f.tgt.join("skills/a/state.json").exists());
    }

    #[test]
    fn target_path_that_is_a_directory_is_a_conflict() {
        let f = fx();
        put(&f.src, "docs/x.md", "doc");
        fs::create_dir_all(f.tgt.join("docs/x.md")).unwrap();
        let r = pull(&f, "", true);
        assert!(r.items.iter().any(|i| i.action == Action::NotAFile));
        assert!(f.tgt.join("docs/x.md").is_dir());
    }

    #[test]
    fn static_prefix_cases() {
        assert_eq!(static_prefix("a/b/**"), ("a/b".to_string(), false));
        assert_eq!(static_prefix("a/*.md"), ("a".to_string(), false));
        assert_eq!(static_prefix("a/b.md"), ("a/b.md".to_string(), true));
        assert_eq!(static_prefix("**"), ("".to_string(), false));
    }
}

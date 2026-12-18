//! `harness-tools check`: structure checks on the tracked tree. It replaces the old Python
//! `repo_check.py`. Personal data is not checked here: `audit` owns that.
//!
//! Checks, in order:
//! 1. required files exist (README, LICENSE, AGENTS.md, the manifest, the installer, ...)
//! 2. `harness-manifest.toml` parses and every entry has a `path`
//! 3. every SKILL.md, agent and command file has valid frontmatter
//! 4. every tracked `.json` file parses (files with a `.jsonc` name are not checked)
//! 5. every tracked `.sh` file passes `bash -n`, every `.py` file parses (`python3 -m ast`)
//!
//! Exit 0 clean, 1 findings, 2 setup error.

use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode, Stdio};

/// Files a consumer or contributor needs at the repo root.
pub const REQUIRED_FILES: &[&str] = &[
    "README.md",
    "LICENSE",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "CLAUDE.md.template",
    "install.sh",
    "harness-manifest.toml",
    ".harness-audit-skip",
    ".claude/settings.json",
];

/// Keys a frontmatter block must carry, by file kind.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Kind {
    Skill,
    Agent,
    Command,
}

impl Kind {
    fn required(self) -> &'static [&'static str] {
        match self {
            // A command is addressed by its file name, so only the description is needed.
            Kind::Command => &["description"],
            Kind::Skill | Kind::Agent => &["name", "description"],
        }
    }
}

/// Which frontmatter kind a tracked path belongs to, if any.
pub fn kind_of(path: &str) -> Option<Kind> {
    let parts: Vec<&str> = path.split('/').collect();
    match parts.as_slice() {
        [".agent", "skills", _, "SKILL.md"] => Some(Kind::Skill),
        [".claude", "agents", f] if f.ends_with(".md") => Some(Kind::Agent),
        [".claude", "commands", f] if f.ends_with(".md") => Some(Kind::Command),
        _ => None,
    }
}

/// The frontmatter problems of one file, empty when it is fine.
pub fn frontmatter_problems(text: &str, kind: Kind) -> Vec<String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    let mut lines = text.lines();
    if lines.next().map(str::trim_end) != Some("---") {
        return vec!["no YAML frontmatter".into()];
    }
    let mut block: Vec<&str> = Vec::new();
    let mut closed = false;
    for l in lines {
        if l.trim_end() == "---" {
            closed = true;
            break;
        }
        block.push(l);
    }
    if !closed {
        return vec!["frontmatter is not closed with ---".into()];
    }
    let mut out = Vec::new();
    for key in kind.required() {
        match value_of(&block, key) {
            None => out.push(format!("frontmatter is missing `{key}`")),
            Some(v) if v.is_empty() => out.push(format!("frontmatter `{key}` is empty")),
            Some(_) => {}
        }
    }
    out
}

/// Value of a top-level `key:` line. A block scalar (`>` or `|`) counts as non-empty when an
/// indented line follows.
fn value_of(block: &[&str], key: &str) -> Option<String> {
    let prefix = format!("{key}:");
    for (i, l) in block.iter().enumerate() {
        if let Some(rest) = l.strip_prefix(&prefix) {
            let v = rest.trim();
            if matches!(v.trim_end_matches(['-', '+']), ">" | "|") {
                let filled = block[i + 1..]
                    .iter()
                    .take_while(|n| n.is_empty() || n.starts_with(' ') || n.starts_with('\t'))
                    .any(|n| !n.trim().is_empty());
                return Some(if filled { "(block)".into() } else { String::new() });
            }
            if v.is_empty() {
                // `key:` followed by an indented continuation is a valid YAML scalar.
                let filled = block[i + 1..]
                    .iter()
                    .take_while(|n| n.is_empty() || n.starts_with(' ') || n.starts_with('\t'))
                    .any(|n| !n.trim().is_empty());
                return Some(if filled { "(block)".into() } else { String::new() });
            }
            return Some(v.to_string());
        }
    }
    None
}

/// Problems with the manifest text: it must parse and every `[[entry]]` needs a `path`.
pub fn manifest_problems(text: &str) -> Vec<String> {
    let v: toml::Value = match toml::from_str(text) {
        Ok(v) => v,
        Err(e) => return vec![format!("does not parse: {}", e.message())],
    };
    let mut out = Vec::new();
    match v.get("entry").and_then(|e| e.as_array()) {
        None => out.push("has no [[entry]] table".into()),
        Some(es) => {
            for (i, e) in es.iter().enumerate() {
                if e.get("path").and_then(|p| p.as_str()).map_or(true, str::is_empty) {
                    out.push(format!("entry {} has no path", i + 1));
                }
            }
        }
    }
    out
}

/// Message of the JSON parse error, or None when the text parses.
pub fn json_problem(text: &str) -> Option<String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    serde_json::from_str::<serde_json::Value>(text).err().map(|e| format!("line {}: {}", e.line(), e.classify_name()))
}

trait ClassifyName {
    fn classify_name(&self) -> &'static str;
}
impl ClassifyName for serde_json::Error {
    fn classify_name(&self) -> &'static str {
        use serde_json::error::Category::*;
        match self.classify() {
            Io => "io error",
            Syntax => "syntax error",
            Data => "data error",
            Eof => "unexpected end",
        }
    }
}

const PY_SCRIPT: &str = "import ast,sys\nbad=0\nfor p in sys.argv[1:]:\n    try:\n        ast.parse(open(p,encoding='utf-8-sig').read(),filename=p)\n    except SyntaxError as e:\n        print(f'{p}:{e.lineno}: python syntax error: {e.msg}')\n        bad+=1\n    except (UnicodeDecodeError,OSError) as e:\n        print(f'{p}:0: unreadable: {e}')\n        bad+=1\nsys.exit(1 if bad else 0)\n";

fn tracked(root: &Path) -> Result<Vec<String>, String> {
    let out = Command::new("git")
        .arg("-C")
        .arg(root)
        .args(["ls-files", "-z"])
        .output()
        .map_err(|e| format!("git not runnable: {e}"))?;
    if !out.status.success() {
        return Err("git ls-files failed".into());
    }
    Ok(out
        .stdout
        .split(|c| *c == 0)
        .filter(|s| !s.is_empty())
        .map(|s| String::from_utf8_lossy(s).into_owned())
        .collect())
}

fn read(root: &Path, rel: &str) -> Option<String> {
    std::fs::read_to_string(root.join(rel)).ok()
}

fn bash_syntax(root: &Path, rel: &str) -> Option<String> {
    let out = Command::new("bash").arg("-n").arg(root.join(rel)).stdout(Stdio::null()).output().ok()?;
    if out.status.success() {
        return None;
    }
    let err = String::from_utf8_lossy(&out.stderr);
    Some(err.lines().last().unwrap_or("syntax error").rsplit(": ").next().unwrap_or("syntax error").to_string())
}

fn python_syntax(root: &Path, files: &[String], findings: &mut Vec<String>) -> Result<bool, String> {
    if files.is_empty() {
        return Ok(true);
    }
    let mut cmd = Command::new("python3");
    cmd.current_dir(root).args(["-I", "-c", PY_SCRIPT]).args(files);
    match cmd.output() {
        Ok(out) => {
            for l in String::from_utf8_lossy(&out.stdout).lines() {
                findings.push(l.to_string());
            }
            Ok(true)
        }
        Err(_) => Ok(false),
    }
}

/// Run every check on the tracked tree of `root`. Returns the findings (path:line: message).
pub fn run_checks(root: &Path, skip_syntax: bool) -> Result<(Vec<String>, usize, bool), String> {
    let files = tracked(root)?;
    let mut findings: Vec<String> = Vec::new();
    for req in REQUIRED_FILES {
        if !files.iter().any(|f| f == req) {
            findings.push(format!("{req}:0: required file is missing"));
        }
    }
    if let Some(t) = read(root, "harness-manifest.toml") {
        for p in manifest_problems(&t) {
            findings.push(format!("harness-manifest.toml:0: {p}"));
        }
    }
    let mut py = Vec::new();
    for f in &files {
        if let Some(kind) = kind_of(f) {
            match read(root, f) {
                Some(t) => {
                    for p in frontmatter_problems(&t, kind) {
                        findings.push(format!("{f}:1: {p}"));
                    }
                }
                None => findings.push(format!("{f}:0: unreadable")),
            }
        }
        if f.ends_with(".json") {
            if let Some(t) = read(root, f) {
                if let Some(p) = json_problem(&t) {
                    findings.push(format!("{f}:0: json does not parse ({p})"));
                }
            }
        }
        if !skip_syntax {
            if f.ends_with(".sh") {
                if let Some(p) = bash_syntax(root, f) {
                    findings.push(format!("{f}:0: bash syntax error ({p})"));
                }
            } else if f.ends_with(".py") {
                py.push(f.clone());
            }
        }
    }
    let mut python_ran = true;
    if !skip_syntax {
        python_ran = python_syntax(root, &py, &mut findings)?;
    }
    findings.sort();
    Ok((findings, files.len(), python_ran))
}

pub fn run_cli(args: &[String]) -> Result<ExitCode, String> {
    let mut root = PathBuf::from(".");
    let mut skip_syntax = false;
    let mut it = args.iter();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--root" => root = PathBuf::from(it.next().ok_or("--root needs a value")?),
            "--no-syntax" => skip_syntax = true,
            s => return Err(format!("unknown option {s}")),
        }
    }
    let (findings, n, python_ran) = run_checks(&root, skip_syntax)?;
    for f in &findings {
        println!("{f}");
    }
    if !python_ran {
        eprintln!("harness-tools check: python3 not found, Python syntax was not checked");
    }
    eprintln!("harness-tools check: {n} tracked files, {} finding(s)", findings.len());
    Ok(if findings.is_empty() { ExitCode::SUCCESS } else { ExitCode::from(1) })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn kinds_follow_the_path() {
        assert_eq!(kind_of(".agent/skills/x/SKILL.md"), Some(Kind::Skill));
        assert_eq!(kind_of(".agent/skills/x/docs/SKILL.md"), None);
        assert_eq!(kind_of(".claude/agents/a.md"), Some(Kind::Agent));
        assert_eq!(kind_of(".claude/commands/c.md"), Some(Kind::Command));
        assert_eq!(kind_of(".claude/commands/sub/c.md"), None);
        assert_eq!(kind_of("README.md"), None);
    }

    #[test]
    fn good_skill_passes() {
        let t = "---\nname: x\ndescription: does a thing\n---\nbody\n";
        assert!(frontmatter_problems(t, Kind::Skill).is_empty());
    }

    #[test]
    fn missing_frontmatter_is_found() {
        assert_eq!(frontmatter_problems("# title\n", Kind::Skill), vec!["no YAML frontmatter"]);
    }

    #[test]
    fn unclosed_frontmatter_is_found() {
        let p = frontmatter_problems("---\nname: x\ndescription: d\n", Kind::Skill);
        assert_eq!(p, vec!["frontmatter is not closed with ---"]);
    }

    #[test]
    fn missing_and_empty_keys_are_found() {
        let p = frontmatter_problems("---\nname:\n---\n", Kind::Skill);
        assert_eq!(p, vec!["frontmatter `name` is empty", "frontmatter is missing `description`"]);
    }

    #[test]
    fn key_must_start_the_line() {
        // `description:` only inside another value does not count.
        let t = "---\nname: x\nnote: description: nope\n---\n";
        let p = frontmatter_problems(t, Kind::Skill);
        assert_eq!(p, vec!["frontmatter is missing `description`"]);
    }

    #[test]
    fn command_needs_only_description() {
        assert!(frontmatter_problems("---\ndescription: d\n---\n", Kind::Command).is_empty());
        assert!(!frontmatter_problems("---\nname: c\n---\n", Kind::Command).is_empty());
    }

    #[test]
    fn block_scalars_count_as_filled() {
        let t = "---\nname: x\ndescription: >\n  long text\n  more\n---\n";
        assert!(frontmatter_problems(t, Kind::Skill).is_empty());
        let empty = "---\nname: x\ndescription: >\n---\n";
        assert_eq!(frontmatter_problems(empty, Kind::Skill), vec!["frontmatter `description` is empty"]);
    }

    #[test]
    fn crlf_and_bom_are_tolerated() {
        let t = "\u{feff}---\r\nname: x\r\ndescription: d\r\n---\r\n";
        assert!(frontmatter_problems(t, Kind::Skill).is_empty());
    }

    #[test]
    fn manifest_checks() {
        assert!(manifest_problems("[[entry]]\npath = \"a/**\"\n").is_empty());
        assert_eq!(manifest_problems("exclude = []\n"), vec!["has no [[entry]] table"]);
        assert_eq!(manifest_problems("[[entry]]\ndest = \"x\"\n"), vec!["entry 1 has no path"]);
        assert!(manifest_problems("[[entry\n")[0].starts_with("does not parse"));
    }

    #[test]
    fn json_checks() {
        assert!(json_problem("{\"a\": [1, 2]}").is_none());
        assert!(json_problem("{\"a\": ").is_some());
        assert!(json_problem("{'a': 1}").is_some());
    }

    fn git(dir: &Path, args: &[&str]) {
        assert!(Command::new("git").arg("-C").arg(dir).args(args).output().unwrap().status.success());
    }

    fn repo_with(files: &[(&str, &str)]) -> tempfile::TempDir {
        let d = tempfile::tempdir().unwrap();
        git(d.path(), &["init", "-q"]);
        for (p, t) in files {
            let full = d.path().join(p);
            std::fs::create_dir_all(full.parent().unwrap()).unwrap();
            std::fs::write(full, t).unwrap();
        }
        git(d.path(), &["add", "-A"]);
        d
    }

    #[test]
    fn missing_required_files_are_reported() {
        let d = repo_with(&[("README.md", "x")]);
        let (f, _, _) = run_checks(d.path(), true).unwrap();
        assert!(f.iter().any(|l| l.starts_with("LICENSE:0: required file is missing")));
        assert!(!f.iter().any(|l| l.starts_with("README.md:")));
    }

    #[test]
    fn tree_findings_are_reported_per_file() {
        let d = repo_with(&[
            (".agent/skills/s/SKILL.md", "no frontmatter\n"),
            ("a.json", "{"),
            ("ok.sh", "echo hi\n"),
            ("bad.sh", "if then\n"),
            ("good.py", "x = 1\n"),
            ("bad.py", "def (:\n"),
        ]);
        let (f, _, py) = run_checks(d.path(), false).unwrap();
        let has = |s: &str| f.iter().any(|l| l.starts_with(s));
        assert!(has(".agent/skills/s/SKILL.md:1: no YAML frontmatter"));
        assert!(has("a.json:0: json does not parse"));
        assert!(has("bad.sh:0: bash syntax error"));
        assert!(!has("ok.sh"));
        if py {
            assert!(has("bad.py:1: python syntax error"));
            assert!(!has("good.py"));
        }
    }
}

//! The leak audit.
//!
//! Two kinds of rule:
//!
//! * Generic rules are compiled in. They know the SHAPE of a leak (an email that
//!   is not a placeholder, a phone number, a token prefix, a private key, an
//!   absolute home path, a runtime state file name) and carry no private name.
//! * The denylist holds the NAMES (people, employer, clients, channels). It is a
//!   private file outside the repo. A denylist hit is reported as `denylist` plus
//!   the 1-based index of the term, never the term itself, so this public source
//!   and every CI log stay free of the names.
//!
//! A finding never prints the matched text: the match may be a live secret.

use regex::{Captures, Regex};
use std::collections::BTreeSet;

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Finding {
    pub path: String,
    pub line: usize,
    pub rule: String,
}

impl std::fmt::Display for Finding {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "{}:{}: {}", self.path, self.line, self.rule)
    }
}

// ---------------------------------------------------------------- generic content rules

pub struct ContentRule {
    pub id: &'static str,
    re: Regex,
    /// Returns true when the match is a real finding (None = every match is one).
    filter: Option<fn(&Captures) -> bool>,
}

fn rule(id: &'static str, pat: &str) -> ContentRule {
    ContentRule { id, re: Regex::new(pat).expect(id), filter: None }
}

/// A token-shaped string whose dash-separated parts are words like "token", "your" or
/// "example", or runs of x, is documentation. Real tokens are random per part.
fn token_is_real(c: &Captures) -> bool {
    let low = c[0].to_ascii_lowercase();
    !low.split(|ch: char| matches!(ch, '-' | '_' | '.')).any(|seg| {
        matches!(
            seg,
            "token" | "your" | "example" | "kamu" | "here" | "changeme" | "redacted" | "dummy"
                | "fake" | "sample" | "placeholder" | "secret" | "key" | "di" | "sini"
        ) || (seg.len() >= 4 && seg.chars().all(|ch| ch == 'x'))
    })
}

fn rule_f(id: &'static str, pat: &str, f: fn(&Captures) -> bool) -> ContentRule {
    ContentRule { id, re: Regex::new(pat).expect(id), filter: Some(f) }
}

const FILE_EXT_TLDS: &[&str] = &[
    "png", "jpg", "jpeg", "gif", "svg", "webp", "ico", "js", "ts", "css", "json", "md", "py", "rs",
    "sh", "txt", "html", "yml", "yaml", "toml", "mp3", "mp4", "wav", "pdf", "zip", "lock", "map",
    "tsx", "jsx", "mjs", "cjs", "ps1", "bat", "log", "csv", "xml",
];

const PLACEHOLDER_EMAIL_DOMAINS: &[&str] = &[
    "example.com", "example.org", "example.net", "yourcompany.com", "yourdomain.com",
    "yourorg.com", "company.com", "domain.com", "users.noreply.github.com", "x.com",
    "client.com", "vendor.com", "perusahaan.com", "x.atlassian.net", "yourcompany.co.id",
];

const PLACEHOLDER_EMAIL_LOCALS: &[&str] = &[
    "you", "your-email", "youremail", "your_email", "yourname", "your.name", "owner", "teammate",
    "user", "username", "name", "me", "email", "someone", "other", "noreply", "no-reply",
    "first.last", "firstname.lastname", "john", "jane", "john.doe", "jane.doe", "foo", "bar",
    "test", "git", "x", "a", "alice", "bob", "admin", "info", "hello", "support", "yourhandle",
    "your-name", "agent", "jira", "confluence", "community", "marketing", "billing", "spam", "dse",
    "sales", "contact", "team", "help", "a", "b",
];

fn email_is_real(c: &Captures) -> bool {
    let local = c[1].to_ascii_lowercase();
    let domain = c[2].to_ascii_lowercase();
    let tld = c[3].to_ascii_lowercase();
    if FILE_EXT_TLDS.contains(&tld.as_str()) {
        return false;
    }
    if matches!(tld.as_str(), "example" | "invalid" | "test" | "local" | "localhost") {
        return false;
    }
    if PLACEHOLDER_EMAIL_DOMAINS.contains(&domain.as_str()) {
        return false;
    }
    if local.contains("noreply") || local.contains("no-reply") || local.contains("notification") {
        return false;
    }
    !PLACEHOLDER_EMAIL_LOCALS.contains(&local.as_str())
}

fn phone_is_real(c: &Captures) -> bool {
    let digits: String = c[0].chars().filter(|d| d.is_ascii_digit()).collect();
    // Obvious placeholders: runs of the same digit and counting sequences.
    for bad in [
        "0000", "1111", "2222", "3333", "4444", "5555", "6666", "7777", "8888", "9999", "12345",
        "23456", "34567", "45678", "56789", "01234", "98765",
    ] {
        if digits.contains(bad) {
            return false;
        }
    }
    true
}

const HOME_PLACEHOLDERS: &[&str] = &[
    "you", "user", "users", "username", "yourname", "your-name", "yourusername", "me", "owner",
    "example", "runner", "ubuntu", "name", "public", "default", "dev", "foo", "alice", "bob",
    "someone", "your_name", "yourhandle", "agent", "x", "u", "z", "foo.bar",
];

fn home_is_real(c: &Captures) -> bool {
    let who = c[1].to_ascii_lowercase();
    if !who.chars().any(|ch| ch.is_ascii_alphanumeric()) {
        return false; // "..." in a doc example
    }
    !HOME_PLACEHOLDERS.contains(&who.as_str())
}

pub fn generic_rules() -> Vec<ContentRule> {
    vec![
        rule_f(
            "email",
            r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.([A-Za-z]{2,}))\b",
            email_is_real,
        ),
        rule_f(
            "phone",
            r"\+\d{1,3}[ .-]?\(?\d{2,4}\)?[ .-]?\d{3,4}[ .-]?\d{2,4}\b|\b0[89]\d{2}[ -]?\d{3,4}[ -]?\d{3,5}\b",
            phone_is_real,
        ),
        rule("whatsapp-jid", r"\b\d{10,15}@(?:s\.whatsapp\.net|c\.us|g\.us)\b"),
        rule_f("slack-token", r"xox[baprs]-[A-Za-z0-9-]{10,}", token_is_real),
        rule("slack-id", r"\b[TCGDU]0[A-Z0-9]{7,}\b"),
        rule_f("github-token", r"\bgh[pousr]_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{20,}\b", token_is_real),
        rule_f("atlassian-token", r"\bATATT[A-Za-z0-9_=-]{20,}\b", token_is_real),
        rule_f("google-api-key", r"\bAIza[A-Za-z0-9_-]{30,}\b", token_is_real),
        rule_f("google-access-token", r"\bya29\.[A-Za-z0-9_-]{20,}", token_is_real),
        rule("google-oauth-secret", r"\bGOCSPX-[A-Za-z0-9_-]{10,}"),
        rule_f("api-key-sk", r"\bsk-[A-Za-z0-9_-]{20,}\b", token_is_real),
        rule("aws-key", r"\bAKIA[0-9A-Z]{16}\b"),
        rule("private-key", r"-----BEGIN (?:RSA |EC |OPENSSH |PGP |DSA |ENCRYPTED )?PRIVATE KEY"),
        rule(
            "secret-json-field",
            r#""(?:client_secret|code_verifier|private_key|refresh_token|api_key|access_token)"\s*:\s*"[A-Za-z0-9+/=_.-]{16,}""#,
        ),
        rule("drive-id", r"\b1[A-Za-z0-9_-]{32,}\b"),
        rule_f(
            "home-path",
            r"(?i)(?:/home/|/Users/|[A-Za-z]:[/\\]+Users[/\\]+|/mnt/[a-z]/Users/)([A-Za-z0-9._-]+)",
            home_is_real,
        ),
    ]
}

/// A Drive id mixes upper and lower case; this keeps long lowercase words and hex
/// hashes out of the drive-id rule.
fn drive_id_plausible(s: &str) -> bool {
    s.chars().any(|c| c.is_ascii_uppercase()) && s.chars().any(|c| c.is_ascii_lowercase())
}

// ---------------------------------------------------------------- denylist

pub struct Term {
    pub index: usize,
    /// Matched against file content lines.
    re: Regex,
    path_only: bool,
}

#[derive(Default)]
pub struct Denylist {
    pub terms: Vec<Term>,
}

impl Denylist {
    /// One term per line. `#` starts a comment. Prefixes:
    /// (none) case-insensitive whole-word match (`\\b`, so `acme_id` is not `acme`; the same on paths), `cs:` the same
    /// case-sensitive,
    /// `sub:` case-insensitive substring, `path:` substring on the path only,
    /// `re:` raw regex. Errors name the line number, never the term.
    pub fn parse(text: &str) -> Result<Denylist, String> {
        let mut terms = Vec::new();
        for (n, raw) in text.lines().enumerate() {
            let line = raw.trim();
            if line.is_empty() || line.starts_with('#') {
                continue;
            }
            let index = terms.len() + 1;
            let (pat, path_only) = if let Some(r) = line.strip_prefix("re:") {
                (r.to_string(), false)
            } else if let Some(r) = line.strip_prefix("sub:") {
                (format!("(?i){}", regex::escape(r)), false)
            } else if let Some(r) = line.strip_prefix("path:") {
                (format!("(?i){}", regex::escape(r)), true)
            } else if let Some(r) = line.strip_prefix("cs:") {
                (format!(r"\b{}\b", regex::escape(r)), false)
            } else {
                (format!(r"(?i)\b{}\b", regex::escape(line)), false)
            };
            let re = Regex::new(&pat).map_err(|_| format!("denylist line {}: invalid term", n + 1))?;
            terms.push(Term { index, re, path_only });
        }
        Ok(Denylist { terms })
    }

    pub fn len(&self) -> usize {
        self.terms.len()
    }

    #[allow(dead_code)]
    pub fn is_empty(&self) -> bool {
        self.terms.is_empty()
    }
}

// ---------------------------------------------------------------- path rules

/// File names git must never carry: credentials, backups, runtime output.
const BLOCKED_GLOBS: &[&str] = &[
    "token*.json", "credentials*.json", "token.env", "*.env", "*credential*", "*secret*",
    "*client_secret*", "*.bak", "*.orig", "*.old", "* copy*", "*.save", "*.bak-*", "*.bak.*",
    "token*.json.*", "*auth_state*", ".*auth_state*", "*_auth.json", "*oauth*.json",
    ".figma_token", ".linkedin_cookie", "*.token", "*.cookie", "*.pickle", "__pycache__",
    "*.py[cod]", ".DS_Store", "settings.local.json", "user_cache.json", "channels.json",
    "*.log", "*.jsonl", "logs", "*.err", "*.err.*", "*.out", "profile", "*_prompt.txt",
    ".*_prompt.txt", "_retired_*.workflow.js",
];

/// Runtime state: exact repo-relative paths (prefix match) that hold real ids,
/// transcripts, cookies or machine paths. Generic locations, no private names.
const EXCLUDED_PATHS: &[&str] = &[
    "meeting-recorder/config.json",
    "meeting-recorder/state.json",
    "meeting-recorder/watcher_heartbeat.json",
    "meeting-recorder/vexa_state.json",
    "meeting-recorder/scratch",
    "meeting-recorder/vexa_token.env",
    "meetbot/target",
    "meetbot/bin",
    "meetbot/data",
    "meetbot/config.toml",
    "meetbot/spike/results",
    "dashboard/logs",
    ".agent/skills/ga4-connector/config.json",
    ".agent/skills/achievements-tracker/config.json",
    ".agent/skills/achievements-tracker/LOCAL.md",
    ".agent/skills/sweep-engine/config.json",
    ".agent/skills/sweep-engine/filter.json",
    ".agent/skills/sweep-engine/state.json",
    ".agent/skills/sweep-engine/runs",
    ".agent/skills/sweep-engine/eval",
    ".agent/skills/linear-connector/team_requests_state.json",
    ".agent/skills/linear-connector/teams.json",
    ".agent/harness.json",
    ".agent/skills/agy-bridge/models.local.json",
    ".agent/config/team_os_sheet.json",
];

/// Runtime state file names that are never right to commit, wherever they sit.
const STATE_NAMES: &[&str] = &[
    "state.json",
    "filter.json",
    "teams.json",
    "team_requests_state.json",
    "models.local.json",
    "watcher_heartbeat.json",
    "vexa_state.json",
];

fn glob_to_regex(glob: &str) -> Regex {
    let mut out = String::from("^");
    let mut chars = glob.chars();
    while let Some(c) = chars.next() {
        match c {
            '*' => out.push_str(".*"),
            '?' => out.push('.'),
            '[' => {
                out.push('[');
                for d in chars.by_ref() {
                    out.push(d);
                    if d == ']' {
                        break;
                    }
                }
            }
            other => out.push_str(&regex::escape(&other.to_string())),
        }
    }
    out.push('$');
    Regex::new(&out).expect("glob")
}

pub struct PathRules {
    blocked: Vec<Regex>,
}

impl Default for PathRules {
    fn default() -> Self {
        PathRules { blocked: BLOCKED_GLOBS.iter().map(|g| glob_to_regex(g)).collect() }
    }
}

/// `x.example`, `x.sample`, `x.template` are placeholders by convention.
fn is_placeholder_name(name: &str) -> bool {
    [".example", ".sample", ".template", ".dist"].iter().any(|s| name.ends_with(s))
}

impl PathRules {
    pub fn check(&self, path: &str) -> Vec<&'static str> {
        let mut hits = Vec::new();
        let comps: Vec<&str> = path.split('/').collect();
        let base = comps.last().copied().unwrap_or("");
        if !is_placeholder_name(base)
            && comps.iter().any(|c| self.blocked.iter().any(|r| r.is_match(c)))
        {
            hits.push("blocked-filename");
        }
        if EXCLUDED_PATHS.iter().any(|d| path == *d || path.starts_with(&format!("{d}/"))) {
            hits.push("excluded-path");
        }
        let env_file = (base == ".env" || base.starts_with(".env.")) && !is_placeholder_name(base);
        if STATE_NAMES.contains(&base) || env_file {
            hits.push("runtime-state-name");
        }
        hits
    }
}

// ---------------------------------------------------------------- scanning

const BINARY_SUFFIXES: &[&str] = &[
    ".pdf", ".pptx", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".docx", ".zip", ".mp4",
    ".mp3", ".wav", ".woff", ".woff2", ".ttf", ".otf", ".gz", ".xlsx",
];

pub fn is_binary_path(path: &str) -> bool {
    let low = path.to_ascii_lowercase();
    BINARY_SUFFIXES.iter().any(|s| low.ends_with(s))
}

pub fn looks_binary(bytes: &[u8]) -> bool {
    bytes.iter().take(8192).any(|b| *b == 0)
}

pub struct Auditor {
    content: Vec<ContentRule>,
    paths: PathRules,
    pub deny: Denylist,
    /// (path prefix, Some(rule id) for a rule-scoped skip, None for a whole-path skip)
    skip: Vec<(String, Option<String>)>,
}

fn path_matches(prefix: &str, path: &str) -> bool {
    path == prefix || path.starts_with(&format!("{prefix}/"))
}

impl Auditor {
    /// Each skip line is `PATH` (skip the path entirely) or `PATH RULE` (skip only that
    /// rule on that path; the rule id is the one a finding prints, for example
    /// `blocked-filename`, and `denylist` covers every denylist term).
    pub fn new(deny: Denylist, skip: Vec<String>) -> Auditor {
        let skip = skip
            .iter()
            .filter_map(|l| {
                let mut it = l.split_whitespace();
                let path = it.next()?.trim_end_matches('/').to_string();
                Some((path, it.next().map(|r| r.to_string())))
            })
            .collect();
        Auditor { content: generic_rules(), paths: PathRules::default(), deny, skip }
    }

    /// True when the whole path is skipped (a path-only line).
    pub fn is_skipped(&self, path: &str) -> bool {
        self.skip.iter().any(|(p, r)| r.is_none() && path_matches(p, path))
    }

    fn rule_skipped(&self, path: &str, rule: &str) -> bool {
        let id = rule.split_whitespace().next().unwrap_or("");
        self.skip.iter().any(|(p, r)| r.as_deref() == Some(id) && path_matches(p, path))
    }

    /// Audit one file. `bytes` is None when the content is not available.
    pub fn scan(&self, path: &str, bytes: Option<&[u8]>) -> Vec<Finding> {
        if self.is_skipped(path) {
            return vec![];
        }
        let mut out: BTreeSet<Finding> = BTreeSet::new();
        let mut add = |line: usize, rule: String| {
            out.insert(Finding { path: path.to_string(), line, rule });
        };
        for id in self.paths.check(path) {
            add(0, id.to_string());
        }
        for t in &self.deny.terms {
            if t.re.is_match(path) {
                add(0, format!("denylist term={}", t.index));
            }
        }
        if !is_binary_path(path) {
            if let Some(b) = bytes {
                if !looks_binary(b) {
                    let text = String::from_utf8_lossy(b);
                    for (i, line) in text.lines().enumerate() {
                        let n = i + 1;
                        for r in &self.content {
                            for c in r.re.captures_iter(line) {
                                if let Some(f) = r.filter {
                                    if !f(&c) {
                                        continue;
                                    }
                                }
                                if r.id == "drive-id" && !drive_id_plausible(&c[0]) {
                                    continue;
                                }
                                add(n, r.id.to_string());
                                break;
                            }
                        }
                        for t in self.deny.terms.iter().filter(|t| !t.path_only) {
                            if t.re.is_match(line) {
                                add(n, format!("denylist term={}", t.index));
                            }
                        }
                    }
                }
            }
        }
        out.into_iter().filter(|f| !self.rule_skipped(path, &f.rule)).collect()
    }
}

pub fn parse_skip_list(text: &str) -> Vec<String> {
    text.lines()
        .map(|l| l.trim().trim_end_matches('/').to_string())
        .filter(|l| !l.is_empty() && !l.starts_with('#'))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    fn auditor(deny: &str) -> Auditor {
        Auditor::new(Denylist::parse(deny).unwrap(), vec![])
    }

    fn rules(f: &[Finding]) -> Vec<String> {
        f.iter().map(|x| x.rule.clone()).collect()
    }

    #[test]
    fn clean_file_passes() {
        let a = auditor("");
        let text = b"# Notes\nContact you@example.com or +1 555 0100.\nSee ~/projects and /home/you/x\nSet SLACK_TOKEN=<your token>\n";
        assert!(a.scan("docs/readme.md", Some(text)).is_empty());
    }

    #[test]
    fn generic_token_hit_names_rule_not_text() {
        let a = auditor("");
        // Built at runtime so this source never holds a token-shaped literal.
        let fake = format!("tok = \"xox{}-{}\"\n", "b", "1234567890-abcdefghij");
        let f = a.scan("scripts/x.py", Some(fake.as_bytes()));
        assert_eq!(rules(&f), vec!["slack-token"]);
        assert_eq!(f[0].line, 1);
        assert!(!format!("{}", f[0]).contains("1234567890"));
    }

    #[test]
    fn generic_email_phone_home_key() {
        let a = auditor("");
        let text = "mail real.person@gmail.com\ncall +62 812 7391 6402\nat /home/someuser/x\nC:/Users/Somebody/y\n-----BEGIN PRIVATE KEY-----\n";
        let r = rules(&a.scan("a.md", Some(text.as_bytes())));
        for want in ["email", "phone", "home-path", "private-key"] {
            assert!(r.contains(&want.to_string()), "missing {want}: {r:?}");
        }
    }

    #[test]
    fn state_file_name_is_blocked() {
        let a = auditor("");
        let r = rules(&a.scan(".agent/skills/sweep-engine/state.json", Some(b"{}")));
        assert!(r.contains(&"runtime-state-name".to_string()));
        assert!(r.contains(&"excluded-path".to_string()));
        assert!(a.scan(".agent/skills/agy-bridge/tok.example", Some(b"X=")).is_empty());
        assert!(!a.scan("config/.env", Some(b"X=1")).is_empty());
    }

    #[test]
    fn denylist_hit_reports_index_not_term() {
        let a = auditor("# comment\nAcmeCorp\ncs:Zed\n");
        let f = a.scan("docs/a.md", Some(b"line one\nwe work with acmecorp here\nZed and zed\n"));
        let shown: Vec<String> = f.iter().map(|x| x.to_string()).collect();
        assert_eq!(shown, vec!["docs/a.md:2: denylist term=1", "docs/a.md:3: denylist term=2"]);
        assert!(shown.iter().all(|s| !s.to_lowercase().contains("acmecorp")));
    }

    #[test]
    fn denylist_word_boundary_and_path() {
        let a = auditor("acme\npath:zeta\n");
        assert!(a.scan("x.md", Some(b"a acmechart and acmed\n")).is_empty());
        assert!(!a.scan("templates/acme-notes.md", Some(b"ok\n")).is_empty());
        // `path:` is a substring match on the path only, so mom_zeta.md is caught
        assert!(!a.scan("templates/mom_zeta.md", Some(b"ok\n")).is_empty());
        assert!(a.scan("x.md", Some(b"zeta in content is not a path hit\n")).is_empty());
        // identifiers are not names: `acme_state` has an underscore next to the word
        assert!(a.scan("x.md", Some(b"let acme_state = 1;\n")).is_empty());
    }

    #[test]
    fn denylist_loaded_from_a_temp_file() {
        let mut f = tempfile::NamedTempFile::new().unwrap();
        writeln!(f, "# private\nsub:secretcodename").unwrap();
        let text = std::fs::read_to_string(f.path()).unwrap();
        let d = Denylist::parse(&text).unwrap();
        assert_eq!(d.len(), 1);
        let a = Auditor::new(d, vec![]);
        let hits = a.scan("notes.md", Some(b"the SecretCodeName project\n"));
        assert_eq!(rules(&hits), vec!["denylist term=1"]);
    }

    #[test]
    fn bad_denylist_line_errors_without_the_term() {
        let e = Denylist::parse("re:(unclosed\n").err().unwrap();
        assert!(e.contains("line 1") && !e.contains("unclosed"));
    }

    #[test]
    fn rule_scoped_skip_suppresses_only_that_rule() {
        let a = Auditor::new(
            Denylist::default(),
            parse_skip_list("# c\n.agent/scripts/harness_secrets.py blocked-filename\n"),
        );
        let p = ".agent/scripts/harness_secrets.py";
        // clean content: the blocked-filename finding is gone
        assert!(a.scan(p, Some(b"print('ok')\n")).is_empty());
        // another path with the same kind of name still fires
        assert_eq!(rules(&a.scan(".agent/scripts/other_secrets.py", Some(b"x\n"))), vec!["blocked-filename"]);
    }

    #[test]
    fn rule_scoped_skip_still_reports_content_and_denylist() {
        let a = Auditor::new(
            Denylist::parse("acme\n").unwrap(),
            parse_skip_list("tools/s_secrets.py blocked-filename\n"),
        );
        let f = a.scan("tools/s_secrets.py", Some(b"at /home/someuser\nacme here\n"));
        assert_eq!(rules(&f), vec!["home-path", "denylist term=1"]);
        assert!(!a.is_skipped("tools/s_secrets.py"));
    }

    #[test]
    fn path_only_skip_line_keeps_whole_path_meaning() {
        let a = Auditor::new(Denylist::parse("acme\n").unwrap(), parse_skip_list("tools/x_secrets.py\n"));
        assert!(a.is_skipped("tools/x_secrets.py"));
        assert!(a.scan("tools/x_secrets.py", Some(b"/home/someuser acme\n")).is_empty());
    }

    #[test]
    fn skip_list_and_binary_are_ignored() {
        let a = Auditor::new(
            Denylist::default(),
            parse_skip_list("# c\ntools/check.py\ndocs/workshop/\n"),
        );
        assert!(a.scan("tools/check.py", Some(b"/home/someuser\n")).is_empty());
        assert!(a.scan("docs/workshop/a.md", Some(b"/home/someuser\n")).is_empty());
        assert!(a.scan("img/a.png", Some(b"/home/someuser\n")).is_empty());
        assert!(!a.scan("other.md", Some(b"/home/someuser\n")).is_empty());
    }
}

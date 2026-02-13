use std::fs;
use std::path::Path;

pub fn detect_repo() -> Option<(String, String)> {
    let git_config_path = Path::new(".git/config");
    if !git_config_path.exists() {
        return None;
    }

    let contents = fs::read_to_string(git_config_path).ok()?;
    let mut in_origin = false;

    for line in contents.lines() {
        let trimmed = line.trim();
        if trimmed == "[remote \"origin\"]" {
            in_origin = true;
            continue;
        }
        if trimmed.starts_with('[') {
            in_origin = false;
            continue;
        }
        if in_origin && trimmed.starts_with("url = ") {
            let url = trimmed.strip_prefix("url = ")?;
            return parse_forgejo_url(url);
        }
    }

    None
}

fn parse_forgejo_url(url: &str) -> Option<(String, String)> {
    let path = if url.starts_with("ssh://") {
        // ssh://git@git.yackey.cloud/org/repo.git
        let parsed = url::Url::parse(url).ok()?;
        parsed.path().to_string()
    } else if url.contains("://") {
        // https://forgejo.yackey.cloud/org/repo.git
        let parsed = url::Url::parse(url).ok()?;
        parsed.path().to_string()
    } else if let Some((_host, path)) = url.split_once(':') {
        // git@git.yackey.cloud:org/repo.git
        format!("/{path}")
    } else {
        return None;
    };

    let path: &str = path.strip_prefix('/').unwrap_or(&path);
    let path: &str = path.strip_suffix(".git").unwrap_or(path);

    let (owner, repo): (&str, &str) = path.split_once('/')?;
    if owner.is_empty() || repo.is_empty() {
        return None;
    }

    Some((owner.to_string(), repo.to_string()))
}

pub fn parse_owner_repo(input: &str) -> Option<(String, String)> {
    let (owner, repo) = input.split_once('/')?;
    if owner.is_empty() || repo.is_empty() {
        return None;
    }
    Some((owner.to_string(), repo.to_string()))
}

pub fn resolve_owner_repo(arg: Option<&str>) -> Result<(String, String), String> {
    if let Some(input) = arg {
        parse_owner_repo(input)
            .ok_or_else(|| format!("Invalid owner/repo format: {input}"))
    } else {
        detect_repo()
            .ok_or_else(|| "Not in a git repository with a Forgejo remote. Specify owner/repo explicitly.".to_string())
    }
}

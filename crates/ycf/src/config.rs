use serde::{Deserialize, Serialize};
use std::fs;
use std::path::PathBuf;

#[derive(Debug, Serialize, Deserialize)]
pub struct Config {
    pub auth: AuthConfig,
    pub defaults: DefaultsConfig,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct AuthConfig {
    pub token: Option<String>,
}

#[derive(Debug, Serialize, Deserialize)]
pub struct DefaultsConfig {
    pub host: String,
    pub output: String,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            auth: AuthConfig { token: None },
            defaults: DefaultsConfig {
                host: "forgejo.yackey.cloud".to_string(),
                output: "text".to_string(),
            },
        }
    }
}

impl Config {
    fn config_path() -> PathBuf {
        let config_dir = dirs::config_dir()
            .unwrap_or_else(|| PathBuf::from("~/.config"))
            .join("ycf");
        config_dir.join("config.toml")
    }

    pub fn load() -> Result<Config, Box<dyn std::error::Error>> {
        let path = Self::config_path();
        if !path.exists() {
            return Ok(Config::default());
        }
        let contents = fs::read_to_string(&path)?;
        let config: Config = toml::from_str(&contents)?;
        Ok(config)
    }

    pub fn save(&self) -> Result<(), Box<dyn std::error::Error>> {
        let path = Self::config_path();
        if let Some(parent) = path.parent() {
            fs::create_dir_all(parent)?;
        }
        let contents = toml::to_string_pretty(self)?;
        fs::write(&path, contents)?;
        Ok(())
    }

    pub fn token(&self) -> Option<String> {
        if let Ok(token) = std::env::var("YCF_TOKEN") {
            if !token.is_empty() {
                return Some(token);
            }
        }
        self.auth.token.clone()
    }

    pub fn base_url(&self) -> String {
        format!("https://{}/api/v1", self.defaults.host)
    }
}

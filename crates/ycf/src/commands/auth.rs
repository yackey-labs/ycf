use clap::Subcommand;

use crate::config::Config;
use ycf_client::ForgejoClient;

#[derive(Subcommand)]
pub enum AuthCommand {
    /// Log in to Forgejo (stores token in config)
    Login {
        /// API token (prompted if not provided)
        #[arg(long)]
        token: Option<String>,
    },
    /// Show current authentication status
    Status,
}

pub async fn execute(
    cmd: AuthCommand,
    config: &mut Config,
) -> Result<(), Box<dyn std::error::Error>> {
    match cmd {
        AuthCommand::Login { token } => {
            let token = match token {
                Some(t) => t,
                None => {
                    let input: String = dialoguer::Password::new()
                        .with_prompt("Enter your Forgejo API token")
                        .interact()?;
                    input
                }
            };

            // Verify the token works
            let client = ForgejoClient::new(config.base_url(), &token);
            let user = client.get("/user").await?;
            let username = user
                .get("login")
                .and_then(|v| v.as_str())
                .unwrap_or("unknown");

            config.auth.token = Some(token);
            config.save()?;

            println!("Logged in as {username} on {}", config.defaults.host);
            Ok(())
        }
        AuthCommand::Status => {
            let host = &config.defaults.host;
            match config.token() {
                Some(token) => {
                    let masked = if token.len() > 4 {
                        format!("{}...", &token[..4])
                    } else {
                        "****".to_string()
                    };
                    println!("Host:  {host}");
                    println!("Token: {masked}");
                    println!("Status: authenticated");
                }
                None => {
                    println!("Host:  {host}");
                    println!("Token: not set");
                    println!("Status: not authenticated");
                }
            }
            Ok(())
        }
    }
}

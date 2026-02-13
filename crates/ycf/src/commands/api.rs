use clap::Args;
use reqwest::Method;
use std::str::FromStr;

use crate::output::print_json;
use ycf_client::ForgejoClient;

#[derive(Args)]
pub struct ApiCommand {
    /// HTTP method (GET, POST, PUT, PATCH, DELETE)
    method: String,
    /// API path (e.g., /repos/owner/repo)
    path: String,
    /// Request body as JSON string
    #[arg(long)]
    data: Option<String>,
}

pub async fn execute(
    cmd: ApiCommand,
    client: &ForgejoClient,
) -> Result<(), Box<dyn std::error::Error>> {
    let method = Method::from_str(&cmd.method.to_uppercase())
        .map_err(|e| format!("Invalid HTTP method '{}': {e}", cmd.method))?;

    let body = match cmd.data {
        Some(data) => Some(serde_json::from_str(&data)?),
        None => None,
    };

    let result = client.request(method, &cmd.path, body).await?;
    print_json(&result);

    Ok(())
}

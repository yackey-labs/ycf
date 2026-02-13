mod commands;
mod config;
mod output;
mod repo_context;

use clap::{Parser, Subcommand};

use commands::{
    activitypub::ActivitypubCommand, admin::AdminCommand, api::ApiCommand, auth::AuthCommand,
    issue::IssueCommand, misc::MiscCommand, notification::NotificationCommand,
    organization::OrganizationCommand, package::PackageCommand, repository::RepositoryCommand,
    settings::SettingsCommand, user::UserCommand,
};
use config::Config;
use ycf_client::ForgejoClient;

#[derive(Parser)]
#[command(name = "ycf", about = "Yackey Cloud Forgejo CLI", version)]
struct Cli {
    /// Forgejo host (overrides config)
    #[arg(long, global = true)]
    host: Option<String>,

    /// Output as JSON
    #[arg(long, global = true)]
    json: bool,

    /// Suppress output
    #[arg(long, global = true)]
    quiet: bool,

    #[command(subcommand)]
    command: Commands,
}

#[derive(Subcommand)]
enum Commands {
    /// Manage authentication
    #[command(subcommand)]
    Auth(AuthCommand),
    /// Make raw API requests
    Api(ApiCommand),
    /// Repository operations
    #[command(subcommand)]
    Repo(RepositoryCommand),
    /// Issue operations
    #[command(subcommand)]
    Issue(IssueCommand),
    /// User operations
    #[command(subcommand)]
    User(UserCommand),
    /// Organization operations
    #[command(subcommand)]
    Org(OrganizationCommand),
    /// Admin operations
    #[command(subcommand)]
    Admin(AdminCommand),
    /// Notification operations
    #[command(subcommand)]
    Notification(NotificationCommand),
    /// Package operations
    #[command(subcommand)]
    Package(PackageCommand),
    /// ActivityPub operations
    #[command(subcommand)]
    Activitypub(ActivitypubCommand),
    /// Miscellaneous operations
    #[command(subcommand)]
    Misc(MiscCommand),
    /// Instance settings
    #[command(subcommand)]
    Settings(SettingsCommand),
}

#[tokio::main]
async fn main() {
    if let Err(e) = run().await {
        eprintln!("Error: {e}");
        std::process::exit(1);
    }
}

async fn run() -> Result<(), Box<dyn std::error::Error>> {
    let cli = Cli::parse();
    let mut config = Config::load()?;

    if let Some(host) = &cli.host {
        config.defaults.host = host.clone();
    }

    // Auth doesn't need a token
    if let Commands::Auth(cmd) = cli.command {
        commands::auth::execute(cmd, &mut config).await?;
        return Ok(());
    }

    // All other commands need authentication
    let token = config.token().ok_or(
        "Not authenticated. Run `ycf auth login` or set YCF_TOKEN environment variable.",
    )?;
    let client = ForgejoClient::new(config.base_url(), token);

    match cli.command {
        Commands::Auth(_) => unreachable!(),
        Commands::Api(cmd) => commands::api::execute(cmd, &client).await?,
        Commands::Repo(cmd) => cmd.execute(&client).await?,
        Commands::Issue(cmd) => cmd.execute(&client).await?,
        Commands::User(cmd) => cmd.execute(&client).await?,
        Commands::Org(cmd) => cmd.execute(&client).await?,
        Commands::Admin(cmd) => cmd.execute(&client).await?,
        Commands::Notification(cmd) => cmd.execute(&client).await?,
        Commands::Package(cmd) => cmd.execute(&client).await?,
        Commands::Activitypub(cmd) => cmd.execute(&client).await?,
        Commands::Misc(cmd) => cmd.execute(&client).await?,
        Commands::Settings(cmd) => cmd.execute(&client).await?,
    }

    Ok(())
}

#!/usr/bin/env python3
"""
Code generator for ycf CLI.
Reads swagger.v1.json and generates Rust source files:
  - crates/ycf-client/src/models/types.rs  (all struct definitions)
  - crates/ycf-client/src/models/mod.rs
  - crates/ycf-client/src/api/<tag>.rs      (API method impls)
  - crates/ycf-client/src/api/mod.rs
  - crates/ycf/src/commands/<tag>.rs         (CLI command modules)
  - crates/ycf/src/commands/mod.rs
"""

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "swagger.v1.json"
CLIENT_SRC = ROOT / "crates" / "ycf-client" / "src"
CLI_SRC = ROOT / "crates" / "ycf" / "src"

MODELS_DIR = CLIENT_SRC / "models"
API_DIR = CLIENT_SRC / "api"
COMMANDS_DIR = CLI_SRC / "commands"

# ---------------------------------------------------------------------------
# Tag mappings
# ---------------------------------------------------------------------------
TAG_TO_MODULE = {
    "repository": "repository",
    "issue": "issue",
    "user": "user",
    "organization": "organization",
    "admin": "admin",
    "notification": "notification",
    "package": "package",
    "activitypub": "activitypub",
    "miscellaneous": "misc",
    "settings": "settings",
}

TAG_TO_CLI_NAME = {
    "repository": "repo",
    "issue": "issue",
    "user": "user",
    "organization": "org",
    "admin": "admin",
    "notification": "notification",
    "package": "package",
    "activitypub": "activitypub",
    "miscellaneous": "misc",
    "settings": "settings",
}

RUST_KEYWORDS = {
    "type", "ref", "self", "Self", "move", "box", "match", "mod", "in",
    "where", "async", "await", "fn", "use", "pub", "struct", "enum",
    "trait", "impl", "for", "loop", "while", "if", "else", "return",
    "break", "continue", "let", "const", "static", "extern", "crate",
    "super", "as", "abstract", "become", "do", "final", "macro",
    "override", "priv", "typeof", "unsized", "virtual", "yield", "true",
    "false", "mut", "dyn",
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def to_snake_case(name: str) -> str:
    """Convert camelCase/PascalCase to snake_case."""
    # Insert underscore before uppercase letters that follow lowercase/digits
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', name)
    # Insert underscore between consecutive uppercase followed by lowercase
    s = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', s)
    # Replace dashes/spaces with underscores
    s = s.replace('-', '_').replace(' ', '_')
    return s.lower()


def to_kebab_case(name: str) -> str:
    """Convert snake_case to kebab-case."""
    return to_snake_case(name).replace('_', '-')


def to_pascal_case(name: str) -> str:
    """Convert a name to PascalCase."""
    parts = to_snake_case(name).split('_')
    return ''.join(p.capitalize() for p in parts if p)


def safe_rust_field(name: str) -> tuple[str, str | None]:
    """
    Return (rust_field_name, serde_rename_or_None).
    If the field name is a Rust keyword, we rename it and add serde(rename).
    If the field has non-ident chars (like dashes), we convert and add rename.
    """
    snake = to_snake_case(name)
    # Make sure it's a valid Rust ident
    if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', snake):
        snake = re.sub(r'[^a-zA-Z0-9_]', '_', snake)
        if snake[0].isdigit():
            snake = '_' + snake

    if snake in RUST_KEYWORDS:
        return (f"{snake}_", name)
    elif snake != name:
        return (snake, name)
    else:
        return (snake, None)


def ref_to_type(ref: str) -> str:
    """Extract type name from $ref string."""
    return ref.split('/')[-1]


def resolve_type(schema: dict, spec: dict) -> str:
    """Resolve a JSON schema to a Rust type string."""
    if '$ref' in schema:
        type_name = ref_to_type(schema['$ref'])
        # Check if this is a ref-only definition (alias)
        defn = spec.get('definitions', {}).get(type_name, {})
        if '$ref' in defn and 'properties' not in defn:
            return ref_to_type(defn['$ref'])
        return type_name

    typ = schema.get('type', '')
    fmt = schema.get('format', '')

    if typ == 'string':
        return 'String'
    elif typ == 'integer':
        return 'i64'
    elif typ == 'boolean':
        return 'bool'
    elif typ == 'number':
        return 'f64'
    elif typ == 'array':
        items = schema.get('items', {})
        inner = resolve_type(items, spec)
        return f'Vec<{inner}>'
    elif typ == 'object':
        additional = schema.get('additionalProperties')
        if additional:
            if isinstance(additional, dict) and additional:
                val_type = resolve_type(additional, spec)
            else:
                val_type = 'serde_json::Value'
            return f'std::collections::HashMap<String, {val_type}>'
        if schema.get('properties'):
            # Inline object — treat as Value
            return 'serde_json::Value'
        return 'serde_json::Value'
    elif typ == 'file':
        return 'String'
    else:
        return 'serde_json::Value'


# ---------------------------------------------------------------------------
# Generate models/types.rs
# ---------------------------------------------------------------------------

def generate_models(spec: dict) -> str:
    """Generate all struct definitions from the swagger definitions."""
    lines = [
        "// Auto-generated by codegen/generate.py — do not edit manually",
        "",
        "#![allow(non_snake_case, unused)]",
        "",
        "use serde::{Deserialize, Serialize};",
        "",
    ]

    definitions = spec.get('definitions', {})
    # Sort for deterministic output
    for name in sorted(definitions.keys()):
        defn = definitions[name]

        # Skip ref-only aliases (they just point to another definition)
        if '$ref' in defn and 'properties' not in defn:
            target = ref_to_type(defn['$ref'])
            lines.append(f"pub type {name} = {target};")
            lines.append("")
            continue

        # Handle primitive type aliases (e.g., "type": "string" with no properties)
        defn_type = defn.get('type', '')
        if defn_type in ('string', 'integer', 'number', 'boolean') and 'properties' not in defn:
            rust_type = {'string': 'String', 'integer': 'i64', 'number': 'f64', 'boolean': 'bool'}[defn_type]
            lines.append(f"pub type {name} = {rust_type};")
            lines.append("")
            continue

        # Handle array type aliases (e.g., QuotaGroupList = Vec<QuotaGroup>)
        if defn_type == 'array' and 'properties' not in defn:
            items = defn.get('items', {})
            inner = resolve_type(items, spec)
            lines.append(f"pub type {name} = Vec<{inner}>;")
            lines.append("")
            continue

        description = defn.get('description', '').strip()
        if description:
            for desc_line in description.split('\n'):
                lines.append(f"/// {desc_line.strip()}")

        lines.append("#[derive(Debug, Clone, Serialize, Deserialize, Default)]")
        lines.append(f"pub struct {name} {{")

        properties = defn.get('properties', {})
        required = set(defn.get('required', []))

        for prop_name in sorted(properties.keys()):
            prop = properties[prop_name]
            rust_type = resolve_type(prop, spec)
            is_required = prop_name in required

            # Detect self-referential fields → Box
            is_self_ref = False
            if '$ref' in prop and ref_to_type(prop['$ref']) == name:
                is_self_ref = True
            if (prop.get('type') == 'array' and '$ref' in prop.get('items', {})
                    and ref_to_type(prop['items']['$ref']) == name):
                is_self_ref = True

            field_name, rename = safe_rust_field(prop_name)

            # Field doc
            prop_desc = prop.get('description', '').strip()
            if prop_desc:
                for desc_line in prop_desc.split('\n'):
                    lines.append(f"    /// {desc_line.strip()}")

            # Serde attributes
            attrs = []
            if rename is not None:
                attrs.append(f'rename = "{rename}"')
            if not is_required:
                attrs.append('skip_serializing_if = "Option::is_none"')

            if attrs:
                lines.append(f"    #[serde({', '.join(attrs)})]")

            # Wrap in Box if self-referential
            if is_self_ref:
                if is_required:
                    lines.append(f"    pub {field_name}: Box<{rust_type}>,")
                else:
                    lines.append(f"    pub {field_name}: Option<Box<{rust_type}>>,")
            elif is_required:
                lines.append(f"    pub {field_name}: {rust_type},")
            else:
                lines.append(f"    pub {field_name}: Option<{rust_type}>,")

        lines.append("}")
        lines.append("")

    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Gather operations grouped by tag
# ---------------------------------------------------------------------------

def gather_operations(spec: dict) -> dict[str, list[dict]]:
    """Parse all operations from paths, grouped by first tag."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    seen_ids: dict[str, int] = {}

    for path, methods in spec.get('paths', {}).items():
        for method in ('get', 'post', 'put', 'delete', 'patch', 'head', 'options'):
            if method not in methods:
                continue
            info = methods[method]
            tags = info.get('tags', ['miscellaneous'])
            tag = tags[0]
            op_id = info.get('operationId', '')
            if not op_id:
                continue

            # Deduplicate
            snake_id = to_snake_case(op_id)
            if snake_id in seen_ids:
                seen_ids[snake_id] += 1
                snake_id = f"{snake_id}_{seen_ids[snake_id]}"
            else:
                seen_ids[snake_id] = 0

            params = info.get('parameters', [])
            path_params = [p for p in params if p.get('in') == 'path']
            query_params = [p for p in params if p.get('in') == 'query']
            body_params = [p for p in params if p.get('in') == 'body']

            # Determine response type hint
            responses = info.get('responses', {})
            success_schema = None
            for code in ('200', '201'):
                if code in responses:
                    resp = responses[code]
                    if 'schema' in resp:
                        success_schema = resp['schema']
                        break
                    elif '$ref' in resp:
                        ref_name = ref_to_type(resp['$ref'])
                        resp_def = spec.get('responses', {}).get(ref_name, {})
                        if 'schema' in resp_def:
                            success_schema = resp_def['schema']
                            break

            grouped[tag].append({
                'path': path,
                'method': method,
                'op_id': op_id,
                'snake_id': snake_id,
                'summary': info.get('summary', ''),
                'path_params': path_params,
                'query_params': query_params,
                'body_params': body_params,
                'success_schema': success_schema,
                'tag': tag,
            })

    return grouped


# ---------------------------------------------------------------------------
# Generate API method files
# ---------------------------------------------------------------------------

def param_rust_type(param: dict, spec: dict) -> str:
    """Determine Rust type for a parameter."""
    if 'schema' in param:
        return resolve_type(param['schema'], spec)
    typ = param.get('type', 'string')
    fmt = param.get('format', '')
    if typ == 'integer':
        return 'i64'
    elif typ == 'boolean':
        return 'bool'
    elif typ == 'number':
        return 'f64'
    elif typ == 'array':
        items = param.get('items', {})
        inner = resolve_type(items, spec)
        return f'Vec<{inner}>'
    else:
        return 'String'


def generate_api_file(tag: str, operations: list[dict], spec: dict) -> str:
    """Generate an API method file for a given tag."""
    lines = [
        "// Auto-generated by codegen/generate.py — do not edit manually",
        "",
        "#![allow(unused)]",
        "",
        "use crate::ForgejoClient;",
        "use crate::error::ClientError;",
        "",
        "impl ForgejoClient {",
    ]

    for op in operations:
        summary = op['summary'].replace('"', '\\"')
        lines.append(f"    /// {summary}")

        # Build method signature
        sig_params = ["&self"]

        # Path params
        for pp in op['path_params']:
            pname = to_snake_case(pp['name'])
            if pname in RUST_KEYWORDS:
                pname = f"{pname}_"
            ptype = param_rust_type(pp, spec)
            if ptype == 'i64':
                sig_params.append(f"{pname}: i64")
            else:
                sig_params.append(f"{pname}: &str")

        # Query params (all optional)
        for qp in op['query_params']:
            qname = to_snake_case(qp['name'])
            if qname in RUST_KEYWORDS:
                qname = f"{qname}_"
            qtype = param_rust_type(qp, spec)
            sig_params.append(f"{qname}: Option<{qtype}>")

        # Body param
        has_body = len(op['body_params']) > 0
        if has_body:
            sig_params.append("body: Option<serde_json::Value>")

        sig = ", ".join(sig_params)
        lines.append(f"    pub async fn {op['snake_id']}({sig}) -> Result<serde_json::Value, ClientError> {{")

        # Build path string with format! if there are path params
        raw_path = op['path']
        # Use _url_path to avoid collisions with query params named "path"
        if op['path_params']:
            fmt_path = raw_path
            fmt_args = []
            for pp in op['path_params']:
                placeholder = '{' + pp['name'] + '}'
                pname = to_snake_case(pp['name'])
                if pname in RUST_KEYWORDS:
                    pname = f"{pname}_"
                fmt_path = fmt_path.replace(placeholder, '{}')
                fmt_args.append(pname)
            args_str = ", ".join(fmt_args)
            lines.append(f'        let _url_path = format!("{fmt_path}", {args_str});')
        else:
            lines.append(f'        let _url_path = "{raw_path}".to_string();')

        # Build query string
        if op['query_params']:
            lines.append("        let mut query_parts: Vec<String> = Vec::new();")
            for qp in op['query_params']:
                qname = to_snake_case(qp['name'])
                if qname in RUST_KEYWORDS:
                    qname = f"{qname}_"
                orig_name = qp['name']
                qtype = param_rust_type(qp, spec)
                lines.append(f'        if let Some(v) = {qname} {{')
                if qtype.startswith('Vec<'):
                    lines.append(f'            let v_str: Vec<String> = v.iter().map(|x| x.to_string()).collect();')
                    lines.append(f'            query_parts.push(format!("{orig_name}={{}}", v_str.join(",")));')
                else:
                    lines.append(f'            query_parts.push(format!("{orig_name}={{}}", v));')
                lines.append(f'        }}')
            lines.append('        let query = if query_parts.is_empty() { String::new() } else { format!("?{}", query_parts.join("&")) };')
            path_expr = 'format!("{}{}", _url_path, query)'
        else:
            path_expr = '_url_path'

        # HTTP method call
        method = op['method'].upper()
        rust_method = op['method'].lower()
        if has_body:
            if rust_method == 'delete':
                lines.append(f"        self.delete_with_body(&{path_expr}, body).await")
            else:
                lines.append(f"        self.{rust_method}(&{path_expr}, body).await")
        else:
            if rust_method in ('get', 'delete', 'head'):
                lines.append(f"        self.{rust_method}(&{path_expr}).await")
            else:
                lines.append(f"        self.{rust_method}(&{path_expr}, None).await")

        lines.append("    }")
        lines.append("")

    lines.append("}")
    lines.append("")

    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Generate CLI command files
# ---------------------------------------------------------------------------

def strip_tag_prefix(op_id: str, tag: str) -> str:
    """
    Strip the tag prefix from an operationId.
    e.g., repoListBranches with tag=repository → ListBranches
          adminSearchEmails with tag=admin → SearchEmails
    """
    # Common prefixes for each tag
    prefixes = {
        'repository': 'repo',
        'issue': 'issue',
        'user': 'user',
        'organization': 'org',
        'admin': 'admin',
        'notification': 'notify',
        'package': 'package',
        'activitypub': 'activitypub',
        'miscellaneous': '',
        'settings': 'settings',
    }
    prefix = prefixes.get(tag, tag)
    if prefix and op_id.lower().startswith(prefix.lower()):
        stripped = op_id[len(prefix):]
        # Don't return empty
        if stripped:
            # Make sure first char is uppercase for PascalCase
            return stripped[0].upper() + stripped[1:] if stripped else op_id
    return op_id


def generate_command_file(tag: str, operations: list[dict], spec: dict) -> str:
    """Generate a CLI command file for a given tag."""
    module_name = TAG_TO_MODULE[tag]
    enum_name = to_pascal_case(module_name) + "Command"
    cli_name = TAG_TO_CLI_NAME[tag]

    lines = [
        "// Auto-generated by codegen/generate.py — do not edit manually",
        "",
        "#![allow(unused)]",
        "",
        "use clap::{Args, Subcommand};",
        "use ycf_client::ForgejoClient;",
        "",
        "#[derive(Subcommand)]",
        f"pub enum {enum_name} {{",
    ]

    # Collect variant info for the match block
    variants = []

    for op in operations:
        summary = op['summary'].replace('"', '\\"')
        stripped = strip_tag_prefix(op['op_id'], tag)
        variant_name = to_pascal_case(stripped)
        cmd_name = to_kebab_case(stripped)
        args_struct = f"{variant_name}Args"

        # Avoid duplicate variant names
        existing_variants = [v['variant_name'] for v in variants]
        if variant_name in existing_variants:
            variant_name = to_pascal_case(op['op_id'])
            cmd_name = to_kebab_case(op['op_id'])
            args_struct = f"{variant_name}Args"

        lines.append(f"    /// {summary}")
        lines.append(f'    #[command(name = "{cmd_name}")]')
        lines.append(f"    {variant_name}({args_struct}),")

        variants.append({
            'op': op,
            'variant_name': variant_name,
            'args_struct': args_struct,
            'cmd_name': cmd_name,
        })

    lines.append("}")
    lines.append("")

    # Generate Args structs
    for v in variants:
        op = v['op']
        lines.append("#[derive(Args)]")
        lines.append(f"pub struct {v['args_struct']} {{")

        # Check if this op has owner+repo path params
        path_param_names = [p['name'] for p in op['path_params']]
        has_owner_repo = 'owner' in path_param_names and 'repo' in path_param_names

        if has_owner_repo:
            lines.append("    /// Repository (owner/repo)")
            lines.append("    pub repo: Option<String>,")

        # Other path params (not owner/repo if combined)
        for pp in op['path_params']:
            if has_owner_repo and pp['name'] in ('owner', 'repo'):
                continue
            pname = to_snake_case(pp['name'])
            if pname in RUST_KEYWORDS:
                pname = f"{pname}_"
            ptype = param_rust_type(pp, spec)
            desc = pp.get('description', pp['name']).replace('"', '\\"')
            lines.append(f"    /// {desc}")
            if ptype == 'i64':
                lines.append(f"    pub {pname}: i64,")
            else:
                lines.append(f"    pub {pname}: String,")

        # Query params as optional args
        for qp in op['query_params']:
            qname = to_snake_case(qp['name'])
            if qname in RUST_KEYWORDS:
                qname = f"{qname}_"
            qtype = param_rust_type(qp, spec)
            desc = qp.get('description', qp['name']).replace('"', '\\"')
            lines.append(f"    /// {desc}")
            if qname in ('page', 'limit'):
                default = "1" if qname == "page" else "20"
                if qtype == 'i64':
                    lines.append(f'    #[arg(long, default_value = "{default}")]')
                    lines.append(f"    pub {qname}: i64,")
                else:
                    lines.append(f"    #[arg(long)]")
                    lines.append(f"    pub {qname}: Option<{qtype}>,")
            else:
                lines.append(f"    #[arg(long)]")
                if qtype == 'i64':
                    lines.append(f"    pub {qname}: Option<i64>,")
                elif qtype == 'bool':
                    lines.append(f"    pub {qname}: bool,")
                else:
                    lines.append(f"    pub {qname}: Option<String>,")

        # Body param → accept json string
        if op['body_params']:
            lines.append("    /// Request body as JSON string")
            lines.append("    #[arg(long)]")
            lines.append("    pub body: Option<String>,")

        # JSON output flag
        lines.append("    /// Output as JSON")
        lines.append("    #[arg(long)]")
        lines.append("    pub json: bool,")

        lines.append("}")
        lines.append("")

    # Generate execute impl
    lines.append(f"impl {enum_name} {{")
    lines.append(f"    pub async fn execute(self, client: &ForgejoClient) -> Result<(), Box<dyn std::error::Error>> {{")
    lines.append("        match self {")

    for v in variants:
        op = v['op']
        lines.append(f"            Self::{v['variant_name']}(args) => {{")

        # Build the client call arguments
        call_args = []
        path_param_names = [p['name'] for p in op['path_params']]
        has_owner_repo = 'owner' in path_param_names and 'repo' in path_param_names

        if has_owner_repo:
            lines.append('                let (owner, repo_name) = crate::commands::parse_repo_arg(args.repo.as_deref())?;')

        for pp in op['path_params']:
            pname = to_snake_case(pp['name'])
            if pname in RUST_KEYWORDS:
                pname = f"{pname}_"
            ptype = param_rust_type(pp, spec)
            if has_owner_repo and pp['name'] == 'owner':
                call_args.append("owner")
                continue
            if has_owner_repo and pp['name'] == 'repo':
                call_args.append("repo_name")
                continue
            if ptype == 'i64':
                call_args.append(f"args.{pname}")
            else:
                call_args.append(f"&args.{pname}")

        for qp in op['query_params']:
            qname = to_snake_case(qp['name'])
            if qname in RUST_KEYWORDS:
                qname = f"{qname}_"
            qtype = param_rust_type(qp, spec)
            if qname in ('page', 'limit'):
                if qtype == 'i64':
                    call_args.append(f"Some(args.{qname})")
                else:
                    call_args.append(f"args.{qname}.clone()")
            elif qtype == 'bool':
                call_args.append(f"Some(args.{qname})")
            elif qtype == 'Vec<i64>':
                call_args.append(f"args.{qname}.as_ref().map(|s| s.split(',').filter_map(|x| x.trim().parse().ok()).collect())")
            elif qtype.startswith('Vec<'):
                call_args.append(f"args.{qname}.as_ref().map(|s| s.split(',').map(|x| x.trim().to_string()).collect())")
            else:
                call_args.append(f"args.{qname}.clone()")

        if op['body_params']:
            lines.append('                let body = args.body.map(|b| serde_json::from_str(&b)).transpose()?;')
            call_args.append("body")

        args_str = ", ".join(call_args)
        lines.append(f"                let result = client.{op['snake_id']}({args_str}).await?;")
        lines.append("                println!(\"{}\", serde_json::to_string_pretty(&result)?);")
        lines.append("                Ok(())")
        lines.append("            }")

    lines.append("        }")
    lines.append("    }")
    lines.append("}")
    lines.append("")

    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Write files
# ---------------------------------------------------------------------------

def write_file(path: Path, content: str):
    """Write content to file, creating parent dirs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    print(f"  wrote {path.relative_to(ROOT)}")


def main():
    print("Loading swagger spec...")
    with open(SPEC) as f:
        spec = json.load(f)

    # ---- Models ----
    print("Generating models...")
    models_content = generate_models(spec)
    write_file(MODELS_DIR / "types.rs", models_content)
    write_file(MODELS_DIR / "mod.rs", "pub mod types;\npub use types::*;\n")

    # ---- API methods ----
    print("Generating API methods...")
    operations = gather_operations(spec)
    api_modules = []

    for tag in sorted(operations.keys()):
        module = TAG_TO_MODULE.get(tag)
        if module is None:
            print(f"  WARNING: unknown tag '{tag}', skipping")
            continue
        api_content = generate_api_file(tag, operations[tag], spec)
        write_file(API_DIR / f"{module}.rs", api_content)
        api_modules.append(module)

    api_mod = "// Auto-generated by codegen/generate.py — do not edit manually\n\n"
    for m in sorted(api_modules):
        api_mod += f"pub mod {m};\n"
    write_file(API_DIR / "mod.rs", api_mod)

    # ---- CLI commands ----
    print("Generating CLI commands...")
    cmd_modules = []

    for tag in sorted(operations.keys()):
        module = TAG_TO_MODULE.get(tag)
        if module is None:
            continue
        cmd_content = generate_command_file(tag, operations[tag], spec)
        write_file(COMMANDS_DIR / f"{module}.rs", cmd_content)
        cmd_modules.append(module)

    # commands/mod.rs includes hand-written modules too
    cmd_mod_lines = [
        "// Auto-generated by codegen/generate.py — do not edit manually",
        "// Hand-written modules (auth, api) are included alongside generated ones.",
        "",
        "pub mod auth;",
        "pub mod api;",
    ]
    for m in sorted(cmd_modules):
        cmd_mod_lines.append(f"pub mod {m};")

    # Helper for parsing owner/repo
    cmd_mod_lines.extend([
        "",
        "/// Parse an optional owner/repo string, falling back to git remote.",
        "pub fn parse_repo_arg(repo: Option<&str>) -> Result<(&str, &str), Box<dyn std::error::Error>> {",
        '    let repo = repo.ok_or("Repository argument required (owner/repo)")?;',
        '    let parts: Vec<&str> = repo.splitn(2, \'/\').collect();',
        '    if parts.len() != 2 {',
        '        return Err("Repository must be in owner/repo format".into());',
        '    }',
        '    Ok((parts[0], parts[1]))',
        "}",
        "",
    ])
    write_file(COMMANDS_DIR / "mod.rs", '\n'.join(cmd_mod_lines) + '\n')

    print(f"\nDone! Generated {len(spec.get('definitions', {}))} models, "
          f"{sum(len(ops) for ops in operations.values())} API methods, "
          f"{len(cmd_modules)} command modules.")


if __name__ == "__main__":
    main()

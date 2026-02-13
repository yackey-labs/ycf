use serde_json::Value;
use tabled::{Table, settings::Style};

#[derive(Debug, Clone, Copy)]
pub enum OutputFormat {
    Text,
    Json,
    Quiet,
}

pub fn print_json(value: &Value) {
    println!("{}", serde_json::to_string_pretty(value).unwrap_or_default());
}

pub fn print_value(value: &Value, json: bool) {
    if json {
        print_json(value);
    } else if let Some(obj) = value.as_object() {
        let headers: Vec<&str> = obj.keys().map(|k| k.as_str()).collect();
        let row: Vec<String> = obj
            .values()
            .map(|v| match v {
                Value::String(s) => s.clone(),
                Value::Null => String::new(),
                other => other.to_string(),
            })
            .collect();
        print_table(&headers, vec![row]);
    } else {
        print_json(value);
    }
}

pub fn print_table(headers: &[&str], rows: Vec<Vec<String>>) {
    let mut builder = tabled::builder::Builder::default();
    builder.push_record(headers.iter().map(|h| h.to_string()));
    for row in rows {
        builder.push_record(row);
    }
    let mut table = builder.build();
    table.with(Style::modern());
    println!("{table}");
}

pub fn print_list(value: &Value, json: bool, columns: &[&str]) {
    if json {
        print_json(value);
        return;
    }

    if let Some(arr) = value.as_array() {
        let rows: Vec<Vec<String>> = arr
            .iter()
            .map(|item| {
                columns
                    .iter()
                    .map(|col| match item.get(*col) {
                        Some(Value::String(s)) => s.clone(),
                        Some(Value::Null) | None => String::new(),
                        Some(other) => other.to_string(),
                    })
                    .collect()
            })
            .collect();
        print_table(columns, rows);
    } else {
        print_json(value);
    }
}

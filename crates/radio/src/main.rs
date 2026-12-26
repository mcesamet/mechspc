use axum::{
    Json, Router,
    http::StatusCode,
    routing::{get, post},
};
use mechspc_core::radio::{Budget, Scenario};
use serde_json::{Value, json};

const SOLVER: &str = "free-space-3";

fn equation_trace() -> &'static Value {
    static TRACE: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    TRACE.get_or_init(|| {
        let register: Value =
            serde_json::from_str(include_str!("../../../services/api/equations.json"))
                .expect("invalid equation register");
        let mut fields = json!({});
        for item in register["equations"].as_array().unwrap() {
            if item["solver"] == SOLVER {
                let field = item["output"]["field"].as_str().unwrap();
                fields[field] = json!({"id": item["id"], "version": item["version"]});
            }
        }
        json!({"revision": register["revision"], "fields": fields})
    })
}

async fn solve(Json(s): Json<Scenario>) -> Result<Json<Value>, (StatusCode, Json<Value>)> {
    let b: Budget = s.evaluate().map_err(|detail| {
        (
            StatusCode::UNPROCESSABLE_ENTITY,
            Json(json!({"error":detail})),
        )
    })?;
    let curve: Vec<_> = (0..=60)
        .map(|i| {
            let scale = 2f64.powf((i as f64 - 30.) / 15.);
            json!({"range_km":s.range_km*scale,"margin_db":b.margin_db-20.*scale.log10()})
        })
        .collect();
    Ok(Json(
        json!({"solver":SOLVER,"equation_register":equation_trace(),"scenario":s,"budget":b,"curve":curve}),
    ))
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let router = Router::new()
        .route("/api/radio", post(solve))
        .route("/api/radio/health", get(|| async { "ready" }));
    let address = std::env::var("BIND").unwrap_or_else(|_| "127.0.0.1:9010".into());
    axum::serve(tokio::net::TcpListener::bind(address).await?, router).await
}

#[test]
fn register_covers_radio_vectors() {
    let trace = equation_trace();
    assert_eq!(trace["fields"].as_object().unwrap().len(), 12);
    assert_eq!(trace["fields"]["doppler_hz"]["id"], "physics.shift");
    assert_eq!(trace["revision"].as_str().unwrap().len(), 64);
}

use axum::{
    Json, Router,
    http::StatusCode,
    routing::{get, post},
};
use mechspc_core::radio::{Budget, Scenario};
use serde_json::{Value, json};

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
        json!({"solver":"free-space-2","scenario":s,"budget":b,"curve":curve}),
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

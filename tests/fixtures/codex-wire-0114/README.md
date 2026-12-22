# Exact upstream schema inputs

The JSON files are exact Git blobs from openai/codex tag rust-v0.114.0. PINS.json names each original public file, Git object ID and byte length. They are retained as development fixtures under the upstream Apache-2.0 license; the production decoder has no JSON-schema runtime dependency and implements only a closed subset. Upstream repository: https://github.com/openai/codex/tree/rust-v0.114.0/codex-rs/app-server-protocol/schema/json.

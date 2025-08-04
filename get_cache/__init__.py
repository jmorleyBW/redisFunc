import json
import redis
import os
import azure.functions as func
import logging

def main(req: func.HttpRequest) -> func.HttpResponse:
    try:
        # Log incoming request
        logging.info("📥 Received request to /api/get-cache")

        # Get Redis env vars
        redis_host = os.getenv("REDIS_HOST")
        redis_port = os.getenv("REDIS_PORT")
        redis_key = os.getenv("REDIS_KEY")

        if not all([redis_host, redis_port, redis_key]):
            logging.error("❌ Missing one or more Redis environment variables.")
            return func.HttpResponse(
                json.dumps({"error": "Missing Redis environment variables"}),
                status_code=500,
                mimetype="application/json"
            )

        # Compose Redis URL
        redis_url = f"rediss://:{redis_key}@{redis_host}:{redis_port}"
        logging.info(f"🔗 Connecting to Redis at {redis_url}")

        r = redis.from_url(redis_url)

        # Attempt to get the data
        logging.info("📦 Reading data from Redis key: ProductInfo")
        raw_data = r.hgetall("ProductInfo")
        logging.info(f"✅ Retrieved {len(raw_data)} records from Redis.")

        # Try decoding Redis keys and values
        product_data = {}
        for k, v in raw_data.items():
            try:
                decoded_key = int(k.decode("utf-8"))
                decoded_value = json.loads(v)
                product_data[decoded_key] = decoded_value
            except Exception as decode_err:
                logging.warning(f"⚠️ Failed to decode entry {k}: {decode_err}")

        return func.HttpResponse(
            json.dumps(product_data),
            mimetype="application/json",
            status_code=200
        )

    except Exception as e:
        logging.exception("❌ Exception in get_cache function.")
        return func.HttpResponse(
            json.dumps({"error": str(e)}),
            status_code=500,
            mimetype="application/json"
        )

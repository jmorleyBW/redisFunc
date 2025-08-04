import logging
import json
import os
import requests
import gzip
import io
import redis
import azure.functions as func

def get_oauth_token():
    url = "https://productinfo.bradfordwhite.com/webcm/rest/oauth/token?allowexpire=true&grant_type=password&language=en"
    headers = {
        "Authorization": "Basic ZXBpbS1jbGllbnQ6ZXBpbS1jbGllbnQ=",
        "username": os.getenv("API_USERNAME"),
        "password": os.getenv("API_PASSWORD"),
        "User-Agent": "Mozilla/5.0",
        "Accept": "*/*"
    }
    response = requests.post(url, headers=headers, data={})
    with gzip.GzipFile(fileobj=io.BytesIO(response.content)) as f:
        decompressed = f.read().decode("utf-8")
        json_data = json.loads(decompressed)
        return json_data.get("access_token")

def main(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('☁️ Manual Redis update started.')

    token = get_oauth_token()
    if not token:
        return func.HttpResponse("❌ Failed to get OAuth token", status_code=500)

    url = "https://productinfo.bradfordwhite.com/webcm/rest/api/items/search?forUI=true"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "*/*",
        "User-Agent": "PostmanRuntime/7.44.1"
    }

    base_payload = {
        "repositoryId": "10142",
        "userPreferenceId": "25154",
        "searchConfigList": [
            {
                "andInd": "true",
                "searchConfigAttrs": [
                    {
                        "attributeId": "1004876",
                        "defaultValue": "Yes",
                        "searchTypeCode": "10"
                    }
                ],
                "searchTypeCode": "0"
            }
        ]
    }

    redis_url = f"rediss://:{os.getenv('REDIS_KEY')}@{os.getenv('REDIS_HOST')}:{os.getenv('REDIS_PORT')}"
    redis_client = redis.from_url(redis_url)

    all_items = []
    page = 1
    page_size = 50

    while True:
        logging.info(f"🔄 Fetching page {page}...")
        payload = base_payload.copy()
        payload["page"] = page
        payload["pageSize"] = page_size

        response = requests.post(url, headers=headers, json=payload)
        response.raise_for_status()

        try:
            with gzip.GzipFile(fileobj=io.BytesIO(response.content)) as f:
                decompressed = f.read().decode("utf-8")
                product_data = json.loads(decompressed)
        except:
            product_data = response.json()

        items = product_data.get("data", {}).get("itemList", [])
        if not items:
            break
        all_items.extend(items)
        page += 1

    redis_client.set("products:data", json.dumps(all_items), ex=60 * 60 * 8)
    redis_client.delete("ProductInfo")

    for item in all_items:
        item_id = item.get("itemId")
        item_data_map = item.get("itemDataMap", {})
        filtered = {k: v for k, v in item_data_map.items() if k.startswith("F_") or k.startswith("r")}
        if item_id and filtered:
            redis_client.hset("ProductInfo", item_id, json.dumps(filtered))

    redis_client.expire("ProductInfo", 60 * 60 * 8)

    return func.HttpResponse(f"✅ Updated Redis with {len(all_items)} items", status_code=200)

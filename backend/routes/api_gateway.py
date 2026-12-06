from fastapi import APIRouter, Form, HTTPException,Depends,Request
from db.database import get_db,db_pool
from utils.helpers import generate_api_key
from utils.auth import verify_token
import requests

api_gateway=APIRouter()

@api_gateway.get("/my-dashboard")
def my_dashboard(user=Depends(verify_token)):
    conn = get_db()
    cursor = conn.cursor()
    email = user["sub"]
    try:
        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_id = cursor.fetchone()[0]


        cursor.execute("SELECT api_key, api_id FROM api_keys WHERE user_id=%s", (user_id,))
        keys = cursor.fetchall()

        result = []

        for key, api_id in keys:
            cursor.execute("SELECT name FROM apis WHERE id=%s", (api_id,))
            api_name = cursor.fetchone()[0]

            cursor.execute(
                "SELECT total_requests FROM usage_summary WHERE api_id=%s AND api_key=%s",
                (api_id, key)
            )
            usage = cursor.fetchone()
            usage = usage[0] if usage else 0


            cursor.execute(
                "SELECT balance FROM wallet WHERE api_key=%s",
                (key,)
            )
            wallet = cursor.fetchone()
            balance = wallet[0] if wallet else 0

            result.api_gatewayend({
                "api_name": api_name,
                "api_key": key,
                "usage": usage,
                "balance": balance
            })
        return {"data": result}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)

@api_gateway.get("/apis")
def get_apis():
    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute("SELECT id, name FROM apis")
        data = cursor.fetchall()

        return {"apis": data}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)


@api_gateway.post("/generate-key")
def generate_key(api_id: int = Form(...), user=Depends(verify_token)):

    conn = get_db()
    cursor = conn.cursor()
    try:
        email = user["sub"]

        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_id = cursor.fetchone()[0]

        cursor.execute(
            "SELECT api_key FROM api_keys WHERE api_id=%s AND user_id=%s",
            (api_id, user_id)
        )
        existing = cursor.fetchone()

        if existing:
            return {"api_key": existing[0]}

        key = generate_api_key()

        cursor.execute(
            "INSERT INTO api_keys (api_id, user_id, api_key) VALUES (%s, %s, %s)",
            (api_id, user_id, key)
        )
        conn.commit() 

        return {"api_key": key}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)

@api_gateway.get("/gateway/{slug}/{path:path}")
def gateway(
    slug: str,
    path: str,
    request: Request
):
    conn = get_db()
    cursor = conn.cursor()

    api_key = request.query_params.get("api_key")

    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")
        
    cursor.execute("SELECT id, base_url FROM apis WHERE slug=%s", (slug,))
    api = cursor.fetchone()

    if not api:
        raise HTTPException(status_code=404, detail="API not found")

    api_id, base_url = api


    cursor.execute(
        "SELECT * FROM api_keys WHERE api_id=%s AND api_key=%s",
        (api_id, api_key)
    )
    if not cursor.fetchone():
        raise HTTPException(status_code=403, detail="Invalid API key")

    cursor.execute(
        "SELECT total_requests FROM usage_summary WHERE api_id=%s AND api_key=%s",
        (api_id, api_key)
    )
    data = cursor.fetchone()

    total_requests = data[0] if data else 0

    # Free tier (100 requests)
    if total_requests >= 100:


        cursor.execute(
            "SELECT balance FROM wallet WHERE api_key=%s",
            (api_key,)
        )
        wallet = cursor.fetchone()

        if not wallet or wallet[0] <= 0:
            raise HTTPException(
                status_code=402,
                detail="Limit exhausted. Please recharge."
            )

        new_balance = wallet[0] - 1

        cursor.execute(
            "UPDATE wallet SET balance=%s WHERE api_key=%s",
            (new_balance, api_key)
        )

    params = dict(request.query_params)
    params.pop("api_key", None)

    url = f"{base_url}/{path}"



    cursor.execute(
        "INSERT INTO usage_logs (api_id, api_key) VALUES (%s, %s)",
        (api_id, api_key)
    )

    cursor.execute("""
        INSERT INTO usage_summary (api_id, api_key, total_requests)
        VALUES (%s, %s, 1)
        ON CONFLICT (api_id, api_key)
        DO UPDATE SET total_requests = usage_summary.total_requests + 1
    """, (api_id, api_key))

    conn.commit()

    try:
        response = requests.get(url, params=params, timeout=5)
    except requests.exceptions.RequestException as e:
        cursor.close()
        db_pool.putconn(conn) 
        return {"error": "External API failed", "details": str(e)}


    if response.status_code != 200:
        return {
            "error": "API returned error",
            "status_code": response.status_code,
            "response": response.text
        }


    try:
        return response.json()
    except:
        return {"response": response.text}
    finally:
            cursor.close()
            db_pool.putconn(conn)

@api_gateway.get("/my-usage")
def get_usage(user=Depends(verify_token)):
    conn = get_db()
    cursor = conn.cursor()
    try:
        email = user["sub"]

        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_id = cursor.fetchone()[0]

        cursor.execute("""
            SELECT apis.name, usage_summary.total_requests, api_keys.api_key
            FROM usage_summary
            JOIN api_keys ON usage_summary.api_key = api_keys.api_key
            JOIN apis ON usage_summary.api_id = apis.id
            WHERE api_keys.user_id = %s
        """, (user_id,))

        data = cursor.fetchall()

        return {"usage": data}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)

@api_gateway.get("/analytics")
def analytics(user=Depends(verify_token)):

    conn = get_db()
    cursor = conn.cursor()
    try:
        email = user["sub"]

        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_id = cursor.fetchone()[0]

        cursor.execute("SELECT api_key FROM api_keys WHERE user_id=%s", (user_id,))
        keys = [k[0] for k in cursor.fetchall()]

        if not keys:
            return {"data": []}

        format_strings = ','.join(['%s'] * len(keys))

        query = f"""
            SELECT DATE(timestamp) as day, COUNT(*) as total
            FROM usage_logs
            WHERE api_key IN ({format_strings})
            AND timestamp >= NOW() - INTERVAL '7 days'
            GROUP BY day
            ORDER BY day
        """
        cursor.execute(query, tuple(keys))
        rows = cursor.fetchall()

        return {"data": rows}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)
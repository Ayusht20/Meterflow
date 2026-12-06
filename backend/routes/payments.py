from db.database import get_db,db_pool
from fastapi import APIRouter, Form, HTTPException,Depends
from utils.auth import verify_token
from utils.razorpay import client, RAZORPAY_KEY_ID

payments=APIRouter()

@payments.post("/create-order")
def create_order(amount: float = Form(...), api_key: str = Form(...),user=Depends(verify_token)):
    try:
        conn = get_db()
        cursor = conn.cursor()
        email = user["sub"]

        # 2. Get the User ID of the logged-in user
        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_record = cursor.fetchone()
        if not user_record:
            raise HTTPException(status_code=404, detail="User not found")
        user_id = user_record[0]

        # 3. VERIFY OWNERSHIP: Does this api_key belong to this user_id?
        cursor.execute(
            "SELECT 1 FROM api_keys WHERE api_key=%s AND user_id=%s",
            (api_key, user_id)
        )
        if not cursor.fetchone():
            cursor.close()
            db_pool.putconn(conn)
            raise HTTPException(
                status_code=403, 
                detail="Unauthorized: This API key does not belong to your account."
            )
        order = client.order.create({
            "amount": int(amount * 100),
            "currency": "INR",
            "payment_capture": 1,

            "notes": {
                "user_id": str(user_id),
                "api_key": api_key,
                "amount": str(amount)
            }
        })

        return {
            "order_id": order["id"],
            "key": RAZORPAY_KEY_ID
        }

    except Exception as e:
        print("PAYMENT ERROR:", e)
        raise HTTPException(status_code=400, detail="Payment verification failed")
    finally:
        cursor.close()
        db_pool.putconn(conn)

@payments.post("/verify-payment")
def verify_payment(
    razorpay_order_id: str = Form(...),
    razorpay_payment_id: str = Form(...),
    razorpay_signature: str = Form(...),
    user=Depends(verify_token)
):
    conn = get_db()
    cursor = conn.cursor()

    try:

        # ---------------- VERIFY SIGNATURE ----------------
        client.utility.verify_payment_signature({
            "razorpay_order_id": razorpay_order_id,
            "razorpay_payment_id": razorpay_payment_id,
            "razorpay_signature": razorpay_signature
        })

        # ---------------- CURRENT USER ----------------
        email = user["sub"]

        cursor.execute(
            "SELECT id FROM users WHERE email=%s",
            (email,)
        )

        current_user = cursor.fetchone()

        if not current_user:
            raise HTTPException(
                status_code=404,
                detail="User not found"
            )

        current_user_id = current_user[0]

        # ---------------- FETCH ORDER FROM RAZORPAY ----------------
        order = client.order.fetch(razorpay_order_id)

        notes = order.get("notes", {})

        stored_user_id = int(notes.get("user_id"))
        api_key = notes.get("api_key")
        amount = float(notes.get("amount"))

        # ---------------- OWNERSHIP VALIDATION ----------------
        if current_user_id != stored_user_id:
            raise HTTPException(
                status_code=403,
                detail="Unauthorized payment verification"
            )

        # ---------------- DUPLICATE PAYMENT CHECK ----------------
        cursor.execute(
            """
            SELECT 1
            FROM payments
            WHERE razorpay_payment_id=%s
            """,
            (razorpay_payment_id,)
        )

        if cursor.fetchone():
            raise HTTPException(
                status_code=400,
                detail="Payment already processed"
            )

        # ---------------- CALCULATE CREDITS ----------------
        credits = int(amount * 500)

        # ---------------- UPDATE WALLET ----------------
        cursor.execute(
            """
            SELECT balance
            FROM wallet
            WHERE api_key=%s
            """,
            (api_key,)
        )

        wallet = cursor.fetchone()

        if wallet:

            cursor.execute(
                """
                UPDATE wallet
                SET balance = balance + %s
                WHERE api_key=%s
                """,
                (credits, api_key)
            )

        else:

            cursor.execute(
                """
                INSERT INTO wallet
                (api_key, balance)
                VALUES (%s, %s)
                """,
                (api_key, credits)
            )

        # ---------------- STORE PAYMENT HISTORY ----------------
        cursor.execute(
            """
            INSERT INTO payments
            (
                api_key,
                amount,
                credits,
                razorpay_payment_id
            )
            VALUES (%s, %s, %s, %s)
            """,
            (
                api_key,
                amount,
                credits,
                razorpay_payment_id
            )
        )

        conn.commit()

        return {
            "message": "Payment successful ✅"
        }

    except HTTPException as e:
        conn.rollback()
        raise e

    except Exception as e:

        conn.rollback()

        print("VERIFY PAYMENT ERROR:", e)

        raise HTTPException(
            status_code=500,
            detail="Payment verification failed"
        )

    finally:
        cursor.close()
        db_pool.putconn(conn)


@payments.get("/payments")
def get_payments(user=Depends(verify_token)):

    conn = get_db()
    cursor = conn.cursor()
    try:
        email = user["sub"]

        cursor.execute("SELECT id FROM users WHERE email=%s", (email,))
        user_id = cursor.fetchone()[0]

        cursor.execute("""
            SELECT amount, credits, razorpay_payment_id, created_at
            FROM payments
            WHERE api_key IN (
                SELECT api_key FROM api_keys WHERE user_id=%s
            )
            ORDER BY created_at DESC
        """, (user_id,))
        data = cursor.fetchall()
        return {"payments": data}
    except HTTPException as e:
        raise e
    finally:
        cursor.close()
        db_pool.putconn(conn)